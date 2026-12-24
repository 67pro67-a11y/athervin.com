# Athervin website: full steps to go live on Hostinger (hPanel)

> **Stage 1 is built.** To install it, follow [install-live.md](install-live.md). This page is the full plan, including payment, SMS and WhatsApp.

What this guide covers: turning the preview into a working website on **Hostinger**, managed from **hPanel**, where every button works:
- Login sends real one-time codes.
- "Ask a question" and "Talk to an expert" reach the right expert.
- Payments go through a real gateway.
- Clients get email, SMS and WhatsApp messages.

**Who does what**

| Who | Their part |
|---|---|
| **You** (the firm) | Open the accounts in the firm's name and complete their approvals. These steps need your documents and signatures. |
| **Developer** (Claude, or your developer) | Builds the backend, sets up the server, connects each account and tests it. |

**Never paste passwords or API keys into chat or email.** Step 8 explains where they go.

---

## Which Hostinger plan you need

Open **hPanel → Hosting** (or **Websites**) and check your plan's name.

| Your plan | Can it run this website? |
|---|---|
| **Single / Premium / Business Web Hosting** or **Cloud Startup / Professional / Enterprise** | These are shared hosting plans, built for WordPress and PHP sites. They can't run the Django backend (logins, expert queries, payments, invoices, Tally export). Keep the plan for email and the domain, and **add a VPS** for the website. |
| **KVM VPS** (KVM 1, 2, 4, 8) | Yes. This is the right plan. |

**Recommended:** **KVM 2 VPS** (2 CPU cores, 8 GB RAM), with **India** as the server location so the data stays in India. KVM 1 is enough to start, and you can upgrade later in hPanel without reinstalling.

The alternative is to rebuild the backend in PHP (Laravel) to fit shared hosting, but that's more work and less suited to this site. The VPS is the better choice.

---

## Overview and timing

| Step | What | Who | Usual time |
|---|---|---|---|
| 0 | Collect documents | You | 1 day |
| 1 | Domain in hPanel | You | Same day |
| 2 | VPS in India, set up in hPanel | You, then developer | 1 day |
| 3 | Email: firm mailboxes and sending email from the site | You, then developer | 1 day |
| 4 | Payment gateway | You, then developer | A few days to 2 weeks |
| 5 | SMS with DLT registration | You, then developer | A few days to 2 weeks |
| 6 | WhatsApp Business | You, then developer | A few days to 2 weeks |
| 7 | Expert teams and routing | You | 1 day |
| 8 | Build, connect, store keys | Developer | Runs alongside steps 3–6 |
| 9 | Testing every button | Developer, then you | 2–3 days |
| 10 | Go live | Both | 1 day |
| 11 | Ongoing checks | You (monthly) | — |

**Start steps 4, 5 and 6 on the same day.** All three wait on outside approvals, so running them together saves weeks.

---

## Step 0: Collect these documents (scanned PDFs)

- [ ] Firm PAN card
- [ ] GST registration certificate
- [ ] Partnership deed, or LLP or company incorporation certificate
- [ ] PAN and Aadhaar of each partner or director
- [ ] Cancelled cheque or bank statement for the firm's current account
- [ ] Proof of office address (electricity bill, rent agreement or similar)
- [ ] Firm letterhead, used for the authorisation letters in steps 5 and 6
- [ ] One person named as the **authorised signatory** for all these accounts
- [ ] A **dedicated mobile number** for WhatsApp Business that is not used on the WhatsApp app (step 6)
- [ ] A shared firm email, for example accounts@ or admin@, to own every account. Avoid a personal email, so access isn't lost if someone leaves.

---

## Step 1: Domain in hPanel

**If you bought the domain from Hostinger:**
1. Open **hPanel → Domains** and click your domain, for example athervin.in.
2. Turn on **Auto-renewal**.
3. Turn on **Domain lock** (transfer lock) and **privacy protection**, if offered for your domain extension.
4. Check that the domain is on **Hostinger's name servers** (Domains → your domain → **DNS / Nameservers**). That way every DNS record in this guide is added in hPanel.

**If the domain is with another registrar (GoDaddy, BigRock…):** either transfer it to Hostinger (**hPanel → Domains → Transfer**), or change its name servers at the other registrar to the two Hostinger name servers shown in **hPanel → Domains → DNS / Nameservers**. It can take up to a day to take effect.

**Secure your hPanel login:**
5. In **hPanel → Profile (top right) → Security**, turn on **two-factor authentication**.
6. To give the developer access without sharing your password, use **hPanel → Profile → Account sharing**. Add the developer's email and give access to the VPS and the domain only. You can remove it any time.

