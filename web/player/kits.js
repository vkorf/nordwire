// Nord Drum 3P kits in the browser: read the kit YAML format and turn a kit into the MIDI that sets it.
// Mirrors src/nordwire/kit.py and params.py; the golden test keeps the messages byte for byte equal.
// MIDI only edits the kit loaded on the Nord. Keeping it in a slot is STORE KIT on the device.

export const NORD_CHANNELS = [1, 2, 3, 4, 5, 6];
const CONTROL_CHANGE = 0xb0;

export class KitFormatError extends Error {}
export class KitError extends Error {}

// ---- YAML subset: nested mappings of scalars, comments, quoted strings. Enough for kit files, nothing more.

const MAPPING_LINE = /^( *)([^\s:#"'][^:#]*?|"[^"]*"|'[^']*'):(?:\s+(.*))?$/;

function withoutComment(line) {
  let quote = null;
  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];
    if (quote) {
      if (char === quote) quote = null;
    } else if (char === '"' || char === "'") {
      quote = char;
    } else if (char === '#' && (i === 0 || /\s/.test(line[i - 1]))) {
      return line.slice(0, i);
    }
  }
  return line;
}

function unquote(text) {
  if (text.startsWith('"')) return JSON.parse(text);
  return text.slice(1, -1).replaceAll("''", "'");
}

