import { chromium } from 'playwright-core';
import fs from 'fs';
const FPS=30, DUR=460, N=FPS*DUR;
fs.mkdirSync('film_frames',{recursive:true});
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--disable-gpu-sandbox','--window-size=1920,1080']});
const page=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
await page.addInitScript(()=>{window.__capture=true;});
page.on('pageerror',e=>console.log('PAGEERROR:',e.message));
await page.goto('http://127.0.0.1:5199/film.html',{waitUntil:'load'});
await page.waitForFunction('window.__ready === true',null,{timeout:90000});
const t0=Date.now();
for(let i=0;i<N;i++){
  const t=i/FPS;
  const path=`film_frames/帧_${String(i).padStart(6,'0')}.jpg`;
  if(fs.existsSync(path)) continue;
  await page.evaluate(t=>window.__seek(t),t);
  await page.screenshot({path,type:'jpeg',quality:84});
  if(i%300===0) console.log(`frame ${i}/${N} t=${t.toFixed(1)} elapsed=${((Date.now()-t0)/60000).toFixed(1)}min`);
}
console.log('ALL DONE', ((Date.now()-t0)/60000).toFixed(1),'min');
await browser.close();
