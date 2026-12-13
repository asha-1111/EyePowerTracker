from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import (
    CalibrationRecord,
    ExaminationReport,
    ExaminationSession,
    VisualAcuityResult,
)


class ResultsAndMonocularPagesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('res_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Result Patient',
            consent_accepted=True,
        )
        CalibrationRecord.objects.create(
            session=self.session, user=self.user, px_per_mm=3.78, distance_m=2.0, card_calibrated=True
        )
        VisualAcuityResult.objects.create(
            session=self.session,
            chart_mode='tumbling_e',
            right_den=6,
            left_den=12,
            right_responses=[{'den': 60, 'correct': 5}, {'den': 6, 'correct': 4}],
            left_responses=[{'den': 60, 'correct': 5}, {'den': 12, 'correct': 3}],
        )

    def test_right_and_left_eye_result_pages_and_summary(self):
        r_od = self.client.get(reverse('exam_right_eye_results', args=[self.session.pk]))
        self.assertContains(r_od, 'Right Eye (OD)')
        self.assertContains(r_od, '6/6')

        r_os = self.client.get(reverse('exam_left_eye_results', args=[self.session.pk]))
        self.assertContains(r_os, 'Left Eye (OS)')
        self.assertContains(r_os, '6/12')

        r_sum = self.client.get(reverse('exam_summary', args=[self.session.pk]))
        self.assertEqual(r_sum.status_code, 200)
        self.assertContains(r_sum, 'Not assessed')
        self.assertContains(r_sum, 'Objective refraction')
        self.assertTrue(ExaminationReport.objects.filter(session=self.session).exists())
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, ExaminationSession.STATUS_COMPLETED)
