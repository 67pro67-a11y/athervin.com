"""Prints a fresh login code, for when email is not working. Start the login on the website first, then run this."""
from django.core.management.base import BaseCommand, CommandError

from core.api import new_code
from core.models import AuditLog, User


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email, **kw):
        user = User.objects.filter(email=email.lower(), is_active=True).first()
        if not user:
            raise CommandError("No active login with this email.")
        AuditLog.objects.create(who="Server", action="Login code printed", target=user.email)
        self.stdout.write(f"Code: {new_code(user)} (valid for 10 minutes)")
