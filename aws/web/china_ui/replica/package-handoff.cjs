const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const source = path.resolve(__dirname, '..');
const deliveryRoot = path.resolve(source, '..', 'deliverables');
const label = 'NBA-CHINA-GAMES-UI-20261010-v1.3';
fs.mkdirSync(deliveryRoot, { recursive: true });
const stage = path.join(deliveryRoot, fs.existsSync(path.join(deliveryRoot, label)) ? `${label}-${Date.now()}` : label);
fs.mkdirSync(stage);
const files = [
  'index.html', 'serve.cjs', 'qa/browser-client.cjs',
  'replica/index.html', 'replica/screen.css', 'replica/screen.js', 'replica/model-ports.js',
  'replica/README.md', 'replica/ALL-MODULES.md', 'replica/INTEGRATION.md', 'replica/HANDOFF.md',
  'replica/sync-entry.cjs', 'replica/serve.cjs', 'replica/capture-entry.cjs', 'replica/verify-video.cjs', 'replica/package-handoff.cjs',
  'replica/assets', 'replica/contracts', 'public/demo_dense_labels.mp4',
  'replica/artifacts/desktop-1672.png', 'replica/artifacts/video-expanded-1440.png',
  'replica/artifacts/video-expanded-390.png', 'replica/artifacts/video-verification.json',
];
for (const file of files) {
  const target = path.join(stage, file);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.cpSync(path.join(source, file), target, { recursive: true });
}
fs.copyFileSync(path.join(source, 'replica/HANDOFF.md'), path.join(stage, 'README.md'));
fs.writeFileSync(path.join(stage, 'start.cmd'), '@echo off\r\ncd /d "%~dp0"\r\nwhere node >nul 2>&1\r\nif errorlevel 1 (\r\n  echo Please install Node.js 18 or later, then run this file again.\r\n  pause\r\n  exit /b 1\r\n)\r\necho Open http://127.0.0.1:4176/ in your browser.\r\nnode serve.cjs\r\npause\r\n');
fs.writeFileSync(path.join(stage, 'package.json'), JSON.stringify({name:'nba-china-games-ui',version:'1.3.0',private:true,scripts:{start:'node serve.cjs','sync-entry':'node replica/sync-entry.cjs'},engines:{node:'>=18'}}, null, 2) + '\n');
const manifest = [];
function walk(folder) {
  for (const entry of fs.readdirSync(folder, { withFileTypes: true })) {
    const file = path.join(folder, entry.name);
    if (entry.isDirectory()) walk(file);
    else manifest.push({file:path.relative(stage,file).split(path.sep).join('/'),bytes:fs.statSync(file).size,sha256:crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex')});
  }
}
walk(stage);
fs.writeFileSync(path.join(stage, 'handoff-manifest.json'), JSON.stringify({version:'1.3.0',created:new Date().toISOString(),files:manifest}, null, 2) + '\n');
fs.writeFileSync(path.join(deliveryRoot, 'latest-ui-package.json'), JSON.stringify({stage,zip:`${stage}.zip`,files:manifest.length}, null, 2) + '\n');
console.log(JSON.stringify({stage,zip:`${stage}.zip`,files:manifest.length}, null, 2));
