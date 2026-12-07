#!/usr/bin/env node
// Native Node.js 22/24 only: local HTTP + CDP + FFmpeg, with deterministic seeking.
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

const HELP = `Usage:
  node scripts/render_cdp.mjs --project <dir> --out <mp4|stillsDir> [options]

  --project <dir>       Project root (default: process.cwd())
  --out <path>          Required; MP4 file or stills directory, relative to project
  --entry <file>        HTML entry relative to project (default: index.html)
  --fps <number>        Output frames per second (default: 30)
  --crf <number>        x264 CRF 0..51 (default: 16)
  --from <sec>          First video time, inclusive (default: 0)
  --to <sec>            End time, exclusive (default: page duration)
  --stills "1.0,5.5"    Export PNGs at these absolute page times instead of MP4
  --audio <wav>         Audio relative to project; trimmed from --from
  --width <pixels>      Viewport/output width (default: 1920)
  --height <pixels>     Viewport/output height (default: 1080)
  --screenshot         Force CDP screenshot (DOM / WebGL / mixed pages)
  --chrome <path>       Override Chrome/Edge (then CHROME_PATH, shared bin, scan)
  --ffmpeg <path>       Override FFmpeg (then FFMPEG_PATH, shared bin, PATH, scan)
  --help               Print help without starting any process

Page contract: __ready, optional __bootFailed, __SEEK__(t), __DURATION__.
Legacy: __ready, prepare(t), renderFrame(t), __total. Optional __canvas for 2D.
`;

function parseArgs(argv) {
  const args = { project: process.cwd(), entry: 'index.html', fps: 30, crf: 16, from: 0, to: null, width: 1920, height: 1080, screenshot: false };
  const values = new Set(['project', 'out', 'entry', 'fps', 'crf', 'from', 'to', 'stills', 'audio', 'width', 'height', 'chrome', 'ffmpeg']);
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i].replace(/^--/, '');
    if (argv[i] === '--screenshot') { args.screenshot = true; continue; }
    if (!argv[i].startsWith('--') || !values.has(key)) throw new Error(`Unknown argument: ${argv[i]}`);
    if (!argv[i + 1] || argv[i + 1].startsWith('--')) throw new Error(`Missing value for --${key}`);
    args[key] = argv[++i];
  }
  if (!args.out) throw new Error('--out is required (see --help)');
  for (const key of ['fps', 'crf', 'from', 'width', 'height', ...(args.to === null ? [] : ['to'])]) {
    args[key] = Number(args[key]);
    if (!Number.isFinite(args[key])) throw new Error(`--${key} must be finite`);
  }
  if (args.fps <= 0 || args.from < 0 || (args.to !== null && args.to <= args.from)) throw new Error('Require fps > 0 and 0 <= from < to');
  if (args.crf < 0 || args.crf > 51) throw new Error('--crf must be between 0 and 51');
  if (![args.width, args.height].every(n => Number.isInteger(n) && n > 0)) throw new Error('Width and height must be positive integers');
  if (args.stills !== undefined) {
    const parts = args.stills.split(',');
    if (parts.some(s => !s.trim())) throw new Error('--stills requires comma-separated nonnegative seconds');
    args.stills = parts.map(Number);
    if (!args.stills.length || args.stills.some(t => !Number.isFinite(t) || t < 0)) throw new Error('Invalid --stills time');
  } else {
    if (args.width % 2 || args.height % 2) throw new Error('MP4 yuv420p requires even width and height');
    if (path.extname(args.out).toLowerCase() !== '.mp4') throw new Error('--out must end in .mp4 for video');
  }
  args.project = fs.realpathSync(path.resolve(args.project));
  if (!fs.statSync(args.project).isDirectory()) throw new Error('--project must be a directory');
  args.out = path.resolve(args.project, args.out);
  if (args.audio) {
    args.audio = path.resolve(args.project, args.audio);
    if (!isFile(args.audio)) throw new Error(`Audio not found: ${args.audio}`);
    if (args.audio === args.out) throw new Error('Output must not overwrite the audio input');
  }
  const entry = path.resolve(args.project, args.entry);
  if (!inside(args.project, entry) || !isFile(entry) || !inside(args.project, fs.realpathSync(entry))) throw new Error('--entry must be an existing file inside --project');
  if (args.out === entry) throw new Error('Output must not overwrite the entry page');
  args.entry = path.relative(args.project, entry).split(path.sep).map(encodeURIComponent).join('/');
  return args;
}

