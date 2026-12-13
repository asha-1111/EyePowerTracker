from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import AstigmatismResult, ExaminationSession


class AstigmatismTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('astig_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Astig Patient',
            consent_accepted=True,
        )

    def test_astigmatism_chart_svg_and_submission(self):
        r_svg = self.client.get(reverse('exam_astigmatism_svg', args=[self.session.pk]))
        self.assertEqual(r_svg.status_code, 200)
        self.assertEqual(r_svg['Content-Type'], 'image/svg+xml')
        self.assertIn('<line', r_svg.content.decode())

        r_post = self.client.post(reverse('exam_astigmatism', args=[self.session.pk]), {
            'right_eye_uniform': 'no',
            'right_darker_axis': 'vertical_12_6',
            'left_eye_uniform': 'yes',
            'left_darker_axis': '',
        })
        self.assertRedirects(r_post, reverse('exam_alignment', args=[self.session.pk]))
        res = AstigmatismResult.objects.get(session=self.session)
        self.assertFalse(res.right_eye_uniform)
        self.assertTrue(res.left_eye_uniform)
        self.assertIn('not a refraction test', res.summary_text)
