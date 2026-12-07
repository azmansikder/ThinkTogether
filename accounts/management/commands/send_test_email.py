from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Send a test email to confirm that EMAIL_* settings (for example Gmail SMTP) work.'

    def add_arguments(self, parser):
        parser.add_argument('recipient', help='Address that should receive the test email.')

    def handle(self, *args, **options):
        self.stdout.write(f'Email backend: {settings.EMAIL_BACKEND}')
        if settings.EMAIL_BACKEND.endswith('console.EmailBackend'):
            self.stdout.write(self.style.WARNING(
                'Console backend: the message will be printed below, not sent. '
                'Set EMAIL_HOST in your .env file to send real email.'
            ))
        try:
            send_mail(
                'Think Together test email',
                'If you can read this, Think Together can send password reset codes.',
                settings.DEFAULT_FROM_EMAIL,
                [options['recipient']],
                fail_silently=False,
            )
        except Exception as exc:
            raise CommandError(
                f'Sending failed: {exc}. For Gmail, check EMAIL_HOST_USER, the 16-character App Password '
                'in EMAIL_HOST_PASSWORD, and that 2-Step Verification is on for the Google account.'
            )
        self.stdout.write(self.style.SUCCESS(f'Test email sent to {options["recipient"]}.'))
