// The browser must send exactly what the Python library and the hardware-tested rig send.

import { test } from 'node:test';
import assert from 'node:assert/strict';

import { kitMessages, KitError, paramTable, parseKit, toHex } from '../kits.js';
import { repoJson, repoText } from './helpers.mjs';

const NORD_CHANNEL = 10;
const GOLDEN_KITS = ['E01-nin-crushed-909', 'E06-broken-machine'];
const table = paramTable(repoJson('data/nord_drum_3p/params.json'));

function fixtureKit(name) {
  return parseKit(repoText(`tests/fixtures/kits/${name}.yaml`));
}

for (const name of GOLDEN_KITS) {
  test(`applying ${name} sends the golden messages byte for byte`, () => {
    const golden = repoJson(`tests/fixtures/rig/apply-${name}.json`).messages;
    assert.deepEqual(kitMessages(fixtureKit(name), table, NORD_CHANNEL).map(toHex), golden);
  });
}

test('the MIDI channel sets the status byte', () => {
  const kit = parseKit('name: x\nkit:\n  delay rate: 0\n');
  const [message] = kitMessages(kit, table, 1);
  assert.equal(message[0], 0xb0);
});

test('a channel value is preceded by the CC 70 focus on its Nord channel', () => {
  const kit = parseKit('name: x\nchannels:\n  6:\n    pan: 0\n');
  const [focus] = kitMessages(kit, table, NORD_CHANNEL);
  assert.deepEqual(focus, [0xb9, 70, 127]);
});

test('an out-of-range value is refused with the channel and parameter named', () => {
  const kit = parseKit('name: x\nchannels:\n  2:\n    pan: 99\n');
  assert.throws(() => kitMessages(kit, table, NORD_CHANNEL), { name: 'Error', message: /channel 2, pan/ });
});

test('an unknown parameter is refused', () => {
  const kit = parseKit('name: x\nkit:\n  wobble: 1\n');
  assert.throws(() => kitMessages(kit, table, NORD_CHANNEL), KitError);
});

const nd2Table = paramTable(repoJson('data/nord_drum_2/params.json'));

test('a Nord Drum 2 kit sends the same messages as the Python library', () => {
  const kit = parseKit(repoText('tests/fixtures/nd2/nd2-test-kit.yaml'));
  const expected = repoJson('tests/fixtures/nd2/nd2-test-kit.messages.json').messages;
  assert.deepEqual(kitMessages(kit, nd2Table, NORD_CHANNEL).map(toHex), expected);
});

test('a kit names its device, a 3P kit by default', () => {
  assert.deepEqual([parseKit('name: x\n').device, parseKit('name: x\ndevice: nord-drum-2\n').device],
    ['nord-drum-3p', 'nord-drum-2']);
});
