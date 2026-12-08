from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from unittest.mock import patch

from accounts.models import (
    BillingTransaction,
    InstitutionalInquiry,
    Notification,
    Plan,
    Subscription,
)
from researchpanel.models import ResearchPost
from researchpanel.models import Collaboration
from .models import Message, Project, SavedResearch


User = get_user_model()


class StudentPanelSecurityTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='student-test', email='student-test@example.test',
            password='Test-password-12345', role='student', first_name='Sage',
        )
        self.researcher = User.objects.create_user(
            username='researcher-test', email='researcher-test@example.test',
            password='Test-password-12345', role='researcher', first_name='Robin',
        )
        self.published = ResearchPost.objects.create(
            researcher=self.researcher, title='Published study', abstract='Public abstract',
            content='Public content', field='Biology', status='published',
        )
        self.draft = ResearchPost.objects.create(
            researcher=self.researcher, title='Private draft', abstract='Draft abstract',
            content='Draft content', field='Biology', status='draft',
        )
        self.client.force_login(self.student)

    def test_search_only_exposes_published_research_and_existing_status(self):
        Collaboration.objects.create(
            researcher=self.researcher, student=self.student,
            topic=self.published.title, status='rejected',
        )

        response = self.client.get(reverse('studentpanel:search_research'), {'q': 'study'})

        self.assertContains(response, self.published.title)
        self.assertNotContains(response, self.draft.title)
        self.assertContains(response, 'Rejected')

    def test_save_research_is_post_only_and_published_only(self):
        save_url = reverse('studentpanel:save_research', args=[self.published.pk])
        self.assertEqual(self.client.get(save_url).status_code, 405)

        response = self.client.post(save_url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(SavedResearch.objects.filter(student=self.student, research=self.published).exists())
        self.assertEqual(self.client.post(reverse('studentpanel:save_research', args=[self.draft.pk])).status_code, 404)

    def test_messages_reject_blank_input_and_notify_recipient(self):
        message_url = reverse('studentpanel:messages')
        response = self.client.post(f'{message_url}?user={self.researcher.pk}', {
            'user_id': self.researcher.pk,
            'content': '  \n ',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Message.objects.exists())

        response = self.client.post(f'{message_url}?user={self.researcher.pk}', {
            'user_id': self.researcher.pk,
            'content': '  Hello researcher  ',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Message.objects.filter(sender=self.student, receiver=self.researcher, content='Hello researcher').exists())
        self.assertTrue(Notification.objects.filter(
            recipient=self.researcher,
            notification_type=Notification.Type.MESSAGE,
        ).exists())

    def test_opening_chat_marks_only_incoming_messages_read(self):
        incoming = Message.objects.create(sender=self.researcher, receiver=self.student, content='Incoming')
        outgoing = Message.objects.create(sender=self.student, receiver=self.researcher, content='Outgoing')
        incoming_notification = Notification.objects.create(
            recipient=self.student,
            sender=self.researcher,
            notification_type=Notification.Type.MESSAGE,
            title='New message',
            message='Incoming',
        )

        response = self.client.get(reverse('studentpanel:messages'), {'user': self.researcher.pk})

        incoming.refresh_from_db()
        outgoing.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(incoming.is_read)
        self.assertFalse(outgoing.is_read)
        incoming_notification.refresh_from_db()
        self.assertTrue(incoming_notification.is_read)

    def test_student_cannot_enter_researcher_panel(self):
        response = self.client.get(reverse('researchpanel:dashboard'))

        self.assertRedirects(response, reverse('studentpanel:dashboard'), fetch_redirect_response=False)

    def test_plans_billing_shows_database_plans_and_real_storage_usage(self):
        response = self.client.get(reverse('studentpanel:plans_billing'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="plans-standalone"')
        self.assertContains(response, 'id="panelSidebar"')
        self.assertContains(response, 'css/plans_billing.css')
        self.assertContains(response, 'Student Panel')
        self.assertContains(response, 'Free plan')
        self.assertContains(response, 'Pro Researcher')
        self.assertContains(response, 'University Institutional')
        self.assertContains(response, '0% used')
        self.assertContains(response, '0.0 MB used')
        self.assertContains(response, 'SSLCommerz')
        self.assertNotContains(response, 'Demo only')
        self.assertContains(response, reverse('studentpanel:plans_billing'))

        self.client.force_login(self.researcher)
        response = self.client.get(reverse('studentpanel:plans_billing'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Researcher Panel')

    def test_institutional_inquiry_is_saved_for_admin_follow_up(self):
        response = self.client.post(reverse('studentpanel:plans_billing'), {
            'action': 'institutional-inquiry',
            'institution_name': 'Example University',
            'contact_email': 'research-office@example.test',
            'phone': '+8801700000000',
            'message': 'We are interested in an institutional workspace.',
        })

        self.assertRedirects(response, reverse('studentpanel:plans_billing'), fetch_redirect_response=False)
        inquiry = InstitutionalInquiry.objects.get(user=self.student)
        self.assertEqual(inquiry.institution_name, 'Example University')
        self.assertEqual(inquiry.status, InstitutionalInquiry.Status.NEW)

    def test_free_plan_limits_active_projects_and_pro_removes_the_limit(self):
        project_data = {
            'title': 'First project',
            'description': 'A project description',
            'field': 'Biology',
            'status': 'ongoing',
        }
        response = self.client.post(reverse('studentpanel:create_project'), project_data)
        self.assertRedirects(response, reverse('studentpanel:my_projects'), fetch_redirect_response=False)

        response = self.client.post(reverse('studentpanel:create_project'), {
            **project_data,
            'title': 'Second project',
        })
        self.assertRedirects(response, reverse('studentpanel:plans_billing'), fetch_redirect_response=False)
        self.assertEqual(Project.objects.filter(student=self.student, status='ongoing').count(), 1)

        pro = Plan.objects.get(slug='pro')
        subscription = Subscription.objects.get(user=self.student)
        subscription.plan = pro
        subscription.current_period_end = timezone.now() + timedelta(days=30)
        subscription.save()
        response = self.client.post(reverse('studentpanel:create_project'), {
            **project_data,
            'title': 'Second project',
        })
        self.assertRedirects(response, reverse('studentpanel:my_projects'), fetch_redirect_response=False)
        self.assertEqual(Project.objects.filter(student=self.student, status='ongoing').count(), 2)

    @override_settings(
        SSLCOMMERZ_STORE_ID='sandbox-store',
        SSLCOMMERZ_STORE_PASSWORD='sandbox-password',
        SSLCOMMERZ_IS_SANDBOX=True,
        PAYMENT_CALLBACK_BASE_URL='https://research.example.test',
    )
    @patch('studentpanel.views.create_payment_session')
    def test_checkout_creates_pending_transaction_and_redirects_to_gateway(self, create_session):
        gateway_url = 'https://sandbox.sslcommerz.com/gwprocess/test-session'
        create_session.return_value = {'GatewayPageURL': gateway_url}

        response = self.client.post(
            reverse('studentpanel:billing_checkout', args=['pro']),
            {
                'full_name': 'Sage Student',
                'email': self.student.email,
                'phone': '+8801700000000',
                'address': 'University Road',
                'city': 'Dhaka',
                'postcode': '1207',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], gateway_url)
        payment = BillingTransaction.objects.get(user=self.student)
        self.assertEqual(payment.status, BillingTransaction.Status.PENDING)
        self.assertEqual(payment.amount_bdt, 200)
        self.assertEqual(payment.plan.slug, 'pro')
        self.assertEqual(
            create_session.call_args.kwargs['callback_urls']['ipn'],
            'https://research.example.test/student/plans/payment/ipn/',
        )

    @patch('studentpanel.views.validate_payment')
    def test_only_server_validated_payment_activates_pro_and_duplicate_callback_is_safe(self, validate):
        pro = Plan.objects.get(slug='pro')
        payment = BillingTransaction.objects.create(
            user=self.student,
            plan=pro,
            merchant_transaction_id='transaction-123',
            amount_bdt=pro.price_bdt,
        )
        validate.return_value = {
            'val_id': 'validation-123',
            'bank_tran_id': 'bank-123',
            'card_type': 'VISA',
        }
        url = reverse('studentpanel:payment_success')

        response = self.client.post(url, {'tran_id': payment.merchant_transaction_id, 'val_id': 'validation-123'})

        self.assertRedirects(response, reverse('studentpanel:plans_billing'), fetch_redirect_response=False)
        payment.refresh_from_db()
        subscription = Subscription.objects.get(user=self.student)
        self.assertEqual(payment.status, BillingTransaction.Status.PAID)
        self.assertEqual(subscription.plan, pro)
        self.assertIsNotNone(subscription.current_period_end)
        self.assertEqual(subscription.current_period_end - subscription.started_at, timedelta(days=30))

        self.client.post(url, {'tran_id': payment.merchant_transaction_id, 'val_id': 'validation-123'})
        self.assertEqual(validate.call_count, 1)

    @patch('studentpanel.views.validate_payment')
    def test_invalid_gateway_validation_does_not_activate_plan(self, validate):
        from accounts.sslcommerz import SSLCommerzValidationError

        pro = Plan.objects.get(slug='pro')
        payment = BillingTransaction.objects.create(
            user=self.student,
            plan=pro,
            merchant_transaction_id='transaction-invalid',
            amount_bdt=pro.price_bdt,
        )
        validate.side_effect = SSLCommerzValidationError('Amount mismatch.')

        response = self.client.post(reverse('studentpanel:payment_success'), {
            'tran_id': payment.merchant_transaction_id,
            'val_id': 'tampered-validation',
        })

        self.assertRedirects(response, reverse('studentpanel:plans_billing'), fetch_redirect_response=False)
        self.assertEqual(Subscription.objects.get(user=self.student).plan.slug, 'free')
        payment.refresh_from_db()
        self.assertEqual(payment.status, BillingTransaction.Status.PENDING)

    def test_paper_detail_is_public_but_old_research_detail_route_is_gone(self):
        old_panel_path = f'/research/post/{self.published.pk}/'
        self.assertEqual(self.client.get(old_panel_path).status_code, 404)

        response = self.client.get(reverse('public_research_detail', args=[self.published.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.published.title)


class SSLCommerzReadinessTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='checkout-student',
            email='checkout-student@example.test',
            password='Test-password-12345',
            role='student',
        )
        self.client.force_login(self.student)
        self.url = reverse('studentpanel:billing_checkout', args=['pro'])
        self.valid_data = {
            'full_name': 'Sage Student',
            'email': self.student.email,
            'phone': '01700000000',
            'address': 'University Road',
            'city': 'Dhaka',
            'postcode': '1207',
        }

    @override_settings(SSLCOMMERZ_STORE_ID='', SSLCOMMERZ_STORE_PASSWORD='', PAYMENT_CALLBACK_BASE_URL='https://x.example.test')
    def test_checkout_explains_missing_store_credentials(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'SSLCOMMERZ_STORE_ID')

    @override_settings(
        SSLCOMMERZ_STORE_ID='sandbox-store',
        SSLCOMMERZ_STORE_PASSWORD='sandbox-password',
        PAYMENT_CALLBACK_BASE_URL='http://localhost:8000',
    )
    @patch('studentpanel.views.create_payment_session')
    def test_checkout_refuses_non_https_callback(self, create_session):
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'must start with https://')
        create_session.assert_not_called()
        self.assertFalse(BillingTransaction.objects.filter(user=self.student).exists())

    def test_phone_numbers_are_normalised_and_validated(self):
        from accounts.forms import BillingDetailsForm

        valid = BillingDetailsForm(data={**self.valid_data, 'phone': '+880 1700-000000'})
        self.assertTrue(valid.is_valid(), valid.errors)
        self.assertEqual(valid.cleaned_data['phone'], '01700000000')

        invalid = BillingDetailsForm(data={**self.valid_data, 'phone': '12345'})
        self.assertFalse(invalid.is_valid())
        self.assertIn('phone', invalid.errors)
