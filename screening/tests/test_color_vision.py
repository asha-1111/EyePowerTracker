from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import ColorVisionResult, ExaminationSession
from ..services.modules import COLOR_PLATES


class ColorVisionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('color_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Color Patient',
            consent_accepted=True,
        )

    def test_original_svg_plate_rendering_and_scoring(self):
        r_get = self.client.get(reverse('exam_color_vision', args=[self.session.pk]))
        self.assertEqual(r_get.status_code, 200)

        r_svg = self.client.get(reverse('exam_color_plate_svg', args=[self.session.pk, COLOR_PLATES[0]['id']]))
        self.assertEqual(r_svg.status_code, 200)
        self.assertEqual(r_svg['Content-Type'], 'image/svg+xml')
        self.assertIn('<circle', r_svg.content.decode())

        # Invalid non-numeric input rejected
        bad = self.client.post(reverse('exam_color_vision', args=[self.session.pk]), {
            f'plate_{COLOR_PLATES[0]["id"]}': 'abc',
        })
        self.assertEqual(bad.status_code, 400)

        # Valid answers recorded
        payload = {f'plate_{p["id"]}': p['expected'] for p in COLOR_PLATES}
        payload[f'plate_{COLOR_PLATES[-1]["id"]}'] = '99'
        r_ok = self.client.post(reverse('exam_color_vision', args=[self.session.pk]), payload)
        self.assertRedirects(r_ok, reverse('exam_astigmatism', args=[self.session.pk]))
        res = ColorVisionResult.objects.get(session=self.session)
        self.assertEqual(res.correct_count, len(COLOR_PLATES) - 1)
        self.assertEqual(res.screening_outcome, ColorVisionResult.OUTCOME_REVIEW)
