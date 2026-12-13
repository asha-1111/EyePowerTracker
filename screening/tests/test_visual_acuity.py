from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .. import engine, logic
from ..models import CalibrationRecord, ExaminationSession, VisualAcuityResult


class ExamVisualAcuityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('va_user', password='ClinicUser!234')
        self.client.force_login(self.user)
        self.session = ExaminationSession.objects.create(
            user=self.user,
            patient_name='VA Patient',
            consent_accepted=True,
        )
        CalibrationRecord.objects.create(
            session=self.session,
            user=self.user,
            px_per_mm=3.78,
            distance_m=2.0,
            card_calibrated=True,
        )

    def _run_key(self):
        return f'exam_va_run_{self.session.pk}'

    def test_snellen_svg_and_engine_flow(self):
        svg = engine.render_snellen_svg('K', 40)
        self.assertEqual(engine.SNELLEN_LETTERS, ('C', 'D', 'H', 'K', 'N', 'O', 'R', 'S', 'V', 'Z'))
        self.assertEqual(set(engine.SNELLEN_GRIDS), set(engine.SNELLEN_LETTERS))
        with self.assertRaises(ValueError):
            engine.render_snellen_svg('E', 40)
        self.assertIn('<svg', svg)
        self.assertIn('<rect', svg)

        r_start = self.client.post(reverse('exam_visual_acuity', args=[self.session.pk]), {
            'chart_mode': 'snellen',
            'glasses': '1',
        })
        self.assertRedirects(r_start, reverse('exam_visual_acuity_run', args=[self.session.pk]))
        run = self.client.session[self._run_key()]
        self.assertEqual(run['mode'], engine.MODE_SNELLEN)

        for _ in range(250):
            run = self.client.session.get(self._run_key())
            if not run:
                break
            if run['phase'] == engine.BETWEEN:
                self.client.post(reverse('exam_visual_acuity_next', args=[self.session.pk]))
                continue
            eye = engine.current_eye(run)
            den = logic.LINES[run['line']]
            if (eye == 'right' and den in (60, 36)) or (eye == 'left' and den == 60):
                choice = run['target']
            else:
                choice = next(c for c in run['choices'] if c != run['target'])
            self.client.post(reverse('exam_visual_acuity_answer', args=[self.session.pk]), {
                'direction': choice,
                'trial': run['trial'],
            })

        va = VisualAcuityResult.objects.get(session=self.session)
        self.assertEqual(va.chart_mode, 'snellen')
        self.assertEqual((va.right_den, va.left_den), (36, 60))
        self.assertTrue(va.glasses_worn)
        self.assertTrue(va.follow_up_needed)

    def test_snellen_rejects_invalid_choice(self):
        self.client.post(reverse('exam_visual_acuity', args=[self.session.pk]), {'chart_mode': 'snellen'})
        self.client.post(reverse('exam_visual_acuity_next', args=[self.session.pk]))
        run = self.client.session[self._run_key()]
        self.client.post(reverse('exam_visual_acuity_answer', args=[self.session.pk]), {
            'direction': 'INVALID',
            'trial': run['trial'],
        })
        self.assertEqual(self.client.session[self._run_key()]['shown'], 0)
