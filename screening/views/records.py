import csv

from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import engine
from ..logic import (
    LINES,
    explain,
    finest_drawable,
    follow_up,
    inconsistent_eyes,
    label,
    limited_by_screen,
    line_sizes,
    plausible_calibration,
    valid_setup,
)
from ..models import ContentBlock, ExaminationSession, Record, ScreeningRule
from ..services.examination import CLINICAL_NOT_ASSESSED
from ..services.reports import build_legacy_record_pdf_bytes
from .public import RUN_KEY, SESSION_OK, privacy

GUEST_KEY = 'guest_result'


def calibrate(request):
    if not request.session.get(SESSION_OK):
        return redirect('home')
    return render(
        request,
        'calibrate.html',
        {'setup_notes': ContentBlock.text(ContentBlock.SETUP)},
    )


def _setup_from(data):
    """Read and validate px / dist / cal from GET or POST data; None if unusable."""
    try:
        px, dist = float(data['px']), float(data['dist'])
    except (KeyError, ValueError):
        return None
    if not valid_setup(dist, px) or finest_drawable(line_sizes(dist, px)) is None:
        return None
    return px, dist, data.get('cal') == '1'


def test_view(request):
    """Start page of the quick test: glasses checkbox and a notice about the screen's limits."""
    if not request.session.get(SESSION_OK):
        return redirect('home')
    setup = _setup_from(request.GET)
    if setup is None:
        return redirect('calibrate')
    px, dist, calibrated = setup
    undrawable = [s['den'] for s in line_sizes(dist, px) if not s['drawable']]
    return render(
        request,
        'test.html',
        {
            'px': px,
            'dist': dist,
            'calibrated': calibrated,
            'undrawable': undrawable,
            'undrawable_labels': ', '.join(f'6/{d}' for d in undrawable),
        },
    )


@require_POST
def test_start(request):
    if not request.session.get(SESSION_OK):
        return redirect('home')
    setup = _setup_from(request.POST)
    if setup is None:
        return redirect('calibrate')
    px, dist, calibrated = setup
    mode = request.POST.get('mode', engine.MODE_TUMBLING_E)
    request.session[RUN_KEY] = engine.new_run(
        dist, px, calibrated, bool(request.POST.get('glasses')), mode=mode
    )
    return redirect('test_run')


def _current_run(request):
    if not request.session.get(SESSION_OK):
        return None
    return request.session.get(RUN_KEY)


def test_run(request):
    run = _current_run(request)
    if not run:
        return redirect('calibrate')
    progress_pct = min(100, int((run['shown'] / 5) * 100))
    ctx = {
        'phase': run['phase'],
        'trial': run['trial'],
        'eye': engine.current_eye(run),
        'other_eye': engine.other_eye(run),
        'status': engine.status(run),
        'mode': run.get('mode', engine.MODE_TUMBLING_E),
        'choices': run.get('choices', engine.DIRS),
        'progress_pct': progress_pct,
        'line_label': f"6/{LINES[run['line']]}",
    }
    return render(request, 'test_run.html', ctx)


@require_POST
def test_next(request):
    run = _current_run(request)
    if not run:
        return redirect('calibrate')
    if run['phase'] == engine.BETWEEN:
        engine.begin_trials(run)
        request.session[RUN_KEY] = run
    return redirect('test_run')


@require_POST
def test_answer(request):
    run = _current_run(request)
    if not run:
        return redirect('calibrate')
    try:
        trial = int(request.POST.get('trial', ''))
    except ValueError:
        trial = None
    if run['phase'] != engine.TRIAL or trial != run['trial']:
        return redirect('test_run')
    try:
        engine.answer(run, request.POST.get('direction'))
    except ValueError:
        return redirect('test_run')
    if run['phase'] == engine.DONE:
        return _finish_run(request, run)
    request.session[RUN_KEY] = run
    return redirect('test_run')


def test_symbol(request):
    """The optotype image for the symbol currently on screen (SVG drawn by Python)."""
    run = _current_run(request)
    if not run or run['phase'] != engine.TRIAL or request.GET.get('t') != str(run['trial']):
        raise Http404
    resp = HttpResponse(engine.render_current_symbol_svg(run), content_type='image/svg+xml')
    resp['Cache-Control'] = 'no-store'
    return resp


def _finish_run(request, run):
    data = engine.finish_data(run)
    request.session.pop(RUN_KEY, None)
    if request.user.is_authenticated:
        rec = Record.objects.create(user=request.user, **data)
        return redirect('result', pk=rec.pk)
    request.session[GUEST_KEY] = data
    return redirect('guest_result')


def result_context(rec):
    """Everything the result page needs, derived from a (saved or unsaved) Record."""
    rule = ScreeningRule.current()
    responses = rec.responses or {}
    inconsistent = inconsistent_eyes(responses, rule.min_top_line_correct)
    needs, notes = follow_up(
        rec.right_den,
        rec.left_den,
        rule.threshold_den,
        rule.eye_difference_lines,
        inconsistent,
    )

    warnings = []
    if not rec.calibrated:
        warnings.append(
            'The screen size was not confirmed with a card. Treat this result as an '
            'educational prototype, not a measurement.'
        )
    if not plausible_calibration(rec.px_per_mm):
        warnings.append(
            'The calibration value looks unusual for a normal screen, so the symbol '
            'sizes may be wrong. Check browser zoom and repeat the card step.'
        )
    sizes = line_sizes(rec.distance_m, rec.px_per_mm)
    for eye, den in (('right', rec.right_den), ('left', rec.left_den)):
        if limited_by_screen(den, sizes):
            warnings.append(
                f'On this screen and distance the smallest symbols could not be drawn accurately, '
                f'so your {eye} eye result cannot be better than {label(den)}. '
                'Sit further away or use a higher-resolution screen to test finer lines.'
            )

    table = []
    for den in LINES:
        row = {'den': den}
        for eye in ('right', 'left'):
            found = next((r['correct'] for r in responses.get(eye, []) if r['den'] == den), None)
            row[eye] = found
        if row['right'] is not None or row['left'] is not None:
            table.append(row)

    return {
        'rec': rec,
        'needs': needs,
        'notes': notes,
        'warnings': warnings,
        'table': table,
        'explain_right': explain(rec.right_den),
        'explain_left': explain(rec.left_den),
        'result_notes': ContentBlock.text(ContentBlock.RESULT),
        'not_assessed': CLINICAL_NOT_ASSESSED,
    }


