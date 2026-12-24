"""GST invoices, credit notes and payments. Amounts are worked out here, never taken from the browser."""
import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db.models import Sum
from django.utils import timezone

from . import ids
from .models import BillDoc, BillLine, Client, Firm, Order, Payment, Query

P = Decimal("0.01")


class Bad(Exception):
    """A problem the person can fix. Shown as the message."""


def money(v, label="Amount"):
    try:
        d = Decimal(str(v if v not in (None, "") else 0).replace(",", "").strip())
        if not d.is_finite() or abs(d) >= Decimal("1e10"):
            raise InvalidOperation
    except InvalidOperation:
        raise Bad(f"{label} must be a number.")
    return d.quantize(P, ROUND_HALF_UP)


def day(v, label="Date"):
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError:
        raise Bad(f"{label} is not a valid date.")


def fy(d):
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y % 100:02d}-{(y + 1) % 100:02d}"


def next_no(model, field, prefix, date):
    """Next number in this financial year's series. Locks the firm row so two people never get the same number."""
    Firm.objects.select_for_update().get(pk=1)
    pre = f"{prefix}/{fy(date)}/"
    used = model.objects.filter(**{f"{field}__startswith": pre}).values_list(field, flat=True)
    return pre + f"{max([int(n[len(pre):]) for n in used], default=0) + 1:04d}"


def tax(lines, govt, pos):
    firm = Firm.get()
    taxable = sum(lines, Decimal(0))
    if pos == firm.state:
        cgst = sgst = (taxable * Decimal("0.09")).quantize(P, ROUND_HALF_UP)
        igst = Decimal(0)
    else:
        cgst = sgst = Decimal(0)
        igst = (taxable * Decimal("0.18")).quantize(P, ROUND_HALF_UP)
    exact = taxable + cgst + sgst + igst + govt
    total = exact.quantize(Decimal(1), ROUND_HALF_UP)
    return {"taxable": taxable, "cgst": cgst, "sgst": sgst, "igst": igst, "govt_fee": govt,
            "round_off": total - exact, "total": total.quantize(P)}


def make_bill(user, kind, date, party, lines, govt, govt_label, **extra):
    bill = BillDoc.objects.create(kind=kind, no=next_no(BillDoc, "no", kind, date), date=date, created_by=user,
                                  govt_label=govt_label, **party, **extra, **tax([a for _, _, a in lines], govt, party["pos"]))
    BillLine.objects.bulk_create([BillLine(bill=bill, description=d, sac=s, amount=a) for d, s, a in lines])
    return bill


def new_invoice(user, x):
    today = timezone.localdate()
    client = Client.objects.filter(code=x.get("c")).first() if x.get("c") else None
    sample = bool(client and client.sample)
    if not sample and not Firm.get().ready:
        raise Bad("Enter the firm's real details in Settings first. Until then, invoices can only be made for sample clients.")
    if not sample and Client.objects.filter(sample=True).exists():
        raise Bad("Remove the sample data before issuing real invoices, so that your numbering starts at 0001.")
    gstin = str(x.get("gstin") or "").upper().strip()
    if gstin and not ids.gstin_ok(gstin):
        raise Bad("Enter a valid 15-character GSTIN, or choose \"Not registered\".")
    pos = gstin[:2] or str(x.get("pos") or "")
    if pos not in ids.STATES:
        raise Bad("Choose the place of supply.")
    name, addr = str(x.get("name") or "").strip(), str(x.get("addr") or "").strip()
    if not name or not addr:
        raise Bad("Enter the customer name and billing address.")
    date = day(x.get("d"), "Invoice date")
    if date > today:
        raise Bad("The invoice date cannot be in the future.")
    lines = []
    for i, l in enumerate(x.get("lines") or [], 1):
        d, sac, amt = str(l.get("d") or "").strip(), str(l.get("sac") or ""), money(l.get("amt"), f"Line {i} amount")
        if not d or amt <= 0 or not re.fullmatch(r"\d{4,8}", sac):
            raise Bad(f"Line {i}: check the description, SAC and amount.")
        lines.append((d[:250], sac, amt))
    if not lines:
        raise Bad("Add at least one service.")
    govt = money(x.get("gov"), "Government fee")
    if govt < 0:
        raise Bad("Government fee cannot be negative.")
    order = None
    if x.get("order"):
        order = Order.objects.filter(no=x["order"], client=client).first()
        if not order:
            raise Bad("That order does not belong to this client.")
    party = {"client": client, "name": name[:200], "gstin": gstin, "address": addr[:300], "pos": pos,
             "email": str(x.get("email") or "").strip()[:254], "phone": client.phone if client else ""}
    return make_bill(user, "INV", date, party, lines, govt, str(x.get("govd") or "")[:150], order=order)


