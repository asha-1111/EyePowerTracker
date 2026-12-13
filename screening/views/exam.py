from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import engine
from ..forms import (
    AstigmatismForm,
    EyeAlignmentForm,
    EyeMovementForm,
    NearVisionForm,
    PatientInfoForm,
    SymptomAssessmentForm,
)
from ..logic import LINES, explain, line_sizes
from ..models import (
    AstigmatismResult,
    CalibrationRecord,
    ColorVisionResult,
    ContentBlock,
    ExaminationSession,
    EyeAlignmentResult,
    EyeMovementResult,
    NearVisionResult,
    Record,
    SymptomAssessment,
    VisualAcuityResult,
)
from ..services.examination import (
    CLINICAL_NOT_ASSESSED,
    build_session_summary_context,
    evaluate_visual_acuity_findings,
    finalize_examination_session,
    get_or_create_profile,
    get_step_list_for_session,
    next_incomplete_step,
    save_calibration_for_session,
)
from ..services.modules import (
    COLOR_PLATES,
    NEAR_LEVELS,
    NEAR_VERIFICATION_WORDS,
    PLATE_BY_ID,
    evaluate_color_vision,
    interpret_near_vision,
    randomized_plate_order,
    render_astigmatism_dial_svg,
    render_color_plate_svg,
    summarize_alignment,
    summarize_astigmatism,
    summarize_movement,
    summarize_symptoms,
)
from ..services.reports import build_examination_pdf_bytes
from .public import symptom_texts


def _get_user_session(request, session_id):
    return get_object_or_404(ExaminationSession, pk=session_id, user=request.user)


def _exam_run_key(session_id):
    return f'exam_va_run_{session_id}'


def _color_order_key(session_id):
    return f'exam_color_order_{session_id}'


def _require_consent_or_redirect(session):
    if session.urgent_symptoms_flagged or session.status == ExaminationSession.STATUS_URGENT_STOPPED:
        return redirect('exam_consent_safety', session_id=session.pk)
    if not session.consent_accepted:
        return redirect('exam_consent_safety', session_id=session.pk)
    return None


@login_required
def exam_start(request):
    profile = get_or_create_profile(request.user)
    active_sessions = ExaminationSession.objects.filter(
        user=request.user,
        status__in=[ExaminationSession.STATUS_IN_PROGRESS, ExaminationSession.STATUS_PAUSED],
    ).order_by('-updated_at')

    if request.method == 'POST':
        full_name = request.user.get_full_name() or request.user.username
        session = ExaminationSession.objects.create(
            user=request.user,
            patient_name=full_name,
            age=profile.age,
            uses_glasses=profile.wears_corrective_lenses,
            previous_screening_info=profile.previous_screening_notes,
            current_step='patient_info',
        )
        return redirect('exam_patient_info', session_id=session.pk)

    return render(request, 'examination/start.html', {
        'active_sessions': active_sessions,
        'profile': profile,
    })


