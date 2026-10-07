"""Fetch pinned MIT Three.js modules and their license for offline use."""
from pathlib import Path
import hashlib
import json
import urllib.request

ROOT = Path(__file__).resolve().parent
VERSION = '0.170.0'
FILES = {
    'three.module.js': 'build/three.module.js',
    'OrbitControls.js': 'examples/jsm/controls/OrbitControls.js',
    'GLTFExporter.js': 'examples/jsm/exporters/GLTFExporter.js',
    'loaders/GLTFLoader.js': 'examples/jsm/loaders/GLTFLoader.js',
    'utils/BufferGeometryUtils.js': 'examples/jsm/utils/BufferGeometryUtils.js',
    'LICENSE': 'LICENSE',
}

def main():
    target = ROOT / 'vendor'
    target.mkdir(exist_ok=True)
    manifest = {'package': 'three', 'version': VERSION, 'license': 'MIT', 'files': []}
    for name, suffix in FILES.items():
        url = f'https://cdn.jsdelivr.net/npm/three@{VERSION}/{suffix}'
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            data = path.read_bytes()
        else:
            with urllib.request.urlopen(url, timeout=40) as response:
                data = response.read()
            path.write_bytes(data)
        manifest['files'].append({'path': name, 'url': url, 'sha256': hashlib.sha256(data).hexdigest()})
    (target / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'Three.js {VERSION}: {len(FILES)} files ready in {target}')

if __name__ == '__main__':
    main()
