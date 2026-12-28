const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const WWW_DIR = path.join(ROOT, 'www');

const FILES_TO_COPY = [
  'index.html',
  'sw.js',
  'manifest.webmanifest',
  'version.json',
  'CHANGELOG.md',
  'icon.svg',
  'icon-192.png',
  'icon-512.png',
];

const indexSrc = path.join(ROOT, 'index.html');
if (!fs.existsSync(indexSrc)) {
  console.error(`[sync-www] ERROR: Missing required file: ${indexSrc}`);
  process.exit(1);
}

fs.rmSync(WWW_DIR, { recursive: true, force: true });
fs.mkdirSync(WWW_DIR, { recursive: true });

let copiedCount = 0;
for (const file of FILES_TO_COPY) {
  const src = path.join(ROOT, file);
  const dest = path.join(WWW_DIR, file);
  if (!fs.existsSync(src)) {
    console.warn(`[sync-www] WARN: Skipping missing file: ${file}`);
    continue;
  }
  fs.copyFileSync(src, dest);
  copiedCount++;
}

console.log(`[sync-www] Synced ${copiedCount} file(s) into www/`);
