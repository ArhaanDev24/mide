// The browser half: the web chat that the recorded terminal session just started. Real model, nothing staged.
// node brand/howto/web.js OUT_DIR
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const out = process.argv[2], site = process.env.SITE || 'http://127.0.0.1:8000';
(async () => {
  const b = await chromium.launch(), size = { width: 1280, height: 760 }, c = await b.newContext({ viewport: size, recordVideo: { dir: out, size } }), p = await c.newPage(), t0 = Date.now(), marks = [];
  const mark = (name, fast) => { marks.push([(Date.now() - t0) / 1000, name, !!fast]); console.log(name); }, rest = ms => p.waitForTimeout(ms), busy = async () => await p.locator('#send').textContent() != 'Send';
  await p.goto(site); await p.waitForSelector('#text:visible', { timeout: 300000 }); await rest(500); mark('open'); await rest(2200);
  await p.click('#folder'); mark('folder'); await rest(500); await p.locator('#folderpath').pressSequentially('~/bike-shop', { delay: 70 }); await rest(500); await p.click('#folderopen'); await p.waitForSelector('#folderon:visible'); await rest(1800);
  mark('ask'); await p.locator('#text').pressSequentially('Compare bike sales in the first and second quarter, and tell me what to do next.', { delay: 32 }); await rest(500); await p.click('#send');
  mark('think', true); let asked = 0, cut = false;
  while (await busy()) {
    if (!cut && await p.locator('.node.gone').count()) { cut = true; mark('cut'); await rest(4200); mark('again', true); }
    if (await p.locator('.fork').count() && await p.isEnabled('.fork .main')) { mark(asked++ ? 'more' : 'split'); await rest(asked > 1 ? 1800 : 5200); await p.click('.fork .main'); mark(asked > 1 ? 'again' : 'bridge', asked > 1); if (asked == 1) { await rest(2600); mark('again', true); } }
    else if (!asked && await p.locator('.node.bad').count() && marks.at(-1)[1] == 'think') { mark('flag'); await rest(3600); mark('prepare', true); }
    await rest(150);
  }
  mark('answer'); await rest(5200); await p.click('nav >> text=Debugger'); await p.waitForSelector('.gnode'); mark('graph'); await rest(2600);
  const swapped = await p.locator('.gnode.got.new').count() ? '.gnode.got.new' : '.gnode.new';
  if (await p.locator(swapped).count()) { await p.locator(swapped).last().click(); mark(swapped.includes('got') ? 'diff' : 'pair'); await rest(5200); }
  await p.click('nav >> text=Check a model'); mark('check'); await rest(2800); await p.click('nav >> text=Settings'); mark('settings'); await rest(3600); mark('end'); await rest(300);
  await c.close(); const v = fs.readdirSync(out).find(f => f.endsWith('.webm') && f != 'web.webm'); fs.renameSync(path.join(out, v), path.join(out, 'web.webm')); fs.writeFileSync(path.join(out, 'web.json'), JSON.stringify(marks)); await b.close();
})().catch(e => { console.log('FAIL', e.message.slice(0, 500)); process.exit(1); });