@login_required
def exam_patient_info(request, session_id):
    session = _get_user_session(request, session_id)
    form = PatientInfoForm(request.POST or None, instance=session)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.status = ExaminationSession.STATUS_IN_PROGRESS
        obj.mark_step_done('patient_info')
        if not obj.consent_accepted:
            obj.current_step = 'consent_safety'
        obj.save()
        return redirect('exam_consent_safety', session_id=session.pk)
    return render(request, 'examination/patient_info.html', {
        'session': session,
        'form': form,
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_consent_safety(request, session_id):
    session = _get_user_session(request, session_id)
    urgent_list = symptom_texts()
    routine_check_options = [
        'Blurred vision',
        'Mild headaches',
        'Eye strain',
        'Dry eyes',
        'Mild redness',
        'Light sensitivity',
        'Double vision',
    ]

    if request.method == 'POST':
        selected_urgent = request.POST.getlist('urgent')
        selected_routine = request.POST.getlist('routine_symptoms')
        consent = bool(request.POST.get('consent'))

        if selected_urgent:
            session.urgent_symptoms_flagged = True
            session.urgent_symptoms_details = selected_urgent
            session.safety_check_symptoms = selected_routine
            session.status = ExaminationSession.STATUS_URGENT_STOPPED
            session.save(update_fields=[
                'urgent_symptoms_flagged',
                'urgent_symptoms_details',
                'safety_check_symptoms',
                'status',
                'updated_at',
            ])
            request.session.pop(_exam_run_key(session.pk), None)
            return render(request, 'examination/consent_safety.html', {
                'session': session,
                'urgent_list': urgent_list,
                'routine_options': routine_check_options,
                'urgent_blocked': True,
                'safety_notes': ContentBlock.text(ContentBlock.SAFETY),
                'steps': get_step_list_for_session(session),
            })

        if not consent:
            return render(request, 'examination/consent_safety.html', {
                'session': session,
                'urgent_list': urgent_list,
                'routine_options': routine_check_options,
                'consent_error': True,
                'safety_notes': ContentBlock.text(ContentBlock.SAFETY),
                'steps': get_step_list_for_session(session),
            }, status=400)

        session.urgent_symptoms_flagged = False
        session.urgent_symptoms_details = []
        session.safety_check_symptoms = selected_routine
        session.consent_accepted = True
        session.consent_timestamp = timezone.now()
        session.status = ExaminationSession.STATUS_IN_PROGRESS
        session.mark_step_done('consent_safety')
        session.current_step = 'instructions'
        session.save()
        return redirect('exam_instructions', session_id=session.pk)

    return render(request, 'examination/consent_safety.html', {
        'session': session,
        'urgent_list': urgent_list,
        'routine_options': routine_check_options,
        'urgent_blocked': session.urgent_symptoms_flagged,
        'safety_notes': ContentBlock.text(ContentBlock.SAFETY),
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_instructions(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    if request.method == 'POST':
        session.mark_step_done('instructions')
        session.current_step = 'calibration'
        session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
        return redirect('exam_calibration', session_id=session.pk)
    return render(request, 'examination/instructions.html', {
        'session': session,
        'setup_notes': ContentBlock.text(ContentBlock.SETUP),
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_calibration(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    profile = get_or_create_profile(request.user)
    existing = getattr(session, 'calibration', None)
    error = None

    if request.method == 'POST':
        px = request.POST.get('px')
        dist = request.POST.get('dist')
        cal_flag = request.POST.get('cal') == '1'
        screen_w = request.POST.get('screen_w', 0)
        screen_h = request.POST.get('screen_h', 0)
        dpr = request.POST.get('dpr', 1.0)
        try:
            screen_w_int = int(screen_w or 0)
            screen_h_int = int(screen_h or 0)
            dpr_float = float(dpr or 1.0)
        except (TypeError, ValueError):
            screen_w_int, screen_h_int, dpr_float = 0, 0, 1.0

        rec, error = save_calibration_for_session(
            session=session,
            user=request.user,
            px_per_mm=px,
            distance_m=dist,
            card_calibrated=cal_flag,
            screen_width_px=screen_w_int,
            screen_height_px=screen_h_int,
            device_pixel_ratio=dpr_float,
        )
        if rec:
            messages.success(request, 'Display calibration saved and validated.')
            return redirect('exam_visual_acuity', session_id=session.pk)

    return render(
        request,
        'examination/calibration.html',
        {
            'session': session,
            'existing': existing,
            'default_dist': existing.distance_m if existing else profile.preferred_distance_m,
            'default_px': existing.px_per_mm if existing else 3.78,
            'error': error,
            'setup_notes': ContentBlock.text(ContentBlock.SETUP),
            'steps': get_step_list_for_session(session),
        },
        status=400 if error else 200,
    )


@login_required
def exam_progress(request, session_id):
    session = _get_user_session(request, session_id)
    steps = get_step_list_for_session(session)
    nxt = next_incomplete_step(session)
    return render(request, 'examination/progress.html', {
        'session': session,
        'steps': steps,
        'next_step': nxt,
    })


@login_required
@require_POST
def exam_pause(request, session_id):
    session = _get_user_session(request, session_id)
    if session.status == ExaminationSession.STATUS_IN_PROGRESS:
        session.status = ExaminationSession.STATUS_PAUSED
        session.save(update_fields=['status', 'updated_at'])
        messages.info(request, f'Examination {session.exam_code} paused. You can resume anytime from your dashboard.')
    return redirect('dashboard')


@login_required
def exam_visual_acuity(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    cal = getattr(session, 'calibration', None)
    if not cal:
        messages.warning(request, 'Please complete device calibration before starting visual acuity.')
        return redirect('exam_calibration', session_id=session.pk)

    sizes = line_sizes(cal.distance_m, cal.px_per_mm)
    undrawable = [s['den'] for s in sizes if not s['drawable']]

    if request.method == 'POST':
        mode = request.POST.get('chart_mode', engine.MODE_TUMBLING_E)
        glasses = bool(request.POST.get('glasses'))
        session.uses_glasses = glasses
        session.save(update_fields=['uses_glasses', 'updated_at'])
        request.session[_exam_run_key(session.pk)] = engine.new_run(
            cal.distance_m,
            cal.px_per_mm,
            cal.card_calibrated,
            glasses,
            mode=mode,
        )
        return redirect('exam_visual_acuity_run', session_id=session.pk)

    return render(request, 'examination/visual_acuity_intro.html', {
        'session': session,
        'cal': cal,
        'undrawable': undrawable,
        'undrawable_labels': ', '.join(f'6/{d}' for d in undrawable),
        'existing': getattr(session, 'visual_acuity', None),
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_visual_acuity_run(request, session_id):
    session = _get_user_session(request, session_id)
    run = request.session.get(_exam_run_key(session.pk))
    if not run:
        return redirect('exam_visual_acuity', session_id=session.pk)
    progress_pct = min(100, int((run['shown'] / 5) * 100))
    return render(request, 'examination/visual_acuity_run.html', {
        'session': session,
        'phase': run['phase'],
        'trial': run['trial'],
        'eye': engine.current_eye(run),
        'other_eye': engine.other_eye(run),
        'status': engine.status(run),
        'mode': run.get('mode', engine.MODE_TUMBLING_E),
        'choices': run.get('choices', engine.DIRS),
        'progress_pct': progress_pct,
        'line_label': f"6/{LINES[run['line']]}",
        'steps': get_step_list_for_session(session),
    })


@login_required
@require_POST
def exam_visual_acuity_next(request, session_id):
    session = _get_user_session(request, session_id)
    key = _exam_run_key(session.pk)
    run = request.session.get(key)
    if not run:
        return redirect('exam_visual_acuity', session_id=session.pk)
    if run['phase'] == engine.BETWEEN:
        engine.begin_trials(run)
        request.session[key] = run
    return redirect('exam_visual_acuity_run', session_id=session.pk)


@login_required
@require_POST
def exam_visual_acuity_answer(request, session_id):
    session = _get_user_session(request, session_id)
    key = _exam_run_key(session.pk)
    run = request.session.get(key)
    if not run:
        return redirect('exam_visual_acuity', session_id=session.pk)
    try:
        trial = int(request.POST.get('trial', ''))
    except ValueError:
        trial = None
    if run['phase'] != engine.TRIAL or trial != run['trial']:
        return redirect('exam_visual_acuity_run', session_id=session.pk)
    try:
        engine.answer(run, request.POST.get('direction'))
    except ValueError:
        return redirect('exam_visual_acuity_run', session_id=session.pk)

    if run['phase'] == engine.DONE:
        data = engine.finish_data(run)
        request.session.pop(key, None)
        rec = Record.objects.create(user=request.user, **data)
        session.acuity_record = rec
        needs, notes, warnings = evaluate_visual_acuity_findings(
            data['right_den'],
            data['left_den'],
            data['responses'],
            data['distance_m'],
            data['px_per_mm'],
            data['calibrated'],
        )
        VisualAcuityResult.objects.update_or_create(
            session=session,
            defaults={
                'record': rec,
                'chart_mode': run.get('mode', engine.MODE_TUMBLING_E),
                'glasses_worn': data['glasses'],
                'right_den': data['right_den'],
                'left_den': data['left_den'],
                'right_responses': data['responses']['right'],
                'left_responses': data['responses']['left'],
                'warnings': warnings,
                'follow_up_needed': needs,
                'follow_up_notes': notes,
            },
        )
        session.mark_step_done('visual_acuity')
        session.current_step = 'near_vision'
        session.save(update_fields=['acuity_record', 'completed_steps', 'current_step', 'updated_at'])
        return redirect('exam_right_eye_results', session_id=session.pk)

    request.session[key] = run
    return redirect('exam_visual_acuity_run', session_id=session.pk)


@login_required
def exam_visual_acuity_symbol(request, session_id):
    session = _get_user_session(request, session_id)
    run = request.session.get(_exam_run_key(session.pk))
    if not run or run['phase'] != engine.TRIAL or request.GET.get('t') != str(run['trial']):
        raise Http404
    resp = HttpResponse(engine.render_current_symbol_svg(run), content_type='image/svg+xml')
    resp['Cache-Control'] = 'no-store'
    return resp


@login_required
def exam_near_vision(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    existing = getattr(session, 'near_vision', None)
    cal = getattr(session, 'calibration', None)
    px_per_mm = cal.px_per_mm if cal else 3.78

    if request.method == 'POST':
        form = NearVisionForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            right_ans = (cd.get('right_verification_answer') or '').strip()
            left_ans = (cd.get('left_verification_answer') or '').strip()
            r_ok = right_ans == NEAR_VERIFICATION_WORDS['right']['answer']
            l_ok = left_ans == NEAR_VERIFICATION_WORDS['left']['answer']
            summary = interpret_near_vision(
                cd['right_eye_level'],
                cd['left_eye_level'],
                cd['viewing_distance_cm'],
                r_ok,
                l_ok,
            )
            NearVisionResult.objects.update_or_create(
                session=session,
                defaults={
                    'viewing_distance_cm': cd['viewing_distance_cm'],
                    'right_eye_level': cd['right_eye_level'],
                    'left_eye_level': cd['left_eye_level'],
                    'both_eyes_level': cd.get('both_eyes_level') or '',
                    'right_verification_passed': r_ok,
                    'left_verification_passed': l_ok,
                    'responses': {
                        'right_verification': right_ans,
                        'left_verification': left_ans,
                    },
                    'summary_text': summary,
                },
            )
            session.mark_step_done('near_vision')
            session.current_step = 'color_vision'
            session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
            messages.success(request, 'Near vision screening saved.')
            return redirect('exam_color_vision', session_id=session.pk)
    else:
        initial = {}
        if existing:
            initial = {
                'viewing_distance_cm': existing.viewing_distance_cm,
                'right_eye_level': existing.right_eye_level,
                'left_eye_level': existing.left_eye_level,
                'both_eyes_level': existing.both_eyes_level,
            }
        form = NearVisionForm(initial=initial)

    return render(request, 'examination/near_vision.html', {
        'session': session,
        'form': form,
        'near_levels': NEAR_LEVELS,
        'verification': NEAR_VERIFICATION_WORDS,
        'px_per_mm': px_per_mm,
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_color_vision(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard

    order_key = _color_order_key(session.pk)
    plate_order = request.session.get(order_key)
    if not plate_order:
        plate_order = randomized_plate_order()
        request.session[order_key] = plate_order
    plates = [PLATE_BY_ID[pid] for pid in plate_order if pid in PLATE_BY_ID]
    error = None

    if request.method == 'POST':
        submitted = {}
        for plate in plates:
            val = (request.POST.get(f'plate_{plate["id"]}') or '').strip()
            if val and not (val.isdigit() and 1 <= len(val) <= 2):
                error = 'Please enter numeric values (1–2 digits) or leave blank if unreadable.'
                break
            submitted[plate['id']] = val

        if not error:
            evaluated = evaluate_color_vision(submitted)
            ColorVisionResult.objects.update_or_create(
                session=session,
                defaults=evaluated,
            )
            session.mark_step_done('color_vision')
            session.current_step = 'astigmatism'
            session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
            messages.success(request, 'Color vision screening recorded.')
            return redirect('exam_astigmatism', session_id=session.pk)

    return render(
        request,
        'examination/color_vision.html',
        {
            'session': session,
            'plates': plates,
            'existing': getattr(session, 'color_vision', None),
            'error': error,
            'steps': get_step_list_for_session(session),
        },
        status=400 if error else 200,
    )


@login_required
def exam_color_plate_svg(request, session_id, plate_id):
    _get_user_session(request, session_id)
    if plate_id not in PLATE_BY_ID:
        raise Http404
    svg = render_color_plate_svg(plate_id)
    resp = HttpResponse(svg, content_type='image/svg+xml')
    resp['Cache-Control'] = 'no-store'
    return resp


@login_required
def exam_astigmatism(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    existing = getattr(session, 'astigmatism', None)

    if request.method == 'POST':
        form = AstigmatismForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            r_uni = cd['right_eye_uniform'] == 'yes'
            l_uni = cd['left_eye_uniform'] == 'yes'
            r_axis = '' if r_uni else cd.get('right_darker_axis', '')
            l_axis = '' if l_uni else cd.get('left_darker_axis', '')
            summary = summarize_astigmatism(r_uni, r_axis, l_uni, l_axis)
            AstigmatismResult.objects.update_or_create(
                session=session,
                defaults={
                    'right_eye_uniform': r_uni,
                    'right_darker_axis': r_axis,
                    'left_eye_uniform': l_uni,
                    'left_darker_axis': l_axis,
                    'observations': {'notes': cd.get('notes', '')},
                    'summary_text': summary,
                },
            )
            session.mark_step_done('astigmatism')
            session.current_step = 'eye_alignment'
            session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
            messages.success(request, 'Astigmatism screening observation saved.')
            return redirect('exam_alignment', session_id=session.pk)
    else:
        initial = {}
        if existing:
            initial = {
                'right_eye_uniform': 'yes' if existing.right_eye_uniform else 'no',
                'right_darker_axis': existing.right_darker_axis,
                'left_eye_uniform': 'yes' if existing.left_eye_uniform else 'no',
                'left_darker_axis': existing.left_darker_axis,
                'notes': (existing.observations or {}).get('notes', ''),
            }
        form = AstigmatismForm(initial=initial)

    return render(request, 'examination/astigmatism.html', {
        'session': session,
        'form': form,
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_astigmatism_svg(request, session_id):
    _get_user_session(request, session_id)
    resp = HttpResponse(render_astigmatism_dial_svg(), content_type='image/svg+xml')
    resp['Cache-Control'] = 'no-store'
    return resp


@login_required
def exam_alignment(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    existing = getattr(session, 'alignment', None)
    form = EyeAlignmentForm(request.POST or None, instance=existing)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.session = session
        obj.summary_text = summarize_alignment(
            obj.right_cover_shift, obj.left_cover_shift, obj.diplopia_reported
        )
        obj.save()
        session.mark_step_done('eye_alignment')
        session.current_step = 'eye_movement'
        session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
        messages.success(request, 'Eye alignment screening saved.')
        return redirect('exam_movement', session_id=session.pk)

    return render(request, 'examination/alignment.html', {
        'session': session,
        'form': form,
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_movement(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    existing = getattr(session, 'movement', None)
    form = EyeMovementForm(request.POST or None, instance=existing)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.session = session
        obj.summary_text = summarize_movement(
            obj.horizontal_smoothness,
            obj.vertical_smoothness,
            obj.discomfort_or_pulling,
            obj.double_vision_during_tracking,
        )
        obj.save()
        session.mark_step_done('eye_movement')
        session.current_step = 'symptoms'
        session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
        messages.success(request, 'Eye movement screening saved.')
        return redirect('exam_symptoms', session_id=session.pk)

    return render(request, 'examination/movement.html', {
        'session': session,
        'form': form,
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_symptoms(request, session_id):
    session = _get_user_session(request, session_id)
    guard = _require_consent_or_redirect(session)
    if guard:
        return guard
    existing = getattr(session, 'symptoms', None)
    form = SymptomAssessmentForm(request.POST or None, instance=existing)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.session = session
        obj.severity_score = obj.compute_severity_score()
        obj.summary_text = summarize_symptoms(obj)
        obj.save()
        session.mark_step_done('symptoms')
        session.current_step = 'summary'
        session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
        return redirect('exam_summary', session_id=session.pk)

    return render(request, 'examination/symptoms.html', {
        'session': session,
        'form': form,
        'steps': get_step_list_for_session(session),
    })


@login_required
def exam_right_eye_results(request, session_id):
    session = _get_user_session(request, session_id)
    va = getattr(session, 'visual_acuity', None)
    near = getattr(session, 'near_vision', None)
    astig = getattr(session, 'astigmatism', None)
    alignment = getattr(session, 'alignment', None)
    return render(request, 'results/eye_detail.html', {
        'session': session,
        'eye_name': 'Right Eye (OD)',
        'eye_side': 'right',
        'va': va,
        'acuity_label': va.right_label if va else 'Not assessed',
        'acuity_explain': explain(va.right_den) if va else 'Distance visual acuity has not been completed yet.',
        'eye_rows': va.right_responses if va else [],
        'near_level': near.right_eye_level if near else 'Not assessed',
        'astig_uniform': astig.right_eye_uniform if astig else None,
        'astig_axis': astig.right_darker_axis if astig else '',
        'alignment_shift': alignment.get_right_cover_shift_display() if alignment else 'Not assessed',
        'next_url_name': 'exam_left_eye_results',
        'next_label': 'View Left Eye Results',
    })


@login_required
def exam_left_eye_results(request, session_id):
    session = _get_user_session(request, session_id)
    va = getattr(session, 'visual_acuity', None)
    near = getattr(session, 'near_vision', None)
    astig = getattr(session, 'astigmatism', None)
    alignment = getattr(session, 'alignment', None)
    return render(request, 'results/eye_detail.html', {
        'session': session,
        'eye_name': 'Left Eye (OS)',
        'eye_side': 'left',
        'va': va,
        'acuity_label': va.left_label if va else 'Not assessed',
        'acuity_explain': explain(va.left_den) if va else 'Distance visual acuity has not been completed yet.',
        'eye_rows': va.left_responses if va else [],
        'near_level': near.left_eye_level if near else 'Not assessed',
        'astig_uniform': astig.left_eye_uniform if astig else None,
        'astig_axis': astig.left_darker_axis if astig else '',
        'alignment_shift': alignment.get_left_cover_shift_display() if alignment else 'Not assessed',
        'next_url_name': 'exam_near_vision' if near is None else 'exam_summary',
        'next_label': 'Continue to Near Vision Test' if near is None else 'Go to Examination Summary',
    })


@login_required
def exam_summary(request, session_id):
    session = _get_user_session(request, session_id)
    summary = finalize_examination_session(session)
    summary['steps'] = get_step_list_for_session(session)
    return render(request, 'examination/summary.html', summary)


@login_required
def exam_report_detail(request, session_id):
    session = _get_user_session(request, session_id)
    summary = build_session_summary_context(session)
    if not summary['report']:
        summary = finalize_examination_session(session)
    return render(request, 'results/detailed_report.html', summary)


@login_required
def exam_report_preview(request, session_id):
    session = _get_user_session(request, session_id)
    summary = build_session_summary_context(session)
    if not summary['report']:
        summary = finalize_examination_session(session)
    return render(request, 'results/exam_report_preview.html', summary)


@login_required
def exam_report_pdf(request, session_id):
    session = _get_user_session(request, session_id)
    if not hasattr(session, 'report'):
        finalize_examination_session(session)
    pdf_bytes = build_examination_pdf_bytes(session)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="eyepower-{session.exam_code}.pdf"'
    return response


@login_required
@require_POST
def exam_delete(request, session_id):
    session = _get_user_session(request, session_id)
    if session.acuity_record:
        session.acuity_record.delete()
    session.delete()
    messages.success(request, 'Examination session deleted.')
    return redirect('history')