def creditable(inv):
    s = inv.credit_notes.aggregate(t=Sum("taxable"), g=Sum("govt_fee"))
    return inv.taxable - (s["t"] or 0), inv.govt_fee - (s["g"] or 0)


def due(inv):
    paid = inv.payments.aggregate(a=Sum("amount"), t=Sum("tds"))
    credit = inv.credit_notes.aggregate(t=Sum("total"))["t"] or 0
    return max(Decimal(0), inv.total - credit - (paid["a"] or 0) - (paid["t"] or 0))


def locked_invoice(no):
    inv = BillDoc.objects.select_for_update().filter(no=no, kind="INV").first()
    if not inv:
        raise Bad("Choose an invoice.")
    return inv


def new_credit_note(user, x):
    inv = locked_invoice(x.get("ref"))
    date, amt, govt = day(x.get("d")), money(x.get("amt"), "Taxable value"), money(x.get("gov"), "Government fee")
    left, govt_left = creditable(inv)
    if amt <= 0 or amt > left:
        raise Bad(f"Taxable value must be above zero and not more than ₹{left}.")
    if govt < 0 or govt > govt_left:
        raise Bad(f"Government fee refund cannot be more than ₹{govt_left}.")
    if date < inv.date or date > timezone.localdate():
        raise Bad("The date must be between the invoice date and today.")
    reason, note = str(x.get("reason") or "").strip(), str(x.get("note") or "").strip()
    if not reason or (reason == "Other" and not note):
        raise Bad("Describe the reason.")
    first = inv.lines.first()
    party = {k: getattr(inv, k) for k in ("client", "name", "gstin", "address", "pos", "email", "phone")}
    return make_bill(user, "CN", date, party, [(f"{first.description}: {reason.lower()}"[:250], first.sac, amt)],
                     govt, inv.govt_label, against=inv, reason=(f"{reason}: {note}" if note else reason)[:250])


def record_payment(user, x):
    inv = locked_invoice(x.get("no"))
    amt, tds, date = money(x.get("amt")), money(x.get("tds"), "TDS"), day(x.get("d"))
    left = due(inv)
    if amt < 0 or tds < 0 or amt + tds <= 0:
        raise Bad("Enter the amount received.")
    if amt + tds > left:
        raise Bad(f"Amount and TDS together cannot be more than the ₹{left} due.")
    if date < inv.date or date > timezone.localdate():
        raise Bad("The payment date must be between the invoice date and today.")
    ref = str(x.get("txn") or "").strip()[:40]
    if not ref:
        raise Bad("Enter the UTR, cheque or receipt number.")
    if Payment.objects.filter(ref=ref).exists():
        raise Bad("A payment with this reference number is already recorded.")
    return Payment.objects.create(invoice=inv, ref=ref, date=date, amount=amt, tds=tds,
                                  mode=str(x.get("mode") or "Bank transfer")[:60], created_by=user)


def query_ref():
    return next_no(Query, "ref", "Q", timezone.localdate())
