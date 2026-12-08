import { test } from 'node:test';
import assert from 'node:assert/strict';

import { KitFormatError, kitProblems, paramTable, parseKit, parseYamlEntries } from '../kits.js';
import { kitFiles, repoJson, repoText } from './helpers.mjs';

const table = paramTable(repoJson('data/nord_drum_3p/params.json'));
const indexByFile = new Map(repoJson('kits/index.json').map((entry) => [`kits/${entry.file}`, entry]));
const ALL_KITS = [...kitFiles('kits'), ...kitFiles('tests/fixtures/kits')];

test('the kit library has kits to parse', () => {
  assert.ok(kitFiles('kits').length >= 50);
});

for (const path of ALL_KITS) {
  test(`${path} parses into a valid kit`, () => {
    assert.deepEqual(kitProblems(parseKit(repoText(path)), table), []);
  });

  test(`${path} has Nord channels 1 to 6 in order`, () => {
    const kit = parseKit(repoText(path));
    assert.deepEqual(kit.channels.map(({ channel }) => channel), [1, 2, 3, 4, 5, 6]);
  });
}

for (const [path, entry] of indexByFile) {
  test(`${path} reads the name, style and tempo kits/index.json lists`, () => {
    const kit = parseKit(repoText(path));
    assert.deepEqual([kit.name, kit.style, kit.tempoBpm], [entry.name, entry.style, entry.tempo]);
  });
}

test('comments are dropped, also after a value', () => {
  assert.deepEqual(parseYamlEntries('# head\nname: dub  # trailing\n'), [['name', 'dub']]);
});

test('a hash inside a word or quotes is kept', () => {
  assert.deepEqual(parseYamlEntries('a: C#1\nb: "x # y"\n'), [['a', 'C#1'], ['b', 'x # y']]);
});

test('whole numbers become numbers, signed ones too', () => {
  assert.deepEqual(parseYamlEntries('pan: -6\nlevel: 44\n'), [['pan', -6], ['level', 44]]);
});

test('decimal numbers become numbers', () => {
  assert.deepEqual(parseYamlEntries('tempo_bpm: 92.5\n'), [['tempo_bpm', 92.5]]);
});

test('quoted values stay text', () => {
  assert.deepEqual(parseYamlEntries(`a: "off"\nb: 'it''s'\nc: "12"\n`), [['a', 'off'], ['b', "it's"], ['c', '12']]);
});

test('a value may contain a colon', () => {
  assert.deepEqual(parseYamlEntries('name: waltz 3/4: brushes\n'), [['name', 'waltz 3/4: brushes']]);
});

test('indented lines nest under the key above', () => {
  const text = 'channels:\n  1:\n    pan: 0\n  2:\n    pan: 3\nkit:\n  delay rate: 82\n';
  assert.deepEqual(parseYamlEntries(text), [
    ['channels', [['1', [['pan', 0]]], ['2', [['pan', 3]]]]],
    ['kit', [['delay rate', 82]]],
  ]);
});

test('channels keep file order', () => {
  const kit = parseKit('name: x\nchannels:\n  3:\n    pan: 0\n  1:\n    pan: 0\n');
  assert.deepEqual(kit.channels.map(({ channel }) => channel), [3, 1]);
});

test('a list is outside the subset and fails with the line number', () => {
  assert.throws(() => parseYamlEntries('name: x\n- a\n'), { name: 'Error', message: /line 2/ });
});

test('a flow mapping value is outside the subset', () => {
  assert.throws(() => parseYamlEntries('kit: {a: 1}\n'), KitFormatError);
});

test('uneven indentation fails', () => {
  assert.throws(() => parseYamlEntries('kit:\n    a: 1\n  b: 2\n'), /indentation/);
});