---

## Step 2: VPS in India, set up in hPanel

**You: buy and create the VPS**
1. Buy a **KVM 2** (or KVM 1) **VPS** from Hostinger, using the firm's details.
2. In the setup screens:
   - **Server location:** **India**.
   - **Operating system:** plain OS → **Ubuntu 24.04 LTS** (no control panel needed).
   - **Root password:** a long, unique password. Keep it in a password manager and don't share it by chat.
   - **SSH key:** if the developer sends you their *public* SSH key (it starts with `ssh-ed25519` or `ssh-rsa` and is safe to share), paste it here.
3. Once it's ready, open **hPanel → VPS → Manage**. Note the **IPv4 address** shown at the top and send it to the developer. The IP address isn't secret.

**Developer: set up the server**

| What | Where |
|---|---|
| Firewall: allow only web (80, 443) and SSH (22) | **hPanel → VPS → Manage → Security → Firewall** (create a rule set and activate it), and `ufw` on the server |
| Malware scanner | **hPanel → VPS → Security → Malware scanner** (turn on) |
| Website software | Python, Django, gunicorn, nginx, PostgreSQL database, Redis for background jobs, on the VPS |
| Client documents | Stored in a private folder on the VPS, never publicly reachable, and included in backups |
| Secure https padlock | Free Let's Encrypt certificate (certbot), renewing itself automatically |
| Backups | **hPanel → VPS → Manage → Backups & Monitoring**: weekly automatic backups are included. Also a **daily database backup** copied off the server (step 10) |
| Snapshots | **hPanel → VPS → Snapshots**: take one before every big update, to roll back in one click |
| Server health | **hPanel → VPS → Backups & Monitoring → Server usage**: CPU, memory, disk |

**You or the developer: point the domain to the VPS**

4. In **hPanel → Domains → your domain → DNS / Nameservers → DNS records**:
   - Edit (or add) the **A** record: Name `@`, points to **the VPS IP**, TTL 3600.
   - Add (or edit) the **A** record: Name `www`, points to **the VPS IP**. Or use a **CNAME** `www` → `athervin.in`.
   - Add an **A** record: Name `staging`, points to **the VPS IP**. This is the test copy of the site.
   - Delete any old **A** record for `@` or `www` that points to the shared hosting, otherwise visitors may land on the old site.
5. Set up two copies of the site on the VPS:
   - **staging** (staging.athervin.in), for testing;
   - **production** (athervin.in), the real site.

**Note:** if you also host a WordPress site on the shared plan, keep it on a subdomain (for example blog.athervin.in) by pointing that subdomain's A record to the shared hosting IP. **hPanel → Websites → Dashboard** shows that IP.

---

## Step 3: Email in hPanel

There are two kinds of email.

### 3a. Firm mailboxes (you)

These are mailboxes for people, such as hello@athervin.in, accounts@ and each expert's address.

1. Open **hPanel → Emails**, choose your domain and **Set up** Hostinger Email (included with most hosting plans, or buy Business Email).
2. Create the mailboxes:
   - **hello@** for website enquiries;
   - **accounts@** for invoices and payments;
   - **noreply@** for automatic messages from the site;
   - one per expert or team (from step 7).
3. hPanel adds the email DNS records itself (**MX**, **SPF** TXT and **DKIM**) when the domain uses Hostinger name servers. To check, open **hPanel → Emails → your domain → DNS settings / Connect domain**. Every record should show as connected.
4. Add a **DMARC** record in **DNS records**:
   - type **TXT**;
   - name `_dmarc`;
   - value `v=DMARC1; p=none; rua=mailto:hello@athervin.in`.

   After a month without problems, change `p=none` to `p=quarantine`.
5. Staff can read mail at **mail.hostinger.com**, or in Outlook or a phone mail app using the settings in **hPanel → Emails → Configuration settings**.

### 3b. Email sent by the website (developer)

This covers query alerts to experts, confirmations to clients, invoices, receipts and login codes.

- **To start (low volume):** the site sends through the **noreply@athervin.in** Hostinger mailbox over SMTP:
  - server `smtp.hostinger.com`;
  - port `465` (SSL);
  - user `noreply@athervin.in`.

  The mailbox password is stored as in step 8. Hostinger mailboxes have a **daily sending limit**, which is fine for a small firm.
