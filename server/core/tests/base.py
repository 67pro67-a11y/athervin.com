import json
import re

from django.core.management import call_command
from django.test import TestCase

from core.models import Client, Email, User

PASSWORD = "correct horse battery"


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_catalogue", verbosity=0, stdout=open("/dev/null", "w"))
        call_command("load_sample", verbosity=0, stdout=open("/dev/null", "w"))
        mk = User.objects.create_user
        cls.partner = mk("partner@firm.test", PASSWORD, name="Test Partner", role="partner", code="TP", membership="104513")
        cls.staff = mk("staff@firm.test", PASSWORD, name="Test Staff", role="staff", code="TS")
        cls.saf, cls.kvt = Client.objects.get(code="SAF"), Client.objects.get(code="KVT")
        cls.client_user = mk("client@saf.test", PASSWORD, name="Sharda Owner", role="client", client=cls.saf)
        cls.other_user = mk("client@kvt.test", PASSWORD, name="Kaveri Owner", role="client", client=cls.kvt)

    def post(self, name, data=None, status=200):
        r = self.client.post(f"/api/{name}", json.dumps(data or {}), content_type="application/json")
        self.assertEqual(r.status_code, status, r.content[:300])
        return r.json()

    def fails(self, name, data=None):
        return self.post(name, data, 400)["error"]

    def as_(self, user):
        self.client.force_login(user)

    def state(self):
        html = self.client.get("/").content.decode()
        return json.loads(re.search(r'id="ath">(.*?)</script>', html, re.S).group(1))

    def last_mail(self, to):
        return Email.objects.filter(to__contains=to).order_by("-id").first()
