from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import ExaminationSession, Record


class HistoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('hist_user', password='ClinicUser!234')
        self.other = User.objects.create_user('other_hist', password='ClinicUser!234')
        self.client.force_login(self.user)
        for i in range(13):
            Record.objects.create(
                user=self.user,
                distance_m=2.0,
                px_per_mm=3.78,
                calibrated=(i % 2 == 0),
                right_den=6 if i < 6 else 18,
                left_den=6 if i < 6 else 18,
                responses={'right': [], 'left': []},
            )
        Record.objects.create(
            user=self.other, distance_m=2.0, px_per_mm=3.78, right_den=6, left_den=6, responses={}
        )

    def test_history_pagination_and_filters(self):
        p1 = self.client.get(reverse('history'))
        self.assertEqual(p1.status_code, 200)
        self.assertEqual(len(p1.context['recs']), 10)
        p2 = self.client.get(reverse('history'), {'page': 2})
        self.assertEqual(len(p2.context['recs']), 3)

        r_cal = self.client.get(reverse('history'), {'outcome': 'calibrated'})
        self.assertEqual(r_cal.context['total_filtered'], 7)

        r_fu = self.client.get(reverse('history'), {'outcome': 'follow_up'})
        self.assertEqual(r_fu.context['total_filtered'], 7)

        r_search = self.client.get(reverse('history'), {'q': '18'})
        self.assertEqual(r_search.context['total_filtered'], 7)

    def test_session_deletion_from_history(self):
        sess = ExaminationSession.objects.create(user=self.user, patient_name='Del Patient')
        r = self.client.post(reverse('exam_delete', args=[sess.pk]))
        self.assertRedirects(r, reverse('history'))
        self.assertFalse(ExaminationSession.objects.filter(pk=sess.pk).exists())
