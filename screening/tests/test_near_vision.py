from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import ExaminationSession, NearVisionResult


class NearVisionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('near_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Near Patient',
            consent_accepted=True,
        )

    def test_near_vision_page_and_submission(self):
        r_get = self.client.get(reverse('exam_near_vision', args=[self.session.pk]))
        self.assertContains(r_get, '40 cm')

        r_post = self.client.post(reverse('exam_near_vision', args=[self.session.pk]), {
            'viewing_distance_cm': '40',
            'right_eye_level': 'N6',
            'left_eye_level': 'N8',
            'both_eyes_level': 'N5',
            'right_verification_answer': '47',
            'left_verification_answer': '83',
        })
        self.assertRedirects(r_post, reverse('exam_color_vision', args=[self.session.pk]))
        res = NearVisionResult.objects.get(session=self.session)
        self.assertEqual(res.right_eye_level, 'N6')
        self.assertTrue(res.right_verification_passed)
        self.assertTrue(res.left_verification_passed)
