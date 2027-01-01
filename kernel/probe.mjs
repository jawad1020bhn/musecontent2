/* Capability probe only: Chromium launch, WebGL renderer, font shaping and screenshot. */
import fs from 'node:fs/promises';
import {createRequire} from 'node:module';
const require = createRequire(new URL('../.tools/node/package.json', import.meta.url));
const chromium = require('@sparticuz/chromium').default;
const puppeteer = require('puppeteer-core');
const executablePath = await chromium.executablePath();
const browser = await puppeteer.launch({args:[...chromium.args,'--no-sandbox','--disable-setuid-sandbox'],executablePath,headless:true});
try {
  const page = await browser.newPage();
  await page.setViewport({width:1080,height:1920,deviceScaleFactor:1});
  const result = await page.evaluate(async () => {
    const canvas = document.createElement('canvas'); canvas.width=1080; canvas.height=1920; document.body.appendChild(canvas);
    const gl = canvas.getContext('webgl');
    const dbg = gl && gl.getExtension('WEBGL_debug_renderer_info');
    const gpu = gl ? {webgl:true,version:gl.getParameter(gl.VERSION),renderer:dbg?gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)} : {webgl:false};
    const fontCanvas = document.createElement('canvas'); fontCanvas.width=1080; fontCanvas.height=1920;
    const ctx = fontCanvas.getContext('2d');
    ctx.fillStyle='#111';ctx.fillRect(0,0,1080,1920);ctx.fillStyle='#fff';ctx.font='700 72px sans-serif';ctx.direction='rtl';ctx.fillText('مرحبا 123',80,400);
    return {gpu,arabic_measured_width:ctx.measureText('مرحبا 123').width};
  });
  await page.evaluate(() => { document.body.style.margin='0'; });
  await page.screenshot({path:process.argv[2] || '/tmp/arena-font-probe.png'});
  console.log(JSON.stringify({ok:result.gpu.webgl && result.arabic_measured_width>0,...result,chrome:executablePath}));
} finally { await browser.close(); }
