// Records the README video from the real app with a real model. Nothing on screen is staged.
//   MIDE_HOME=/tmp/film mide serve --no-open --port 8161     then     node brand/film.js OUT_DIR
// Playwright records in real time. Waiting is sped up afterwards by film.py, which labels it.
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const out = process.argv[2], site = process.env.SITE || 'http://127.0.0.1:8161', model = process.env.MODEL || 'Qwen/Qwen3-0.6B';
(async () => {
  const b = await chromium.launch(), size = { width: 1280, height: 760 };
  const setup = await b.newPage(); await setup.goto(site);
  await setup.waitForTimeout(800);
  if (await setup.isVisible('#ownname')) { await setup.fill('#ownname', model); await setup.click('#own button'); }
  await setup.waitForSelector('#text:visible', { timeout: 300000 }); await setup.close();
  const c = await b.newContext({ viewport: size, recordVideo: { dir: out, size } }), p = await c.newPage(), t0 = Date.now(), marks = [];
  const mark = (name, fast) => marks.push({ at: (Date.now() - t0) / 1000, name, fast: !!fast }), rest = ms => p.waitForTimeout(ms);
  await p.goto(site); await p.waitForSelector('#text:visible'); await rest(700); mark('ask');
  await p.setInputFiles('#file', ['trip.txt', 'travel-tips.txt'].map(f => path.join(__dirname, 'film', f))); await rest(900);
  await p.locator('#text').pressSequentially('Make me a short to-do list for this trip.', { delay: 28 }); await rest(500); await p.click('#send');
  mark('think', true); await p.waitForSelector('.node.bad', { timeout: 180000 }); mark('flag'); await rest(1800);
  mark('prepare', true); await p.waitForSelector('.fork', { timeout: 120000 }); mark('split'); await rest(3600);
  await p.click('text=Delete and replace'); mark('bridge'); await rest(2200); mark('finish', true);
  // Another bad thought may follow. Answer it the same way, on camera. If the same one returns, mide cuts its cause.
  let cut = false;
  while (await p.locator('#send').textContent() != 'Send') { if (await p.locator('.fork').count() && await p.isEnabled('.fork .main')) { mark('again'); await rest(1200); await p.click('.fork .main'); await rest(1200); mark('finish', true); } if (!cut && await p.locator('.node.gone').count()) { cut = true; mark('cut'); await rest(2600); mark('finish', true); } await rest(200); }
  mark('answer'); await rest(2000); await p.click('nav >> text=Debugger'); await p.waitForSelector('.gnode.new'); await rest(1300);
  await p.locator('.gnode.new').first().click(); mark('diff'); await rest(4200); mark('end'); await rest(300);
  await c.close(); const v = fs.readdirSync(out).find(f => f.endsWith('.webm')); fs.renameSync(path.join(out, v), path.join(out, 'raw.webm'));
  fs.writeFileSync(path.join(out, 'marks.json'), JSON.stringify(marks)); await b.close(); console.log(marks);
})().catch(e => { console.log('FAIL', e.message.slice(0, 400)); process.exit(1); });
