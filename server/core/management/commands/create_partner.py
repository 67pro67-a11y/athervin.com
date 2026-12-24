"""Creates the first login: a partner with full access. Asks for the password without showing it."""
import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from core.models import User


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **kw):
        email = input("Your email: ").strip().lower()
        if User.objects.filter(email=email).exists():
            raise CommandError("This email already has a login.")
        name, code = input("Your name: ").strip(), input("Your initials, up to 4 letters: ").strip().upper()
        user = User(email=email, name=name, code=code, title="Partner", role="partner")
        pw = getpass.getpass("Choose a password (at least 10 characters): ")
        if pw != getpass.getpass("Type it again: "):
            raise CommandError("The passwords do not match. Run the command again.")
        user.set_password(pw)
        try:
            validate_password(pw, user)
            user.full_clean()
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        user.save()
        self.stdout.write(f"Done. {name} can now log in.")
