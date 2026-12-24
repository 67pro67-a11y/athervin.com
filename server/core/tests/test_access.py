"""Who can log in, and who can see what."""
import json
import re
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client as Browser
from django.test import override_settings

from core import api
from core.models import Attempt, Document, User

from .base import PASSWORD, Base


class LoginTests(Base):
    def code(self, email):
        return re.search(r"\d{6}", self.last_mail(email).subject).group()

    def test_password_and_code(self):
        r = self.post("login", {"email": "Client@SAF.test", "password": PASSWORD})
        self.assertEqual(r["next"], "code")
        self.assertEqual(self.state()["role"], "")  # a password alone gives nothing
        code = self.code("client@saf.test")
        wrong = "000000" if code != "000000" else "111111"
        self.assertIn("not right", self.post("login/code", {"code": wrong})["problem"])
        self.assertEqual(self.post("login/code", {"code": code})["state"]["role"], "client")
        self.client.logout()
        self.assertIn("expired", self.post("login/code", {"code": code})["problem"])  # a code works once

    def test_locks_after_five_wrong_passwords(self):
        for _ in range(5):
            self.assertIn("not right", self.post("login", {"email": "staff@firm.test", "password": "x"})["problem"])
        self.assertIn("locked", self.post("login", {"email": "staff@firm.test", "password": PASSWORD})["problem"])

    def test_client_cannot_use_admin_login(self):
        self.assertIn("problem", self.post("login", {"email": "client@saf.test", "password": PASSWORD, "admin": True}))

    def test_too_many_tries_from_one_address(self):
        Attempt.objects.bulk_create([Attempt(kind="login", ip="127.0.0.1") for _ in range(20)])
        self.assertIn("Too many", self.fails("login", {"email": "a@b.test", "password": "x"}))

    def test_set_password_link_works_once(self):
        self.post("forgot", {"email": "client@saf.test"})
        link = re.search(r"#setpw-(\S+)", self.last_mail("client@saf.test").body).group(1)
        self.assertIn("too short", self.fails("password", {"link": link, "password": "abc"}))
        self.post("password", {"link": link, "password": "a much longer phrase"})
        self.assertIn("expired", self.fails("password", {"link": link, "password": "another long phrase"}))

    def test_unknown_email_is_not_revealed(self):
        self.assertEqual(self.post("forgot", {"email": "nobody@x.test"}), {})

    def test_request_without_token_is_refused(self):
        b = Browser(enforce_csrf_checks=True)
        self.assertEqual(b.post("/api/forgot", "{}", content_type="application/json").status_code, 403)


class AccessTests(Base):
    def test_every_action_needs_the_right_role(self):
        public = {"login", "login/code", "forgot", "password", "query"}
        self.assertEqual({n for n, (role, _) in api.ACTIONS.items() if not role}, public)
        for name, (role, _) in api.ACTIONS.items():
            if name not in public:
                self.assertIn("log in", self.fails(name), name)
        self.as_(self.client_user)
        for name, (role, _) in api.ACTIONS.items():
            if role in ("staff", "partner"):
                self.assertIn("log in", self.fails(name), name)
        self.as_(self.staff)
        for name, (role, _) in api.ACTIONS.items():
            if role in ("partner", "client"):
                self.assertIn("log in", self.fails(name), name)

    def test_visitor_page_has_no_client_data(self):
        s = self.state()
        self.assertEqual(s["role"], "")
        self.assertFalse({"clients", "bills", "queries", "staff", "me", "tasks", "logins"} & set(s))
        self.assertNotIn("bank", s["firm"])

    def test_client_sees_only_own_records(self):
        self.as_(self.client_user)
        s = self.state()
        self.assertEqual([c["c"] for c in s["clients"]], ["SAF"])
        for key in ("bills", "payments", "orders", "tasks", "documents", "certs"):
            self.assertEqual({x["c"] for x in s[key]} - {"SAF"}, set(), key)
        self.assertFalse({"queries", "logins", "recons", "extAll", "engagements"} & set(s))
        self.assertNotIn("Kaveri", json.dumps(s))

    def test_client_cannot_touch_another_clients_task(self):
        t = self.kvt.tasks.first()
        t.status = "Client approval"
        t.save()
        self.as_(self.client_user)
        self.assertIn("no longer exists", self.fails("task/approve", {"id": t.id, "sum": []}))
        self.assertIn("no longer exists", self.fails("task/comment", {"id": t.id, "text": "hello"}))

    def test_files_are_private(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            d = self.saf.documents.filter(status="Requested").first()
            up = lambda name, body=b"data": self.client.post("/api/upload", {"id": d.id, "file": SimpleUploadedFile(name, body)})
            self.as_(self.other_user)
            self.assertEqual(up("a.pdf").status_code, 400)
            self.as_(self.client_user)
            self.assertIn("not accepted", up("page.html").json()["error"])
            self.assertEqual(up("../../a b.pdf", b"%PDF-1").status_code, 200)
            d.refresh_from_db()
            self.assertEqual((d.status, d.filename), ("Uploaded", "a b.pdf"))
            url = f"/files/{d.id}/"
            r = self.client.get(url)
            self.assertEqual(b"".join(r.streaming_content), b"%PDF-1")
            self.assertIn("attachment", r["Content-Disposition"])
            self.as_(self.staff)
            self.assertEqual(self.client.get(url).status_code, 200)
            self.as_(self.other_user)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_settings_pages_are_for_partners(self):
        for user, code in ((None, 302), (self.client_user, 302), (self.staff, 302), (self.partner, 200)):
            self.client.logout()
            if user:
                self.as_(user)
            self.assertEqual(self.client.get("/manage/").status_code, code, user)
        for page in ("firm/1/change", "user", "user/add", "service", "extension/add", "email", "auditlog", "client", "noticesource"):
            self.assertEqual(self.client.get(f"/manage/core/{page}/").status_code, 200, page)

    def test_text_from_visitors_cannot_break_out_of_the_page(self):
        self.post("query", {"mode": "talk", "name": "</script><script>alert(1)</script>", "phone": "9876543210", "expert": "ca"})
        self.as_(self.staff)
        r = self.client.get("/")
        self.assertNotIn(b"<script>alert", r.content)
        self.assertIn("script-src 'nonce-", r["Content-Security-Policy"])

    def test_staff_login_is_invited_by_email(self):
        self.as_(self.partner)
        r = self.client.post("/manage/core/user/add/", {"name": "New Person", "email": "New@firm.test", "role": "staff", "code": "np", "is_active": "on"})
        self.assertEqual(r.status_code, 302, r.content[-2000:])
        self.assertEqual(User.objects.get(email="new@firm.test").code, "NP")
        self.assertIn("#setpw-", self.last_mail("new@firm.test").body)
