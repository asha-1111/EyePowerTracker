from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Avg
from django.shortcuts import redirect, render
from django.utils.timezone import localtime

from ..forms import AccountSettingsForm, ProfileUpdateForm, RegisterForm
from ..models import ExaminationSession, Record
from ..services.examination import get_or_create_profile, next_incomplete_step

GUEST_KEY = 'guest_result'


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        get_or_create_profile(user)
        login(request, user)
        return redirect('guest_result' if request.session.get(GUEST_KEY) else 'dashboard')
    return render(request, 'registration/register.html', {'form': form})


@login_required
def dashboard(request):
    user = request.user
    patient_profile = get_or_create_profile(user)

    records = Record.objects.filter(user=user).order_by('-created')
    sessions = ExaminationSession.objects.filter(user=user).select_related(
        'visual_acuity',
        'calibration',
        'symptoms',
        'report',
    ).order_by('-started_at')

    completed_sessions = sessions.filter(status=ExaminationSession.STATUS_COMPLETED)
    active_session = sessions.filter(
        status__in=[ExaminationSession.STATUS_IN_PROGRESS, ExaminationSession.STATUS_PAUSED]
    ).first()
    active_next = next_incomplete_step(active_session) if active_session else None

    total_records = records.count()
    total_completed_exams = completed_sessions.count()
    latest_record = records.first()
    latest_session = completed_sessions.first()

    # Plot the most recent 12 records in chronological order.
    recent_12 = list(records[:12])
    recent_12.reverse()
    chart = {
        'labels': [localtime(r.created).strftime('%d %b') for r in recent_12],
        'right': [r.right_den or 120 for r in recent_12],
        'left': [r.left_den or 120 for r in recent_12],
    }

    latest_symptoms = latest_session.symptoms if (latest_session and hasattr(latest_session, 'symptoms')) else None
    latest_report = latest_session.report if (latest_session and hasattr(latest_session, 'report')) else None

    completed_modules_avg = 0
    if total_completed_exams:
        counts = [s.completed_module_count for s in completed_sessions[:20]]
        completed_modules_avg = round((sum(counts) / len(counts)) / 8 * 100)

    return render(request, 'dashboard.html', {
        'profile': patient_profile,
        'total': total_records,
        'total_completed_exams': total_completed_exams,
        'latest': latest_record,
        'latest_session': latest_session,
        'latest_symptoms': latest_symptoms,
        'latest_report': latest_report,
        'active_session': active_session,
        'active_next': active_next,
        'recent': records[:5],
        'recent_sessions': sessions[:5],
        'chart': chart,
        'average_distance': records.aggregate(v=Avg('distance_m'))['v'],
        'completed_modules_avg': completed_modules_avg,
    })


@login_required
def profile(request):
    patient_profile = get_or_create_profile(request.user)
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST)
        if form.is_valid():
            _save_profile_form(request.user, patient_profile, form.cleaned_data)
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile')
    else:
        form = ProfileUpdateForm(initial=_profile_initial(request.user, patient_profile))
    total_exams = ExaminationSession.objects.filter(
        user=request.user, status=ExaminationSession.STATUS_COMPLETED
    ).count()
    total_records = Record.objects.filter(user=request.user).count()
    return render(request, 'profile.html', {
        'form': form,
        'profile': patient_profile,
        'total_exams': total_exams,
        'total_records': total_records,
    })


@login_required
def profile_edit(request):
    patient_profile = get_or_create_profile(request.user)
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST)
        if form.is_valid():
            _save_profile_form(request.user, patient_profile, form.cleaned_data)
            messages.success(request, 'Patient profile details saved.')
            return redirect('profile')
    else:
        form = ProfileUpdateForm(initial=_profile_initial(request.user, patient_profile))
    return render(request, 'profile/edit_profile.html', {
        'form': form,
        'profile': patient_profile,
    })


@login_required
def account_settings(request):
    patient_profile = get_or_create_profile(request.user)
    if request.method == 'POST':
        form = AccountSettingsForm(request.POST)
        if form.is_valid():
            patient_profile.preferred_distance_m = form.cleaned_data['preferred_distance_m']
            patient_profile.wears_corrective_lenses = form.cleaned_data['wears_corrective_lenses']
            patient_profile.lens_type = form.cleaned_data['lens_type']
            patient_profile.last_eye_exam_period = form.cleaned_data['last_eye_exam_period']
            patient_profile.save()
            messages.success(request, 'Account screening preferences updated.')
            return redirect('account_settings')
    else:
        form = AccountSettingsForm(initial={
            'preferred_distance_m': patient_profile.preferred_distance_m,
            'wears_corrective_lenses': patient_profile.wears_corrective_lenses,
            'lens_type': patient_profile.lens_type,
            'last_eye_exam_period': patient_profile.last_eye_exam_period,
        })
    return render(request, 'profile/account_settings.html', {
        'form': form,
        'profile': patient_profile,
    })


@login_required
def help_guidance(request):
    return render(request, 'profile/help_guidance.html')


def _profile_initial(user, patient_profile):
    return {
        'first_name': user.first_name,
        'last_name': user.last_name,
        'email': user.email,
        'date_of_birth': patient_profile.date_of_birth,
        'wears_corrective_lenses': patient_profile.wears_corrective_lenses,
        'lens_type': patient_profile.lens_type,
        'last_eye_exam_period': patient_profile.last_eye_exam_period,
        'preferred_distance_m': patient_profile.preferred_distance_m,
        'previous_screening_notes': patient_profile.previous_screening_notes,
    }


def _save_profile_form(user, patient_profile, cleaned):
    user.first_name = cleaned['first_name']
    user.last_name = cleaned['last_name']
    user.email = cleaned['email']
    user.save(update_fields=['first_name', 'last_name', 'email'])

    patient_profile.date_of_birth = cleaned.get('date_of_birth')
    patient_profile.wears_corrective_lenses = bool(cleaned.get('wears_corrective_lenses'))
    patient_profile.lens_type = cleaned.get('lens_type') or patient_profile.lens_type
    patient_profile.last_eye_exam_period = cleaned.get('last_eye_exam_period') or patient_profile.last_eye_exam_period
    if cleaned.get('preferred_distance_m') is not None:
        patient_profile.preferred_distance_m = cleaned['preferred_distance_m']
    patient_profile.previous_screening_notes = cleaned.get('previous_screening_notes', '')
    patient_profile.save()
