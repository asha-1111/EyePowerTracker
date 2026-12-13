from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import ExaminationSession, SymptomAssessment


class SymptomAndWorkflowSafetyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('sym_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Symptom Patient',
            consent_accepted=True,
        )

    def test_urgent_symptom_stops_exam_workflow(self):
        r = self.client.post(reverse('exam_consent_safety', args=[self.session.pk]), {
            'urgent': ['Severe eye pain'],
            'consent': '1',
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Routine Digital Screening Stopped')
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, ExaminationSession.STATUS_URGENT_STOPPED)
        self.assertTrue(self.session.urgent_symptoms_flagged)

    def test_symptom_questionnaire_scoring_and_persistence(self):
        r = self.client.post(reverse('exam_symptoms', args=[self.session.pk]), {
            'blurred_vision': 'frequently',
            'headaches': 'occasionally',
            'eye_strain': 'always',
            'dryness': 'never',
            'redness': 'never',
            'double_vision': 'never',
            'light_sensitivity': 'occasionally',
            'reading_difficulties': 'frequently',
            'night_vision_difficulties': 'never',
        })
        self.assertRedirects(r, reverse('exam_summary', args=[self.session.pk]))
        sym = SymptomAssessment.objects.get(session=self.session)
        self.assertEqual(sym.severity_score, 9)
        self.assertIn('blurred vision (frequently)', sym.summary_text)
