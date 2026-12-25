// Copies MuseScore's WebAssembly engine (the webmscore package) into public/engine,
// where index.html loads it with a plain <script>. It is not committed: ~17 MB.
import { copyFileSync, mkdirSync, existsSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const from = join(root, 'node_modules', 'webmscore');
const to = join(root, 'public', 'engine');
const files = ['webmscore.js', 'webmscore.lib.wasm', 'webmscore.lib.data', 'webmscore.lib.mem.wasm'];

mkdirSync(to, { recursive: true });
for (const file of files) {
  const src = join(from, file);
  const dst = join(to, file);
  if (existsSync(dst) && statSync(dst).size === statSync(src).size) continue;
  copyFileSync(src, dst);
  console.log(`engine: copied ${file}`);
}
