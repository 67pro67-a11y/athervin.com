# athervin.com

Website for **Athervin**, a tax and compliance firm. It covers GST, income tax, ROC, trademark, accounting and CA certificates.

**Status: stage 1 of the live website is built.** Logins, queries, the client portal, documents, tasks, GST invoices, bank reconciliation, certificates and email work on a server. Not switched on yet: online payment (stage 2), SMS and WhatsApp (stage 3).

**To put it on your server, follow [docs/install-live.md](docs/install-live.md).**

There is one design file, `index.html`:
- **Opened on its own**, it is the preview: sample data, and nothing is sent.
- **On the server**, the same file is served with the real data and `server/core/live.js` added, so a design change shows in both.

## See the preview

Open `index.html` in a browser by double-clicking it. Use the **View as Admin / Client** switch at the top to see both sides.

The published preview is also at https://claude.ai/artifact/CimDbYrFEH23My2FMtUdSa

## What's in the preview

**Public site**
- Services menu with 12 groups and 66 services, search, and a service page for each.
- Trademark classes, all 45 of them, with search.
- Plans and prices: plans show when you point to or tap an option.
- Compliance calendar:
  - next 30 days of due dates;
  - income tax and advance tax dates;
  - PF/ESI moved to the next working day when the 15th is a Sunday or holiday;
  - extensions applied automatically.
- "Talk to an expert" and "Ask a question" flows, which pick the right expert by service.
- Pay online (preview only), through a sandbox gateway page, with an email, SMS and WhatsApp receipt preview.

**Client portal**
- Filings, document uploads and approvals.
- Orders and invoices, with **order and invoice PDF downloads**.

**Admin**
- Task board, clients, bank reconciliation, certificates and fees.
- GST tax invoices and credit notes, for GST-registered and unregistered clients.
- Payments received.
- **Excel export for Tally**, in the same layout as the firm's existing Tally upload sheet.
- Due date updates log.

## How changes are made

1. **Ask for the change.** Describe what you want, for example "make the plans section smaller".
2. **The change is made here**, in this repository, and the live site isn't touched.
3. **Check it** in the preview.
4. **Put it live** with one command on the server: `/opt/athervin/deploy/update.sh`. It backs up your data first.
5. **Undo at any time.** Every version is kept in this repository's history and can be restored.

Prices, services, staff, expert emails, holidays and firm details are changed in **Admin → Settings**, with no code change.

Prices on the server belong to you: an update never overwrites them. If prices are changed in `index.html` instead, run `node tools/export_seed.js`, then on the server `athervin load_catalogue --overwrite SERVICE-ID`.

## Tests

```
npm install && npm test                                    # the preview
cd server && pip install -r requirements.txt
DEBUG=1 python manage.py test --parallel 3 --exclude-tag browser   # rules, access, billing, due dates
DEBUG=1 python manage.py test core.tests.test_browser              # clicks through the live site as visitor, client and partner
```

The server tests need PostgreSQL with a user `athervin` (password `athervin`) that may create databases.

## Files

| Path | What |
|---|---|
| `index.html` | The design, and the whole preview |
| `server/` | The live website: Django with PostgreSQL |
| `server/core/live.js` | Connects the design's buttons to the server |
| `server/core/api.py` | Every action a button can do, and who may do it |
| `server/core/notices.py` | Reads due date extensions from official websites and applies them |
| `deploy/` | Install, update, backup and restore scripts for the server |
| `docs/install-live.md` | **Put the live website on your Hostinger VPS** |
| `docs/go-live-hostinger.md` | The full plan, with payment gateway, SMS (DLT) and WhatsApp |
| `docs/go-live-aws.md` | The same plan for AWS Mumbai, as an alternative |
| `tests/` | Browser tests for the preview (`smoke.js`) and the live site (`live.js`) |

**Never commit passwords or API keys to this repository.** They belong in the server's protected settings file. See step 8 of the go-live guide.
