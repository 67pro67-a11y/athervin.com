# Upload the website to an unmanaged VPS (Hostinger, Ubuntu 24.04)

These steps put the current website (`index.html`) live on your own VPS at your domain, with https. It takes about 30–45 minutes the first time. After that, an update is one command.

**Before you start: this is the preview.** Login, payments and expert queries are simulated, and the firm details are samples. The site shows a "Preview with sample data" bar at the top. Put it on a **test address first**, such as `staging.athervin.com`. Use the main domain only once the real backend and real firm details are in (see `go-live-hostinger.md`).

Your domain, **athervin.com**, is already filled in everywhere. Replace only **203.0.113.10** with your VPS IP address.

---

## What you need

- [ ] A Hostinger **KVM VPS** with **Ubuntu 24.04**, server location India
- [ ] The VPS **IP address** and **root password**: hPanel → VPS → Manage
- [ ] Your domain, managed in hPanel → Domains
- [ ] Access to this GitHub repository (67pro67-a11y/athervin.com)

---

## Step 1: Point the domain to the VPS (hPanel)

1. Open **hPanel → Domains → your domain → DNS / Nameservers → DNS records**.
2. For the **test address**, add an **A** record:
   - Name: `staging`
   - Points to: your VPS IP
   - TTL: 3600
3. For the **main site** (later), edit the **A** record for `@` to point to the VPS IP, and add or edit `www` (A record to the VPS IP).
4. Delete any other **A** record for the same name that points somewhere else.
5. Wait 5–30 minutes. Sometimes it takes longer, up to a day.

---

## Step 2: Open the server's terminal

Either:
- **The easy way:** **hPanel → VPS → Manage → Browser terminal**. It opens a terminal in your browser, already logged in.
- **From your computer:**
  - Windows: open PowerShell. Mac: open Terminal.
  - Run `ssh root@203.0.113.10` and enter the root password.

Every command below is typed or pasted into that terminal and run with Enter. Lines starting with `#` are only notes.

---

## Step 3: Update the server and install the web server

```bash
apt update && apt upgrade -y
apt install -y nginx git certbot python3-certbot-nginx ufw
```

## Step 4: Turn on the firewall

```bash
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable
ufw status
```

`ufw status` should list **OpenSSH** and **Nginx Full** as ALLOW.

Also turn on the firewall in **hPanel → VPS → Manage → Security → Firewall**. Allow ports **22, 80 and 443** only.

---

## Step 5: Give the server read-only access to the private repository

The repository is private, so the server needs a **deploy key**. This key can only read this one repository.

1. On the server, create the key:

   ```bash
   ssh-keygen -t ed25519 -f /root/.ssh/athervin_deploy -N "" -C "athervin-vps"
   cat /root/.ssh/athervin_deploy.pub
   ```

2. Copy the line it prints. It starts with `ssh-ed25519`. This is the *public* half, safe to copy. Never copy the file without `.pub`.

3. On GitHub, open the repository and add the key:
   - Go to **Settings → Deploy keys → Add deploy key**.
   - Title: `Hostinger VPS`.
   - Paste the line.
   - Leave **Allow write access unticked**.
   - Click **Add key**.

4. Back on the server, tell it to use that key for GitHub:

   ```bash
   printf 'Host github-athervin\n  HostName github.com\n  User git\n  IdentityFile /root/.ssh/athervin_deploy\n  IdentitiesOnly yes\n' >> /root/.ssh/config
   chmod 600 /root/.ssh/config
   ssh-keyscan github.com >> /root/.ssh/known_hosts
   ```

---

## Step 6: Download the website from GitHub

```bash
git clone github-athervin:67pro67-a11y/athervin.com.git /opt/athervin
mkdir -p /var/www/athervin
cp /opt/athervin/index.html /var/www/athervin/index.html
chown -R www-data:www-data /var/www/athervin
chmod +x /opt/athervin/deploy/update.sh
```

The repository is kept in `/opt/athervin`. Only the website file is copied to `/var/www/athervin`, which is the folder visitors can see. The readme, guides and tests are never shown on the website.