function inside(root, target) {
  const relative = path.relative(root, target);
  return relative !== '..' && !relative.startsWith(`..${path.sep}`) && !path.isAbsolute(relative);
}
function isFile(candidate) { try { return fs.statSync(candidate).isFile(); } catch { return false; } }
function directories(root) {
  try { return fs.readdirSync(root, { withFileTypes: true }).filter(e => e.isDirectory()).map(e => path.join(root, e.name)).sort(); }
  catch { return []; }
}
function onPath(name) {
  if (!name) return null;
  if (isFile(name)) return path.resolve(name);
  if (name.includes('/') || name.includes('\\')) return null;
  const extensions = process.platform === 'win32' ? ['', ...(process.env.PATHEXT || '.EXE;.CMD;.BAT').split(';')] : [''];
  for (const directory of (process.env.PATH || '').split(path.delimiter).filter(Boolean)) {
    for (const extension of extensions) {
      const candidate = path.join(directory.replace(/^"|"$/g, ''), name + extension);
      if (isFile(candidate)) return candidate;
    }
  }
  return null;
}
function roots(project) {
  const found = new Set();
  for (const start of [project, process.cwd(), path.dirname(fileURLToPath(import.meta.url))]) {
    for (let root = path.resolve(start); ; root = path.dirname(root)) {
      found.add(root);
      if (root === path.dirname(root)) break;
    }
  }
  return [...found];
}
function findNested(root, filename, depth = 8) {
  if (depth < 0 || !fs.existsSync(root)) return null;
  const direct = path.join(root, filename);
  if (isFile(direct)) return direct;
  for (const child of directories(root)) {
    const found = findNested(child, filename, depth - 1);
    if (found) return found;
  }
  return null;
}
function findRemotionFfmpeg(projectDir, exeName) {
  const remotionDir = path.join(projectDir, 'node_modules', '@remotion');
  if (!fs.existsSync(remotionDir)) return null;
  for (const pkg of directories(remotionDir)) {
    if (!path.basename(pkg).startsWith('compositor-')) continue;
    const candidate = path.join(pkg, exeName);
    if (isFile(candidate)) return candidate;
  }
  return null;
}
function discover(kind, args) {
  const chrome = kind === 'chrome';
  const chromeBin = process.platform === 'win32' ? 'chrome-headless-shell.exe' : 'chrome-headless-shell';
  const ffmpegBin = process.platform === 'win32' ? 'ffmpeg.exe' : 'ffmpeg';
  const searchRoots = roots(args.project);
  const sharedBins = searchRoots.map((r) => path.join(r, '_shared', 'bin', chrome ? chromeBin : ffmpegBin));
  const candidates = chrome
    ? [args.chrome, process.env.CHROME_PATH, ...sharedBins]
    : [args.ffmpeg, process.env.FFMPEG_PATH, ...sharedBins, onPath('ffmpeg')];
  for (const candidate of candidates) {
    const found = candidate && onPath(candidate);
    if (found) return found;
  }
  const seen = new Set();
  for (const root of searchRoots) {
    for (const project of [root, ...directories(root)]) {
      if (seen.has(project)) continue;
      seen.add(project);
      const found = chrome
        ? findNested(path.join(project, 'node_modules', '.remotion', 'chrome-headless-shell'), chromeBin)
        : findRemotionFfmpeg(project, ffmpegBin);
      if (found && isFile(found)) return found;
    }
  }
  if (chrome) {
    const system = [];
    for (const base of [process.env.PROGRAMFILES, process.env['PROGRAMFILES(X86)'], process.env.LOCALAPPDATA].filter(Boolean)) {
      system.push(path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'), path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'));
    }
    system.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge');
    for (const name of ['chrome-headless-shell', 'google-chrome', 'chromium', 'chromium-browser', 'microsoft-edge', 'chrome', 'msedge']) system.push(onPath(name));
    for (const candidate of system) if (candidate && isFile(candidate)) return candidate;
  }
  throw new Error(`${chrome ? 'Chrome/Edge' : 'FFmpeg'} not found. Use --${kind} <executable> or ${chrome ? 'CHROME_PATH' : 'FFMPEG_PATH'}.`);
}

