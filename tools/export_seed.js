// Copies the services, prices and sample data out of index.html into server/core/seed/*.json.
// Run after changing prices or services in index.html:  node tools/export_seed.js
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
(async () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8').replace('/*LIVE*/',
    'window.SEED={catalogue:{CATS,SV,EXPERTS,CAT_EX,SVC_EX,FIRM},sample:{CL,STAFF,ROLE,TASKS,ENG,GDOC,PAY,ORDERS:ORDERS.map(o=>({...o,scope:orderScope(o)})),BK,ST,CERTS,PT,DOCS}};');
  const b = await chromium.launch(), p = await b.newPage();
  await p.setContent(html, { waitUntil: 'domcontentloaded' });
  const seed = await p.evaluate(() => window.SEED);
  await b.close();
  for (const [k, v] of Object.entries(seed)) fs.writeFileSync(path.join(root, 'server/core/seed', k + '.json'), JSON.stringify(v, null, 1) + '\n');
  console.log(seed.catalogue.SV.length + ' services exported');
})();