- **When volume grows, or if mail lands in spam:** move website email to a transactional email service, for example **Zoho ZeptoMail**, Brevo or Amazon SES. You add their DNS records (a TXT for SPF/verification and a CNAME or TXT for DKIM) in **hPanel → DNS records**, and the developer switches the SMTP details. Nothing else changes.
- **Test:** send a test email to Gmail and Outlook and check it lands in the inbox, not spam.

---

## Step 4: Payment gateway

Choose one: **Razorpay**, **Cashfree** or **PayU**. All support UPI, cards and net banking. The steps are much the same.

**Before you apply, the website must show these pages.** Gateways check for them:
- [ ] Terms and conditions
- [ ] Privacy policy, written to cover India's DPDP Act 2023
- [ ] Refund and cancellation policy
- [ ] Contact page with address, phone and email
- [ ] Prices for services, already on the site

The developer adds these pages. You approve the wording, or have it checked.

**You:**
1. Sign up with the firm's shared email and the authorised signatory's mobile.
2. Choose the business type (partnership, LLP or private limited) and enter PAN, GST and bank details.
3. Upload the documents from step 0.
4. Give the website address. If the real site isn't live yet, give the staging address and say it's going live soon.
5. Finish the video or phone KYC if they ask for it.
6. Once approved, the dashboard shows **test keys**, available at once, and **live keys**, after activation.

**Developer:**
7. Connects the "Pay" buttons with the **test keys**.
8. Sets up a **webhook**: an address on your site that the gateway calls when a payment succeeds or fails, protected with a webhook secret. This is what marks invoices paid and sends receipts, even if the client closes the browser.
9. Matches each payment to its invoice number and records the gateway's transaction ID.

---

## Step 5: SMS with DLT registration (compulsory in India)

Used for: login codes, payment alerts and "query received" messages.

### 5a. DLT registration (you)

1. **Pick one telecom operator's DLT portal.** Jio, Airtel, Vi or BSNL all work, and one registration covers every network.
2. **Register as a Principal Entity**, which means you are the business sending messages. Expect to need:
   - the firm's PAN, plus the GST certificate or incorporation proof;
   - an authorisation letter on letterhead, naming the authorised person, in the portal's format;
   - the authorised person's ID;
   - a registration fee, which varies by operator.
