"""Loads services, plans, expert teams, notice sources and starting firm details.
Safe to run again: it only adds what is missing, so prices edited in Settings are kept."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Expert, Firm, NoticeSource, Plan, Service, ServiceGroup

SEED = Path(__file__).resolve().parents[2] / "seed"
SOURCES = [
    ("CBDT (Income Tax Department)", "https://incometaxindia.gov.in/Pages/communications/circulars.aspx", "ITR, tax audit, TDS/TCS returns, advance tax, Form 16"),
    ("Income tax e-filing portal", "https://www.incometax.gov.in/iec/foportal/latest-news", "Income tax returns and forms"),
    ("GST portal", "https://www.gst.gov.in/newsandupdates", "GSTR-1, IFF, GSTR-3B, CMP-08, GSTR-4, GSTR-9/9C"),
    ("CBIC", "https://cbic-gst.gov.in/central-tax-notifications.html", "GST notifications"),
    ("Ministry of Corporate Affairs", "https://www.mca.gov.in/content/mca/global/en/acts-rules/ebooks/circulars.html", "AOC-4, MGT-7, ADT-1, DIR-3 KYC, LLP forms, AGM"),
    ("EPFO", "https://www.epfindia.gov.in/site_en/Updates.php", "Provident fund payments and returns"),
    ("ESIC", "https://www.esic.gov.in/circulars", "ESI contributions"),
    ("Press Information Bureau", "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3", "Government press releases on all of the above"),
]


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--overwrite", nargs="+", metavar="SERVICE", default=[],
                            help="Replace these services (page ids, for example gst-returns) with the version in the repository")

    @transaction.atomic
    def handle(self, *args, overwrite, **kw):
        d = json.loads((SEED / "catalogue.json").read_text(encoding="utf-8"))
        f = d["FIRM"]
        Firm.objects.get_or_create(pk=1, defaults=dict(
            name=f["n"], address=f["addr"], city="Pune", state=f["st"], pan=f["pan"], gstin=f["gst"], email=f["email"],
            hello_email="hello@athervin.example", phone=f["ph"], bank=f["bank"]))
        ex = {}
        for i, e in enumerate(d["EXPERTS"]):
            ex[e["id"]], _ = Expert.objects.get_or_create(key=e["id"], defaults=dict(
                name=e["n"], initials=e["i"], hue=e["h"], description=e["d"], order=i))
        groups = {}
        for i, c in enumerate(d["CATS"]):
            groups[c["id"]], _ = ServiceGroup.objects.get_or_create(key=c["id"], defaults=dict(
                name=c["name"], blurb=c["blurb"], description=c["desc"], expert=ex[d["CAT_EX"][c["id"]]], order=i))
        added = 0
        for i, s in enumerate(d["SV"]):
            if s["id"] not in overwrite and Service.objects.filter(key=s["id"]).exists():
                continue
            special = d["SVC_EX"].get(s["id"])
            svc, new = Service.objects.update_or_create(key=s["id"], defaults=dict(
                group=groups[s["cat"]], name=s["name"], blurb=s["blurb"], description=s["desc"], price=s["price"], per=s["per"],
                govt_fee=bool(s.get("gov")), documents="\n".join(s.get("docs", [])), steps=s.get("steps", []),
                expert=ex[special] if special else None, order=i))
            svc.plans.all().delete()
            for j, p in enumerate(s.get("plans", [])):
                Plan.objects.create(service=svc, name=p["n"], price=p["p"], per=p["b"], featured=bool(p.get("f")), items="\n".join(p["i"]), order=j)
            added += 1
        for name, url, covers in SOURCES:
            NoticeSource.objects.get_or_create(name=name, defaults={"url": url, "covers": covers})
        self.stdout.write(f"{added} services added or replaced; {Service.objects.count()} in total")
