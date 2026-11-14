import { chromium } from 'playwright-core';
import fs from 'fs';

const FPS = 30;
const DURATION = 20;
const N = FPS * DURATION;
fs.rmSync('frames', { recursive: true, force: true });
fs.mkdirSync('frames', { recursive: true });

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
page.on('pageerror', e => console.log('pageerror:', e.message));
await page.goto('http://127.0.0.1:5199/', { waitUntil: 'load' });
await page.waitForFunction('window.__ready === true', { timeout: 60000 });

for (let i = 0; i < N; i++) {
  const t = i / FPS;
  await page.evaluate(t => window.__seek(t), t);
  await page.waitForTimeout(20);
  await page.screenshot({
    path: `frames/帧_${String(i).padStart(6, '0')}.jpg`,
    type: 'jpeg',
    quality: 90,
  });
  if (i % 60 === 0) console.log('frame', i, '/', N);
}
await browser.close();
console.log('captured', N);
