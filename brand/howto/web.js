// The browser half. mide opens this as if it were your browser (BROWSER="node brand/howto/web.js OUT_DIR %s &"). Real model, nothing staged.
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const out = process.argv[2], site = process.argv[3];
(async () => {
  const b = await chromium.launch(), size = { width: 1280, height: 760 }, c = await b.newContext({ viewport: size, recordVideo: { dir: out, size } }), p = await c.newPage(), t0 = Date.now(), marks = [];
  const mark = (name, fast) => { marks.push([(Date.now() - t0) / 1000, name, !!fast]); console.log(name); }, rest = ms => p.waitForTimeout(ms), busy = () => p.evaluate(() => document.body.classList.contains('busy'));
  await p.goto(site); mark('load', true); await p.waitForSelector('#text:visible', { timeout: 300000 }); await rest(600); mark('open'); await rest(2400);
  await p.click('#plus'); mark('folder'); await rest(900); await p.click('#folder'); await p.waitForSelector('#folderpath:visible'); await rest(300); await p.locator('#folderpath').pressSequentially('~/bike-shop', { delay: 65 }); await rest(400); await p.click('#folderopen'); await p.waitForSelector('.chip'); await rest(1300);
  mark('ask'); await p.locator('#text').pressSequentially('Compare bike sales in the first and second quarter, and tell me what to do next.', { delay: 30 }); await rest(500); await p.click('#send');
  mark('think', true); let asked = 0;
  while (await busy()) {
    if (await p.isVisible('#stop') && await p.isEnabled('#stopacts .main')) {
      mark(asked ? 'more' : 'flag'); await rest(asked ? 2200 : 4600); await p.click('#stopacts .main'); mark('wait', true); await p.waitForFunction(() => document.getElementById('stop').classList.contains('gone') || document.getElementById('stop').hidden, null, { timeout: 300000 });
      if (!asked++) { mark('bridge'); await rest(2400); } mark('again', true);
    }
    await rest(120);
  }
  mark('answer'); await rest(5600); await p.click('text=See how it thought'); await p.waitForSelector('.gnode'); mark('graph'); await rest(2600);
  if (await p.locator('.gnode.new').count()) { await p.locator('.gnode.new').first().click(); await rest(500); mark('pair'); await rest(4800); await p.screenshot({ path: path.join(out, 'debugger.png') }); }
  await p.click('nav >> text=Check a model'); mark('check'); await rest(2400); await p.click('nav >> text=Settings'); mark('settings'); await rest(3000); mark('end'); await rest(300);
  const answer = await p.evaluate(() => [...document.querySelectorAll('.turn.answer')].at(-1).textContent); console.log(answer);
  await c.close(); const v = fs.readdirSync(out).find(f => f.endsWith('.webm') && f != 'web.webm'); fs.renameSync(path.join(out, v), path.join(out, 'web.webm')); fs.writeFileSync(path.join(out, 'web.json'), JSON.stringify(marks)); await b.close(); console.log('DONE');
})().catch(e => { console.log('FAIL', e.message.slice(0, 500)); process.exit(1); });
