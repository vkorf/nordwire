// The player page in a fake document at phone and desktop width: it loads, lists kits, shows values, sends.

import { afterEach, beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';

import { startPlayer } from '../app.js';
import { kitMessages, paramTable, parseKit } from '../kits.js';
import { FakeAudio, FakeDocument } from './fake-dom.mjs';
import { repoJson, repoText } from './helpers.mjs';

const WIDTHS = [390, 1280];
const KIT_COUNT = repoJson('kits/index.json').length;
const table = paramTable(repoJson('data/nord_drum_3p/params.json'));
let consoleErrors;
let originalError;

beforeEach(() => {
  consoleErrors = [];
  originalError = console.error;
  console.error = (...args) => consoleErrors.push(args);
});

afterEach(() => {
  console.error = originalError;
});

function repoFetch(url) {
  const path = url.replace(/^(\.\.\/)+/, '');
  try {
    const text = repoText(path);
    return Promise.resolve({ ok: true, status: 200, text: async () => text });
  } catch {
    return Promise.resolve({ ok: false, status: 404, text: async () => '' });
  }
}

class FakeMidiOutput {
  constructor(name) { this.name = name; this.sent = []; }

  send(message) { this.sent.push(message); }
}

function webMidi(outputs) {
  return { requestMIDIAccess: async () => ({ outputs: new Map(outputs.map((output, i) => [String(i), output])) }) };
}

async function openPlayer({ width = 1280, navigator = {} } = {}) {
  const document = new FakeDocument();
  const root = document.createElement('section');
  root.setAttribute('data-root', '../../');
  const audio = new FakeAudio();
  const env = { document, navigator, fetch: repoFetch, createAudio: () => audio, sleep: async () => {},
    innerWidth: width };
  await startPlayer(root, env);
  return { root, audio };
}

async function settle() {
  await new Promise((resolve) => { setTimeout(resolve, 0); });
}

async function openKit(root, name) {
  root.find('button', name).click();
  await settle();
}

for (const width of WIDTHS) {
  test(`at ${width} px the page lists every kit without console errors`, async () => {
    const { root } = await openPlayer({ width });
    assert.deepEqual([root.find('tbody').children.length, consoleErrors], [KIT_COUNT, []]);
  });

  test(`at ${width} px opening a kit shows it without console errors`, async () => {
    const { root } = await openPlayer({ width });
    await openKit(root, 'broken machine');
    assert.deepEqual([root.find('h3').textContent, consoleErrors], ['broken machine', []]);
  });
}

test('the page markup holds the player root, its stylesheet and its module', () => {
  const html = repoText('web/player/index.html');
  assert.match(html, /data-nordwire-player[^>]*data-root="\.\.\/\.\.\/"[\s\S]*/);
  assert.match(html, /href="player\.css"[\s\S]*type="module" src="app\.js"/);
});

test('a style tab shows only that style', async () => {
  const { root } = await openPlayer();
  root.find('button', 'jazz').click();
  const styles = root.find('tbody').children.map((row) => row.children[1].textContent);
  assert.deepEqual([...new Set(styles)], ['jazz']);
});

test('the all tab shows every kit again', async () => {
  const { root } = await openPlayer();
  root.find('button', 'jazz').click();
  root.find('button', 'all').click();
  assert.equal(root.find('tbody').children.length, KIT_COUNT);
});

test('listen plays the kit preview', async () => {
  const { root, audio } = await openPlayer();
  const row = root.find('tbody').children.find((tr) => tr.textContent.startsWith('broken machine'));
  row.find('button', 'Listen').click();
  assert.deepEqual(audio.played, ['../../kits/industrial/broken-machine.mp3']);
});

test('listen twice stops the preview', async () => {
  const { root, audio } = await openPlayer();
  const row = root.find('tbody').children.find((tr) => tr.textContent.startsWith('broken machine'));
  row.find('button', 'Listen').click();
  row.find('button', 'Stop').click();
  assert.equal(audio.paused, true);
});

test('a kit without a preview says so instead of a button', async () => {
  const { root } = await openPlayer();
  const row = root.find('tbody').children.find((tr) => tr.textContent.startsWith('hypnotic industrial'));
  assert.equal(row.findAll('button', 'Listen').length, 0);
});

test('an open kit shows pad 1 values', async () => {
  const { root } = await openPlayer();
  await openKit(root, 'broken machine');
  assert.match(root.byClass('nw-pad-values').textContent, /^Pad 1.*tone waveA3/);
});

test('clicking a pad shows its values', async () => {
  const { root } = await openPlayer();
  await openKit(root, 'broken machine');
  root.find('button', 'Pad 3').click();
  assert.match(root.byClass('nw-pad-values').textContent, /^Pad 3.*tone waveF4/);
});

test('without Web MIDI a note replaces the send button', async () => {
  const { root } = await openPlayer({ navigator: {} });
  await openKit(root, 'broken machine');
  assert.equal(root.findAll('button', 'Send to Nord').length, 0);
});

test('without Web MIDI the page says what sending needs', async () => {
  const { root } = await openPlayer({ navigator: {} });
  await openKit(root, 'broken machine');
  assert.match(root.byClass('nw-note').textContent, /Chrome or Edge/);
});

async function sendToNord(outputs) {
  const { root } = await openPlayer({ navigator: webMidi(outputs) });
  await openKit(root, 'broken machine');
  root.find('button', 'Send to Nord').click();
  await settle();
  return root;
}

test('send to Nord sends the kit messages on channel 10', async () => {
  const output = new FakeMidiOutput('interface');
  await sendToNord([output]);
  const kit = parseKit(repoText('kits/industrial/broken-machine.yaml'));
  assert.deepEqual(output.sent, kitMessages(kit, table, 10));
});

test('after sending the page says the kit is not stored until STORE KIT', async () => {
  const root = await sendToNord([new FakeMidiOutput('interface')]);
  assert.match(root.byClass('nw-send').textContent, /STORE KIT/);
});

test('with several MIDI outputs nothing is sent before a port is picked', async () => {
  const outputs = [new FakeMidiOutput('one'), new FakeMidiOutput('two')];
  await sendToNord(outputs);
  assert.deepEqual(outputs.map((output) => output.sent.length), [0, 0]);
});

test('with no MIDI output the page says to connect one', async () => {
  const root = await sendToNord([]);
  assert.match(root.byClass('nw-send').textContent, /No MIDI output found/);
});
