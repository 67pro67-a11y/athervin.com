"""Queries, tasks, billing, bank reconciliation and certificates."""
import base64
import datetime as dt

from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from core import billing, outbox
from core.models import AuditLog, BillDoc, Certificate, Client, Email, Expert, Extension, Firm, Order, Plan, Query, Service, Task, User

from .base import Base

INVOICE = {"t": "INV", "c": "SAF", "name": "Sharda", "gstin": "", "pos": "27", "addr": "Pune", "email": "a@saf.test",
           "lines": [{"d": "GST return", "sac": "9982", "amt": "1000.55"}], "gov": "200"}


class QueryTests(Base):
    Q = {"mode": "ask", "name": "Asha", "phone": "+91 98765 43210", "email": "asha@x.test", "svc": "gst-returns", "q": "When do I file?", "expert": "ca"}

    def test_reaches_the_expert_and_is_answered(self):
        Expert.objects.filter(key="ca").update(emails="ca1@firm.test, ca2@firm.test")
        ref = self.post("query", self.Q)["ref"]
        q = Query.objects.get(ref=ref)
        self.assertEqual((q.phone, q.status), ("9876543210", "New"))
        self.assertIn("ca2@firm.test", self.last_mail("ca1@firm.test").to)
        self.assertIn(ref, self.last_mail("asha@x.test").subject)
        self.as_(self.staff)
        self.post("query/reply", {"ref": ref, "text": "By the 11th.", "mail": True})
        q.refresh_from_db()
        self.assertEqual((q.status, q.assigned), ("Answered", self.staff))
        self.assertIn("By the 11th.", self.last_mail("asha@x.test").body)

    def test_checks(self):
        self.assertIn("mobile", self.fails("query", {**self.Q, "phone": "12345"}))
        self.assertIn("email", self.fails("query", {**self.Q, "email": "bad"}))
        self.post("query", {**self.Q, "website": "spam"})
        self.assertEqual(Query.objects.count(), 0)
        for _ in range(8):
            self.post("query", self.Q)
        self.assertIn("Too many", self.fails("query", self.Q))
        self.assertEqual(Query.objects.values("ref").distinct().count(), 8)

    def test_order_from_query(self):
        ref = self.post("query", self.Q)["ref"]
        self.as_(self.staff)
        no = self.post("order/new", {"query": ref, "c": "SAF", "s": "gst-returns", "plan": "One year", "fee": "10,999", "per": "year",
                                     "bill": "Yearly", "term": "FY 2026-27", "scope": "a\nb"})["no"]
        self.assertEqual(Order.objects.get(no=no).fee, 10999)
        self.assertEqual(Query.objects.get(ref=ref).status, "Closed")


class EmailTests(Base):
    def test_sends_wipes_codes_and_skips_sample_addresses(self):
        outbox.queue("a@x.test", "Code\nBcc: evil", "secret 123456", secret=True)
        self.assertEqual(outbox.queue("someone@sharda.example", "Hi", "x").status, "sample")
        outbox.send_waiting()
        self.assertEqual([m.to for m in mail.outbox], [["a@x.test"]])
        self.assertNotIn("123456", Email.objects.get(to="a@x.test").body)

    def test_failure_is_retried(self):
        m = outbox.queue("a@x.test", "Hi", "x")
        with self.settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="127.0.0.1", EMAIL_PORT=1, EMAIL_USE_SSL=False):
            with self.assertLogs("core.outbox", "WARNING"):
                outbox.send_waiting()
        m.refresh_from_db()
        self.assertEqual((m.status, m.tries), ("waiting", 1))
        self.assertGreater(m.next_try, timezone.now())


class TaskTests(Base):
    def test_nothing_is_filed_without_approval(self):
        self.as_(self.staff)
        t = Task.objects.get(client=self.saf, service="GSTR-3B")
        self.assertIn("not approved", self.fails("task/save", {"id": t.id, "next": 1}))
        shown = t.summary
        self.post("task/save", {"id": t.id, "sum": "Output tax = 50000\nPayable = 20000"})
        self.as_(self.client_user)
        self.assertIn("changed", self.fails("task/approve", {"id": t.id, "sum": shown}))  # figures moved after the page was opened
        self.post("task/approve", {"id": t.id, "sum": [["Output tax", 50000], ["Payable", 20000]]})
        self.as_(self.staff)
        self.assertIn("already approved", self.fails("task/save", {"id": t.id, "sum": "Output tax = 1"}))
        self.assertIn("acknowledgement", self.fails("task/save", {"id": t.id, "next": 1}))
        self.post("task/save", {"id": t.id, "st": "Filed", "ref": "AA2712"})
        t.refresh_from_db()
        self.assertEqual((t.status, t.approved_by), ("Filed", "Sharda Owner <client@saf.test>"))

    def test_statutory_work_cannot_skip_approval(self):
        self.as_(self.staff)
        t = Task.objects.get(client=self.kvt, service="GSTR-3B")
        self.assertIn("not approved", self.fails("task/save", {"id": t.id, "st": "Filed", "ref": "X"}))
        self.post("task/save", {"id": t.id, "st": "Filed", "ref": "X", "offline": "Owner, by phone, 18 Dec"})

    def test_monthly_tasks_are_made_once(self):
        self.as_(self.staff)
        s = self.state()["next"]
        before = Task.objects.count()
        made = self.post("task/month")["made"]
        self.assertEqual(Task.objects.count(), before + made)
        self.assertGreater(made, 0)
        self.assertNotEqual(self.state()["next"], s)

    def test_reminder_once(self):
        from core.management.commands.worker import remind
        today = timezone.localdate()
        Client.objects.filter(pk=self.saf.pk).update(email="owner@saf.test")
        Task.objects.filter(client=self.saf, service="TDS deposit").update(due=today + dt.timedelta(2))
        remind()
        self.assertIn("Reminder", self.last_mail("owner@saf.test").subject)
        self.assertEqual(remind(), 0)


