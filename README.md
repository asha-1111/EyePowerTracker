# EyePowerTracker

A clinic-inspired digital eye screening and longitudinal vision tracking platform built with Django, ReportLab, HTML5, CSS3, and JavaScript.

## Key Capabilities

- **Structured 11-Step Clinical Screening Workflow**:
  1. Patient Information Confirmation
  2. Consent & Urgent Symptom Safety Triage (halts routine screening and presents urgent-care guidance if acute red-flag symptoms are selected)
  3. Examination Instructions & Preparation
  4. Device & Screen Calibration (85.6 mm payment-card reference sizing, screen resolution & DPR detection, viewing distance validation)
  5. Distance Visual Acuity Screening (Tumbling E & 10-letter Sloan-set bitmap screening (digital approximation), 6/60 to 6/6, 3-of-5 pass threshold, separate right and left eye testing, server-side answer checking)
  6. Near Vision Reading Screening (N18 to N5 calibrated print preview at 40 cm with verification check)
  7. Color Vision Screening (original algorithmically generated SVG pseudoisochromatic dot-mosaic plates in randomized order)
  8. Astigmatism Radial Fan Screening (clock-dial observation per eye)
  9. Eye Alignment Screening (guided cover/uncover check)
  10. Eye Movement Screening (guided horizontal and vertical smooth-pursuit tracking)
  11. Structured 9-Item Symptom Assessment & Complete Examination Summary
- **Patient Dashboard & Longitudinal Tracking**: Real database statistics, right vs left visual acuity trend chart, pause/resume support, and clean empty states.
- **Professional Reporting & History**: Detailed examination reports, PDF report preview, multi-section ReportLab PDF downloads, CSV export, search, date/outcome filters, pagination, and safe record deletion.
- **Security & Privacy**: Authentication, CSRF protection, server-side validation, strict user data isolation (IDOR prevention), account deletion confirmation, custom 400/403/404/500 error pages, and Django Admin management.

## Clinical & Digital Limitations

EyePowerTracker is an educational and preliminary digital vision screening platform. It **never** diagnoses medical conditions, **never** prescribes glasses or contact lenses, and **never** fabricates clinical values.

The following assessments always appear in summaries and PDF reports as **Not assessed — Requires in-person clinical examination**:
- Objective refraction
- Subjective refraction
- Glasses prescription (SPH / CYL / Axis)
- Intraocular pressure measurement
- Slit-lamp examination
- Retina examination
- Dilated fundus examination
- Professional pupil examination
- Comprehensive binocular vision assessment

## Project Structure

```text
EyePowerTracker/
├── manage.py
├── requirements.txt
├── .env.example
├── README.md
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── screening/
│   ├── admin.py
│   ├── context_processors.py
│   ├── engine.py
│   ├── forms.py
│   ├── logic.py
│   ├── models.py
│   ├── urls.py
│   ├── migrations/
│   ├── services/
│   │   ├── examination.py
│   │   ├── modules.py
│   │   └── reports.py
│   ├── views/
│   │   ├── account.py
│   │   ├── exam.py
│   │   ├── public.py
│   │   └── records.py
│   └── tests/
├── templates/
│   ├── base.html
│   ├── components/
│   ├── authentication / registration/
│   ├── examination/
│   ├── profile/
│   ├── public/
│   ├── results/
│   └── errors/
├── static/
│   ├── css/app.css
│   ├── js/app.js
│   ├── images/
│   └── icons/
└── media/
```

## Windows PowerShell Installation & Startup Guide

1. Open Windows PowerShell in the `EyePowerTracker` folder (containing `manage.py`):

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution for the current terminal session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

2. Upgrade `pip` and install dependencies:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

3. Optional environment configuration:

```powershell
Copy-Item .env.example .env
```

4. Run database migrations:

```powershell
python manage.py migrate
```

5. Create an administrator account (superuser):

```powershell
python manage.py createsuperuser
```

6. Collect static files (required if running with `DJANGO_DEBUG=0` or a production static server):

```powershell
python manage.py collectstatic --noinput
```

7. Start the local development server:

```powershell
python manage.py runserver
```

Access the application at `http://127.0.0.1:8000/` and the clinical admin panel at `http://127.0.0.1:8000/admin/`.

## Verification Commands

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test -v 2
```

## Notes & Known Limitations

- Physical clinical equipment tests (refraction, intraocular pressure, slit-lamp, dilated fundus) are **NOT TESTABLE ONLINE** and are explicitly marked as not assessed.
- Browser-based screen calibration and color plate rendering depend on physical monitor DPI, OS display scaling, browser zoom (keep at 100%), and color profiles.
- Development mode uses `django.core.mail.backends.console.EmailBackend`; configure an SMTP backend via `.env` before deploying to production.
- External Google Fonts and Chart.js CDN scripts enhance typography and interactive charts when online; offline fallbacks remain readable.


## Visual acuity chart notes

The letter mode uses the ten-letter Sloan inventory: **C, D, H, K, N, O, R, S, V, Z**.
The current renderer draws these as 5×5 bitmap approximations. This corrects the letter
inventory but does **not** make the display a clinically validated Sloan or Snellen chart.
Do not use its output to prescribe corrective lenses or make a diagnosis. Validate optotype
geometry, angular size, spacing, luminance, and device calibration against an appropriate
clinical standard before any clinical use. Users who normally need prescription glasses
should wear their usual correction for the corrected-acuity screening and select the
“wearing glasses” checkbox; do not ask them to force an unaided test.
