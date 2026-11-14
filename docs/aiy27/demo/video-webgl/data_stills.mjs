import { chromium } from 'playwright-core';
import fs from 'fs';
fs.mkdirSync('data_stills', { recursive: true });
const browser = await chromium.launch({ executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless:true, args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--disable-gpu-sandbox','--window-size=1920,1080'] });
const page = await browser.newPage({ viewport:{width:1920,height:1080}, deviceScaleFactor:1 });
await page.addInitScript(()=>{ window.__capture = true; });
page.on('pageerror', e=>console.log('pageerror:', e.message));
await page.goto('http://127.0.0.1:5199/data.html', { waitUntil:'load' });
await page.waitForFunction('window.__ready === true', { timeout:60000 });
for (const t of [0.8, 4, 8, 12, 16, 19]) {
  await page.evaluate(t=>window.__seek(t), t);
  await page.waitForTimeout(120);
  await page.screenshot({ path:`data_stills/d_${String(t).padStart(4,'0')}.jpg`, type:'jpeg', quality:92 });
  console.log('still', t);
}
await browser.close();
