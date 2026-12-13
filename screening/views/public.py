from django.contrib import messages
from django.shortcuts import redirect, render

from ..forms import ContactForm
from ..models import ContentBlock, ScreeningModuleConfig, UrgentSymptom
from ..services.examination import CLINICAL_NOT_ASSESSED

SESSION_OK = 'screening_ok'
RUN_KEY = 'screening_run'

DEFAULT_SYMPTOMS = [
    'Sudden loss of vision or sudden change in vision',
    'Severe eye pain',
    'Flashes of light or many new floaters',
    'Eye injury or chemical exposure',
]


def symptom_texts():
    """Symptoms are admin-editable; fall back to the safe defaults if none are active."""
    texts = list(UrgentSymptom.objects.filter(active=True).values_list('text', flat=True))
    return texts or DEFAULT_SYMPTOMS


def home(request):
    ctx = {
        'symptoms': symptom_texts(),
        'modules': ScreeningModuleConfig.objects.filter(enabled=True)[:6],
    }
    if request.method == 'POST':
        if request.POST.getlist('urgent'):
            request.session.pop(SESSION_OK, None)
            request.session.pop(RUN_KEY, None)
            ctx['urgent'] = True
            return render(request, 'home.html', ctx)
        if not request.POST.get('consent'):
            ctx['consent_error'] = True
            return render(request, 'home.html', ctx, status=400)
        request.session[SESSION_OK] = True
        return redirect('calibrate')
    return render(request, 'home.html', ctx)


def about(request):
    return render(request, 'public/about.html', {
        'not_assessed': CLINICAL_NOT_ASSESSED,
    })


def how_it_works(request):
    modules = ScreeningModuleConfig.objects.filter(enabled=True)
    return render(request, 'public/how_it_works.html', {'modules': modules})


def screening_overview(request):
    modules = ScreeningModuleConfig.objects.filter(enabled=True)
    return render(request, 'public/screening_overview.html', {
        'modules': modules,
        'not_assessed': CLINICAL_NOT_ASSESSED,
    })


def privacy(request, error=False):
    return render(
        request,
        'privacy.html',
        {
            'privacy_notes': ContentBlock.text(ContentBlock.PRIVACY),
            'error': error,
        },
        status=400 if error else 200,
    )


def terms(request):
    return render(request, 'public/terms.html')


def medical_disclaimer(request):
    return render(request, 'public/medical_disclaimer.html', {
        'disclaimer_notes': ContentBlock.text(ContentBlock.DISCLAIMER),
        'safety_notes': ContentBlock.text(ContentBlock.SAFETY),
        'not_assessed': CLINICAL_NOT_ASSESSED,
    })


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your inquiry has been recorded. Thank you for contacting EyePowerTracker.')
        return redirect('contact')
    return render(request, 'public/contact.html', {'form': form})


def custom_400(request, exception=None):
    return render(request, 'errors/400.html', status=400)


def custom_403(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def custom_404(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def custom_500(request):
    return render(request, 'errors/500.html', status=500)
