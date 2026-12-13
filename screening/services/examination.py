"""Orchestration for the structured multi-step clinical eye examination workflow."""
from django.db import transaction
from django.utils import timezone

from ..logic import (
    finest_drawable,
    follow_up,
    inconsistent_eyes,
    label,
    limited_by_screen,
    line_sizes,
    plausible_calibration,
    valid_setup,
)
from ..models import (
    CalibrationRecord,
    ExaminationReport,
    ExaminationSession,
    PatientProfile,
    ScreeningRule,
)

CLINICAL_NOT_ASSESSED = [
    {'name': 'Objective refraction', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Subjective refraction', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Glasses prescription (SPH / CYL / Axis)', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Intraocular pressure measurement', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Slit-lamp examination', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Retina examination', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Dilated fundus examination', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Professional pupil examination', 'status': 'Not assessed — Requires in-person clinical examination.'},
    {'name': 'Comprehensive binocular vision assessment', 'status': 'Not assessed — Requires in-person clinical examination.'},
]

WORKFLOW_STEPS_META = [
    {'slug': 'patient_info', 'order': 1, 'title': 'Patient Information', 'url_name': 'exam_patient_info'},
    {'slug': 'consent_safety', 'order': 2, 'title': 'Consent & Safety Screening', 'url_name': 'exam_consent_safety'},
    {'slug': 'instructions', 'order': 3, 'title': 'Examination Instructions', 'url_name': 'exam_instructions'},
    {'slug': 'calibration', 'order': 4, 'title': 'Device Calibration', 'url_name': 'exam_calibration'},
    {'slug': 'visual_acuity', 'order': 5, 'title': 'Distance Visual Acuity', 'url_name': 'exam_visual_acuity'},
    {'slug': 'near_vision', 'order': 6, 'title': 'Near Vision Test', 'url_name': 'exam_near_vision'},
    {'slug': 'color_vision', 'order': 7, 'title': 'Color Vision Screening', 'url_name': 'exam_color_vision'},
    {'slug': 'astigmatism', 'order': 8, 'title': 'Astigmatism Screening', 'url_name': 'exam_astigmatism'},
    {'slug': 'eye_alignment', 'order': 9, 'title': 'Eye Alignment Screening', 'url_name': 'exam_alignment'},
    {'slug': 'eye_movement', 'order': 10, 'title': 'Eye Movement Screening', 'url_name': 'exam_movement'},
    {'slug': 'symptoms', 'order': 11, 'title': 'Symptom Assessment', 'url_name': 'exam_symptoms'},
    {'slug': 'summary', 'order': 12, 'title': 'Examination Summary', 'url_name': 'exam_summary'},
]


def get_or_create_profile(user):
    profile, _ = PatientProfile.objects.get_or_create(user=user)
    return profile


def get_step_list_for_session(session):
    completed = set(session.completed_steps or [])
    items = []
    for meta in WORKFLOW_STEPS_META:
        slug = meta['slug']
        items.append({
            **meta,
            'done': slug in completed,
            'current': session.current_step == slug,
        })
    return items


def next_incomplete_step(session):
    completed = set(session.completed_steps or [])
    for meta in WORKFLOW_STEPS_META:
        if meta['slug'] not in completed:
            return meta
    return WORKFLOW_STEPS_META[-1]


def validate_calibration_payload(px_per_mm, distance_m):
    """Validate physical screen calibration and viewing distance."""
    try:
        px = float(px_per_mm)
        dist = float(distance_m)
    except (TypeError, ValueError):
        return None, 'Calibration values must be valid numbers.'

    if not valid_setup(dist, px):
        return None, (
            'Calibration out of supported range. Viewing distance must be 0.5–6.0 m and '
            'pixel density must be 1.0–30.0 px/mm.'
        )

    sizes = line_sizes(dist, px)
    if finest_drawable(sizes) is None:
        return None, (
            'At this screen pixel density and viewing distance, even the largest optotype (6/60) '
            'cannot be drawn accurately. Increase distance or verify card calibration.'
        )

    return {'px_per_mm': round(px, 3), 'distance_m': round(dist, 2), 'sizes': sizes}, None


def save_calibration_for_session(
    session,
    user,
    px_per_mm,
    distance_m,
    card_calibrated=False,
    screen_width_px=0,
    screen_height_px=0,
    device_pixel_ratio=1.0,
    notes='',
):
    """Validate and persist a CalibrationRecord for an ExaminationSession."""
    parsed, err = validate_calibration_payload(px_per_mm, distance_m)
    if err:
        return None, err

    px = parsed['px_per_mm']
    dist = parsed['distance_m']
    is_plausible = plausible_calibration(px)
    if not card_calibrated:
        status = CalibrationRecord.STATUS_UNCALIBRATED
    elif not is_plausible:
        status = CalibrationRecord.STATUS_IMPLAUSIBLE
    else:
        status = CalibrationRecord.STATUS_VALID

    record, _ = CalibrationRecord.objects.update_or_create(
        session=session,
        defaults={
            'user': user,
            'px_per_mm': px,
            'distance_m': dist,
            'screen_width_px': max(int(screen_width_px or 0), 0),
            'screen_height_px': max(int(screen_height_px or 0), 0),
            'device_pixel_ratio': float(device_pixel_ratio or 1.0),
            'card_calibrated': bool(card_calibrated),
            'is_plausible': is_plausible,
            'calibration_status': status,
            'notes': notes,
        },
    )
    session.mark_step_done('calibration')
    if session.current_step == 'calibration':
        session.current_step = 'visual_acuity'
    session.save(update_fields=['completed_steps', 'current_step', 'updated_at'])
    return record, None


def evaluate_visual_acuity_findings(right_den, left_den, responses, distance_m, px_per_mm, calibrated):
    """Evaluate distance acuity using the preserved ScreeningRule and logic.py thresholds."""
    rule = ScreeningRule.current()
    inconsistent = inconsistent_eyes(responses, rule.min_top_line_correct)
    needs, notes = follow_up(
        right_den,
        left_den,
        rule.threshold_den,
        rule.eye_difference_lines,
        inconsistent,
    )
    warnings = []
    if not calibrated:
        warnings.append(
            'The screen size was not confirmed with a card. Treat this result as an '
            'educational prototype, not a measurement.'
        )
    if not plausible_calibration(px_per_mm):
        warnings.append(
            'The calibration value looks unusual for a normal screen, so the symbol '
            'sizes may be wrong. Check browser zoom and repeat the card step.'
        )
    sizes = line_sizes(distance_m, px_per_mm)
    for eye, den in (('right', right_den), ('left', left_den)):
        if limited_by_screen(den, sizes):
            warnings.append(
                f'On this screen and distance the smallest symbols could not be drawn accurately, '
                f'so your {eye} eye result cannot be better than {label(den)}. '
                'Sit further away or use a higher-resolution screen to test finer lines.'
            )
    return needs, notes, warnings


def build_session_summary_context(session):
    """Gather all completed and missing modules plus clinical limitations for an ExaminationSession."""
    calibration = getattr(session, 'calibration', None)
    va = getattr(session, 'visual_acuity', None)
    near = getattr(session, 'near_vision', None)
    color = getattr(session, 'color_vision', None)
    astig = getattr(session, 'astigmatism', None)
    alignment = getattr(session, 'alignment', None)
    movement = getattr(session, 'movement', None)
    symptoms = getattr(session, 'symptoms', None)
    report = getattr(session, 'report', None)

    modules_status = [
        {
            'name': 'Device Calibration',
            'completed': calibration is not None,
            'status_text': calibration.get_calibration_status_display() if calibration else 'Not assessed',
            'url_name': 'exam_calibration',
        },
        {
            'name': 'Distance Visual Acuity',
            'completed': va is not None,
            'status_text': f'R: {va.right_label} / L: {va.left_label}' if va else 'Not assessed',
            'url_name': 'exam_visual_acuity',
        },
        {
            'name': 'Near Vision Screening',
            'completed': near is not None,
            'status_text': f'R: {near.right_eye_level} / L: {near.left_eye_level}' if near else 'Not assessed',
            'url_name': 'exam_near_vision',
        },
        {
            'name': 'Color Vision Screening',
            'completed': color is not None,
            'status_text': f'{color.correct_count}/{color.total_plates} plates' if color else 'Not assessed',
            'url_name': 'exam_color_vision',
        },
        {
            'name': 'Astigmatism Screening',
            'completed': astig is not None,
            'status_text': 'Completed' if astig else 'Not assessed',
            'url_name': 'exam_astigmatism',
        },
        {
            'name': 'Eye Alignment Screening',
            'completed': alignment is not None,
            'status_text': 'Completed' if alignment else 'Not assessed',
            'url_name': 'exam_alignment',
        },
        {
            'name': 'Eye Movement Screening',
            'completed': movement is not None,
            'status_text': 'Completed' if movement else 'Not assessed',
            'url_name': 'exam_movement',
        },
        {
            'name': 'Symptom Assessment',
            'completed': symptoms is not None,
            'status_text': f'Score {symptoms.severity_score}/27' if symptoms else 'Not assessed',
            'url_name': 'exam_symptoms',
        },
    ]

    recommendations = []
    overall = ExaminationReport.REC_ROUTINE

    if session.urgent_symptoms_flagged:
        overall = ExaminationReport.REC_URGENT
        recommendations.append(
            'Urgent ocular symptoms were flagged during safety triage. Seek prompt in-person evaluation '
            'from an ophthalmologist, optometrist, or urgent care clinic.'
        )
    else:
        if va and va.follow_up_needed:
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.extend(va.follow_up_notes or [])
        if near and (near.right_eye_level in ('N12', 'N18', 'unable') or near.left_eye_level in ('N12', 'N18', 'unable')):
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.append('Near-reading difficulty noted; consider a near-vision and reading-add assessment.')
        if color and color.screening_outcome == 'review_suggested':
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.append('One or more color-screening plates were missed; a standardized physical color vision test is advised.')
        if astig and (not astig.right_eye_uniform or not astig.left_eye_uniform):
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.append('Uneven radial fan lines reported; a clinical refraction can check for astigmatism.')
        if alignment and (alignment.right_cover_shift != 'none' or alignment.left_cover_shift != 'none' or alignment.diplopia_reported):
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.append('Alignment observation or double vision noted; an in-person binocular vision exam is advised.')
        if movement and (movement.horizontal_smoothness != 'smooth' or movement.vertical_smoothness != 'smooth' or movement.discomfort_or_pulling or movement.double_vision_during_tracking):
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.append('Eye movement discomfort or tracking irregularity reported; consider an ocular motility check.')
        if symptoms and symptoms.severity_score >= 8:
            overall = ExaminationReport.REC_FOLLOW_UP
            recommendations.append('Elevated visual symptom frequency reported; share this symptom log with an eye-care professional.')

    if not recommendations:
        recommendations.append(
            'Completed digital screening checks did not flag an immediate follow-up trigger. '
            'Continue routine comprehensive eye examinations as advised by an eye-care professional.'
        )

    return {
        'session': session,
        'calibration': calibration,
        'va': va,
        'near': near,
        'color': color,
        'astig': astig,
        'alignment': alignment,
        'movement': movement,
        'symptoms': symptoms,
        'report': report,
        'modules_status': modules_status,
        'not_assessed': CLINICAL_NOT_ASSESSED,
        'overall_recommendation': overall,
        'recommendations': recommendations,
    }


@transaction.atomic
def finalize_examination_session(session):
    """Mark an ExaminationSession completed (if not urgent-stopped) and generate its ExaminationReport."""
    summary = build_session_summary_context(session)
    if session.status != ExaminationSession.STATUS_URGENT_STOPPED:
        session.status = ExaminationSession.STATUS_COMPLETED
        session.current_step = 'summary'
        session.mark_step_done('summary')
        if not session.completed_at:
            session.completed_at = timezone.now()
        session.save(update_fields=['status', 'current_step', 'completed_steps', 'completed_at', 'updated_at'])

    report_num = f'REP-{session.exam_code}'
    report, _ = ExaminationReport.objects.update_or_create(
        session=session,
        defaults={
            'user': session.user,
            'report_number': report_num,
            'overall_recommendation': summary['overall_recommendation'],
            'recommendations': summary['recommendations'],
            'not_assessed_items': CLINICAL_NOT_ASSESSED,
        },
    )
    summary['report'] = report
    return summary
