import { chromium } from 'playwright-core';
import fs from 'fs';

const OUT = 'stills';
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  headless: true,
  args: [
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
    '--no-sandbox',
    '--disable-gpu-sandbox',
    '--window-size=1920,1080',
  ],
});
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
await page.addInitScript(() => { window.__capture = true; });
page.on('console', m => { if (m.type() === 'error') console.log('console:', m.text()); });
page.on('pageerror', e => console.log('pageerror:', e.message));
await page.goto('http://127.0.0.1:5199/', { waitUntil: 'load' });
await page.waitForFunction('window.__ready === true', { timeout: 60000 });
const times = [0.6, 2.5, 4.9, 6.6, 8.2, 9.8, 11.2, 13.2, 14.8, 16.2, 17.6, 19.0];
for (const t of times) {
  await page.evaluate(t => window.__seek(t), t);
  await page.waitForTimeout(120);
  await page.screenshot({ path: `${OUT}/${String(t).padStart(4, '0')}.jpg`, type: 'jpeg', quality: 92 });
  console.log('still', t);
}
await browser.close();