@login_required
def result(request, pk):
    rec = get_object_or_404(Record, pk=pk, user=request.user)
    return render(request, 'result.html', result_context(rec))


def guest_result(request):
    data = request.session.get(GUEST_KEY)
    if not data:
        return redirect('home')
    ctx = result_context(Record(**data))
    ctx['guest'] = True
    return render(request, 'result.html', ctx)


@login_required
@require_POST
def save_guest(request):
    data = request.session.pop(GUEST_KEY, None)
    if not data:
        return redirect('history')
    rec = Record.objects.create(user=request.user, **data)
    return redirect('result', pk=rec.pk)


@login_required
def history(request):
    qs = Record.objects.filter(user=request.user).select_related('examination_session').order_by('-created')
    sessions_qs = ExaminationSession.objects.filter(user=request.user).select_related(
        'visual_acuity', 'calibration', 'report'
    ).order_by('-started_at')

    q = (request.GET.get('q') or '').strip()
    date_from = (request.GET.get('date_from') or '').strip()
    date_to = (request.GET.get('date_to') or '').strip()
    outcome = (request.GET.get('outcome') or 'all').strip()

    if q:
        qs = qs.filter(
            Q(right_den__icontains=q)
            | Q(left_den__icontains=q)
            | Q(examination_session__exam_code__icontains=q)
            | Q(examination_session__patient_name__icontains=q)
        )
        sessions_qs = sessions_qs.filter(
            Q(exam_code__icontains=q) | Q(patient_name__icontains=q)
        )
    if date_from:
        qs = qs.filter(created__date__gte=date_from)
        sessions_qs = sessions_qs.filter(started_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(created__date__lte=date_to)
        sessions_qs = sessions_qs.filter(started_at__date__lte=date_to)

    rule = ScreeningRule.current()
    if outcome == 'calibrated':
        qs = qs.filter(calibrated=True)
    elif outcome == 'uncalibrated':
        qs = qs.filter(calibrated=False)
    elif outcome == 'follow_up':
        qs = qs.filter(
            Q(right_den__isnull=True)
            | Q(left_den__isnull=True)
            | Q(right_den__gt=rule.threshold_den)
            | Q(left_den__gt=rule.threshold_den)
        )
    elif outcome == 'within_threshold':
        qs = qs.filter(
            right_den__lte=rule.threshold_den,
            left_den__lte=rule.threshold_den,
        )

    all_for_chart = list(Record.objects.filter(user=request.user).order_by('created'))
    chart = {
        'labels': [timezone.localtime(r.created).strftime('%d %b %H:%M') for r in all_for_chart],
        'right': [r.right_den or 120 for r in all_for_chart],
        'left': [r.left_den or 120 for r in all_for_chart],
    }

    paginator = Paginator(qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(
        request,
        'history.html',
        {
            'recs': page_obj.object_list,
            'page_obj': page_obj,
            'total_filtered': paginator.count,
            'sessions': sessions_qs[:20],
            'chart': chart,
            'q': q,
            'date_from': date_from,
            'date_to': date_to,
            'outcome': outcome,
        },
    )


@login_required
def export_history(request):
    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = 'attachment; filename="eyepower_history.csv"'
    w = csv.writer(resp)
    w.writerow([
        'date',
        'right_eye',
        'left_eye',
        'glasses_worn',
        'distance_m',
        'px_per_mm',
        'calibrated_with_card',
    ])
    for r in Record.objects.filter(user=request.user).order_by('created'):
        w.writerow([
            timezone.localtime(r.created).strftime('%Y-%m-%d %H:%M'),
            r.right_label,
            r.left_label,
            'yes' if r.glasses else 'no',
            r.distance_m,
            round(r.px_per_mm, 3),
            'yes' if r.calibrated else 'no',
        ])
    return resp


@login_required
@require_POST
def delete_record(request, pk):
    get_object_or_404(Record, pk=pk, user=request.user).delete()
    return redirect('history')


@login_required
@require_POST
def delete_account(request):
    if request.POST.get('confirm') != 'DELETE':
        return privacy(request, error=True)
    user = request.user
    logout(request)
    user.delete()
    return redirect('home')


@login_required
def report_pdf(request, pk):
    rec = get_object_or_404(Record, pk=pk, user=request.user)
    pdf_bytes = build_legacy_record_pdf_bytes(rec, request.user)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="eyepower-report-{rec.pk}.pdf"'
    return response


@login_required
def report_preview(request, pk):
    rec = get_object_or_404(Record, pk=pk, user=request.user)
    ctx = result_context(rec)
    return render(request, 'report_preview.html', ctx)
