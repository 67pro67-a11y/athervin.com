"""Statutory dates match the page's own rules, and extensions apply themselves safely."""
import datetime as dt
import json
import re
import subprocess
from unittest import mock

from django.conf import settings

from core import notices
from core.duedates import base_dues
from core.models import Email, Extension, Holiday, Notice, NoticeSource, Task

from .base import Base

D = dt.date


class DueDateTests(Base):
    def test_same_as_the_page_for_three_years(self):
        html = (settings.REPO_DIR / "index.html").read_text(encoding="utf-8")
        mon = re.search(r"const MON=.*?;", html).group()
        holi = re.search(r"const HOLI=.*?;", html).group()
        fn = re.search(r"function baseDues\(y,m\)\{.*?\n\}", html, re.S).group()
        js = (f"{mon}{holi}{fn};HOLI['2027-3-15']='Local';const o=[];for(let y=2026;y<2029;y++)for(let m=0;m<12;m++)"
              "o.push(baseDues(y,m).map(x=>x.d+' '+x.t).sort());console.log(JSON.stringify(o))")
        page = json.loads(subprocess.check_output(["node", "-e", js]))
        ours = [sorted(f"{x['d']} {x['t']}" for x in base_dues(y, m, {D(2027, 3, 15)})) for y in range(2026, 2029) for m in range(12)]
        self.assertEqual(ours, page)

    def test_pf_moves_off_sunday_and_holiday(self):
        pf = lambda y, m: next(x["d"] for x in base_dues(y, m) if x["t"].startswith("PF"))
        self.assertEqual(pf(2026, 10), 16)  # 15 Nov 2026 is a Sunday
        Holiday.objects.create(date=D(2026, 11, 16), name="Test")
        self.assertEqual(pf(2026, 10), 17)
        self.assertEqual(pf(2026, 7), 17)  # Saturday 15 Aug is Independence Day, then Sunday


TODAY = D(2026, 12, 10)


class NoticeTests(Base):
    def read(self, text, today=TODAY):
        r = notices.parse(text, today)
        return r["filing"], r["old"], r["new"], r["states"]

    def test_reads_clear_notices(self):
        for text, want in [
            ("CBDT extends due date for filing of ITRs from 31st July 2026 to 15th September 2026",
             ("Income tax return (non-audit)", D(2026, 7, 31), D(2026, 9, 15), "")),
            ("Due date for filing of FORM GSTR-3B for the month of November, 2026 extended till the 27th December 2026",
             ("GSTR-3B for Nov", D(2026, 12, 20), D(2026, 12, 27), "")),
            ("Extension of due date of GSTR-1 for the period November 2026 to 13.12.2026",
             ("GSTR-1 for Nov", D(2026, 12, 11), D(2026, 12, 13), "")),
            ("Time limit for GSTR-3B for the month of November 2026 is extended up to 24.12.2026 for registered persons in Tamil Nadu",
             ("GSTR-3B for Nov", D(2026, 12, 20), D(2026, 12, 24), "33")),
            ("Extension of due date for filing of tax audit report under section 44AB from 30.09.2026 to 31.10.2026",
             ("Tax audit report", D(2026, 9, 30), D(2026, 10, 31), "")),
            ("MCA extends time for filing e-form MGT-7 without additional fee from 29th November, 2026 to 31st December, 2026",
             ("MGT-7 / MGT-7A annual return", D(2026, 11, 29), D(2026, 12, 31), "")),
        ]:
            self.assertEqual(self.read(text, D(2026, 6, 1)), want, text)

    def test_unclear_notices_change_nothing(self):
        for text in [
            "Extension of due date of GSTR-3B",
            "No proposal to extend due date of ITR beyond 31st July 2026 to 31 August 2026",
            "Due date for GSTR-3B for the month of November 2026 extended to 30.12.2026 for taxpayers in flood affected districts of Assam",
            "Due date of GSTR-1 and GSTR-3B for November 2026 extended to 27.12.2026",
            "GSTR-3B for the month of November 2026 extended to 15.12.2026",  # earlier than the statutory date
            "GSTR-3B for the month of November 2026 extended to 27.12.2026 except in Tamil Nadu",
            "Extension of tenure of Chairman up to 31.12.2026",
        ]:
            with self.assertRaises(notices.Unclear, msg=text):
                self.read(text)

    RSS = """<rss><channel><item><title>Due date of GSTR-3B for the month of November 2026 extended to 27 December 2026</title>
      <link>https://www.pib.gov.in/x?id=1&amp;l=1</link></item><item><title>GSTN launches a new help desk for all taxpayers</title><link>https://a.gov.in/2</link></item></channel></rss>"""

    def run_source(self, body):
        src = NoticeSource.objects.first()
        with mock.patch.object(notices, "fetch", return_value=(body.encode(), "text/html")), \
                mock.patch.object(notices.timezone, "localdate", return_value=TODAY):
            return notices.check(src), src

    def test_applied_by_itself_with_undo(self):
        self.saf.email = "owner@saf.test"
        self.saf.save()
        moved, src = self.run_source(self.RSS)
        self.assertEqual((moved, src.last_error), (1, ""))
        t = Task.objects.get(client=self.saf, service="GSTR-3B")
        self.assertEqual(t.due, D(2026, 12, 27))
        self.assertIn("New due date", self.last_mail("owner@saf.test").subject)
        self.client.logout()
        self.assertEqual(self.state()["ext"][0]["nd"], "2026-12-27")
        self.assertEqual(self.run_source(self.RSS)[0], 0)  # read again next hour: nothing twice
        self.as_(self.staff)
        self.post("extension/undo", {"id": Extension.objects.get().id})
        t.refresh_from_db()
        self.assertEqual(t.due, D(2026, 12, 20))
        self.run_source(self.RSS)
        t.refresh_from_db()
        self.assertEqual(t.due, D(2026, 12, 20))  # an undone extension stays undone

    def test_state_extension_only_for_that_state(self):
        html = '<table><tr><td>12</td><td>GSTR-3B for the month of November 2026 is extended to 24.12.2026 for persons registered in Karnataka</td><td><a href="/a.pdf">PDF</a></td></tr></table>'
        self.assertEqual(self.run_source(html)[0], 1)
        self.assertEqual(Task.objects.get(client=self.kvt, service="GSTR-3B").due, D(2026, 12, 24))
        self.assertEqual(Task.objects.get(client=self.saf, service="GSTR-3B").due, D(2026, 12, 20))
        self.client.logout()
        self.assertEqual(self.state()["ext"], [])

    def test_unclear_notice_is_emailed(self):
        self.run_source('<ul><li><a href="https://x.gov.in/a">Extension of due date of GSTR-1 and GSTR-3B to 27.12.2026</a></li></ul>')
        self.assertEqual(Extension.objects.count(), 0)
        self.assertEqual(Notice.objects.count(), 1)
        self.assertTrue(Email.objects.filter(subject__contains="not applied").exists())

    def test_blocked_site_is_reported(self):
        src = NoticeSource.objects.first()
        with mock.patch.object(notices, "fetch", side_effect=OSError("403 Forbidden")):
            notices.check(src)
        self.assertIn("403", src.last_error)
        self.assertIsNone(src.last_ok)

    def test_only_official_sites(self):
        for u in ("http://www.gst.gov.in/", "https://gst.gov.in.evil.com/", "https://example.com/", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                notices.fetch(u)
