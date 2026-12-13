"""Professional multi-section ReportLab PDF report generation."""
from io import BytesIO

from django.utils.timezone import localtime

from .examination import CLINICAL_NOT_ASSESSED, build_session_summary_context


def _draw_wrapped(pdf, text, x, y, max_width, line_height=13, font='Helvetica', size=9.5, color=None):
    from reportlab.lib.utils import simpleSplit

    pdf.setFont(font, size)
    if color is not None:
        pdf.setFillColor(color)
    lines = simpleSplit(str(text), font, size, max_width)
    for line in lines:
        if y < 24 * 2.83465:
            pdf.showPage()
            y = 272 * 2.83465
            pdf.setFont(font, size)
            if color is not None:
                pdf.setFillColor(color)
        pdf.drawString(x, y, line)
        y -= line_height
    return y


def build_examination_pdf_bytes(session):
    """Build a comprehensive clinic-style PDF report for an ExaminationSession."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    summary = build_session_summary_context(session)
    report = summary['report']
    buf = BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    navy = colors.HexColor('#101c2d')
    teal = colors.HexColor('#0d918b')
    slate = colors.HexColor('#475569')
    muted = colors.HexColor('#64748b')
    border = colors.HexColor('#dbe4ec')
    tint = colors.HexColor('#f1f5f9')
    warn_bg = colors.HexColor('#fffbeb')
    warn_fg = colors.HexColor('#92400e')

    pdf.setTitle(f'EyePowerTracker Report {session.exam_code}')

    def header_bar():
        pdf.setFillColor(navy)
        pdf.rect(0, height - 28 * mm, width, 28 * mm, fill=1, stroke=0)
        pdf.setFillColor(colors.white)
        pdf.setFont('Helvetica-Bold', 17)
        pdf.drawString(18 * mm, height - 13 * mm, 'EyePowerTracker')
        pdf.setFont('Helvetica', 9.5)
        pdf.setFillColor(colors.HexColor('#9bdcd5'))
        pdf.drawString(18 * mm, height - 19.5 * mm, 'Digital Vision Screening & Longitudinal Tracking Report')
        pdf.setFillColor(colors.white)
        pdf.setFont('Helvetica-Bold', 9.5)
        pdf.drawRightString(width - 18 * mm, height - 13 * mm, f'Exam ID: {session.exam_code}')
        pdf.setFont('Helvetica', 8.5)
        when = localtime(session.completed_at or session.started_at).strftime('%d %b %Y, %I:%M %p')
        pdf.drawRightString(width - 18 * mm, height - 19.5 * mm, f'Date: {when}')

    def section_heading(title, y):
        if y < 40 * mm:
            pdf.showPage()
            y = height - 22 * mm
        pdf.setFillColor(teal)
        pdf.rect(18 * mm, y - 1 * mm, 3 * mm, 5 * mm, fill=1, stroke=0)
        pdf.setFillColor(navy)
        pdf.setFont('Helvetica-Bold', 11.5)
        pdf.drawString(23 * mm, y, title)
        pdf.setStrokeColor(border)
        pdf.line(18 * mm, y - 3 * mm, width - 18 * mm, y - 3 * mm)
        return y - 8.5 * mm

    header_bar()
    y = height - 38 * mm

    # Patient & Session Info Box
    pdf.setFillColor(tint)
    pdf.setStrokeColor(border)
    pdf.roundRect(18 * mm, y - 22 * mm, width - 36 * mm, 24 * mm, 4, fill=1, stroke=1)
    pdf.setFillColor(navy)
    pdf.setFont('Helvetica-Bold', 10)
    patient_label = session.patient_name or session.user.get_full_name() or session.user.username
    pdf.drawString(22 * mm, y - 6 * mm, f'Patient: {patient_label}')
    pdf.setFont('Helvetica', 9)
    pdf.setFillColor(slate)
    age_text = f'{session.age} years' if session.age else 'Not specified'
    pdf.drawString(22 * mm, y - 12 * mm, f'Age: {age_text}   |   Corrective lenses worn: {"Yes" if session.uses_glasses else "No"}')
    pdf.drawString(22 * mm, y - 18 * mm, f'Status: {session.get_status_display()}   |   Report No: {report.report_number if report else session.exam_code}')
    y -= 30 * mm

    # Calibration details
    y = section_heading('Device & Calibration Details', y)
    cal = summary['calibration']
    if cal:
        cal_text = (
            f'Status: {cal.get_calibration_status_display()} | Distance: {cal.distance_m:.2f} m | '
            f'Pixel Density: {cal.px_per_mm:.2f} px/mm (~{cal.estimated_ppi} PPI) | '
            f'Screen: {cal.screen_width_px}x{cal.screen_height_px} (DPR {cal.device_pixel_ratio:.2f})'
        )
    else:
        cal_text = 'Not assessed — Device calibration was not recorded for this session.'
    y = _draw_wrapped(pdf, cal_text, 18 * mm, y, width - 36 * mm, color=slate)
    y -= 4 * mm

    # Right & Left Eye Visual Acuity
    y = section_heading('Distance Visual Acuity & Monocular Summary', y)
    va = summary['va']
    if va:
        pdf.setFillColor(navy)
        pdf.setFont('Helvetica-Bold', 10.5)
        pdf.drawString(20 * mm, y, f'Right Eye (OD): {va.right_label}')
        pdf.drawString(108 * mm, y, f'Left Eye (OS): {va.left_label}')
        y -= 5.5 * mm
        pdf.setFillColor(slate)
        pdf.setFont('Helvetica', 9)
        pdf.drawString(20 * mm, y, f'Chart Mode: {va.get_chart_mode_display()} | Glasses worn: {"Yes" if va.glasses_worn else "No"}')
        y -= 6.5 * mm
    else:
        y = _draw_wrapped(pdf, 'Distance Visual Acuity: Not assessed.', 18 * mm, y, width - 36 * mm, color=muted)
        y -= 3 * mm

    # Individual Module Summaries
    y = section_heading('Completed Screening Modules', y)
    near = summary['near']
    color = summary['color']
    astig = summary['astig']
    alignment = summary['alignment']
    movement = summary['movement']
    symptoms = summary['symptoms']

    module_rows = [
        ('Near Vision Screening', f'R: {near.right_eye_level} | L: {near.left_eye_level} @ {near.viewing_distance_cm} cm — {near.summary_text}' if near else 'Not assessed.'),
        ('Color Vision Screening', f'{color.correct_count}/{color.total_plates} plates identified — {color.summary_text}' if color else 'Not assessed.'),
        ('Astigmatism Screening', astig.summary_text if astig else 'Not assessed.'),
        ('Eye Alignment Screening', alignment.summary_text if alignment else 'Not assessed.'),
        ('Eye Movement Screening', movement.summary_text if movement else 'Not assessed.'),
        ('Symptom Assessment', symptoms.summary_text if symptoms else 'Not assessed.'),
    ]
    for title, desc in module_rows:
        y = _draw_wrapped(pdf, f'{title}:', 18 * mm, y, width - 36 * mm, font='Helvetica-Bold', size=9.5, color=navy)
        y = _draw_wrapped(pdf, desc, 22 * mm, y, width - 40 * mm, font='Helvetica', size=9, color=slate)
        y -= 2.5 * mm

    # Recommendations
    y = section_heading('Follow-up Guidance & Recommendations', y)
    for rec_item in summary['recommendations']:
        y = _draw_wrapped(pdf, f'- {rec_item}', 20 * mm, y, width - 38 * mm, font='Helvetica', size=9, color=slate)
    y -= 4 * mm

    # Not Assessed Clinical Examinations
    y = section_heading('Clinical Examinations Not Assessed Digitally', y)
    for item in CLINICAL_NOT_ASSESSED:
        y = _draw_wrapped(pdf, f'- {item["name"]}: {item["status"]}', 20 * mm, y, width - 38 * mm, font='Helvetica', size=8.8, color=muted)
    y -= 5 * mm

    # Medical Disclaimer Box
    if y < 38 * mm:
        pdf.showPage()
        y = height - 24 * mm
    pdf.setFillColor(warn_bg)
    pdf.setStrokeColor(colors.HexColor('#fcd34d'))
    pdf.roundRect(18 * mm, y - 20 * mm, width - 36 * mm, 22 * mm, 4, fill=1, stroke=1)
    pdf.setFillColor(warn_fg)
    pdf.setFont('Helvetica-Bold', 9)
    pdf.drawString(21 * mm, y - 5.5 * mm, 'Important Medical Disclaimer')
    _draw_wrapped(
        pdf,
        'EyePowerTracker is an educational digital screening tool, not a medical diagnosis. It does not perform '
        'refraction or measure glasses prescriptions (SPH, CYL, Axis), intraocular pressure, or retinal health. '
        'Always consult a qualified optometrist or ophthalmologist for clinical care.',
        21 * mm,
        y - 10 * mm,
        width - 42 * mm,
        line_height=10.5,
        font='Helvetica',
        size=8,
        color=warn_fg,
    )

    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def build_legacy_record_pdf_bytes(rec, user):
    """Build a polished PDF report for a standalone Record (legacy/quick distance screening)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    navy = colors.HexColor('#101c2d')
    teal = colors.HexColor('#0d918b')
    slate = colors.HexColor('#475569')
    border = colors.HexColor('#dbe4ec')

    pdf.setTitle(f'EyePowerTracker Screening Report #{rec.pk}')
    pdf.setFillColor(navy)
    pdf.rect(0, height - 26 * mm, width, 26 * mm, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont('Helvetica-Bold', 18)
    pdf.drawString(20 * mm, height - 13 * mm, 'EyePowerTracker')
    pdf.setFont('Helvetica', 10)
    pdf.setFillColor(colors.HexColor('#9bdcd5'))
    pdf.drawString(20 * mm, height - 19 * mm, 'Preliminary Visual-Acuity Screening Report')

    y = height - 38 * mm
    pdf.setFillColor(navy)
    pdf.setFont('Helvetica-Bold', 12)
    pdf.drawString(20 * mm, y, 'Screening Details')
    pdf.setStrokeColor(border)
    pdf.line(20 * mm, y - 2.5 * mm, width - 20 * mm, y - 2.5 * mm)
    y -= 9 * mm

    lines = [
        f'User: {user.get_full_name() or user.username}',
        f'Record ID: EPT-REC-{rec.pk}',
        f'Date: {localtime(rec.created).strftime("%d %B %Y, %I:%M %p")}',
        f'Right eye: {rec.right_label}',
        f'Left eye: {rec.left_label}',
        f'Viewing distance: {rec.distance_m:.2f} metres',
        f'Pixel density: {rec.px_per_mm:.2f} px/mm',
        f'Calibration: {"Card calibrated" if rec.calibrated else "Not card calibrated"}',
        f'Glasses worn: {"Yes" if rec.glasses else "No"}',
    ]
    pdf.setFont('Helvetica', 10)
    pdf.setFillColor(slate)
    for line in lines:
        pdf.drawString(20 * mm, y, line)
        y -= 6.5 * mm

    y -= 4 * mm
    pdf.setFillColor(navy)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawString(20 * mm, y, 'Clinical Assessments Not Performed')
    y -= 6.5 * mm
    for item in CLINICAL_NOT_ASSESSED:
        y = _draw_wrapped(pdf, f'- {item["name"]}: {item["status"]}', 20 * mm, y, width - 40 * mm, line_height=11, size=8.5, color=slate)

    y -= 5 * mm
    pdf.setFillColor(teal)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawString(20 * mm, y, 'Important Notice')
    y -= 6 * mm
    notice = [
        'This is an educational preliminary screening result, not a medical diagnosis.',
        'It does not measure prescription values such as SPH, CYL or Axis.',
        'A qualified eye-care professional should perform a comprehensive eye examination.',
    ]
    for line in notice:
        y = _draw_wrapped(pdf, line, 20 * mm, y, width - 40 * mm, line_height=12, size=9, color=slate)

    pdf.showPage()
    pdf.save()
    return buf.getvalue()