---

## Step 7: Set up the web server for your domain

Both configs are ready, with your domain filled in. Nothing needs editing.

**Now: the test address, staging.athervin.com**

```bash
cp /opt/athervin/deploy/nginx-athervin-staging.conf /etc/nginx/sites-available/athervin-staging
ln -s /etc/nginx/sites-available/athervin-staging /etc/nginx/sites-enabled/athervin-staging
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx
```

**Later, when going live: athervin.com and www.athervin.com**

```bash
cp /opt/athervin/deploy/nginx-athervin.conf /etc/nginx/sites-available/athervin
ln -s /etc/nginx/sites-available/athervin /etc/nginx/sites-enabled/athervin
nginx -t
systemctl reload nginx
```

`nginx -t` must say **syntax is ok** and **test is successful**.

Open `http://staging.athervin.com` (or `http://athervin.com` once live) in a browser. You should see the website.

---

## Step 8: Turn on https (free certificate)

```bash
certbot --nginx -d staging.athervin.com
# for the main site instead:
# certbot --nginx -d athervin.com -d www.athervin.com
```

Enter an email for renewal notices and agree to the terms. If asked, choose to **redirect** http to https.

The certificate renews itself automatically. To check that renewal works:

```bash
certbot renew --dry-run
```

Open **https://staging.athervin.com**. The padlock should show.

---

## Step 9: Take a snapshot

In **hPanel → VPS → Snapshots → Create snapshot**. This saves the whole working server, so you can roll back in one click.

---

## Updating the website later

When a change has been made in the GitHub repository (for example, one you asked for in Claude), run one command on the server:

```bash
/opt/athervin/deploy/update.sh
```

It downloads the latest version from GitHub, keeps the previous version, and puts the new one live. It prints which version is now live.

**To undo the last update:**

```bash
/opt/athervin/deploy/update.sh --undo
```

---

## Optional: safer logins (recommended before going public)

Do this only once you can log in with an SSH key. Ask the developer to help the first time, because a mistake here can lock you out. The hPanel **Browser terminal** still works if that happens.

```bash
# create your own user instead of using root every day
adduser athervinadmin
usermod -aG sudo athervinadmin
# copy root's authorised keys to the new user (if you set up an SSH key when creating the VPS)
rsync --archive --chown=athervinadmin:athervinadmin /root/.ssh/authorized_keys /home/athervinadmin/.ssh/ 2>/dev/null || true
```

Then, in `/etc/ssh/sshd_config`, set `PasswordAuthentication no` and `PermitRootLogin no`, and run `systemctl restart ssh`. Test logging in as the new user in a second window **before** closing the first one.

Also turn on automatic security updates:

```bash
apt install -y unattended-upgrades
dpkg-reconfigure -plow unattended-upgrades
```

---

## If something doesn't work

| Problem | Check |
|---|---|
| Browser can't find the site | DNS: in hPanel the A record points to the VPS IP. Wait longer after a change. Check with `ping staging.athervin.com` |
| "Welcome to nginx" page | The default site is still on: `rm -f /etc/nginx/sites-enabled/default && systemctl reload nginx` |
| `git clone` says permission denied | The deploy key wasn't added to **this** repository on GitHub, or the `Host github-athervin` lines are missing in `/root/.ssh/config` |
| `nginx -t` says "conflicting server name" | The same address is set up twice. List the sites with `ls /etc/nginx/sites-enabled` and keep one file per address |
| certbot fails | The domain must already open over http (step 7), and ports 80 and 443 must be allowed in both firewalls |
| Site loads but looks old | Run `/opt/athervin/deploy/update.sh`, then refresh the browser with Ctrl+F5 |

---

## Next: the real backend

When the Django backend is built (real logins, expert queries, payments, email, SMS and WhatsApp), it runs on this same VPS. The same domain and certificate stay, and updates still come from this repository. The backend needs a database and its own setup steps, which will be added to this guide then.
