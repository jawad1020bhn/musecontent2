/* Installation capability probe: Chromium, WebGL, local fonts and a PNG proof.
   This is deliberately not a creative renderer and does not produce video. */
import fs from 'node:fs/promises';
import {existsSync} from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, '.tools/node/package.json'));
const chromiumModule = require('@sparticuz/chromium');
const chromium = chromiumModule.default || chromiumModule;
const puppeteer = require('puppeteer-core');
const output = path.resolve(process.argv[2] || path.join(ROOT, 'probes/chromium-proof.png'));
const fontFiles = [
  ['Archivo', path.join(ROOT, 'skills/motionsmith/templates/fonts/Archivo-VF.ttf')],
  ['Fraunces', path.join(ROOT, 'skills/motionsmith/templates/fonts/Fraunces-VF.ttf')],
  ['JetBrains Mono', path.join(ROOT, 'skills/motionsmith/templates/fonts/JetBrainsMono-VF.ttf')],
  ['Noto Sans Arabic', path.join(ROOT, 'library/assets/NotoSansArabic.ttf')],
];
let browser;
try {
  const missingFonts = fontFiles.filter(([, file]) => !existsSync(file)).map(([family]) => family);
  if (missingFonts.length || fontFiles.length !== 4) {
    throw new Error(`required font files missing: ${missingFonts.join(', ') || 'incomplete font inventory'}`);
  }
  await fs.mkdir(path.dirname(output), {recursive: true});
  const fontCss = await Promise.all(fontFiles.map(async ([family, file]) => {
    const bytes = await fs.readFile(file);
    return `@font-face{font-family:'${family}';src:url(data:font/ttf;base64,${bytes.toString('base64')}) format('truetype');font-weight:100 900;}`;
  }));
  const executablePath = await chromium.executablePath();
  browser = await puppeteer.launch({
    args: [...chromium.args, '--no-sandbox', '--disable-setuid-sandbox'],
    executablePath,
    headless: true,
  });
  const page = await browser.newPage();
  await page.setViewport({width: 1080, height: 1920, deviceScaleFactor: 1});
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(String(error)));
  await page.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>
    ${fontCss.join('\n')}
    html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#101014}
    #proof{display:block;width:1080px;height:1920px}
  </style></head><body><canvas id="proof" width="1080" height="1920"></canvas></body></html>`, {waitUntil: 'load'});
  const result = await page.evaluate(async families => {
    await document.fonts.ready;
    const loadedFonts = {};
    for (const family of families) {
      try {
        await document.fonts.load(`700 72px "${family}"`, 'INSTALL مرحبا 123');
        loadedFonts[family] = document.fonts.check(`700 72px "${family}"`, 'INSTALL');
      } catch (error) {
        loadedFonts[family] = false;
      }
    }
    const canvas = document.getElementById('proof');
    const context = canvas.getContext('2d');
    context.fillStyle = '#101014'; context.fillRect(0, 0, 1080, 1920);
    context.fillStyle = '#f4f1e8'; context.font = '700 72px Archivo, sans-serif';
    context.fillText('INSTALL PROBE 123', 80, 400);
    context.font = '700 72px "Noto Sans Arabic", sans-serif'; context.direction = 'rtl';
    context.fillText('مرحبا 123', 1000, 600);
    const arabicWidth = context.measureText('مرحبا 123').width;
    const glCanvas = document.createElement('canvas');
    const gl = glCanvas.getContext('webgl');
    const debug = gl && gl.getExtension('WEBGL_debug_renderer_info');
    const gpu = gl ? {
      webgl: true,
      version: gl.getParameter(gl.VERSION),
      renderer: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
    } : {webgl: false};
    return {gpu, arabic_measured_width: arabicWidth, loaded_fonts: loadedFonts};
  }, fontFiles.map(([family]) => family));
  await page.screenshot({path: output, type: 'png', fullPage: true});
  const screenshot = await fs.readFile(output);
  const ok = result.gpu.webgl && result.arabic_measured_width > 0 &&
    Object.values(result.loaded_fonts).every(Boolean) && pageErrors.length === 0 && screenshot.length > 0;
  console.log(JSON.stringify({
    ok, ...result, chrome: executablePath, screenshot: output,
    screenshot_sha256: (await import('node:crypto')).createHash('sha256').update(screenshot).digest('hex'),
    screenshot_bytes: screenshot.length, page_errors: pageErrors,
    requested_fonts: fontFiles.map(([family, file]) => ({family, file})),
  }, null, 2));
  if (!ok) process.exitCode = 1;
} catch (error) {
  console.log(JSON.stringify({ok: false, error: String(error.stack || error)}, null, 2));
  process.exitCode = 1;
} finally {
  if (browser) await browser.close();
}
