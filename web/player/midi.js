// Web MIDI: find output ports and send a list of messages with a small gap, so the Nord keeps up.
// Chrome and Edge have Web MIDI; Safari and Firefox do not, and the page only plays previews there.

export const DEFAULT_MIDI_CHANNEL = 10;
export const MESSAGE_GAP_MS = 5;

export function hasWebMidi(nav) {
  return typeof nav?.requestMIDIAccess === 'function';
}

export async function midiOutputs(nav) {
  const access = await nav.requestMIDIAccess({ sysex: false });
  return [...access.outputs.values()];
}

export function wait(ms) {
  return new Promise((resolve) => { setTimeout(resolve, ms); });
}

export async function sendMessages(output, messages, { gapMs = MESSAGE_GAP_MS, sleep = wait } = {}) {
  for (const [index, message] of messages.entries()) {
    if (index > 0) await sleep(gapMs);
    output.send(message);
  }
  return messages.length;
}
