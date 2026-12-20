# Athervin website: full steps to go live

What this guide covers: turning the preview into a working website on servers in Mumbai, where every button works:
- Login sends real one-time codes.
- "Ask a question" and "Talk to an expert" reach the right expert.
- Payments go through a real gateway.
- Clients get email, SMS and WhatsApp messages.

**Who does what**

| Who | Their part |
|---|---|
| **You** (the firm) | Open the accounts in the firm's name and complete their approvals. These steps need your documents and signatures. |
| **Developer** (Claude, or your developer) | Builds the backend, connects each account and tests it. |

**Never paste passwords or API keys into chat or email.** Step 8 explains where they go.

---

## Overview and timing

| Step | What | Who | Usual time |
|---|---|---|---|
| 0 | Collect documents | You | 1 day |
| 1 | Domain name | You | Same day |
| 2 | AWS account (Mumbai) | You, then developer | 1 day |
| 3 | Email sending (Amazon SES) | Developer, you approve | 1–2 days |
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

## Step 1: Domain name

1. Choose a name, for example **athervin.in** or **athervin.com**.
2. Buy it from a registrar: GoDaddy, Hostinger, BigRock, Namecheap or similar. Use the firm's name and shared email.
3. Turn on auto-renew and two-factor login at the registrar.
4. Don't set up any website there. In step 2 the domain is pointed to AWS.

**Optional:** set up firm mailboxes on the domain (Google Workspace or Zoho Mail), for example hello@athervin.in and the experts' addresses.

---

## Step 2: AWS account in Mumbai

**You:**
1. Go to aws.amazon.com and create an account with the firm's shared email. Add a company card for billing.
2. Turn on **multi-factor authentication** for the main (root) login. Store it safely and don't use it day to day.
3. In **Billing → Budgets**, create a monthly budget alert, for example ₹5,000, so a surprise bill is caught early.
4. In **IAM Identity Center** or **IAM**, create a separate login for the developer with only the access they need. Never share the root login.
5. In the top-right region menu, select **Asia Pacific (Mumbai) ap-south-1**.

**Developer:**

| Part | AWS service in Mumbai |
|---|---|
| Website server | Lightsail or EC2, or ECS |
| Database | RDS PostgreSQL, with daily automatic backups |
| Client documents | S3, private and encrypted |
| Email | SES (step 3) |
| Passwords and API keys | Secrets Manager |
| Logs and alerts | CloudWatch |
| Domain | Route 53 (DNS) |
| Secure https padlock | Certificate Manager or Let's Encrypt |

6. The developer gives you four **name-server** addresses from Route 53. You change the domain's name servers to these at your registrar. It can take up to a day to take effect.
7. Set up two copies of the site:
   - **staging** (staging.athervin.in), for testing;
   - **production** (athervin.in), the real site.

---

## Step 3: Email sending (Amazon SES)

Used for: query alerts to experts, confirmations to clients, invoices, payment receipts and login codes by email.

**Developer:**
1. Add your domain as a verified identity in **SES (Mumbai)**.
2. Add these DNS records in Route 53:
   - 3 **DKIM** records, which prove the email really comes from you;
   - an **SPF** record;
   - a **custom MAIL FROM** subdomain, for example mail.athervin.in;
   - a **DMARC** record. Start with monitoring only, then tighten it.
3. Set up handling for bounces and complaints, so bad addresses stop getting mail.

**You** approve the request for **production access**. New SES accounts can only send to verified addresses until AWS approves this, usually within a day. The request asks how the email is used. Answer:

> Transactional email only: confirmations of client queries, invoices, payment receipts and login codes for our clients. No marketing. Bounces and complaints are handled automatically.

4. **Test:** send a test email to Gmail and Outlook and check it lands in the inbox, not spam.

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
4. If asked, verify the domain by adding one DNS record, which the developer can add.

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

1. **Backend (Django + PostgreSQL)**, with these modules:
   - **Queries:** "Ask a question" and "Talk to an expert" are saved with a reference number, routed by service to the team from step 7, and send alerts and confirmations. Admin gets a **Queries inbox** with assignment, status, reply-time tracking and escalation.
   - **Leads and orders:** "Request this plan" becomes a lead, then an order with an order PDF.
   - **Accounts:** client and admin login with password plus a one-time code, password reset, and lockout after wrong attempts.
   - **Client portal:** filings, document uploads (to S3), orders, invoices, PDFs.
   - **GST invoices and credit notes, payments and Tally export**, already designed in the preview.
   - **Compliance calendar and due date updates**, already designed in the preview.
   - **Notifications:** email, SMS and WhatsApp, with a log of every message and whether it was delivered.
2. **Storing keys.** Every API key and password goes into **AWS Secrets Manager**, never into the code. You enter each key there yourself, or the developer sets up a secure form for it.

| Key | From | Notes |
|---|---|---|
| Payment gateway key ID, secret and webhook secret | Gateway dashboard | Test first, live later |
| SMS provider API key | SMS provider | Plus the Entity ID and template IDs, which aren't secret |
| WhatsApp API key or token | BSP or Meta | |
| SES | Not needed | Uses AWS's own permissions |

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
| Document upload | File stored privately; staff see it; the right file types are accepted |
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

1. Switch from test keys to **live keys** for the payment gateway (and SMS or WhatsApp, if they differ).
2. Point **athervin.in** to production and check the https padlock shows.
3. Turn on **monitoring**:
   - an alert if the site goes down;
   - an alert if emails bounce, SMS or WhatsApp messages fail, or payments stop arriving.
4. Turn on the **daily live check**. Each morning the system submits one marked test query and confirms it reached the inbox and that the messages were delivered. If not, the partner gets an alert.
5. Confirm **daily database backups**, and do one **test restore** so you know they work.
6. Make one real submission through each button and confirm it arrived.

---

## Step 11: Ongoing (monthly, about 15 minutes)

- [ ] Check the Admin **message log** for failed email, SMS or WhatsApp messages.
- [ ] Check the **Queries inbox** for anything past its reply time.
- [ ] Check the AWS bill against the budget alert.
- [ ] Top up SMS and WhatsApp credit if low.
- [ ] Every year: renew the domain (auto-renew), review DLT and WhatsApp templates if the wording changed, and update the policy pages if the law changes.
- [ ] Any change to SMS or WhatsApp wording needs the template **re-approved** before the site uses it. Tell the developer first.

---

## Also check

- **ICAI guidelines for CA firm websites:** confirm that what the site shows (fees, service descriptions, wording like "experts") fits the current ICAI rules before launch.
- **Privacy (DPDP Act 2023):** the privacy policy and consent tick boxes should say what client data is collected, why, how long it's kept, and how a client can ask for it to be deleted.
- **Real firm details:** replace the preview's sample details (address, GSTIN, bank account, phone, staff names, prices) with the real ones.

---

## Your checklist, in order

- [ ] Step 0: Documents scanned, authorised signatory chosen, WhatsApp number and shared email ready
- [ ] Step 1: Domain bought
- [ ] Step 2: AWS account created, MFA on, budget alert set, developer login created
- [ ] Steps 4, 5 and 6 started **on the same day**: gateway signup, DLT registration, Meta business verification
- [ ] Step 3: SES production access approved
- [ ] Step 7: Expert routing table filled in and staff list sent
- [ ] Policy page wording approved
- [ ] Keys entered in Secrets Manager (test first, live at launch)
- [ ] Step 9: Manual checks done on staging
- [ ] Step 10: Go live, with the ₹1 live payment tested and refunded
