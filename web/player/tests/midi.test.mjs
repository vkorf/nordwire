import { test } from 'node:test';
import assert from 'node:assert/strict';

import { hasWebMidi, sendMessages } from '../midi.js';

class FakeOutput {
  constructor() { this.sent = []; this.clock = 0; }

  send(message) { this.sent.push({ at: this.clock, message }); }
}

function fakeSleep(output) {
  return async (ms) => { output.clock += ms; };
}

test('messages go out in order', async () => {
  const output = new FakeOutput();
  await sendMessages(output, [[0xb9, 70, 0], [0xb9, 15, 85]], { sleep: fakeSleep(output) });
  assert.deepEqual(output.sent.map(({ message }) => message), [[0xb9, 70, 0], [0xb9, 15, 85]]);
});

test('a small gap separates the messages', async () => {
  const output = new FakeOutput();
  await sendMessages(output, [[1], [2], [3]], { gapMs: 5, sleep: fakeSleep(output) });
  assert.deepEqual(output.sent.map(({ at }) => at), [0, 5, 10]);
});

test('a browser with requestMIDIAccess has Web MIDI', () => {
  assert.equal(hasWebMidi({ requestMIDIAccess: async () => ({}) }), true);
});

test('a browser without requestMIDIAccess has no Web MIDI', () => {
  assert.equal(hasWebMidi({}), false);
});
