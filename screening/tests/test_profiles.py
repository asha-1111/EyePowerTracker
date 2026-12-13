from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import PatientProfile


class ProfileAndPublicPagesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('profile_user', password='ClinicUser!234')

    def test_profile_edit_and_account_settings(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('profile_edit'), {
            'first_name': 'Tariq',
            'last_name': 'Hasan',
            'email': 'tariq@example.com',
            'date_of_birth': '1995-04-10',
            'wears_corrective_lenses': 'on',
            'lens_type': 'glasses',
            'last_eye_exam_period': '6_to_12m',
            'preferred_distance_m': '2.5',
            'previous_screening_notes': 'Routine check',
        })
        self.assertRedirects(resp, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Tariq')
        prof = PatientProfile.objects.get(user=self.user)
        self.assertTrue(prof.wears_corrective_lenses)
        self.assertEqual(prof.preferred_distance_m, 2.5)

        # Future DOB rejected
        bad_dob = self.client.post(reverse('profile_edit'), {
            'date_of_birth': '2099-01-01',
            'preferred_distance_m': '2.0',
        })
        self.assertEqual(bad_dob.status_code, 200)
        self.assertContains(bad_dob, 'cannot be in the future')

        # Account settings update
        r_set = self.client.post(reverse('account_settings'), {
            'preferred_distance_m': '3.0',
            'lens_type': 'contacts',
            'last_eye_exam_period': '1_to_2y',
        })
        self.assertRedirects(r_set, reverse('account_settings'))
        prof.refresh_from_db()
        self.assertEqual(prof.preferred_distance_m, 3.0)
        self.assertEqual(prof.lens_type, 'contacts')

    def test_public_pages_render_and_contact_form_persists(self):
        for name in ('about', 'how_it_works', 'screening_overview', 'privacy', 'terms', 'medical_disclaimer', 'contact'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, msg=name)

        r_msg = self.client.post(reverse('contact'), {
            'name': 'Maya',
            'email': 'maya@example.com',
            'topic': 'Calibration help',
            'message': 'How do I measure 2 metres?',
        })
        self.assertRedirects(r_msg, reverse('contact'))
