from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class AuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='patient_one',
            email='patient1@example.com',
            password='StrongPassword!234',
        )

    def test_valid_registration(self):
        resp = self.client.post(reverse('register'), {
            'username': 'patient_two',
            'first_name': 'Amina',
            'last_name': 'Rahman',
            'email': 'amina@example.com',
            'password1': 'ValidClinic!987',
            'password2': 'ValidClinic!987',
        })
        self.assertRedirects(resp, reverse('dashboard'))
        self.assertTrue(User.objects.filter(username='patient_two').exists())

    def test_invalid_registration_duplicate_weak_and_mismatch(self):
        # Duplicate username
        r_dup = self.client.post(reverse('register'), {
            'username': 'patient_one',
            'password1': 'ValidClinic!987',
            'password2': 'ValidClinic!987',
        })
        self.assertEqual(r_dup.status_code, 200)
        self.assertContains(r_dup, 'already exists')

        # Weak password
        r_weak = self.client.post(reverse('register'), {
            'username': 'patient_weak',
            'password1': '123456',
            'password2': '123456',
        })
        self.assertEqual(r_weak.status_code, 200)
        self.assertEqual(User.objects.filter(username='patient_weak').count(), 0)

        # Password mismatch
        r_mismatch = self.client.post(reverse('register'), {
            'username': 'patient_mis',
            'password1': 'ValidClinic!987',
            'password2': 'DifferentPass!987',
        })
        self.assertEqual(r_mismatch.status_code, 200)
        self.assertEqual(User.objects.filter(username='patient_mis').count(), 0)

    def test_login_logout_and_session_persistence(self):
        bad = self.client.post(reverse('login'), {'username': 'patient_one', 'password': 'wrong'})
        self.assertEqual(bad.status_code, 200)

        ok = self.client.post(reverse('login'), {'username': 'patient_one', 'password': 'StrongPassword!234'})
        self.assertRedirects(ok, reverse('dashboard'))
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)

        out = self.client.post(reverse('logout'))
        self.assertRedirects(out, reverse('home'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)

    def test_protected_routes_redirect_anonymous(self):
        for name in ('dashboard', 'profile', 'profile_edit', 'account_settings', 'exam_start', 'history', 'help_guidance'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302, msg=name)
            self.assertIn('/accounts/login/', resp['Location'])

    def test_password_change_and_reset_flow(self):
        self.client.force_login(self.user)
        r_chg = self.client.post(reverse('password_change'), {
            'old_password': 'StrongPassword!234',
            'new_password1': 'NewClinicPass!456',
            'new_password2': 'NewClinicPass!456',
        })
        self.assertRedirects(r_chg, reverse('password_change_done'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewClinicPass!456'))

        r_reset = self.client.post(reverse('password_reset'), {'email': 'patient1@example.com'})
        self.assertRedirects(r_reset, reverse('password_reset_done'))
