# Put the live website on your Hostinger VPS

This installs the real website: logins, queries, documents, invoices and email all work. Allow about 45 minutes. You copy and paste the commands; the script does the rest.

Start with the **test address**, `staging.athervin.com`. Move to `athervin.com` only after you have tested it (step 9).

Type passwords only into the server's terminal. Never put them in a chat, an email or GitHub.

## What you need

- [ ] Hostinger **KVM VPS**, **Ubuntu 24.04**, location **India** (hPanel → VPS)
- [ ] Your VPS **IP address** (hPanel → VPS → Manage)
- [ ] Two mailboxes, made in **hPanel → Emails**: `noreply@athervin.com` (sends the website's emails) and `hello@athervin.com` (receives queries)
- [ ] Access to this GitHub repository

---

## Step 1: Point the test address to your server

In **hPanel → Domains → athervin.com → DNS / Nameservers**, add a record:

| Type | Name | Points to |
|---|---|---|
| A | `staging` | your VPS IP address |

Wait about 30 minutes. It can take up to a day.

## Step 2: Open the terminal

**hPanel → VPS → Manage → Browser terminal**. Paste each command below and press Enter.

## Step 3: Update the server

```bash
apt update && apt upgrade -y && apt install -y git
```

If **hPanel → VPS → Security → Firewall** is on, allow ports **22, 80 and 443**.

## Step 4: Let the server read the private repository

1. Make a key. This prints one line starting with `ssh-ed25519`:

   ```bash
   mkdir -p /root/.ssh && ssh-keygen -t ed25519 -f /root/.ssh/athervin_deploy -N "" -C "athervin-vps"
   cat /root/.ssh/athervin_deploy.pub
   ```

2. Copy that line. On GitHub, open the repository → **Settings → Deploy keys → Add deploy key**. Title: `Hostinger VPS`. Paste the line. Leave **Allow write access** unticked. Click **Add key**.

3. Tell the server to use the key:

   ```bash
   printf 'Host github-athervin\n  HostName github.com\n  User git\n  IdentityFile /root/.ssh/athervin_deploy\n  IdentitiesOnly yes\n' >> /root/.ssh/config
   chmod 600 /root/.ssh/config
   ssh-keyscan github.com >> /root/.ssh/known_hosts
   ```

## Step 5: Download the code

```bash
git clone github-athervin:67pro67-a11y/athervin.com.git /opt/athervin
```

If it says `/opt/athervin` already exists from an earlier try, run `git -C /opt/athervin pull` instead.

## Step 6: Install

```bash
/opt/athervin/deploy/install.sh
```

It asks for:
1. the mailbox address and password for `noreply@athervin.com`;
2. your email, for https certificate notices;
3. your own login: email, name, initials and a password.

At the end it prints a **backup key**. Write it down and keep it away from the server, for example in a password manager. Without it, a backup cannot be opened.

If anything goes wrong, fix what the message says and run the same command again. It keeps what is already done.

## Step 7: Check that it works

```bash
athervin test_email you@example.com
athervin check_extensions
athervin load_sample --client-email you@example.com
```

Use your own email address in place of `you@example.com`. For the last command it must be **different** from your admin login.

- `test_email` sends you one email. If it fails, it shows the reason.
- `check_extensions` shows which government websites your server can read for due date extensions. **Send this result to your developer.** Some of these sites block automatic reading, and the addresses may need changing.
- `load_sample` adds sample clients to test with, and emails you a link to log in as one of them.

Then test:
- [ ] Open `https://staging.athervin.com/#admin` and log in. A code comes by email.
- [ ] In a private window, send a question from the site. It should appear in **Queries**, and by email.
- [ ] Log in as the sample client. Upload a file, approve GSTR-3B, and download an invoice PDF.
- [ ] In Admin, open **GST invoices**, make an invoice for a sample client, and export to Tally.

## Step 8: Put in your real details

Log in as Admin and open **Settings**:
1. **Logins:** add your staff. Each gets a link by email to set a password.
2. **Firm details:** name, address, PAN, GSTIN, bank account and phone. Tick **These are the firm's real details**.
3. **Expert teams:** the work emails that should get each kind of query.
4. **Services:** check every price and plan.
5. **Holidays:** add the year's festival holidays. PF and ESI dates move past them.
6. For certificates, add each partner's ICAI membership number under **Logins**.

Then remove the sample data. Real invoices are blocked until you do, so that your numbering starts at 0001:

```bash
athervin clear_sample
```

If you already issued invoices this year from another system, tell your developer the last number used before you make the first one here.

## Step 9: Go live on athervin.com

1. In hPanel DNS, point the **A** records for `@` and `www` to your VPS IP. Delete other A or AAAA records with the same names. **Do not change the MX records**, or email stops.
2. Wait 30 minutes, then run:

   ```bash
   /opt/athervin/deploy/install.sh athervin.com
   ```

3. Take a snapshot: **hPanel → VPS → Snapshots**.

The test address keeps working, but it shows the **same website and data**. It is not a separate copy.

---

## Every day use

| To do | Command |
|---|---|
| Put the newest version live | `/opt/athervin/deploy/update.sh` |
| Go back to the version before | `/opt/athervin/deploy/update.sh --undo` |
| Make a backup now | `/opt/athervin/deploy/backup.sh` |
| Check that a backup opens | `/opt/athervin/deploy/restore.sh --test FILE` |
| Email is down and you cannot log in | Start the login on the website, then `athervin login_code your@email` |

An update backs up your data first. If the new version does not start, the old one comes back by itself. Prices and settings you changed are kept.

## Backups

A backup runs every night at 2:40 am and is kept for 14 days in `/var/backups/athervin`. It holds the database and all client documents, and it is encrypted.

**Also keep a copy outside Hostinger.** If the server is lost, the backups on it are lost too. Before real clients use the site:

1. Run `apt install -y rclone && rclone config`.
2. Choose **n** for a new remote and name it exactly `offsite`. Pick your storage and follow the questions.
3. Run `/opt/athervin/deploy/backup.sh`. It should say **Copied off this server**.
4. Once a month, test one backup with `restore.sh --test`.

## If something doesn't work

| Problem | Do this |
|---|---|
| https could not be turned on | The address does not point to the server yet. Check step 1, wait, and run the install again |
| No emails arrive | `athervin test_email you@example.com` shows the reason. To change the mailbox password, run `nano /etc/athervin.env`, then `systemctl restart athervin-web athervin-worker` |
| The site does not open | `journalctl -u athervin-web -n 50` shows the reason |
| Emails or reminders are late | `systemctl restart athervin-worker` |
| A login is locked | It unlocks after 15 minutes, or clear **Locked until** in Settings → Logins |

## Not switched on yet

- **Pay online** shows "Coming soon" until the payment gateway is connected (stage 2). Until then, record bank payments on the invoice page.
- **SMS and WhatsApp** need DLT and Meta approval (stage 3). Until then, clients get email.
