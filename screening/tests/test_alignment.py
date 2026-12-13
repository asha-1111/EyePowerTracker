from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import ExaminationSession, EyeAlignmentResult, EyeMovementResult


class AlignmentAndMovementTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('align_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Align Patient',
            consent_accepted=True,
        )

    def test_alignment_and_movement_modules_persist(self):
        r1 = self.client.post(reverse('exam_alignment', args=[self.session.pk]), {
            'right_cover_shift': 'inward',
            'left_cover_shift': 'none',
            'diplopia_reported': 'on',
            'notes': 'Mild shift noted',
        })
        self.assertRedirects(r1, reverse('exam_movement', args=[self.session.pk]))
        al = EyeAlignmentResult.objects.get(session=self.session)
        self.assertEqual(al.right_cover_shift, 'inward')
        self.assertTrue(al.diplopia_reported)

        r2 = self.client.post(reverse('exam_movement', args=[self.session.pk]), {
            'horizontal_smoothness': 'smooth',
            'vertical_smoothness': 'jerky',
            'discomfort_or_pulling': 'on',
        })
        self.assertRedirects(r2, reverse('exam_symptoms', args=[self.session.pk]))
        mv = EyeMovementResult.objects.get(session=self.session)
        self.assertEqual(mv.vertical_smoothness, 'jerky')
        self.assertTrue(mv.discomfort_or_pulling)
