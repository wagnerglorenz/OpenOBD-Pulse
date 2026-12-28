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

const DIRS_TO_COPY = ['design-system', 'src'];

const indexSrc = path.join(ROOT, 'index.html');
if (!fs.existsSync(indexSrc)) {
  console.error(`[sync-www] ERROR: Missing required file: ${indexSrc}`);
  process.exit(1);
}

fs.rmSync(WWW_DIR, { recursive: true, force: true });
fs.mkdirSync(WWW_DIR, { recursive: true });

let copiedFiles = 0;
for (const file of FILES_TO_COPY) {
  const src = path.join(ROOT, file);
  const dest = path.join(WWW_DIR, file);
  if (!fs.existsSync(src)) {
    console.warn(`[sync-www] WARN: Skipping missing file: ${file}`);
    continue;
  }
  fs.copyFileSync(src, dest);
  copiedFiles++;
}

let copiedDirs = 0;
for (const dir of DIRS_TO_COPY) {
  const src = path.join(ROOT, dir);
  const dest = path.join(WWW_DIR, dir);
  if (!fs.existsSync(src)) {
    console.log(`[sync-www] Skipping absent directory: ${dir}/`);
    continue;
  }
  fs.cpSync(src, dest, { recursive: true });
  copiedDirs++;
}

console.log(`[sync-www] Synced ${copiedFiles} file(s) and ${copiedDirs} director(ies) into www/`);