export function parseScalar(text) {
  const value = text.trim();
  if (/^"(?:[^"\\]|\\.)*"$/.test(value) || /^'(?:[^']|'')*'$/.test(value)) return unquote(value);
  if (/^[-+]?\d+$/.test(value)) return Number.parseInt(value, 10);
  if (/^[-+]?(\d+\.\d*|\.\d+)$/.test(value)) return Number.parseFloat(value);
  if (/^["'[{|>&*!]/.test(value)) throw new KitFormatError(`unsupported YAML value: ${value}`);
  return value;
}

function meaningfulLines(text) {
  return text.split(/\r?\n/)
    .map((raw, index) => ({ number: index + 1, body: withoutComment(raw).trimEnd() }))
    .filter((line) => line.body.trim() !== '');
}

function parseLine(line) {
  const match = MAPPING_LINE.exec(line.body);
  if (!match) throw new KitFormatError(`line ${line.number}: expected 'key: value', got '${line.body.trim()}'`);
  const [, indent, rawKey, rawValue] = match;
  const key = /^["']/.test(rawKey) ? unquote(rawKey) : rawKey.trim();
  return { number: line.number, indent: indent.length, key, value: rawValue };
}

// Entries are kept as [key, value] pairs so channel keys stay in file order, as Python's dict keeps them.
function buildMappings(lines) {
  const root = [];
  const open = [{ indent: -1, entries: root }];
  for (const line of lines) {
    while (line.indent <= open.at(-1).indent) open.pop();
    const parent = open.at(-1);
    if (parent.childIndent !== undefined && line.indent !== parent.childIndent) {
      throw new KitFormatError(`line ${line.number}: indentation does not match the lines above`);
    }
    parent.childIndent = line.indent;
    if (line.value === undefined) {
      const entries = [];
      parent.entries.push([line.key, entries]);
      open.push({ indent: line.indent, entries });
    } else {
      parent.entries.push([line.key, parseScalar(line.value)]);
    }
  }
  return root;
}

export function parseYamlEntries(text) {
  return buildMappings(meaningfulLines(text).map(parseLine));
}

// ---- Kits

export const DEFAULT_DEVICE = 'nord-drum-3p';
const KIT_KEYS = ['name', 'device', 'slot', 'tempo_bpm', 'style', 'notes', 'channels', 'kit'];

function asObject(entries) {
  return Array.isArray(entries) ? Object.fromEntries(entries) : {};
}

function channelsFrom(entries) {
  if (!Array.isArray(entries)) return [];
  return entries.map(([key, values]) => {
    if (!/^\d+$/.test(String(key))) throw new KitError(`channel keys must be numbers 1-6, got ${key}`);
    return { channel: Number(key), values: asObject(values) };
  });
}

export function kitFromEntries(entries) {
  const data = Object.fromEntries(entries);
  const unknown = Object.keys(data).filter((key) => !KIT_KEYS.includes(key));
  if (unknown.length) throw new KitError(`unknown kit keys: ${unknown.join(', ')}`);
  if (data.name === undefined) throw new KitError('a kit needs a name');
  return {
    name: String(data.name),
    device: data.device ?? DEFAULT_DEVICE,
    slot: data.slot ?? null,
    tempoBpm: data.tempo_bpm ?? null,
    style: data.style ?? null,
    notes: data.notes ?? null,
    channels: channelsFrom(data.channels),
    kitWide: asObject(data.kit),
  };
}

export function parseKit(text) {
  return kitFromEntries(parseYamlEntries(text));
}

// ---- Parameters (data/<device>/params.json)

export function ccForPosition(index, positions) {
  return Math.ceil((index * 127) / (positions - 1));
}

function displayText(value) {
  return String(value).trim().toLowerCase();
}

export function paramTable(paramsDocument) {
  const params = new Map(paramsDocument.params.map((param) => [param.name, param]));
  return { params, focusCc: paramsDocument.channel_focus_cc, focusValues: paramsDocument.focus_values };
}

function positionIndex(param, displayValue) {
  return param.positions.map((position) => position.toLowerCase()).indexOf(displayText(displayValue));
}

export function ccValue(param, displayValue) {
  const index = positionIndex(param, displayValue);
  if (index < 0) throw new KitError(`${param.name}: '${displayValue}' is not a display value`);
  return param.cc_values ? param.cc_values[index] : ccForPosition(index, param.positions.length);
}

function valueProblem(where, name, value, params, scope) {
  const param = params.get(name);
  if (!param) return `${where}, '${name}': unknown parameter`;
  if (param.scope !== scope) return `${where}, ${name}: a ${param.scope} parameter`;
  if (positionIndex(param, value) < 0) return `${where}, ${name}: '${value}' is out of range`;
  return null;
}

export function kitProblems(kit, table) {
  const problems = [];
  for (const { channel, values } of kit.channels) {
    if (!NORD_CHANNELS.includes(channel)) {
      problems.push(`channel ${channel}: the Nord has channels 1-6`);
      continue;
    }
    for (const [name, value] of Object.entries(values)) {
      problems.push(valueProblem(`channel ${channel}`, name, value, table.params, 'channel'));
    }
  }
  for (const [name, value] of Object.entries(kit.kitWide)) {
    problems.push(valueProblem('kit', name, value, table.params, 'kit'));
  }
  return problems.filter(Boolean);
}

// ---- MIDI: each message is an array of bytes, channels 1-16 as devices show them.

export function controlChange(midiChannel, control, value) {
  return [CONTROL_CHANGE | (midiChannel - 1), control, value];
}

function paramMessages(param, displayValue, nordChannel, midiChannel, table) {
  const set = controlChange(midiChannel, param.cc, ccValue(param, displayValue));
  if (param.scope === 'kit') return [set];
  const first = param.send_first ? [controlChange(midiChannel, param.send_first.cc, param.send_first.value)] : [];
  return [controlChange(midiChannel, table.focusCc, table.focusValues[nordChannel - 1]), ...first, set];
}

// Channels in file order, each value after a CC 70 focus on its Nord channel, then the kit-wide values.
export function kitMessages(kit, table, midiChannel) {
  const problems = kitProblems(kit, table);
  if (problems.length) throw new KitError(`kit '${kit.name}' is not valid:\n${problems.join('\n')}`);
  const jobs = kit.channels.flatMap(({ channel, values }) =>
    Object.entries(values).map(([name, value]) => [channel, name, value]));
  jobs.push(...Object.entries(kit.kitWide).map(([name, value]) => [null, name, value]));
  return jobs.flatMap(([nordChannel, name, value]) =>
    paramMessages(table.params.get(name), value, nordChannel, midiChannel, table));
}

export function toHex(message) {
  return message.map((byte) => byte.toString(16).toUpperCase().padStart(2, '0')).join(' ');
}

// ---- Library (kits/index.json)

export function styleNames(index) {
  return [...new Set(index.map((entry) => entry.style))];
}

export function kitsOfStyle(index, style) {
  return style ? index.filter((entry) => entry.style === style) : index;
}

// A channel's values grouped by part (noise, tone, click, eq, dist, fx, mix) in parameter table order.
export function valuesByPart(values, table) {
  const groups = new Map();
  for (const param of table.params.values()) {
    if (!(param.name in values)) continue;
    if (!groups.has(param.part)) groups.set(param.part, []);
    groups.get(param.part).push({ name: param.name, value: values[param.name] });
  }
  return groups;
}