class ClientTests(Base):
    X = {"n": "Indus Valley Organics Pvt Ltd", "e": "Private limited", "pan": "AABCI5517P", "gst": "27AABCI5517P1Z6",
         "id": "U01100MH2023PTC401122", "email": "a@indus.test", "ph": "9822011334", "addr": "Nashik", "m": "TS"}

    def test_checks_and_invites(self):
        self.as_(self.staff)
        self.assertIn("4th letter", self.fails("client/new", {**self.X, "e": "HUF"}))
        self.assertIn("GSTIN", self.fails("client/new", {**self.X, "gst": "27AABCI5517P1Z7"}))
        code = self.post("client/new", self.X)["code"]
        self.assertIn("already saved", self.fails("client/new", self.X))
        self.post("client/login", {"c": code, "name": "Owner", "email": "o@indus.test"})
        self.assertIn("#setpw-", self.last_mail("o@indus.test").body)
        self.assertIn("elsewhere", self.fails("client/login", {"c": "SAF", "name": "X", "email": "o@indus.test"}))


class BillingTests(Base):
    def setUp(self):
        self.as_(self.staff)
        self.x = {**INVOICE, "d": timezone.localdate().isoformat()}

    def bill(self, **k):
        return BillDoc.objects.get(no=self.post("bill/new", {**self.x, **k})["no"])

    def test_tax_and_numbering(self):
        a, b = self.bill(), self.bill(pos="29")
        self.assertEqual((a.cgst, a.sgst, a.igst, str(a.total), str(a.round_off)), (billing.money("90.05"), billing.money("90.05"), 0, "1381.00", "0.35"))
        self.assertEqual(str(b.igst), "180.10")
        self.assertEqual(int(b.no[-4:]), int(a.no[-4:]) + 1)
        self.assertRegex(a.no, r"^INV/\d\d-\d\d/\d{4}$")

    def test_browser_totals_are_ignored(self):
        self.assertEqual(self.bill(total=1, taxable=1, no="INV/00-00/9999").taxable, billing.money("1000.55"))

    def test_checks(self):
        future = (timezone.localdate() + dt.timedelta(1)).isoformat()
        for bad, word in (({"d": future}, "future"), ({"lines": []}, "at least"), ({"gstin": "27AAAAA0000A1Z5"}, "GSTIN"),
                          ({"lines": [{"d": "x", "sac": "9982", "amt": "-5"}]}, "Line 1"), ({"gov": "NaN"}, "number")):
            self.assertIn(word, self.fails("bill/new", {**self.x, **bad}))

    def test_real_invoices_wait_for_real_firm_details(self):
        self.assertIn("real details", self.fails("bill/new", {**self.x, "c": ""}))
        Firm.objects.update(ready=True)
        self.assertIn("sample data", self.fails("bill/new", {**self.x, "c": ""}))

    def test_credit_note_and_payment_limits(self):
        a = self.bill()
        cn = {"t": "CN", "ref": a.no, "d": self.x["d"], "reason": "Fee reduced", "amt": "500", "gov": ""}
        self.assertEqual(str(BillDoc.objects.get(no=self.post("bill/new", cn)["no"]).total), "590.00")
        self.assertIn("not more than", self.fails("bill/new", {**cn, "amt": "500.56"}))
        pay = {"no": a.no, "amt": "691", "tds": "100", "d": self.x["d"], "txn": "UTR1", "mode": "UPI", "mail": True}
        self.assertIn("cannot be more", self.fails("payment/new", {**pay, "tds": "101"}))
        self.post("payment/new", pay)
        self.assertEqual(billing.due(a), 0)
        self.assertIn("Payment received", self.last_mail("a@saf.test").subject)
        self.assertIn("cannot be more", self.fails("payment/new", {**pay, "txn": "UTR2"}))

    def test_invoice_email_carries_the_pdf(self):
        a = self.bill()
        self.assertIn("PDF", self.fails("bill/send", {"no": a.no, "pdf": base64.b64encode(b"<html>").decode()}))
        self.post("bill/send", {"no": a.no, "pdf": base64.b64encode(b"%PDF-1.4 x").decode()})
        outbox.send_waiting()
        self.assertEqual(mail.outbox[-1].attachments[0][0], a.no.replace("/", "-") + ".pdf")

    def test_bills_cannot_be_edited_in_settings(self):
        self.as_(self.partner)
        self.assertEqual(self.client.get("/manage/core/billdoc/").status_code, 404)


