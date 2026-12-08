// The player page in headless Chrome at phone, tablet and desktop width: no failed requests, no console errors,
// no horizontal scroll. The server serves the repo root, as scripts/serve_web.py does.
// Skipped when no Chrome or Chromium is installed; the fake-document tests in app.test.mjs always run.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { extname, join, normalize } from 'node:path';

import { REPO_ROOT } from './helpers.mjs';

const CHROME_PATHS = [
  process.env.CHROME_PATH,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
].filter(Boolean);
const CHROME = CHROME_PATHS.find((path) => existsSync(path));
const CONTENT_TYPES = {
  '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.mp3': 'audio/mpeg', '.yaml': 'text/yaml',
};
const WIDTHS = [390, 768, 1280];

function serveRepo() {
  const server = createServer((request, response) => {
    const path = normalize(decodeURIComponent(new URL(request.url, 'http://x').pathname)).replace(/^(\.\.[/\\])+/, '');
    const file = path.endsWith('/') ? `${path}index.html` : path;
    try {
      const body = readFileSync(join(REPO_ROOT, file));
      response.writeHead(200, { 'content-type': CONTENT_TYPES[extname(file)] ?? 'text/plain' }).end(body);
    } catch {
      response.writeHead(404).end();
    }
  });
  return new Promise((resolve) => { server.listen(0, '127.0.0.1', () => resolve(server)); });
}

function launchChrome(profile) {
  const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--disable-gpu', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  const endpoint = new Promise((resolve, reject) => {
    let log = '';
    chrome.stderr.on('data', (chunk) => {
      log += chunk;
      const match = /DevTools listening on (ws:\/\/\S+)/.exec(log);
      if (match) resolve(match[1]);
    });
    chrome.on('exit', () => reject(new Error(`Chrome exited: ${log}`)));
  });
  return { chrome, endpoint };
}

class DevTools {
  constructor(socket) {
    this.socket = socket;
    this.nextId = 1;
    this.pending = new Map();
    this.events = [];
    socket.addEventListener('message', ({ data }) => this.receive(JSON.parse(data)));
  }

  static async connect(url) {
    const socket = new WebSocket(url);
    await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
    return new DevTools(socket);
  }

  receive(message) {
    if (message.id && this.pending.has(message.id)) {
      this.pending.get(message.id)(message);
      this.pending.delete(message.id);
    } else if (message.method) {
      this.events.push(message);
    }
  }

  async call(method, params = {}, sessionId = undefined) {
    const id = this.nextId++;
    const reply = new Promise((resolve) => { this.pending.set(id, resolve); });
    this.socket.send(JSON.stringify({ id, method, params, sessionId }));
    const message = await reply;
    if (message.error) throw new Error(`${method}: ${message.error.message}`);
    return message.result;
  }
}

async function evaluate(devtools, sessionId, expression) {
  const { result } = await devtools.call('Runtime.evaluate', { expression, returnByValue: true }, sessionId);
  return result.value;
}

async function waitFor(check, timeoutMs = 10000) {
  const until = Date.now() + timeoutMs;
  while (Date.now() < until) {
    if (await check()) return;
    await new Promise((resolve) => { setTimeout(resolve, 50); });
  }
  throw new Error('timed out waiting for the page');
}

function errorsOf(events) {
  return events.filter(({ method, params }) => method === 'Runtime.exceptionThrown'
    || (method === 'Runtime.consoleAPICalled' && params.type === 'error')
    || (method === 'Log.entryAdded' && params.entry.level === 'error'))
    .map(({ params }) => JSON.stringify(params).slice(0, 300));
}

function failedRequestsOf(events) {
  return events.filter(({ method, params }) => method === 'Network.responseReceived' && params.response.status >= 400)
    .map(({ params }) => `${params.response.status} ${params.response.url}`);
}

async function pageReport(devtools, url, width) {
  const { targetId } = await devtools.call('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await devtools.call('Target.attachToTarget', { targetId, flatten: true });
  for (const domain of ['Runtime', 'Log', 'Page', 'Network']) await devtools.call(`${domain}.enable`, {}, sessionId);
  await devtools.call('Emulation.setDeviceMetricsOverride',
    { width, height: 900, deviceScaleFactor: 1, mobile: width < 800 }, sessionId);
  await devtools.call('Page.navigate', { url }, sessionId);
  await waitFor(async () => (await evaluate(devtools, sessionId, "document.querySelectorAll('tbody tr').length")) > 0);
  await evaluate(devtools, sessionId, "document.querySelector('.nw-kit-name').click()");
  await waitFor(async () => evaluate(devtools, sessionId, "!document.querySelector('.nw-detail').hidden"));
  const overflow = await evaluate(devtools, sessionId,
    'document.documentElement.scrollWidth - document.documentElement.clientWidth');
  const pageEvents = devtools.events.filter((event) => event.sessionId === sessionId);
  await devtools.call('Target.closeTarget', { targetId });
  return { overflow, errors: errorsOf(pageEvents), failedRequests: failedRequestsOf(pageEvents) };
}

test('the page in headless Chrome', { skip: !CHROME && 'no Chrome or Chromium installed', timeout: 60000 }, async (t) => {
  const server = await serveRepo();
  const profile = mkdtempSync(join(tmpdir(), 'nordwire-chrome-'));
  const { chrome, endpoint } = launchChrome(profile);
  try {
    const devtools = await DevTools.connect(await endpoint);
    const url = `http://127.0.0.1:${server.address().port}/web/player/`;
    for (const width of WIDTHS) {
      await t.test(`at ${width} px loads a kit with no failed requests, no console errors and no horizontal scroll`, async () => {
        assert.deepEqual(await pageReport(devtools, url, width), { overflow: 0, errors: [], failedRequests: [] });
      });
    }
    devtools.socket.close();
  } finally {
    const exited = once(chrome, 'exit');
    chrome.kill();
    await exited;
    server.close();
    rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
  }
});
