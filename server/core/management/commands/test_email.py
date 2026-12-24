"""Sends one test email straight away and shows the exact error if it fails."""
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("to")

    def handle(self, *args, to, **kw):
        try:
            send_mail("Athervin website: test email", "Email from your website works.", settings.DEFAULT_FROM_EMAIL, [to])
        except Exception as e:
            raise CommandError(f"Not sent. {type(e).__name__}: {e}")
        self.stdout.write(f"Sent to {to}. Check the inbox and the spam folder.")
