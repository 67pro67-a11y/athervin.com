"""Loads the sample clients, tasks and invoices for testing. Remove them with clear_sample.
Sample staff cannot log in. Give an email with --client-email to try the client portal yourself."""
import datetime as dt
import json
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core import duedates as dd
from core.api import invite
from core.management.commands.load_catalogue import SEED
from core.models import (BankRecon, BillDoc, BillLine, BookEntry, Certificate, Client, Document, Engagement, Order, Payment, Service,
                         StatementLine, Task, User)

day = dt.date.fromisoformat


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--client-email", default="", help="Your own email, to log in as the sample client")

    @transaction.atomic
    def handle(self, *args, client_email, **kw):
        if Client.objects.exists():
            raise CommandError("There are already clients. Sample data is only for an empty system.")
        d = json.loads((SEED / "sample.json").read_text(encoding="utf-8"))
        taken = set(User.objects.exclude(code=None).values_list("code", flat=True))
        staff = {}
        for code, name in d["STAFF"].items():
            staff[code] = User.objects.create_user(f"{name.lower().replace(' ', '.')}@athervin.example", name=name, title=d["ROLE"][code],
                                                   role="partner" if code == "AR" else "staff", code=code if code not in taken else f"{code}S",
                                                   membership="104512" if code == "AR" else "", is_active=False, sample=True)
        cl = {}
        for c in d["CL"]:
            cl[c["c"]] = Client.objects.create(code=c["c"], name=c["n"], entity=c["e"], pan=c["pan"], gstin=c["gst"], reg_id=c["id"],
                                               address=c["addr"], state=c["pos"], email=c["email"], phone=c["ph"], partner=staff[c["p"]],
                                               manager=staff[c["m"]], sample=True)
        if client_email:
            u = User.objects.create_user(client_email, name="Sample client", role="client", client=cl["SAF"], sample=True)
            invite(u)
            self.stdout.write(f"A link to set the password was emailed to {client_email}")
        figures = next(p for p in d["PT"] if p.get("act") == "approve")["sum"]
        refs = {(p["n"], p["per"]): p.get("ref", "") for p in d["PT"]}
        for t in d["TASKS"]:
            due = day(t["due"])
            title = next((x["t"] for x in dd.base_dues(due.year, due.month - 1)
                          if x["d"] == due.day and (x["t"].startswith(t["s"]) or t["s"] == "TDS deposit" and x["t"].startswith("TDS/TCS"))), "")
            Task.objects.create(client=cl[t["c"]], service=t["s"], period=t["per"], due=due, rule_title=title, rule_due=due if title else None,
                                status=t["st"], assignee=staff[t["a"]], reviewer=staff[t["r"]],
                                summary=figures if t["st"] == "Client approval" else [],
                                reference=refs.get((t["s"], t["per"]), "") if t["st"] == "Filed" else "")
        for c, services, who in d["ENG"]:
            for s in services:
                Engagement.objects.create(client=cl[c], service=s, assignee=staff[who])
        for doc in d["DOCS"]:
            Document.objects.create(client=cl["SAF"], name=doc["n"], status="Requested")
        orders = {}
        for o in d["ORDERS"]:
            orders[o["no"]] = Order.objects.create(no=o["no"], date=day(o["d"]), client=cl[o["c"]], service=Service.objects.get(key=o["s"]),
                                                   plan=o["plan"], fee=o["fee"], per=o["per"], billing=o["bill"], term=o["term"],
                                                   scope="\n".join(o["scope"]), status=o["st"])
        bills, order_of = {}, {n: o for o in d["ORDERS"] for n in o["inv"]}
        num = lambda v: Decimal(str(v))
        for b in d["GDOC"]:
            bills[b["no"]] = bill = BillDoc.objects.create(
                kind=b["t"], no=b["no"], date=day(b["d"]), client=cl[b["c"]], against=bills.get(b.get("ref")), reason=b.get("reason", ""),
                order=orders[order_of[b["no"]]["no"]] if b["no"] in order_of else None, name=b["name"], gstin=b["gstin"], address=b["addr"],
                pos=b["pos"], email=b["email"], phone=b["ph"], taxable=num(b["taxable"]), cgst=num(b["cgst"]), sgst=num(b["sgst"]),
                igst=num(b["igst"]), govt_fee=num(b["gov"]), govt_label=b.get("govd") or "", round_off=num(b["round"]), total=num(b["total"]))
            for l in b["lines"]:
                BillLine.objects.create(bill=bill, description=l["d"], sac=l["sac"], amount=num(l["amt"]))
        for p in d["PAY"]:
            Payment.objects.create(invoice=bills[p["inv"]], ref=p["txn"], date=day(p["d"]), amount=num(p["amt"]), tds=num(p["tds"]), mode=p["mode"])
        r = BankRecon.objects.create(client=cl["SAF"], bank="HDFC Bank", last4="0012", month=dt.date(2026, 11, 1), open_books=500000, open_bank=500000)
        for b in d["BK"]:
            BookEntry.objects.create(recon=r, date=day(b["d"]), party=b["party"], ref=b["ref"], direction=b["dir"], amount=num(b["amt"]))
        for s in d["ST"]:
            StatementLine.objects.create(recon=r, date=day(s["d"]), narration=s["nar"], direction=s["dir"], amount=num(s["amt"]))
        for c in d["CERTS"]:
            Certificate.objects.create(client=cl[c["c"]], kind=c["t"], purpose=c["purpose"], as_of=day(c["asOf"]), rows=c.get("rows") or c["years"],
                                       liabilities=c.get("liab", []), prepared_by=staff[c["prep"]], status=c["st"],
                                       approved_by=staff["AR"] if c["st"] != "In review" else None)
        self.stdout.write(f"Sample data loaded: {len(cl)} clients, {len(bills)} invoices and credit notes")
