import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from unittest.mock import patch

from .models import Notification, PasswordResetCode
from researchpanel.models import ResearchPost


User = get_user_model()


class NotificationEndpointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='notification-user',
            email='notification-user@example.test',
            password='Test-password-12345',
            role='student',
        )
        self.other_user = User.objects.create_user(
            username='other-notification-user',
            email='other-notification-user@example.test',
            password='Test-password-12345',
            role='researcher',
        )
        self.notification = Notification.objects.create(
            recipient=self.user,
            sender=self.other_user,
            notification_type=Notification.Type.MESSAGE,
            title='A message arrived',
            message='Please review this message.',
            target_url=reverse('studentpanel:messages'),
        )
        self.client.force_login(self.user)

    def test_unread_count_is_scoped_to_authenticated_recipient(self):
        response = self.client.get(reverse('accounts:unread_notification_count'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'unread_count': 1})

    def test_open_notification_requires_post_and_recipient_ownership(self):
        other_notification = Notification.objects.create(
            recipient=self.other_user,
            notification_type=Notification.Type.SYSTEM,
            title='Private',
            message='Not yours.',
        )

        self.assertEqual(self.client.get(reverse('accounts:open_notification', args=[self.notification.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse('accounts:open_notification', args=[other_notification.pk])).status_code, 404)

        response = self.client.post(reverse('accounts:open_notification', args=[self.notification.pk]))
        self.notification.refresh_from_db()

        self.assertRedirects(response, reverse('studentpanel:messages'), fetch_redirect_response=False)
        self.assertTrue(self.notification.is_read)

    def test_mark_all_is_post_only_and_rejects_external_redirects(self):
        url = reverse('accounts:mark_all_notifications_read')
        self.assertEqual(self.client.get(url).status_code, 405)

        response = self.client.post(url, {'next': 'https://example.invalid/'} )
        self.notification.refresh_from_db()

        self.assertRedirects(response, reverse('accounts:notifications'), fetch_redirect_response=False)
        self.assertTrue(self.notification.is_read)

    def test_notification_page_uses_role_base_and_status_filter(self):
        response = self.client.get(reverse('accounts:notifications'), {'status': 'unread'})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Student Panel')
        self.assertEqual(list(response.context['notifications_list']), [self.notification])

    def test_public_research_search_only_returns_published_posts(self):
        published = ResearchPost.objects.create(
            researcher=self.other_user,
            title='Public paper for exploration',
            abstract='Published abstract',
            content='Published content',
            field='Biology',
            status='published',
        )
        draft = ResearchPost.objects.create(
            researcher=self.other_user,
            title='Private paper for exploration',
            abstract='Draft abstract',
            content='Draft content',
            field='Biology',
            status='draft',
        )
        self.client.logout()

        response = self.client.get(reverse('accounts:public_research'), {'q': 'exploration'})

        self.assertContains(response, published.title)
        self.assertNotContains(response, draft.title)

    def test_logout_requires_post(self):
        logout_url = reverse('accounts:logout')

        self.assertEqual(self.client.get(logout_url).status_code, 405)
        response = self.client.post(logout_url)

        self.assertRedirects(response, reverse('accounts:login'), fetch_redirect_response=False)


class PasswordResetEmailTests(TestCase):
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_password_reset_emails_code_and_resets_password(self):
        user = User.objects.create_user(
            username='password-reset-user',
            email='password-reset-user@example.test',
            password='Test-password-12345',
        )

        response = self.client.post(reverse('accounts:password_reset'), {'email': user.email})

        self.assertRedirects(
            response,
            reverse('accounts:password_reset_done'),
            fetch_redirect_response=False,
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [user.email])
        code = re.search(r'code is (\d{6})', mail.outbox[0].body).group(1)

        response = self.client.post(
            reverse('accounts:password_reset_confirm'),
            {
                'email': user.email,
                'code': code,
                'new_password1': 'Another-valid-password-987',
                'new_password2': 'Another-valid-password-987',
            },
        )

        self.assertRedirects(
            response,
            reverse('accounts:password_reset_complete'),
            fetch_redirect_response=False,
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password('Another-valid-password-987'))
        self.assertFalse(PasswordResetCode.objects.filter(user=user).exists())

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_unknown_email_gets_same_confirmation_without_sending_email(self):
        response = self.client.post(
            reverse('accounts:password_reset'),
            {'email': 'not-registered@example.test'},
        )

        self.assertRedirects(
            response,
            reverse('accounts:password_reset_done'),
            fetch_redirect_response=False,
        )
        self.assertEqual(mail.outbox, [])

    def test_reset_code_expires_and_is_limited_to_five_attempts(self):
        user = User.objects.create_user(
            username='password-reset-expiry',
            email='password-reset-expiry@example.test',
            password='Test-password-12345',
        )
        reset_code = PasswordResetCode.objects.create(
            user=user,
            code_hash=make_password('123456'),
            created_at=timezone.now() - timedelta(minutes=11),
        )
        confirm_url = reverse('accounts:password_reset_confirm')
        data = {
            'email': user.email,
            'code': '123456',
            'new_password1': 'Another-valid-password-987',
            'new_password2': 'Another-valid-password-987',
        }

        response = self.client.post(confirm_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'invalid or expired')
        self.assertFalse(PasswordResetCode.objects.filter(pk=reset_code.pk).exists())

        reset_code = PasswordResetCode.objects.create(
            user=user,
            code_hash=make_password('123456'),
        )
        data['code'] = '654321'
        for _ in range(5):
            response = self.client.post(confirm_url, data)
            self.assertEqual(response.status_code, 200)
        self.assertFalse(PasswordResetCode.objects.filter(pk=reset_code.pk).exists())

class ProfileSidebarTests(TestCase):
    def test_student_profile_keeps_the_complete_student_sidebar(self):
        student = User.objects.create_user(
            username='profile-student',
            email='profile-student@example.test',
            password='Test-password-12345',
            role='student',
        )
        self.client.force_login(student)

        response = self.client.get(reverse('accounts:profile'))

        self.assertEqual(response.status_code, 200)
        for route_name in (
            'studentpanel:create_project',
            'studentpanel:my_collaborations',
            'studentpanel:browse_researchers',
            'studentpanel:search_research',
            'studentpanel:saved_research',
        ):
            self.assertContains(response, reverse(route_name))

    def test_researcher_profile_keeps_browse_research_in_sidebar(self):
        researcher = User.objects.create_user(
            username='profile-researcher',
            email='profile-researcher@example.test',
            password='Test-password-12345',
            role='researcher',
        )
        self.client.force_login(researcher)

        response = self.client.get(reverse('accounts:profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('researchpanel:search_research'))


class PasswordResetDeliveryFailureTests(TestCase):
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    @patch('accounts.views.send_mail', side_effect=OSError('SMTP connection refused'))
    def test_failed_delivery_shows_message_and_leaves_no_unusable_code(self, send_mail_mock):
        user = get_user_model().objects.create_user(
            username='delivery-user',
            email='delivery-user@example.test',
            password='Test-password-12345',
        )

        response = self.client.post(reverse('accounts:password_reset'), {'email': user.email}, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'We could not send the verification email right now')
        self.assertFalse(PasswordResetCode.objects.filter(user=user).exists())
        self.assertEqual(send_mail_mock.call_count, 1)
