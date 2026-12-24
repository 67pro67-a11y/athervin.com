"""Reads the government pages now and reports what each one gave. The worker does the same every hour."""
from django.core.management.base import BaseCommand

from core import notices
from core.models import NoticeSource


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **kw):
        good = 0
        for s in NoticeSource.objects.filter(active=True).order_by("id"):
            moved = notices.check(s)
            good += not s.last_error
            self.stdout.write(f"{'NOT READ' if s.last_error else 'read    '}  {s.name}: {s.last_error or f'{moved} dates moved'}")
        self.stdout.write(f"\n{good} of {NoticeSource.objects.filter(active=True).count()} sources can be read from this server")
