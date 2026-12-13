from django.db import migrations

SYMPTOMS = [
    'Sudden loss of vision or sudden change in vision',
    'Severe eye pain',
    'Flashes of light or many new floaters',
    'Eye injury or chemical exposure',
]

SETUP = ("Use a bright, evenly lit room and avoid glare or reflections on the screen. "
         "Turn the screen brightness up. Wear your usual glasses or lenses if you have them "
         "and tick the box on the next page.\n\n"
         "Do not move closer to read the symbols. Test one eye at a time and cover the other "
         "eye with your palm without pressing on it.")

RESULT = ("This is a screening activity, not a diagnosis. A visual-acuity result is different "
          "from a glasses prescription and cannot show how much your lenses should change. "
          "Results can vary with lighting, screen size and distance. You can show your saved "
          "history to an eye-care professional.")

PRIVACY = ("Your data is not sold, shared or used for advertising. This is an educational "
           "prototype that has not been clinically validated.")


def seed(apps, schema_editor):
    UrgentSymptom = apps.get_model('screening', 'UrgentSymptom')
    ScreeningRule = apps.get_model('screening', 'ScreeningRule')
    ContentBlock = apps.get_model('screening', 'ContentBlock')
    for i, text in enumerate(SYMPTOMS):
        UrgentSymptom.objects.get_or_create(text=text, defaults={'order': i})
    if not ScreeningRule.objects.exists():
        ScreeningRule.objects.create()
    for key, body in (('setup_notes', SETUP), ('result_notes', RESULT), ('privacy_notes', PRIVACY)):
        ContentBlock.objects.get_or_create(key=key, defaults={'body': body})


class Migration(migrations.Migration):
    dependencies = [('screening', '0002_rules_content_calibrated')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
