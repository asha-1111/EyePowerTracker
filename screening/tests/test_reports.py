from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import (
    CalibrationRecord,
    ColorVisionResult,
    ExaminationSession,
    NearVisionResult,
    Record,
    SymptomAssessment,
    VisualAcuityResult,
)


class ReportsAndPdfTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('pdf_user', first_name='Nadia', last_name='Karim', password='ClinicUser!234')
        self.other = User.objects.create_user('pdf_other', password='ClinicUser!234')
        self.rec = Record.objects.create(
            user=self.user,
            distance_m=2.0,
            px_per_mm=3.78,
            calibrated=True,
            glasses=True,
            right_den=9,
            left_den=6,
            responses={'right': [{'den': 60, 'correct': 5}], 'left': [{'den': 60, 'correct': 5}]},
        )
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='Nadia Karim',
            age=29,
            uses_glasses=True,
            consent_accepted=True,
        )
        CalibrationRecord.objects.create(
            session=self.session, user=self.user, px_per_mm=3.78, distance_m=2.0, card_calibrated=True
        )
        VisualAcuityResult.objects.create(session=self.session, record=self.rec, right_den=9, left_den=6)
        NearVisionResult.objects.create(
            session=self.session, viewing_distance_cm=40, right_eye_level='N6', left_eye_level='N6'
        )
        ColorVisionResult.objects.create(
            session=self.session, total_plates=8, correct_count=8, incorrect_count=0, summary_text='All 8 plates identified.'
        )
        SymptomAssessment.objects.create(
            session=self.session, severity_score=2, summary_text='Mild occasional eye strain.'
        )

    def test_record_pdf_and_preview(self):
        self.client.force_login(self.user)
        r_prev = self.client.get(reverse('report_preview', args=[self.rec.pk]))
        self.assertContains(r_prev, 'Nadia Karim')

        r_pdf = self.client.get(reverse('report_pdf', args=[self.rec.pk]))
        self.assertEqual(r_pdf.status_code, 200)
        self.assertEqual(r_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(r_pdf.content.startswith(b'%PDF-'))

    def test_full_examination_pdf_generation_and_isolation(self):
        self.client.force_login(self.user)
        r_detail = self.client.get(reverse('exam_report_detail', args=[self.session.pk]))
        self.assertContains(r_detail, 'Objective refraction')
        r_prev = self.client.get(reverse('exam_report_preview', args=[self.session.pk]))
        self.assertContains(r_prev, self.session.exam_code)
        r_pdf = self.client.get(reverse('exam_report_pdf', args=[self.session.pk]))
        self.assertEqual(r_pdf.status_code, 200)
        self.assertEqual(r_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(r_pdf.content.startswith(b'%PDF-'))

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('exam_report_pdf', args=[self.session.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('report_pdf', args=[self.rec.pk])).status_code, 404)
