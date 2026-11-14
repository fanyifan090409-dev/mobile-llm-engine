import { chromium } from 'playwright-core';
import fs from 'fs';
fs.mkdirSync('film_stills',{recursive:true});
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--disable-gpu-sandbox','--window-size=1920,1080']});
const page=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
await page.addInitScript(()=>{window.__capture=true;});
page.on('pageerror',e=>console.log('PAGEERROR:',e.message));
page.on('console',m=>{if(m.type()==='error')console.log('CONSOLE:',m.text())});
await page.goto('http://127.0.0.1:5199/film.html',{waitUntil:'load'});
await page.waitForFunction('window.__ready === true',{timeout:60000});
for(const t of [2,16,28,34,41,50,80,103,110,120,132,145,158,168,190,220,230,245,258,270,280,300,330,340,355,370,390,410,420,432,442,452,458]){
  await page.evaluate(t=>window.__seek(t),t);
  await page.waitForTimeout(160);
  await page.screenshot({path:`film_stills/f_${String(t).padStart(3,'0')}.jpg`,type:'jpeg',quality:88});
}
await browser.close();
console.log('done');
