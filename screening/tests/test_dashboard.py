from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import ExaminationSession, Record


class DashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('dash_user', password='ClinicUser!234')
        self.client.force_login(self.user)

    def test_empty_dashboard_renders_clean_empty_state(self):
        r = self.client.get(reverse('dashboard'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'No examinations recorded yet')
        self.assertEqual(r.context['total'], 0)
        self.assertEqual(r.context['total_completed_exams'], 0)

    def test_dashboard_displays_real_database_statistics_and_pause_resume(self):
        Record.objects.create(user=self.user, distance_m=2.0, px_per_mm=3.78, right_den=12, left_den=9, calibrated=True)
        Record.objects.create(user=self.user, distance_m=3.0, px_per_mm=3.78, right_den=6, left_den=6, calibrated=True)
        ExaminationSession.objects.create(
            user=self.user, patient_name='Dash Patient', status=ExaminationSession.STATUS_COMPLETED
        )
        paused = ExaminationSession.objects.create(
            user=self.user, patient_name='Dash Patient', status=ExaminationSession.STATUS_PAUSED, completed_steps=['patient_info']
        )

        r = self.client.get(reverse('dashboard'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['total'], 2)
        self.assertEqual(r.context['total_completed_exams'], 1)
        self.assertAlmostEqual(r.context['average_distance'], 2.5)
        self.assertContains(r, paused.exam_code)
        self.assertContains(r, 'Resume Examination')
        self.assertEqual(len(r.context['chart']['labels']), 2)
