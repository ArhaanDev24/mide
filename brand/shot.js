// The Debugger picture for the website, from the run film.js just made: node brand/shot.js OUT.png
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1.5 }); await p.goto((process.env.SITE || 'http://127.0.0.1:8161') + '/#debug-page');
  await p.waitForSelector('.gnode.new'); await p.locator('.gnode.new').first().click(); await p.waitForTimeout(900); await p.screenshot({ path: process.argv[2] }); await b.close();
})();
