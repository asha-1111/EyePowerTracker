from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from ..models import ExaminationSession, Record


class SecurityAndErrorHandlingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('sec_owner', password='ClinicUser!234')
        self.attacker = User.objects.create_user('sec_attacker', password='ClinicUser!234')
        self.session = ExaminationSession.objects.create(
            user=self.owner, patient_name='<script>alert(1)</script>', consent_accepted=True
        )
        self.record = Record.objects.create(
            user=self.owner, distance_m=2.0, px_per_mm=3.78, right_den=6, left_den=6
        )

    def test_idor_protection_across_exam_endpoints(self):
        self.client.force_login(self.attacker)
        for name in (
            'exam_patient_info',
            'exam_consent_safety',
            'exam_calibration',
            'exam_progress',
            'exam_visual_acuity',
            'exam_near_vision',
            'exam_color_vision',
            'exam_astigmatism',
            'exam_alignment',
            'exam_movement',
            'exam_symptoms',
            'exam_right_eye_results',
            'exam_left_eye_results',
            'exam_summary',
            'exam_report_detail',
            'exam_report_preview',
            'exam_report_pdf',
        ):
            r = self.client.get(reverse(name, args=[self.session.pk]))
            self.assertEqual(r.status_code, 404, msg=name)

        self.assertEqual(self.client.post(reverse('exam_delete', args=[self.session.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('result', args=[self.record.pk])).status_code, 404)
        self.assertTrue(ExaminationSession.objects.filter(pk=self.session.pk).exists())

    def test_xss_escaping_in_patient_name(self):
        self.client.force_login(self.owner)
        r = self.client.get(reverse('exam_summary', args=[self.session.pk]))
        body = r.content.decode()
        self.assertNotIn('<script>alert(1)</script>', body)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', body)

    def test_csrf_enforced_on_post_endpoints(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.owner)
        r = csrf_client.post(reverse('exam_start'))
        self.assertEqual(r.status_code, 403)

    def test_ordinary_user_cannot_access_admin(self):
        self.client.force_login(self.owner)
        r = self.client.get('/admin/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/admin/login/', r['Location'])

    def test_custom_404_page_renders(self):
        r = self.client.get('/nonexistent-route-xyz/')
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, 'Page Not Found', status_code=404)
