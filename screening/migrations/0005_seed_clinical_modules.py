from django.db import migrations

MODULES = [
    ('patient_info', 'Patient Information', 1, 'Confirm patient details, age, and corrective lens usage.'),
    ('consent_safety', 'Consent & Safety Screening', 2, 'Review screening purpose, limitations, and urgent eye symptom triage.'),
    ('instructions', 'Examination Instructions', 3, 'Prepare lighting, posture, and eye-covering technique.'),
    ('calibration', 'Device & Screen Calibration', 4, 'Calibrate physical pixel density and set viewing distance.'),
    ('visual_acuity', 'Distance Visual Acuity', 5, 'Monocular right-eye and left-eye Snellen / Tumbling E screening.'),
    ('near_vision', 'Near Vision Screening', 6, 'Calibrated near-reading acuity check at 40 cm.'),
    ('color_vision', 'Color Vision Screening', 7, 'Original pseudoisochromatic color plate screening.'),
    ('astigmatism', 'Astigmatism Screening', 8, 'Radial fan chart symmetry observation per eye.'),
    ('eye_alignment', 'Eye Alignment Screening', 9, 'Guided cover/uncover alignment observation.'),
    ('eye_movement', 'Eye Movement Screening', 10, 'Guided horizontal and vertical smooth-pursuit tracking.'),
    ('symptoms', 'Symptom Assessment', 11, 'Structured ocular comfort and visual symptom questionnaire.'),
    ('summary', 'Examination Summary', 12, 'Compiled screening findings, clinical limitations, and next steps.'),
]

GUIDES = [
    (
        'visual_acuity',
        'Distance Visual Acuity Instructions',
        '1. Sit at your calibrated viewing distance.\n2. Gently cover one eye with your palm without pressing.\n3. Identify the orientation or optotype clearly.',
        'Do not squint or lean forward during testing.',
    ),
    (
        'near_vision',
        'Near Vision Reading Instructions',
        '1. Hold or sit 40 cm from the calibrated screen.\n2. Wear your usual reading glasses if applicable.\n3. Test right eye, then left eye.',
        'Screen brightness and font rendering affect near print clarity.',
    ),
    (
        'color_vision',
        'Color Vision Plate Instructions',
        '1. Disable night-shift, blue-light filters, or grayscale modes.\n2. View each plate under even room lighting.\n3. Enter the number shown on each dot plate.',
        'Digital displays vary in gamut and calibration; this is a preliminary screening only.',
    ),
]

EXTRA_BLOCKS = [
    (
        'safety_notes',
        'Stop immediately and seek urgent in-person care from an ophthalmologist, optometrist, or emergency clinic if you experience sudden vision loss, severe eye pain, new flashes/floaters, or chemical/physical eye injury.',
    ),
    (
        'medical_disclaimer',
        'EyePowerTracker is an educational and preliminary digital vision screening platform. It does not perform refraction, prescribe glasses or contact lenses, measure intraocular pressure, or inspect the retina. All screening observations must be confirmed by a qualified eye-care professional.',
    ),
]


def seed_clinical_data(apps, schema_editor):
    ScreeningModuleConfig = apps.get_model('screening', 'ScreeningModuleConfig')
    InstructionGuide = apps.get_model('screening', 'InstructionGuide')
    ContentBlock = apps.get_model('screening', 'ContentBlock')

    for slug, name, order, desc in MODULES:
        ScreeningModuleConfig.objects.get_or_create(
            slug=slug,
            defaults={
                'name': name,
                'step_order': order,
                'enabled': True,
                'description': desc,
                'limitations': 'Preliminary digital screening only; not a substitute for clinical equipment.',
            },
        )

    for slug, title, steps_text, safety in GUIDES:
        InstructionGuide.objects.get_or_create(
            module_slug=slug,
            defaults={'title': title, 'steps_text': steps_text, 'safety_notes': safety},
        )

    for key, body in EXTRA_BLOCKS:
        ContentBlock.objects.get_or_create(key=key, defaults={'body': body})


class Migration(migrations.Migration):
    dependencies = [
        ('screening', '0004_contactmessage_instructionguide_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_clinical_data, migrations.RunPython.noop),
    ]