const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'application/javascript', '.mjs': 'application/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.wav': 'audio/wav', '.mp3': 'audio/mpeg', '.mp4': 'video/mp4', '.wasm': 'application/wasm' };
async function startServer(root) {
  const server = http.createServer((req, res) => {
    try {
      const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
      const target = path.resolve(root, pathname.replace(/^[/\\]+/, '') || 'index.html');
      if (!inside(root, target) || !isFile(target) || !inside(root, fs.realpathSync(target))) { res.writeHead(404).end('Not found'); return; }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(target).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
      const stream = fs.createReadStream(target);
      stream.on('error', () => res.destroy());
      stream.pipe(res);
    } catch { res.writeHead(400).end('Bad request'); }
  });
  try {
    await new Promise((resolve, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', resolve); });
    return server;
  } catch (error) { server.close(); throw error; }
}

function startProcess(executable, args, stdio = ['ignore', 'ignore', 'pipe']) {
  const child = spawn(executable, args, { stdio, windowsHide: true });
  const state = { child, done: false, tail: '', result: null };
  child.stderr?.on('data', chunk => { state.tail = (state.tail + chunk.toString()).slice(-8000); });
  state.completion = new Promise(resolve => {
    child.once('error', error => { state.done = true; state.result = { error }; resolve(state.result); });
    child.once('close', (code, signal) => { state.done = true; state.result = { code, signal }; resolve(state.result); });
  });
  // Keep EPIPE from becoming an uncaught exception; writePipe / completion report it.
  child.stdin?.on('error', () => {});
  return state;
}
function checkProcess(state, label) {
  if (state.done) throw new Error(`${label} exited: ${state.result?.error?.message || state.result?.code}\n${state.tail}`);
}
async function finishProcess(state, label) {
  const result = await state.completion;
  if (result.error || result.code !== 0) throw new Error(`${label} failed: ${result.error?.message || result.code}\n${state.tail}`);
}
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
async function stopProcess(state) {
  if (!state || state.done) return;
  state.child.kill();
  await Promise.race([state.completion, delay(1500)]);
  if (!state.done) { state.child.kill('SIGKILL'); await Promise.race([state.completion, delay(1500)]); }
}

class CDPClient {
  constructor(ws) {
    this.ws = ws;
    this.sequence = 0;
    this.pending = new Map();
    this.handlers = new Map();
    ws.addEventListener('message', event => {
      let message;
      try { message = JSON.parse(event.data); } catch { return; }
      const pending = this.pending.get(message.id);
      if (pending) {
        this.pending.delete(message.id);
        clearTimeout(pending.timer);
        if (message.error) pending.reject(new Error(message.error.message));
        else pending.resolve(message.result);
      } else if (message.method) this.handlers.get(message.method)?.(message.params);
    });
    ws.addEventListener('close', () => this.rejectPending('CDP connection closed'));
    ws.addEventListener('error', () => this.rejectPending('CDP connection error'));
  }
  rejectPending(reason) {
    for (const { reject, timer } of this.pending.values()) { clearTimeout(timer); reject(new Error(reason)); }
    this.pending.clear();
  }
  on(method, handler) { this.handlers.set(method, handler); }
  send(method, params = {}, timeout = 60000) {
    const id = ++this.sequence;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error(`CDP timeout: ${method}`)); }, timeout);
      this.pending.set(id, { resolve, reject, timer });
      try { this.ws.send(JSON.stringify({ id, method, params })); }
      catch (error) { clearTimeout(timer); this.pending.delete(id); reject(error); }
    });
  }
  async evaluate(expression) {
    const result = await this.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result?.value;
  }
  close() { this.rejectPending('CDP closed'); this.ws.close(); }
}
async function connectCDP(url) {
  const ws = new WebSocket(url);
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => { ws.close(); reject(new Error('CDP connection timeout')); }, 10000);
    ws.addEventListener('open', () => { clearTimeout(timer); resolve(); }, { once: true });
    ws.addEventListener('error', () => { clearTimeout(timer); reject(new Error('Cannot open CDP WebSocket')); }, { once: true });
  });
  return new CDPClient(ws);
}
async function devtoolsURL(profile, chrome, abort) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    abort.signal.throwIfAborted();
    checkProcess(chrome, 'Chrome');
    try {
      const port = Number(fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split(/\r?\n/)[0]);
      if (port > 0) {
        const response = await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.any([abort.signal, AbortSignal.timeout(1500)]) });
        const targets = await response.json();
        const page = targets.find(target => target.type === 'page' && target.webSocketDebuggerUrl);
        if (page) return page.webSocketDebuggerUrl;
      }
    } catch { /* Chrome may still be starting. */ }
    await delay(100);
  }
  throw new Error(`Timed out waiting for Chrome DevTools\n${chrome.tail}`);
}
async function writePipe(state, buffer) {
  checkProcess(state, 'FFmpeg');
  const stream = state.child.stdin;
  if (stream.destroyed) throw new Error(`FFmpeg input closed\n${state.tail}`);
  if (!stream.write(buffer)) {
    await Promise.race([
      once(stream, 'drain'),
      state.completion.then(() => { throw new Error(`FFmpeg stopped while writing\n${state.tail}`); }),
    ]);
  }
}

