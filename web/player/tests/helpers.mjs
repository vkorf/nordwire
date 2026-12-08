// Shared test helpers: repo paths and file reading. No test opens a MIDI port or plays audio.

import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

export const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');

export function repoText(path) {
  return readFileSync(join(REPO_ROOT, path), 'utf8');
}

export function repoJson(path) {
  return JSON.parse(repoText(path));
}

export function kitFiles(directory) {
  const root = join(REPO_ROOT, directory);
  return readdirSync(root, { recursive: true })
    .filter((name) => name.endsWith('.yaml'))
    .sort()
    .map((name) => relative(REPO_ROOT, join(root, name)));
}
