// The kit player: browse the kit library by style, hear previews, read a kit's values per pad,
// and send a kit to a Nord Drum 3P over Web MIDI. Builds itself inside [data-nordwire-player].

import { kitMessages, kitsOfStyle, NORD_CHANNELS, paramTable, parseKit, styleNames, valuesByPart } from './kits.js';
import { DEFAULT_MIDI_CHANNEL, hasWebMidi, midiOutputs, sendMessages, wait } from './midi.js';

const STORE_KIT_NOTE = 'Nothing is stored until you press STORE KIT on the Nord.';
const NO_WEB_MIDI_NOTE = 'Sending a kit needs Web MIDI: open this page in Chrome or Edge with a MIDI interface '
  + 'connected to the Nord. Listening and reading the values work in any browser.';

// ---- Small DOM helpers

function element(doc, tag, { className, text, attrs = {} } = {}, children = []) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = String(text);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, String(value));
  node.append(...children);
  return node;
}

function button(doc, label, onClick, className) {
  const node = element(doc, 'button', { className, text: label, attrs: { type: 'button' } });
  node.addEventListener('click', onClick);
  return node;
}

// ---- Views

function skeleton(doc) {
  const parts = {
    styles: element(doc, 'div', { className: 'nw-tabs', attrs: { role: 'tablist', 'aria-label': 'Styles' } }),
    rows: element(doc, 'tbody'),
    detail: element(doc, 'section', { className: 'nw-detail', attrs: { 'aria-live': 'polite' } }),
    status: element(doc, 'p', { className: 'nw-status', attrs: { role: 'status' } }),
  };
  const head = element(doc, 'tr', {}, [
    element(doc, 'th', { text: 'Kit' }), element(doc, 'th', { className: 'nw-style', text: 'Style' }),
    element(doc, 'th', { text: 'Tempo' }), element(doc, 'th', { className: 'nw-listen', text: 'Preview' }),
  ]);
  const table = element(doc, 'table', { className: 'nw-kits' }, [element(doc, 'thead', {}, [head]), parts.rows]);
  parts.detail.hidden = true;
  parts.view = element(doc, 'div', { className: 'nw-player-body' }, [
    parts.styles, parts.status, element(doc, 'div', { className: 'nw-layout' }, [table, parts.detail]),
  ]);
  return parts;
}

function styleTab(doc, label, selected, onClick) {
  const tab = button(doc, label, onClick, selected ? 'nw-tab nw-on' : 'nw-tab');
  tab.setAttribute('role', 'tab');
  tab.setAttribute('aria-selected', String(selected));
  return tab;
}

function partList(doc, title, values) {
  const items = values.map(({ name, value }) => element(doc, 'div', { className: 'nw-value' }, [
    element(doc, 'dt', { text: name }), element(doc, 'dd', { text: value }),
  ]));
  return element(doc, 'div', { className: 'nw-part' }, [
    element(doc, 'h4', { text: title }), element(doc, 'dl', {}, items),
  ]);
}

function valueGroups(doc, values, table) {
  const groups = [...valuesByPart(values, table)].map(([part, list]) => partList(doc, part, list));
  return element(doc, 'div', { className: 'nw-parts' }, groups);
}

// ---- The player

class Player {
  constructor(root, env) {
    this.root = root;
    this.env = env;
    this.doc = env.document;
    this.base = root.getAttribute('data-root') ?? '../../';
    this.audio = env.createAudio();
    this.audio.addEventListener('ended', () => this.stopPreview());
    this.playingPreview = null;
    this.style = null;
    this.parts = skeleton(this.doc);
  }

  async start() {
    this.root.replaceChildren(this.parts.view);
    this.parts.status.textContent = 'Loading kits...';
    const [index, paramsDocument] = await Promise.all([
      this.fetchJson('kits/index.json'), this.fetchJson('data/nord_drum_3p/params.json'),
    ]);
    this.index = index;
    this.table = paramTable(paramsDocument);
    this.parts.status.textContent = '';
    this.showStyles();
    this.showRows();
  }

  async fetchText(path) {
    const response = await this.env.fetch(this.base + path);
    if (!response.ok) throw new Error(`could not load ${path} (${response.status})`);
    return response.text();
  }

  async fetchJson(path) {
    return JSON.parse(await this.fetchText(path));
  }

  pickStyle(style) {
    this.style = style;
    this.showStyles();
    this.showRows();
  }

  showStyles() {
    const tabs = [null, ...styleNames(this.index)].map((style) =>
      styleTab(this.doc, style ?? 'all', style === this.style, () => this.pickStyle(style)));
    this.parts.styles.replaceChildren(...tabs);
  }

  showRows() {
    this.parts.rows.replaceChildren(...kitsOfStyle(this.index, this.style).map((entry) => this.kitRow(entry)));
  }

  kitRow(entry) {
    const doc = this.doc;
    const open = button(doc, entry.name, () => this.reportErrors(this.openKit(entry)), 'nw-kit-name');
    const listen = entry.preview
      ? button(doc, 'Listen', () => this.togglePreview(entry, listen), 'nw-btn-line')
      : element(doc, 'span', { className: 'nw-muted', text: 'no preview' });
    return element(doc, 'tr', {}, [
      element(doc, 'td', {}, [open]), element(doc, 'td', { className: 'nw-style', text: entry.style }),
      element(doc, 'td', { text: entry.tempo ?? '' }), element(doc, 'td', { className: 'nw-listen' }, [listen]),
    ]);
  }

