// Smoke test for the website preview: opens every main page on a laptop and a phone,
// fails on any script error or sideways scroll, and checks the main buttons respond.
// Run: npm test   (needs Playwright with Chromium)
const path = require('path');
const { chromium } = require('playwright');

const FILE = 'file://' + path.resolve(__dirname, '..', 'index.html');
const PAGES = ['', '#services', '#svc-gst-reg', '#calendar', '#tm-classes', '#login', '#admin',
  '#portal', '#pay', '#staff', '#staff-gst', '#staff-gst-new', '#staff-gst-cn', '#staff-dues', '#tally', '#contact'];
const SIZES = [['laptop', 1366, 860], ['phone', 390, 844]];

let failures = 0;
const fail = (msg) => { failures++; console.log('FAIL ' + msg); };
const pass = (msg) => console.log('ok   ' + msg);

(async () => {
  const browser = await chromium.launch();
  for (const [name, width, height] of SIZES) {
    const page = await browser.newPage({ viewport: { width, height }, hasTouch: name === 'phone', acceptDownloads: true });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));

    for (const hash of PAGES) {
      await page.goto(FILE + hash);
      await page.waitForTimeout(500);
      const sw = await page.evaluate(() => document.documentElement.scrollWidth);
      if (sw > width) fail(`${name} ${hash || 'home'}: page scrolls sideways (${sw}px)`);
      else pass(`${name} ${hash || 'home'}`);
    }

    // Talk to an expert opens the request form
    await page.goto(FILE);
    await page.waitForTimeout(500);
    await page.click('[data-expert]');
    await page.waitForTimeout(400);
    (await page.isVisible('.xm.on')) ? pass(`${name} expert form opens`) : fail(`${name} expert form did not open`);

    // Plan boxes show plans on hover (laptop) or tap (phone)
    await page.goto(FILE);
    await page.waitForTimeout(500);
    const box = '[data-popt="gst-returns"]';
    await page.locator(box).scrollIntoViewIfNeeded();
    name === 'phone' ? await page.tap(box) : await page.hover(box);
    await page.waitForTimeout(300);
    (await page.locator('#pplans .plan').count()) > 0 ? pass(`${name} plans appear`) : fail(`${name} plans did not appear`);

    // Client portal: order and invoice PDFs download
    if (name === 'laptop') {
      await page.goto(FILE + '#portal');
      await page.waitForTimeout(500);
      for (const sel of ['[data-opdf]', '#v [data-pdf]']) {
        const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }).catch(() => null), page.locator(sel).first().click()]);
        dl && dl.suggestedFilename().endsWith('.pdf') ? pass(`PDF download (${sel})`) : fail(`PDF download (${sel})`);
      }
    }

    errors.length ? fail(`${name}: script errors: ${errors.join(' | ')}`) : pass(`${name}: no script errors`);
    await page.close();
  }
  await browser.close();
  console.log(failures ? `\n${failures} check(s) failed` : '\nAll checks passed');
  process.exit(failures ? 1 : 0);
})();
