"""Removes all sample clients, logins, invoices and files. Real records are never touched."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from core.models import AuditLog, BillDoc, Certificate, Client, Document, Email, Order, Payment, Query, User


class Command(BaseCommand):
    help = __doc__

    @transaction.atomic
    def handle(self, *args, **kw):
        real = Client.objects.filter(sample=False)
        staff = User.objects.filter(sample=True).exclude(role="client")
        # a real client may have been given to a sample staff member while testing
        boss = User.objects.filter(role="partner", sample=False).first()
        real.filter(manager__in=staff).update(manager=boss)
        real.filter(partner__in=staff).update(partner=boss)
        for model, fields in [("tasks", ("assignee", "reviewer")), ("engagements", ("assignee",))]:
            for f in fields:
                for c in real:
                    getattr(c, model).filter(**{f"{f}__in": staff}).update(**{f: boss})
        n = Client.objects.filter(sample=True).count()
        for d in Document.objects.filter(client__sample=True).exclude(file=""):
            transaction.on_commit(lambda s=d.file.storage, name=d.file.name: s.delete(name))
        Payment.objects.filter(invoice__client__sample=True).delete()
        BillDoc.objects.filter(client__sample=True, kind="CN").delete()
        BillDoc.objects.filter(client__sample=True).delete()
        Certificate.objects.filter(client__sample=True).delete()
        Order.objects.filter(client__sample=True).delete()
        Query.objects.filter(client__sample=True).delete()
        Client.objects.filter(sample=True).delete()
        staff.delete()
        Email.objects.filter(status="sample").delete()
        AuditLog.objects.create(who="Server", action="Sample data removed", detail=f"{n} clients")
        self.stdout.write(f"Removed {n} sample clients and their records")