async function main() {
  if (process.argv.slice(2).includes('--help')) { console.log(HELP); return; }
  const args = parseArgs(process.argv.slice(2));
  const chromePath = discover('chrome', args);
  const ffmpegPath = args.stills ? null : discover('ffmpeg', args);
  console.log(`Project: ${args.project}\nChrome: ${chromePath}${ffmpegPath ? `\nFFmpeg: ${ffmpegPath}` : ''}`);
  const abort = new AbortController();
  let server, chrome, cdp, encoder, profile, renderTemp;
  const errors = [];
  const interrupt = () => {
    abort.abort(new Error('Render interrupted'));
    cdp?.close();
    if (encoder && !encoder.done) encoder.child.kill();
    if (chrome && !chrome.done) chrome.child.kill();
  };
  process.once('SIGINT', interrupt);
  process.once('SIGTERM', interrupt);
  try {
    server = await startServer(args.project);
    profile = fs.mkdtempSync(path.join(os.tmpdir(), 'render-cdp-chrome-'));
    chrome = startProcess(chromePath, [
      '--headless=new', '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0',
      `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check',
      '--hide-scrollbars', '--force-device-scale-factor=1', '--autoplay-policy=no-user-gesture-required',
      '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
      `--window-size=${args.width},${args.height}`, 'about:blank',
    ]);
    cdp = await connectCDP(await devtoolsURL(profile, chrome, abort));
    await cdp.send('Runtime.enable');
    await cdp.send('Page.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', { width: args.width, height: args.height, deviceScaleFactor: 1, mobile: false });
    cdp.on('Runtime.consoleAPICalled', params => {
      if (['error', 'warning'].includes(params.type)) {
        const text = params.args.map(arg => arg.value ?? arg.description ?? '').join(' ');
        console.error(`[page:${params.type}] ${text}`);
        if (params.type === 'error') errors.push(text);
      }
    });
    cdp.on('Runtime.exceptionThrown', params => {
      const text = params.exceptionDetails?.exception?.description || params.exceptionDetails?.text || 'Uncaught page exception';
      errors.push(text); console.error(`[page:error] ${text}`);
    });
    const url = `http://127.0.0.1:${server.address().port}/${args.entry}?render=1&w=${args.width}&h=${args.height}`;
    const navigation = await cdp.send('Page.navigate', { url });
    if (navigation.errorText) throw new Error(`Navigation failed: ${navigation.errorText}`);
    const deadline = Date.now() + 60000;
    let state;
    while (true) {
      abort.signal.throwIfAborted();
      checkProcess(chrome, 'Chrome');
      state = await cdp.evaluate(`({ready: window.__ready === true, failed: window.__bootFailed || null,
        modern: typeof window.__SEEK__ === 'function',
        legacy: typeof window.prepare === 'function' && typeof window.renderFrame === 'function',
        duration: typeof window.__SEEK__ === 'function' ? window.__DURATION__ : window.__total})`);
      if (state?.failed) throw new Error(`Page boot failed: ${state.failed}`);
      if (state?.ready) break;
      if (Date.now() > deadline) throw new Error('Timed out waiting for window.__ready === true');
      await delay(100);
    }
    if (!state.modern && !state.legacy) throw new Error('Missing __SEEK__(t) or legacy prepare(t) + renderFrame(t)');
    if (!Number.isFinite(state.duration) || state.duration <= 0) throw new Error('Page duration (__DURATION__ or __total) must be a finite positive number');
    args.to ??= state.duration;
    if (args.from >= args.to || args.to > state.duration + 1e-9) throw new Error(`Require 0 <= from < to <= page duration (${state.duration}s)`);
    if (args.stills?.some(t => t > state.duration)) throw new Error(`Still time exceeds page duration (${state.duration}s)`);
    console.log(`Ready: ${state.modern ? '__SEEK__' : 'legacy'} | duration ${state.duration}s | ${args.width}x${args.height} @ ${args.fps}fps`);
    let screenshot = args.screenshot;
    let modeLogged = false;
    const grab = async time => {
      abort.signal.throwIfAborted();
      if (errors.length) throw new Error(`Page errors: ${errors.join('\n')}`);
      await cdp.evaluate(`(async () => {
        ${state.modern ? `await window.__SEEK__(${time});` : `await window.prepare(${time}); await window.renderFrame(${time});`}
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      })()`);
      if (!screenshot) {
        const data = await cdp.evaluate(`(() => {
          const canvases = document.querySelectorAll('canvas');
          const canvas = window.__canvas || (canvases.length === 1 ? canvases[0] : null);
          try {
            if (!canvas || !canvas.width || !canvas.height || !canvas.getContext('2d')) return null;
            const url = canvas.toDataURL('image/png');
            return url.startsWith('data:image/png;base64,') ? url.slice(22) : null;
          } catch { return null; }
        })()`);
        if (data) {
          if (!modeLogged) { console.log('Capture: Canvas 2D direct PNG'); modeLogged = true; }
          return Buffer.from(data, 'base64');
        }
        screenshot = true;
        console.log('No readable 2D canvas; falling back to CDP screenshot');
      }
      if (!modeLogged) { console.log('Capture: CDP viewport screenshot'); modeLogged = true; }
      const result = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true, captureBeyondViewport: false, clip: { x: 0, y: 0, width: args.width, height: args.height, scale: 1 } });
      return Buffer.from(result.data, 'base64');
    };
    if (args.stills) {
      fs.mkdirSync(args.out, { recursive: true });
      for (let index = 0; index < args.stills.length; index++) {
        const time = args.stills[index];
        const target = path.join(args.out, `t${String(time).padStart(6, '0')}.png`);
        fs.writeFileSync(target, await grab(time));
        console.log(`Still ${index + 1}/${args.stills.length} @ ${time}s -> ${target}`);
      }
    } else {
      fs.mkdirSync(path.dirname(args.out), { recursive: true });
      renderTemp = fs.mkdtempSync(path.join(path.dirname(args.out), '.render-cdp-'));
      const video = path.join(renderTemp, 'video.mp4');
      encoder = startProcess(ffmpegPath, [
        '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-f', 'image2pipe',
        '-framerate', String(args.fps), '-c:v', 'png', '-i', 'pipe:0',
        '-an', '-vf', `scale=${args.width}:${args.height}`, '-c:v', 'libx264', '-preset', 'medium',
        '-crf', String(args.crf), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', video,
      ], ['pipe', 'ignore', 'pipe']);
      const count = Math.max(1, Math.ceil((args.to - args.from) * args.fps - 1e-9));
      const started = Date.now();
      for (let index = 0; index < count; index++) {
        await writePipe(encoder, await grab(args.from + index / args.fps));
        if (index % 60 === 0 || index === count - 1) console.log(`Frame ${index + 1}/${count} | ${((Date.now() - started) / 1000).toFixed(1)}s elapsed`);
      }
      encoder.child.stdin.end();
      await finishProcess(encoder, 'FFmpeg encoder');
      if (args.audio) {
        const muxed = path.join(renderTemp, 'muxed.mp4');
        encoder = startProcess(ffmpegPath, [
          '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-i', video,
          '-ss', String(args.from), '-i', args.audio,
          '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k',
          '-af', 'apad', '-t', String(count / args.fps), '-movflags', '+faststart', muxed,
        ]);
        await finishProcess(encoder, 'FFmpeg audio mux');
        fs.renameSync(muxed, args.out);
      } else fs.renameSync(video, args.out);
    }
    if (errors.length) throw new Error(`Page errors (${errors.length}): ${errors.join('\n')}`);
    console.log(`Done -> ${args.out}`);
  } finally {
    await stopProcess(encoder);
    if (cdp) {
      try { if (chrome && !chrome.done) await cdp.send('Browser.close', {}, 1500); } catch { /* Chrome may close its socket first. */ }
      cdp.close();
    }
    await stopProcess(chrome);
    if (server) { server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); }
    for (const directory of [profile, renderTemp].filter(Boolean)) {
      try { fs.rmSync(directory, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); }
      catch (error) { console.error(`Cleanup warning: ${directory}: ${error.message}`); }
    }
    process.removeListener('SIGINT', interrupt);
    process.removeListener('SIGTERM', interrupt);
  }
}

main().catch(error => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
