"""Clicks through the live website in a real browser (tests/live.js). Skipped where Node or Playwright is missing."""
import os
import shutil
import subprocess
import tempfile
import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command
from django.test import override_settings, tag

from core.models import Client, Email, User

from .base import PASSWORD

READY = shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, cwd=settings.REPO_DIR).returncode == 0


@tag("browser")
@unittest.skipUnless(READY, "Node with Playwright is not installed")
class BrowserTest(StaticLiveServerTestCase):
    def test_live_site(self):
        quiet = open(os.devnull, "w")
        call_command("load_catalogue", stdout=quiet)
        call_command("load_sample", stdout=quiet)
        User.objects.create_user("partner@firm.test", PASSWORD, name="Test Partner", role="partner", code="TP", membership="104513")
        User.objects.create_user("client@saf.test", PASSWORD, name="Sharda Owner", role="client", client=Client.objects.get(code="SAF"))
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media, SITE_URL=self.live_server_url):
            p = subprocess.Popen(["node", str(settings.REPO_DIR / "tests" / "live.js"), self.live_server_url], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, text=True, cwd=settings.REPO_DIR)
            for line in p.stdout:
                if line.startswith("MAIL "):  # the script asks for the newest email to an address
                    m = Email.objects.filter(to__contains=line.split()[1]).order_by("-id").first()
                    p.stdin.write((f"{m.subject} {m.body}" if m else "").replace("\n", " ") + "\n")
                    p.stdin.flush()
                else:
                    print(line, end="")
            self.assertEqual(p.wait(), 0)
