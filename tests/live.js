// Uses the live website as a visitor, a client and a partner. Started by server/core/tests/test_browser.py.
const { chromium } = require('playwright');
const readline = require('readline');
const URL_ = process.argv[2], SHOTS = process.env.SHOTS;
let failures = 0;
const check = (ok, msg) => { if (!ok) failures++; console.log((ok ? 'ok   ' : 'FAIL ') + msg); };
const answers = readline.createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const lock = { p: Promise.resolve() };
const mail = (to) => (lock.p = lock.p.then(async () => { console.log('MAIL ' + to); return (await answers.next()).value; }));
const SIZES = { laptop: { width: 1366, height: 860 }, phone: { width: 390, height: 844 } };

(async () => {
  const browser = await chromium.launch();
  const open = async (size = 'laptop') => {
    const c = await browser.newContext({ viewport: SIZES[size], acceptDownloads: true, reducedMotion: 'reduce' });
    await c.route(/fonts\.(googleapis|gstatic)\.com/, (r) => r.abort()); // no waiting on the network
    const p = await c.newPage();
    p.setDefaultTimeout(5000);
    p.errors = [];
    p.on('pageerror', (e) => p.errors.push(e.message));
    p.on('console', (m) => { if (/Content Security Policy/.test(m.text())) p.errors.push(m.text()); });
    p.on('response', (r) => { if (r.status() >= 500) p.errors.push(r.status() + ' ' + r.url()); });
    await p.goto(URL_);
    return p;
  };
  const go = async (p, h) => { await p.evaluate((h) => { location.hash = h; }, h); await p.waitForFunction((h) => location.hash === '#' + h, h).catch(() => {}); await p.waitForTimeout(80); };
  const toast = (p, t) => p.waitForFunction((t) => document.querySelector('#toast').textContent.includes(t), t).then(() => true, async () => { console.log('  shown instead: ' + await p.textContent('#toast')); return false; });
  const pages = async (p, list, who) => {
    for (const [name, vp] of Object.entries(SIZES)) {
      await p.setViewportSize(vp);
      for (const h of list) {
        await go(p, h);
        const w = await p.evaluate(() => document.documentElement.scrollWidth);
        const at = await p.evaluate(() => location.hash);
        check(w <= vp.width && at === '#' + h, `${who} ${name} #${h}${w > vp.width ? ` scrolls sideways (${w}px)` : ''}${at !== '#' + h ? ' went to ' + at : ''}`);
        if (SHOTS) await p.screenshot({ path: `${SHOTS}/${who}-${name}-${h.replace(/\W/g, '_')}.png`, fullPage: true });
      }
    }
    await p.setViewportSize(SIZES.laptop);
  };
  const login = async (p, hash, email) => {
    await go(p, hash);
    const f = p.locator('form[data-api="login"]').first();
    await f.locator('[name=email]').fill(email);
    await f.locator('[name=password]').fill('correct horse battery');
    await f.locator('[type=submit]').click();
    await p.waitForSelector('[name=code]');
    await p.fill('[name=code]', /\d{6}/.exec(await mail(email))[0]);
    await p.click('form[data-api="login/code"] [type=submit]');
  };
  const submit = (p, api) => p.locator(`form[data-api="${api}"] [type=submit]`).first().click();
  const pdf = async (p, sel) => {
    const [d] = await Promise.all([p.waitForEvent('download').catch(() => null), p.locator(sel).first().click()]);
    check(d && d.suggestedFilename().endsWith('.pdf'), 'PDF downloads: ' + (d && d.suggestedFilename()));
  };

  // ---------- visitor ----------
  const visitor = async () => {
    const p = await open();
    check(await p.locator('#hdr a.hl').textContent() === 'Login' && !(await p.locator('a[href="#admin"]:visible').count()), 'visitor sees only Login');
    await pages(p, ['home', 'services', 'svc-gst-returns', 'calendar', 'tm-classes', 'login', 'pay', 'contact'], 'visitor');
    await go(p, 'staff');
    check(await p.evaluate(() => location.hash) === '#admin', 'visitor cannot open the admin workspace');
    check(await p.locator('#hdr .logins a').count() === 2, 'admin side shows Admin Login and Client Login');
    await go(p, 'svc-gst-returns');
    await p.locator('[data-buy]').nth(1).click();
    await p.fill('#x-n', 'Asha <b>Rao</b>'); await p.fill('#x-p', '9876543210'); await p.fill('#x-e', 'asha@x.test');
    await p.click('#xform [type=submit]');
    await p.click('[data-xsend]');
    await p.waitForSelector('#xbody >> text=/Q\\/\\d\\d-\\d\\d\\/\\d{4}/');
    check(true, 'plan request gets a reference number');
    check(/One year/.test(await mail('hello@athervin.example')) && /received your request/.test(await mail('asha@x.test')), 'expert team and visitor are both emailed');
    check(!p.errors.length, 'visitor: no errors ' + p.errors.join(' | '));
    await p.context().close();
  };

  // ---------- client ----------
  const client = async () => {
    const p = await open();
    await login(p, 'login', 'client@saf.test');
    await p.waitForSelector('text=Sharda Agro Foods');
    check(await p.locator('text=Kaveri').count() === 0, 'client portal shows only this client');
    await pages(p, ['portal', 'pay', 'calendar', 'inv-INV%2F26-27%2F0131'], 'client');
    await go(p, 'portal');
    await pdf(p, '[data-opdf]'); await pdf(p, '#v [data-pdf]');
    p.on('dialog', (d) => d.accept());
    await p.click('[data-do="task/approve"]');
    check(await toast(p, 'Approved'), 'client approves GSTR-3B');
    await p.locator('details summary').first().click();
    await p.locator('form[data-api="task/comment"] textarea').first().fill('When will you pay?');
    await submit(p, 'task/comment');
    check(await toast(p, 'Sent'), 'client asks a question on a filing');
    await p.locator('[data-send]').first().setInputFiles({ name: 'vendors.csv', mimeType: 'text/csv', buffer: Buffer.from('a,b') });
    check(await toast(p, 'Uploaded'), 'client uploads a document');
    const [d] = await Promise.all([p.waitForEvent('download').catch(() => null), p.locator('a[href^="/files/"]').first().click()]);
    check(d && d.suggestedFilename() === 'vendors.csv', 'client downloads the document again');
    await p.reload();
    check(await p.locator('text=vendors.csv').count() > 0, 'everything is still there after a refresh');
    await p.click('[data-signout]');
    await p.waitForSelector('#hdr >> text=Login');
    await go(p, 'portal');
    check(await p.evaluate(() => location.hash) === '#login', 'signed out: the portal is closed');
    check(!p.errors.length, 'client: no errors ' + p.errors.join(' | '));
    await p.context().close();
  };

  // ---------- partner ----------
  const partner = async () => {
    const p = await open();
    p.on('dialog', (d) => d.accept(d.defaultValue() || 'File is blank'));
    await login(p, 'admin', 'partner@firm.test');
    await p.waitForSelector('h1:text("Tasks")');
    await pages(p, ['staff', 'staff-queries', 'staff-clients', 'staff-client-KVT', 'staff-task-7', 'staff-recon', 'staff-certs', 'staff-gst',
      'staff-gst-new', 'staff-gst-cn', 'staff-dues', 'staff-fees', 'tally'], 'partner');
    await go(p, 'staff');
    await p.click('#gen');
    check(await toast(p, 'tasks created'), 'monthly tasks are created');
    // new client
    await go(p, 'staff-clients');
    for (const [k, v] of Object.entries({ n: 'Indus Valley Pvt Ltd', p: 'AABCI5517P', g: '27AABCI5517P1Z6', i: 'U01100MH2023PTC401122', em: 'o@indus.test', ph: '9822011334', ad: 'Nashik' })) await p.fill('#c-' + k, v);
    await p.click('#c-save');
    check(await toast(p, 'Client saved'), 'client is added');
    await p.waitForSelector('h1:text("Indus Valley")');
    await p.locator('form[data-api="client/login"] [name=name]').fill('Owner');
    await p.locator('form[data-api="client/login"] [name=email]').fill('owner@indus.test');
    await submit(p, 'client/login');
    check(await toast(p, 'Login created'), 'client login is created');
    await submit(p, 'engagement');
    check(await toast(p, 'Saved'), 'monthly work is added');
    await p.fill('[name=names]', 'Bank statement\nSales register'); await submit(p, 'document/ask');
    check(await toast(p, 'has been asked'), 'documents are requested');
    await p.locator('[data-give]').setInputFiles({ name: 'return.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1') });
    check(await toast(p, 'Uploaded'), 'file is given to the client');
    // the invited client sets a password in another window
    const q = await open();
    await q.goto(URL_ + '/' + /#setpw-\S+/.exec(await mail('owner@indus.test'))[0]); await q.reload();
    await q.fill('[name=password]', 'correct horse battery'); await submit(q, 'password');
    await q.waitForSelector('text=password is saved');
    await login(q, 'login', 'owner@indus.test');
    await q.waitForSelector('h1:text("Indus Valley")');
    check(!q.errors.length, 'invited client sets a password and logs in');
    await q.context().close();
    // invoice, email, payment, credit note, Tally
    await go(p, 'staff-client-NHH');
    await p.click('#v [data-inv]');
    await p.fill('[data-k=d]', 'GST return filing'); await p.fill('[data-k=amt]', '1000');
    await p.click('#nfform [type=submit]');
    check(await toast(p, 'issued'), 'invoice is issued');
    await p.waitForSelector('[data-mailbill]');
    await p.click('[data-mailbill]');
    check(await toast(p, 'Emailed to'), 'invoice is emailed with its PDF');
    await pdf(p, '[data-pdf]');
    await p.fill('[name=amt]', '500'); await p.fill('[name=txn]', 'UTR99'); await submit(p, 'payment/new');
    check(await toast(p, 'Payment saved'), 'payment is recorded');
    await p.click('[data-mkcn]');
    await p.fill('#cn-amt', '100'); await p.click('#cnform [type=submit]');
    check(await toast(p, 'CN/'), 'credit note is issued');
    await go(p, 'tally');
    const [x] = await Promise.all([p.waitForEvent('download'), p.click('[data-xl]')]);
    check(x.suggestedFilename().endsWith('.xlsx'), 'Tally export downloads');
    // bank
    await go(p, 'staff-recon');
    await p.click('#okall'); check(await toast(p, 'Matches confirmed'), 'bank matches are confirmed');
    await p.locator('[data-mk]').first().click(); check(await toast(p, 'Voucher drafted'), 'bank voucher is created');
    await p.locator('[data-unmatch]').first().click(); check(await toast(p, 'undone'), 'bank match is undone');
    // certificate: draft by staff in the sample data, approve and issue by the partner
    await go(p, 'staff-certs');
    await p.locator('[data-cert]', { hasText: 'Rohan' }).click();
    await p.click('[data-appr]'); check(await toast(p, 'Approved'), 'certificate is approved');
    await p.fill('#udin', '26104513ABCDEFGHIJ'); await p.click('[data-issue]');
    check(await toast(p, 'issued'), 'certificate is issued');
    await pdf(p, '[data-certpdf]');
    // order from a query
    await go(p, 'staff-queries');
    if (SHOTS) await p.screenshot({ path: SHOTS + '/partner-queries-filled.png', fullPage: true });
    if (await p.locator('[data-oq]').count() === 0) { await p.reload(); }
    await p.locator('[data-oq]').first().click();
    await p.locator('form[data-api="order/new"] [name=c]').selectOption({ label: 'Kaveri Textiles LLP' });
    await submit(p, 'order/new');
    check(await toast(p, 'created'), 'query becomes an order');
    await p.goto(URL_ + '/manage/');
    check(await p.locator('text=Firm details').count() > 0, 'Settings opens');
    check(!p.errors.length, 'partner: no errors ' + p.errors.join(' | '));
    await p.context().close();
  };

  try {
    await visitor();
    await Promise.all([client(), partner()]);
  } catch (e) { check(false, e.stack.split('\n').slice(0, 6).join('\n')); }
  await browser.close();
  console.log(failures ? `\n${failures} browser check(s) failed` : '\nAll browser checks passed');
  process.exit(failures ? 1 : 0);
})();