  togglePreview(entry, control) {
    const wasPlaying = this.playingPreview?.entry === entry;
    this.stopPreview();
    if (wasPlaying) return;
    this.audio.src = `${this.base}kits/${entry.preview}`;
    this.playingPreview = { entry, control };
    control.textContent = 'Stop';
    this.reportErrors(this.audio.play());
  }

  stopPreview() {
    if (!this.playingPreview) return;
    this.audio.pause();
    this.playingPreview.control.textContent = 'Listen';
    this.playingPreview = null;
  }

  async openKit(entry) {
    const kit = parseKit(await this.fetchText(`kits/${entry.file}`));
    this.showKit(kit, entry);
  }

  showKit(kit, entry) {
    const doc = this.doc;
    const facts = [entry.style, kit.tempoBpm && `${kit.tempoBpm} bpm`, kit.slot && `made for slot ${kit.slot}`];
    this.padValues = element(doc, 'div', { className: 'nw-pad-values' });
    this.pads = element(doc, 'div', { className: 'nw-pads' });
    const device = element(doc, 'div', { className: 'nw-device' }, [
      element(doc, 'div', { className: 'nw-strip' }, [element(doc, 'b', { text: kit.slot ?? '--' })]), this.pads,
    ]);
    this.parts.detail.replaceChildren(
      element(doc, 'h3', { className: 'nw-detail-name', text: kit.name }),
      element(doc, 'p', { className: 'nw-muted', text: facts.filter(Boolean).join(', ') }),
      device, this.padValues,
      element(doc, 'h4', { className: 'nw-kit-wide', text: 'Kit-wide' }),
      valueGroups(doc, kit.kitWide, this.table),
      this.sendPanel(kit),
    );
    this.parts.detail.hidden = false;
    this.showPad(kit, kit.channels[0]?.channel ?? 1);
    this.parts.detail.scrollIntoView({ block: 'nearest' });
  }

  showPad(kit, channel) {
    const doc = this.doc;
    const pads = NORD_CHANNELS.map((pad) => {
      const node = button(doc, `Pad ${pad}`, () => this.showPad(kit, pad), pad === channel ? 'nw-pad nw-on' : 'nw-pad');
      node.setAttribute('aria-pressed', String(pad === channel));
      return node;
    });
    this.pads.replaceChildren(...pads);
    const values = kit.channels.find((entry) => entry.channel === channel)?.values ?? {};
    this.padValues.replaceChildren(
      element(doc, 'h4', { text: `Pad ${channel}` }), valueGroups(doc, values, this.table));
  }

  sendPanel(kit) {
    const doc = this.doc;
    if (!hasWebMidi(this.env.navigator)) {
      return element(doc, 'p', { className: 'nw-note', text: NO_WEB_MIDI_NOTE });
    }
    const port = element(doc, 'select', { attrs: { 'aria-label': 'MIDI output port' } }, [
      element(doc, 'option', { text: 'found on first send', attrs: { value: '' } }),
    ]);
    const channel = element(doc, 'input', {
      attrs: { type: 'number', min: 1, max: 16, value: DEFAULT_MIDI_CHANNEL, 'aria-label': 'MIDI channel' },
    });
    const status = element(doc, 'p', { className: 'nw-muted', attrs: { role: 'status' } });
    const controls = { port, channel, status, outputs: [] };
    const send = button(doc, 'Send to Nord', () => this.reportErrors(this.sendKit(kit, controls)), 'nw-btn');
    return element(doc, 'div', { className: 'nw-send' }, [
      element(doc, 'label', { text: 'Port' }, [port]), element(doc, 'label', { text: 'Channel' }, [channel]),
      send, status,
    ]);
  }

  async findPorts(controls) {
    controls.outputs = await midiOutputs(this.env.navigator);
    const options = controls.outputs.map((output, index) => element(this.doc, 'option', {
      text: output.name, attrs: { value: index },
    }));
    controls.port.replaceChildren(...options);
  }

  async sendKit(kit, controls) {
    if (!controls.outputs.length) {
      await this.findPorts(controls);
      if (controls.outputs.length > 1) {
        controls.status.textContent = 'Pick the port that reaches the Nord, then press Send to Nord again.';
        return;
      }
    }
    const output = controls.outputs[Number(controls.port.value)];
    if (!output) {
      controls.status.textContent = 'No MIDI output found. Connect a MIDI interface to the Nord and try again.';
      return;
    }
    const messages = kitMessages(kit, this.table, Number(controls.channel.value) || DEFAULT_MIDI_CHANNEL);
    controls.status.textContent = `Sending ${messages.length} messages to ${output.name}...`;
    await sendMessages(output, messages, { sleep: this.env.sleep });
    controls.status.textContent = `Sent ${kit.name} to ${output.name}. ${STORE_KIT_NOTE}`;
  }

  async reportErrors(promise) {
    try {
      await promise;
    } catch (error) {
      this.parts.status.textContent = `Something went wrong: ${error.message}`;
    }
  }
}

export async function startPlayer(root, env) {
  const player = new Player(root, env);
  await player.reportErrors(player.start());
  return player;
}

function browserEnvironment() {
  return {
    document: globalThis.document,
    navigator: globalThis.navigator,
    fetch: (url) => globalThis.fetch(url),
    createAudio: () => new globalThis.Audio(),
    sleep: wait,
  };
}

const pageRoot = globalThis.document?.querySelector('[data-nordwire-player]');
if (pageRoot) startPlayer(pageRoot, browserEnvironment());
