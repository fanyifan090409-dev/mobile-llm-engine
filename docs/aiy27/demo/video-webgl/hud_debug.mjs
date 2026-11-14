import { chromium } from 'playwright-core';
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--disable-gpu-sandbox','--window-size=1920,1080']});
const page=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
await page.addInitScript(()=>{window.__capture=true;});
page.on('pageerror',e=>console.log('PAGEERROR:',e.message));
await page.goto('http://127.0.0.1:5199/film.html',{waitUntil:'load'});
await page.waitForFunction('window.__ready === true',null,{timeout:60000});
for (const t of [50,110,230,340,410,450]){
  const r=await page.evaluate(t=>{window.__seek(t);return {t, txt:document.getElementById('hud-ch').textContent, html:document.getElementById('hud-ch').innerHTML, ch:document.getElementById('ch-kicker').textContent, dur:window.__duration};},t);
  console.log(JSON.stringify(r));
}
await browser.close();