class ReconTests(Base):
    ST = "HDFC Bank statement\nDate,Narration,Chq./Ref.No.,Withdrawal Amt.,Deposit Amt.\n02/10/2026,NEFT CR KAVERI,N305,,\"1,18,000.00\"\n05/10/26,CHQ PAID,000412,45000,\n"
    BK = "Date,Particulars,Voucher No,Payment,Receipt\n01-10-2026,Kaveri Traders,N305,,118000\n03-10-2026,Rent,000412,45000,\n"

    def test_import_confirm_undo_voucher(self):
        self.as_(self.staff)
        x = {"c": "KVT", "month": "2026-10", "bank": "HDFC", "last4": "1234", "open": "100", "books": "100", "statement": self.ST, "book": self.BK}
        self.assertIn("outside", self.fails("recon/new", {**x, "month": "2026-09"}))
        self.assertIn("headings", self.fails("recon/new", {**x, "book": "a,b\n1,2"}))
        r = self.post("recon/new", x)
        rec = next(q for q in r["state"]["recons"] if q["id"] == r["id"])
        s, b = rec["st"], rec["bk"]
        self.assertEqual((s[0]["amt"], s[0]["dir"], b[1]["dir"]), (118000, "in", "out"))
        self.assertIn("no longer possible", self.fails("recon/confirm", {"id": r["id"], "pairs": [{"s": s[0]["id"], "b": b[1]["id"]}]}))
        self.post("recon/confirm", {"id": r["id"], "pairs": [{"s": s[0]["id"], "b": b[0]["id"], "how": "x", "sc": 100}]})
        self.post("recon/undo", {"s": s[0]["id"]})
        self.post("recon/voucher", {"s": s[0]["id"], "party": "Kaveri"})


class CertificateTests(Base):
    def test_two_people_and_udin(self):
        self.as_(self.partner)
        x = {"c": "RMH", "t": "Net worth certificate", "purpose": "Visa", "asOf": "2026-11-30", "rows": "FD = 2500000", "liab": "Loan = 100"}
        self.assertIn("cannot approve", self.fails("cert/approve", {"id": self.post("cert/new", x)["id"]}))
        self.as_(self.staff)
        cid = self.post("cert/new", x)["id"]
        self.assertIn("log in", self.fails("cert/approve", {"id": cid}))
        self.as_(self.partner)
        self.post("cert/approve", {"id": cid})
        self.assertIn("18 characters", self.fails("cert/issue", {"id": cid, "udin": "123"}))
        self.assertIn("membership", self.fails("cert/issue", {"id": cid, "udin": "26999999ABCDEFGHIJ"}))
        self.post("cert/issue", {"id": cid, "udin": "26104513ABCDEFGHIJ"})
        self.assertIn("no longer", self.fails("cert/issue", {"id": cid, "udin": "26104513ABCDEFGHIK"}))


class SettingsTests(Base):
    def test_prices_edited_in_settings_survive_an_update(self):
        Service.objects.filter(key="pvt-ltd").update(price=7777)
        call_command("load_catalogue", stdout=open("/dev/null", "w"))
        self.assertEqual(Service.objects.get(key="pvt-ltd").price, 7777)
        self.assertEqual(next(s for s in self.state()["services"] if s["id"] == "pvt-ltd")["price"], 7777)
        self.assertGreater(Plan.objects.count(), 0)

    def test_clear_sample_keeps_real_records(self):
        self.as_(self.staff)
        self.post("client/new", {**ClientTests.X, "m": "TS"})
        real = Client.objects.get(sample=False)
        real.partner = User.objects.get(code="AR")
        real.save()
        call_command("clear_sample", stdout=open("/dev/null", "w"))
        self.assertEqual(list(Client.objects.all()), [real])
        self.assertEqual((BillDoc.objects.count(), Certificate.objects.count(), User.objects.filter(sample=True).count()), (0, 0, 0))
        Firm.objects.update(ready=True)
        no = self.post("bill/new", {**INVOICE, "c": real.code, "d": timezone.localdate().isoformat()})["no"]
        self.assertTrue(no.endswith("/0001"))

    def test_changes_are_logged(self):
        self.as_(self.staff)
        self.post("client/new", ClientTests.X)
        self.assertTrue(AuditLog.objects.filter(action="Client added", who__contains="staff@firm.test").exists())
