from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import CalibrationRecord, ExaminationSession


class CalibrationWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('cal_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Cal Patient',
            consent_accepted=True,
        )

    def test_valid_calibration_persists(self):
        resp = self.client.post(reverse('exam_calibration', args=[self.session.pk]), {
            'px': '3.78',
            'dist': '2.0',
            'cal': '1',
            'screen_w': '1920',
            'screen_h': '1080',
            'dpr': '1.0',
        })
        self.assertRedirects(resp, reverse('exam_visual_acuity', args=[self.session.pk]))
        cal = CalibrationRecord.objects.get(session=self.session)
        self.assertEqual(cal.calibration_status, CalibrationRecord.STATUS_VALID)
        self.assertTrue(cal.card_calibrated)

    def test_invalid_calibration_is_rejected(self):
        for payload in (
            {'px': '99', 'dist': '2.0', 'cal': '1'},
            {'px': '3.78', 'dist': '15.0', 'cal': '1'},
            {'px': '1.0', 'dist': '0.5', 'cal': '1'},
            {'px': 'invalid', 'dist': '2.0', 'cal': '1'},
        ):
            r = self.client.post(reverse('exam_calibration', args=[self.session.pk]), payload)
            self.assertEqual(r.status_code, 400)
        self.assertFalse(CalibrationRecord.objects.filter(session=self.session).exists())

    def test_implausible_but_in_range_calibration_flagged(self):
        resp = self.client.post(reverse('exam_calibration', args=[self.session.pk]), {
            'px': '18.0',
            'dist': '2.0',
            'cal': '1',
        })
        self.assertRedirects(resp, reverse('exam_visual_acuity', args=[self.session.pk]))
        cal = CalibrationRecord.objects.get(session=self.session)
        self.assertEqual(cal.calibration_status, CalibrationRecord.STATUS_IMPLAUSIBLE)
        self.assertFalse(cal.is_plausible)
