"""Email. Messages are stored first and sent by the worker, so a mail problem never loses a query or slows a page."""
import datetime as dt
import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

from .models import Email

log = logging.getLogger(__name__)
RETRY = [1, 5, 15, 60, 240]  # minutes


def queue(to, subject, body, attachment=None, name="", secret=False):
    to = [t.strip() for t in ([to] if isinstance(to, str) else to) if t and t.strip()]
    # sample clients use .example addresses, which must never be written to
    real = [t for t in to if not t.lower().endswith(".example")]
    if not to:
        return None
    return Email.objects.create(to=", ".join(real or to)[:400], subject=" ".join(subject.split())[:250], body=body,
                                attachment=attachment, attachment_name=name, secret=secret,
                                status="waiting" if real else "sample")


def send_waiting():
    sent = 0
    for m in Email.objects.filter(status="waiting", next_try__lte=timezone.now()).order_by("created")[:50]:
        msg = EmailMessage(m.subject, m.body, settings.DEFAULT_FROM_EMAIL, [t.strip() for t in m.to.split(",")])
        if m.attachment:
            msg.attach(m.attachment_name, bytes(m.attachment), "application/pdf")
        try:
            msg.send()
        except Exception as e:  # any mail failure is retried, then shown to staff in Settings
            m.tries += 1
            m.error = f"{type(e).__name__}: {e}"[:300]
            log.warning("Email %s not sent: %s", m.pk, m.error)
            if m.tries >= len(RETRY):
                m.status = "failed"
            else:
                m.next_try = timezone.now() + dt.timedelta(minutes=RETRY[m.tries - 1])
        else:
            m.status, m.sent, m.error = "sent", timezone.now(), ""
            if m.secret:
                m.body = "(removed after sending)"
            sent += 1
        m.save()
    return sent
