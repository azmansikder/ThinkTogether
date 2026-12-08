from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Notification
from studentpanel.models import Message
from .models import Collaboration, ResearchPost


User = get_user_model()


class ResearcherPanelSecurityTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='collab-student', email='collab-student@example.test',
            password='Test-password-12345', role='student', first_name='Sam',
        )
        self.researcher = User.objects.create_user(
            username='collab-researcher', email='collab-researcher@example.test',
            password='Test-password-12345', role='researcher', first_name='Riley',
        )
        self.other_researcher = User.objects.create_user(
            username='other-researcher', email='other-researcher@example.test',
            password='Test-password-12345', role='researcher',
        )
        self.post = ResearchPost.objects.create(
            researcher=self.researcher, title='Shared study', abstract='Abstract',
            content='Content', field='Physics', status='published',
        )
        self.client.force_login(self.researcher)

    def test_student_request_is_unique_and_notifies_researcher(self):
        request_url = reverse('studentpanel:request_research_collaboration', args=[self.post.pk])

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(request_url).status_code, 405)
        self.client.post(request_url, {'message': 'I would like to collaborate.'})
        self.client.post(request_url, {'message': 'Duplicate request.'})

        self.assertEqual(Collaboration.objects.filter(student=self.student, researcher=self.researcher).count(), 1)
        self.assertEqual(Notification.objects.filter(
            recipient=self.researcher,
            notification_type=Notification.Type.COLLAB_REQUEST,
        ).count(), 1)

    def test_collaboration_transition_is_post_only_scoped_and_notifies_student(self):
        collaboration = Collaboration.objects.create(
            researcher=self.researcher, student=self.student, topic='Shared study',
        )
        action_url = reverse('researchpanel:update_collab', args=[collaboration.pk, 'accept'])
        # Free plan allows one active research post; archive the setup post so acceptance can create a draft.
        ResearchPost.objects.filter(pk=self.post.pk).update(status='archived')

        self.assertEqual(self.client.get(action_url).status_code, 405)
        self.client.force_login(self.other_researcher)
        self.assertEqual(self.client.post(action_url).status_code, 404)

        self.client.force_login(self.researcher)
        response = self.client.post(action_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Notification.objects.filter(
            recipient=self.student,
            notification_type=Notification.Type.COLLAB_ACCEPTED,
        ).count(), 1)
        self.assertEqual(Message.objects.filter(sender=self.researcher, receiver=self.student).count(), 1)
        self.assertEqual(ResearchPost.objects.filter(researcher=self.researcher, status='draft').count(), 1)

        self.client.post(action_url)
        self.assertEqual(Message.objects.filter(sender=self.researcher, receiver=self.student).count(), 1)

    def test_authors_do_not_increment_views_and_public_views_are_atomic(self):
        detail_url = reverse('public_research_detail', args=[self.post.pk])
        self.client.force_login(self.researcher)
        self.client.get(detail_url)
        self.post.refresh_from_db()
        self.assertEqual(self.post.views_count, 0)

        self.client.logout()
        self.client.get(detail_url)
        self.post.refresh_from_db()
        self.assertEqual(self.post.views_count, 1)

    def test_researcher_cannot_enter_student_panel(self):
        response = self.client.get(reverse('studentpanel:dashboard'))

        self.assertRedirects(response, reverse('researchpanel:dashboard'), fetch_redirect_response=False)

    def test_researcher_can_send_direct_message_from_inbox(self):
        message_url = reverse('researchpanel:messages')
        response = self.client.get(message_url, {'user': self.student.pk})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id_content')

        response = self.client.post(f'{message_url}?user={self.student.pk}', {
            'user_id': self.student.pk,
            'content': '  Hello student  ',
        })

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Message.objects.filter(
            sender=self.researcher,
            receiver=self.student,
            content='Hello student',
        ).exists())
        self.assertTrue(Notification.objects.filter(
            recipient=self.student,
            notification_type=Notification.Type.MESSAGE,
            message='Hello student',
        ).exists())

    def test_inbox_defaults_to_conversations_and_search_finds_new_students(self):
        unmessaged_student = User.objects.create_user(
            username='unmessaged-student',
            email='unmessaged-student@example.test',
            password='Test-password-12345',
            role='student',
            first_name='Taylor',
            last_name='Newcomer',
        )
        Message.objects.create(sender=self.student, receiver=self.researcher, content='Existing thread')
        message_url = reverse('researchpanel:messages')

        inbox = self.client.get(message_url)
        self.assertContains(inbox, self.student.get_full_name())
        self.assertNotContains(inbox, unmessaged_student.get_full_name())
        self.assertNotContains(inbox, unmessaged_student.email)

        search = self.client.get(message_url, {'q': 'Taylor'})
        self.assertContains(search, unmessaged_student.get_full_name())
        self.assertNotContains(search, unmessaged_student.email)