/*
 * Build-time check that the app's own code still loads.
 *
 * Run from the app checkout by the Dockerfile, after the dependency overrides.
 * Vite compiles the app when a page is opened, so a Vite or esbuild version
 * that can't compile it would otherwise build a healthy-looking image and only
 * fail in the browser. This starts the same dev server, opens the page and
 * follows every import from it, as a browser would.
 */
import { argv, cwd, exit } from 'node:process';
import { createServer } from 'vite';

const configFile = argv[2];
if (!configFile) {
  console.error('usage: node check-server.mjs <path to vite.config.ha.mjs>');
  exit(2);
}

// Imports in Vite's output are plain, root-absolute strings.
const IMPORT = /(?:\bfrom\s*|\bimport\s*\(?\s*)["'](\/[^"']+)["']/g;

const server = await createServer({
  root: cwd(),
  configFile,
  logLevel: 'error',
  server: { host: '127.0.0.1', port: 4199, strictPort: true, open: false },
});
await server.listen();
const origin = 'http://127.0.0.1:4199';

const failures = [];
async function load(path, type) {
  const response = await fetch(origin + path);
  const body = await response.text();
  const got = response.headers.get('content-type') || '';
  if (!response.ok || !got.includes(type)) {
    failures.push(`${path}: HTTP ${response.status}, ${got}: ${body.slice(0, 300)}`);
    return '';
  }
  return body;
}

const page = await load('/', 'text/html');
const entries = [...page.matchAll(/<script[^>]+type="module"[^>]+src="(\/[^"]+)"/g)].map((m) => m[1]);
if (entries.length === 0) failures.push('/: no module scripts on the page');

const seen = new Set(entries);
const queue = [...entries];
while (queue.length > 0) {
  const batch = queue.splice(0, 16);
  const bodies = await Promise.all(batch.map((path) => load(path, 'javascript')));
  for (const body of bodies) {
    for (const [, path] of body.matchAll(IMPORT)) {
      if (!seen.has(path)) {
        seen.add(path);
        queue.push(path);
      }
    }
  }
}

if (failures.length > 0) {
  console.error(`FAIL: ${failures.length} of ${seen.size} modules did not load.`);
  for (const failure of failures.slice(0, 10)) console.error(failure);
  exit(1);
}
console.log(`Dev server OK: the page and ${seen.size} modules loaded.`);
exit(0);
