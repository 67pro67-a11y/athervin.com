"""Background work: sends email every few seconds, reads extension notices every hour, sends reminders every morning."""
import datetime as dt
import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection
from django.utils import timezone

from core import notices, outbox
from core.api import tell_client
from core.models import Attempt, LoginCode, Task

log = logging.getLogger(__name__)


def remind():
    """One reminder, up to 3 days before the due date, when we are waiting for the client."""
    today = timezone.localdate()
    waiting = Task.objects.filter(status__in=["Waiting for documents", "Client approval"], reminded=None,
                                  due__range=(today, today + dt.timedelta(3))).select_related("client")
    for t in waiting:
        need = "your documents" if t.status == "Waiting for documents" else "your approval"
        tell_client(t.client, f"Reminder: {t} is due on {t.due:%d %b}", f"We still need {need} for {t.service}, {t.period}. It is due on {t.due:%d %b %Y}.")
        t.reminded = today
        t.save(update_fields=["reminded"])
    return len(waiting)


def tidy():
    now = timezone.now()
    Attempt.objects.filter(at__lt=now - dt.timedelta(days=2)).delete()
    LoginCode.objects.filter(expires__lt=now).delete()


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Send waiting email once and stop")

    def handle(self, *args, once, **kw):
        if once:
            self.stdout.write(f"{outbox.send_waiting()} sent")
            return
        next_check, reminded = 0, None
        while True:
            try:
                outbox.send_waiting()
                if time.monotonic() >= next_check:
                    next_check = time.monotonic() + 3600
                    notices.check_all()
                    tidy()
                now = timezone.localtime()
                if now.hour >= 9 and reminded != now.date():
                    remind()
                    reminded = now.date()
            except Exception:
                log.exception("Background work failed; trying again")
                connection.close()
            close_old_connections()
            time.sleep(4)
