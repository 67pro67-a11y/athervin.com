# athervin.com

Website for **Athervin**, a tax and compliance firm. It covers GST, income tax, ROC, trademark, accounting and CA certificates.

**Status: preview.** `index.html` is the complete front-end preview as one file. It runs in any browser with no server. All data in it is sample data:
- the firm name, GSTIN, bank account, clients, staff and prices are placeholders;
- sign-in is simulated;
- no query, payment or message is actually sent.

The next stage is the real backend (Django + PostgreSQL on a Hostinger VPS in India). See [docs/go-live-hostinger.md](docs/go-live-hostinger.md).

## View it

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
- Pay online, through a sandbox gateway page, with an email, SMS and WhatsApp receipt preview.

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
3. **Check it on the test site** (`staging.athervin.in` once the server is set up), or open the updated `index.html`.
4. **Approve it.** It's then copied to the live site, after a snapshot backup of the server.
5. **Undo at any time.** Every version is kept in this repository's history and can be restored.

Everyday content (prices, services, due dates, firm details) will be edited from the Admin panel of the live site, with no code change needed.

## Tests

`tests/smoke.js` checks, on laptop and phone sizes:
- every main page opens with no script errors and no sideways scrolling;
- the expert form opens;
- plans appear;
- order and invoice PDFs download.

```
npm install
npx playwright install chromium
npm test
```

## Files

| Path | What |
|---|---|
| `index.html` | The whole website preview |
| `tests/smoke.js` | Automated checks of pages and main buttons |
| `docs/deploy-vps.md` | **Upload the website to your VPS**: domain, nginx, https, and one-command updates with undo |
| `deploy/` | Ready-made web server configs for **athervin.com** (`nginx-athervin.conf`) and the test address **staging.athervin.com** (`nginx-athervin-staging.conf`), and the update script (`update.sh`) used by that guide |
| `docs/go-live-hostinger.md` | Full steps to go live on Hostinger (hPanel): VPS in India, email, payment gateway, SMS (DLT), WhatsApp, testing |
| `docs/go-live-aws.md` | The same steps for AWS Mumbai, as an alternative |

**Never commit passwords or API keys to this repository.** They belong in the server's protected settings file. See step 8 of the go-live guide.