3. Once approved you get a **DLT Entity ID**. Keep it.
4. **Register a sender ID (header).** It's 6 letters and appears as the sender, for example **ATHRVN**. Register it for transactional or service messages.
5. **Register each message template.** The wording must match exactly what the site sends, and changing parts are marked {#var#}. Suggested templates:

| Use | Template text | Type |
|---|---|---|
| Login code | `{#var#} is your Athervin login code. It is valid for 10 minutes. Do not share it with anyone. - Athervin` | Service implicit, OTP |
| Payment received | `Payment of Rs {#var#} received for invoice {#var#}. Transaction ID {#var#}. Thank you. - Athervin` | Service implicit |
| Query received | `We have received your query {#var#}. Our {#var#} expert will contact you within one working day. - Athervin` | Service implicit |
| Document request | `Please upload {#var#} for {#var#} in your Athervin client portal by {#var#}. - Athervin` | Service implicit |

6. Each approved template gets a **template ID**. Send the list to the developer. These IDs aren't secret.

### 5b. SMS provider (you, then developer)

7. Open an account with an Indian SMS provider such as **MSG91**, Fast2SMS or Kaleyra.
8. Complete their KYC, then enter your **DLT Entity ID**, **sender ID** and **template IDs** in their dashboard.
9. Buy a small amount of credit to start.
10. The developer connects the provider's API key (see step 8) and sends a test code to your phone.

---

## Step 6: WhatsApp Business

Used for: "query received" messages to clients, alerts to experts, payment receipts and invoice links.

### 6a. Meta Business account (you)

1. Go to **business.facebook.com** and create a Business Portfolio in the firm's exact legal name.
2. Add the firm's address, the website (on your domain) and the shared email.
3. Start **Business verification** under Settings → Security Centre. Upload the documents from step 0. The name and address must match the documents exactly.
4. If asked, verify the domain. Meta gives you one TXT record: add it in **hPanel → Domains → your domain → DNS / Nameservers → DNS records**, type TXT, name @.

### 6b. WhatsApp number and provider

5. Choose how to connect:
   - **A provider (BSP):** Interakt, Gupshup, AiSensy or WATI. Easiest, with a dashboard and support. They charge a monthly fee plus Meta's per-message charges.
   - **Meta's Cloud API directly:** no middleman, but everything is done by the developer.
6. Register the **dedicated mobile number** from step 0. It must be able to receive an SMS or call for verification, and it must not be active on the WhatsApp app. If it is, delete that WhatsApp account first.
7. Set the **display name**, for example "Athervin". It must match your business name, and Meta approves it.

### 6c. Message templates

8. Submit these templates in the **Utility** category. Messages that the firm starts need an approved template.

| Template name | Text |
|---|---|
| `query_received` | Hello {{1}}, we have received your query {{2}} about {{3}}. Our expert will contact you within one working day. |
| `expert_new_query` (to staff) | New query {{1}} from {{2}} ({{3}}) about {{4}}. Please reply by {{5}}. |
| `payment_receipt` | Payment of Rs {{1}} received for invoice {{2}}. Transaction ID {{3}}. Thank you for choosing Athervin. |
| `invoice_ready` | Invoice {{1}} for Rs {{2}} is ready. View and pay: {{3}} |
| `documents_needed` | Please upload {{1}} for {{2}} in your client portal by {{3}}. |

9. Once approved, the developer connects the provider's API key and tests each template.

**Note:** clients must agree to receive WhatsApp messages. The developer adds a consent tick box to the forms.

---

## Step 7: Expert teams and routing (you)

Fill in this table. It decides where every query goes.

| Service group | Expert or team | Email | WhatsApp number | Backup person |
|---|---|---|---|---|
| Business registration | | | | |
| Other registrations (IEC, Udyam, FSSAI…) | | | | |
| GST | | | | |
| ESI and EPF | | | | |
| MCA / ROC compliance | | | | |
| Trademark | | | | |
| Professional tax | | | | |
| Income tax | | | | |
| Accounting / bookkeeping | | | | |
| CA certificates (UDIN) | | | | |
| Projects (DPR, CMA) | | | | |
| Expert consultancy | | | | |
| Payments and fees | | | | |
| Website general enquiries | | | | |

Also decide:
- [ ] **Reply time target:** for example, phone call back within 1 working day and written answer within 2 working days. This matches what the website promises now.
- [ ] **Escalation:** if a query isn't picked up in __ hours, alert __ (for example, the partner).
- [ ] **Working hours:** queries outside them get an "We'll reply on the next working day" message.
- [ ] **Staff logins:** list each staff member's name, role (partner, manager, staff) and email. Admins use an authenticator app.

---

## Step 8: Build, connect and store keys (developer)

1. **Backend (Django + PostgreSQL on the VPS)**, with these modules:
   - **Queries:** "Ask a question" and "Talk to an expert" are saved with a reference number, routed by service to the team from step 7, and send alerts and confirmations. Admin gets a **Queries inbox** with assignment, status, reply-time tracking and escalation.
   - **Leads and orders:** "Request this plan" becomes a lead, then an order with an order PDF.
   - **Accounts:** client and admin login with password plus a one-time code, password reset, and lockout after wrong attempts.
   - **Client portal:** filings, document uploads (stored privately on the VPS), orders, invoices, PDFs.
   - **GST invoices and credit notes, payments and Tally export**, already designed in the preview.
   - **Compliance calendar and due date updates**, already designed in the preview.
   - **Notifications:** email, SMS and WhatsApp, with a log of every message and whether it was delivered.
2. **Storing keys.** Every API key and password goes into a protected settings file (`.env`) on the VPS, never into the code. Only the website program can read it. The developer sends you **one-time secure instructions** for entering each key yourself over SSH, or gives you a short admin page to paste keys into. Either way, keys never go through chat or email.

| Key | From | Notes |
|---|---|---|
| Payment gateway key ID, secret and webhook secret | Gateway dashboard | Test first, live later |
| SMS provider API key | SMS provider | Plus the Entity ID and template IDs, which aren't secret |
| WhatsApp API key or token | BSP or Meta | |
| noreply@ mailbox password | hPanel → Emails | Or the ZeptoMail or Brevo key later |

3. Connect everything on **staging** with **test keys** first.

---

## Step 9: Test every button

### 9a. Automated tests (developer)

A test script runs on staging before every update. It clicks each button, fills each form, and checks what happened in the database and the message log:

| Button or flow | What the test checks |
|---|---|
| Ask an expert a question | Query saved, routed to the right team, expert alerted (email and WhatsApp), client confirmation sent with reference number |
| Talk to an expert | Call-back request saved, routed by service, expert alerted, client SMS or WhatsApp sent |
| Request this plan | Lead created, sales alerted, client confirmation sent |
| Client Login | Wrong password refused; code sent by SMS; correct code lets the client in; lockout after repeated failures |
| Admin Login | Authenticator code required; non-staff refused |
| Pay online (success) | Gateway opens, test payment succeeds, webhook marks invoice paid, receipt sent by email, SMS and WhatsApp |
| Pay online (failure) | Failed payment shows the retry page; invoice stays unpaid |
| Document upload | File stored privately on the server; staff see it; the right file types are accepted |
| Invoice, credit note and order PDFs | Download works; amounts match |
| GST invoice and credit note creation | Totals, numbering and GSTIN checks correct |
| Tally export | File opens; every voucher balances |
| Search, menus, calendar, all links | No broken links; every page loads on phone and computer |

### 9b. Manual checks (you and a staff member, on staging)

- [ ] Submit one question for each service group and confirm the **right expert** got the email and WhatsApp.
- [ ] Log in as a client on your own phone and receive the SMS code.
- [ ] Make a **₹1 test payment** with live keys just before launch, then refund it from the gateway dashboard.
- [ ] Check each email arrives in the **inbox, not spam**, in Gmail and Outlook.
- [ ] Open the site on an Android phone, an iPhone and a laptop.

---

## Step 10: Go live

1. Take a **snapshot** in **hPanel → VPS → Snapshots**, so you can roll back if anything goes wrong.
2. Switch from test keys to **live keys** for the payment gateway (and SMS or WhatsApp, if they differ).
3. Check **https://athervin.in** shows the padlock, and that **www** and plain **http** both redirect to it.
4. Turn on **monitoring**:
   - an uptime check, for example UptimeRobot (free), that emails and WhatsApps the partner if the site goes down;
   - an alert if emails bounce, SMS or WhatsApp messages fail, or payments stop arriving.
5. Turn on the **daily live check**. Each morning the system submits one marked test query and confirms it reached the inbox and that the messages were delivered. If not, the partner gets an alert.
6. Backups:
   - Hostinger's weekly VPS backups are on (**hPanel → VPS → Backups & Monitoring**);
   - a **daily database and documents backup** is also copied **off the server**, for example to Google Drive or another storage account in the firm's name;
   - do one **test restore** so you know backups work.
7. Make one real submission through each button and confirm it arrived.

---

## Step 11: Ongoing (monthly, about 15 minutes)

- [ ] Check the Admin **message log** for failed email, SMS or WhatsApp messages.
- [ ] Check the **Queries inbox** for anything past its reply time.
- [ ] Check **hPanel → VPS → Server usage**. If memory or disk stays above about 80%, upgrade the plan in hPanel.
- [ ] Make sure the latest backup exists, both Hostinger's and the off-server copy.
- [ ] Top up SMS and WhatsApp credit if low.
- [ ] Every year: **renew the VPS, the domain and email** in hPanel (auto-renew on), review DLT and WhatsApp templates if the wording changed, and update the policy pages if the law changes.
- [ ] Any change to SMS or WhatsApp wording needs the template **re-approved** before the site uses it. Tell the developer first.
- [ ] Server software updates are applied monthly by the developer, after taking a snapshot.

---

## Also check

- **ICAI guidelines for CA firm websites:** confirm that what the site shows (fees, service descriptions, wording like "experts") fits the current ICAI rules before launch.
- **Privacy (DPDP Act 2023):** the privacy policy and consent tick boxes should say what client data is collected, why, how long it's kept, and how a client can ask for it to be deleted.
- **Real firm details:** replace the preview's sample details (address, GSTIN, bank account, phone, staff names, prices) with the real ones.

---

## Your checklist, in order

- [ ] Plan checked in hPanel; **KVM VPS with location India** bought
- [ ] Step 0: Documents scanned, authorised signatory chosen, WhatsApp number ready
- [ ] Step 1: Domain on Hostinger name servers, auto-renew and 2FA on, **Account sharing** given to the developer
- [ ] Step 2: VPS created (Ubuntu 24.04), IP sent to the developer, A records for @, www and staging pointing to it
- [ ] Steps 4, 5 and 6 started **on the same day**: gateway signup, DLT registration, Meta business verification
- [ ] Step 3: Mailboxes created (hello@, accounts@, noreply@, experts) and DMARC record added
- [ ] Step 7: Expert routing table filled in and staff list sent
- [ ] Policy page wording approved
- [ ] Keys entered securely on the server (test first, live at launch)
- [ ] Step 9: Manual checks done on staging
- [ ] Step 10: Snapshot taken, go live, ₹1 live payment tested and refunded

hPanel menu names can move slightly when Hostinger updates it. If a menu isn't where this guide says, use the search box at the top of hPanel, or ask Hostinger's 24/7 chat.
