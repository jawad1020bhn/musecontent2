/* Thin capture host: serve a MotionSmith piece, seek it, screenshot, pipe to FFmpeg.
   No timeline, layout, asset selection, or creative logic lives here. */
import fs from 'node:fs/promises';
import {existsSync} from 'node:fs';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {createServer} from 'node:http';
import {createRequire} from 'node:module';
const require = createRequire(new URL('../.tools/node/package.json', import.meta.url));
const chromium = require('@sparticuz/chromium').default;
const puppeteer = require('puppeteer-core');

const args = process.argv.slice(2);
const value = key => { const index = args.indexOf(key); if (index < 0) throw new Error(`missing ${key}`); return args[index + 1]; };
const root = path.resolve(value('--root'));
const output = path.resolve(value('--out'));
const ffmpeg = value('--ffmpeg');
const first = Number(value('--first') || 0);
const last = Number(value('--last'));
const fps = Number(value('--fps') || 30);
const width = Number(value('--width') || 1080);
const height = Number(value('--height') || 1920);
const samples = process.env.MOTION_MAX_SAMPLES || '2';
if (!Number.isInteger(first) || !Number.isInteger(last) || last <= first) throw new Error('invalid frame range');
if (!existsSync(ffmpeg)) throw new Error(`ffmpeg missing: ${ffmpeg}`);
await fs.mkdir(path.dirname(output), {recursive: true});
const mime = {'.html':'text/html; charset=utf-8','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.svg':'image/svg+xml','.ttf':'font/ttf','.otf':'font/otf','.woff':'font/woff','.woff2':'font/woff2','.wav':'audio/wav','.mp3':'audio/mpeg','.m4a':'audio/mp4','.mp4':'video/mp4','.webm':'video/webm'};
const server = createServer(async (req, res) => {
  try {
    const pathname = decodeURIComponent(new URL(req.url, 'http://127.0.0.1').pathname);
    const file = path.resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname));
    if (!file.startsWith(root + path.sep)) { res.writeHead(403); res.end(); return; }
    const real = await fs.realpath(file);
    if (!real.startsWith(root + path.sep)) { res.writeHead(403); res.end(); return; }
    const bytes = await fs.readFile(real);
    res.writeHead(200, {'Content-Type': mime[path.extname(real).toLowerCase()] || 'application/octet-stream', 'Cache-Control':'no-store'});
    res.end(bytes);
  } catch { res.writeHead(404); res.end('Not found'); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;
const executablePath = await chromium.executablePath();
const browser = await puppeteer.launch({args: [...chromium.args, '--no-sandbox', '--disable-setuid-sandbox'], executablePath, headless: true});
let ff;
try {
  const page = await browser.newPage();
  await page.setViewport({width, height, deviceScaleFactor: 1});
  const errors = [];
  page.on('pageerror', error => errors.push(String(error)));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  await page.setRequestInterception(true);
  page.on('request', request => {
    const url = request.url();
    if (url.startsWith(`http://127.0.0.1:${port}/`)) request.continue(); else request.abort();
  });
  await page.goto(`http://127.0.0.1:${port}/index.html`, {waitUntil: 'load', timeout: 60000});
  await page.waitForFunction(() => typeof window.seek === 'function' && window.motionInitialized === true, {timeout: 60000});
  await page.evaluate(async () => { if (window.motionReady) await window.motionReady; });
  const config = await page.evaluate(() => window.motionConfig);
  const gpu = await page.evaluate(() => { const gl = document.createElement('canvas').getContext('webgl'); if (!gl) return {webgl:false}; const ext = gl.getExtension('WEBGL_debug_renderer_info'); return {webgl:true, renderer:ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)}; });
  const ffArgs = ['-hide_banner','-loglevel','warning','-n','-f','image2pipe','-vcodec','png','-framerate',String(fps),'-i','pipe:0','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-frames:v',String(last-first),output];
  ff = spawn(ffmpeg, ffArgs, {stdio:['pipe','ignore','pipe']});
  let ffError = '';
  ff.stderr.on('data', data => { ffError += data.toString(); });
  const finished = once(ff, 'close');
  const started = Date.now();
  for (let frame = first; frame < last; frame++) {
    await page.evaluate(async t => { await window.seek(t, true); }, (frame + 0.5) / fps);
    const png = await page.screenshot({type:'png', timeout:120000});
    if (!ff.stdin.write(png)) await once(ff.stdin, 'drain');
  }
  ff.stdin.end();
  const [code] = await finished;
  if (code !== 0) throw new Error(`ffmpeg exit ${code}: ${ffError}`);
  const report = {output, first_frame:first, last_frame_exclusive:last, frames:last-first, fps, width, height, samples, seconds_per_frame:(Date.now()-started)/1000/(last-first), config, gpu, page_errors:errors, chrome:executablePath};
  await fs.writeFile(output + '.host-report.json', JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify({ok:true, ...report}));
  if (errors.length) process.exitCode = 1;
} finally {
  if (ff && ff.exitCode === null) ff.kill();
  await browser.close();
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
}
