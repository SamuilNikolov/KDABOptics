"""Initialize a checkout and check the local scene without starting Unreal."""
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / 'Sim' / 'Content'
TILES = CONTENT / 'KDABTiles'

def check_tiles():
    names = {p.relative_to(TILES).as_posix() for p in TILES.rglob('*.glb') if p.stat().st_size > 12}
    used, manifests = set(), 0
    for path in TILES.glob('*.json'):
        tileset = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(tileset, dict) or 'root' not in tileset:
            continue
        manifests += 1
        stack = [tileset['root']]
        while stack:
            tile = stack.pop()
            stack.extend(tile.get('children', []))
            if 'content' in tile:
                used.add(tile['content']['uri'])
    if used - names:
        raise ValueError(f'Missing or invalid local tiles: {sorted(used-names)}')
    if not used or not manifests:
        raise ValueError('No local tilesets')
    print(f'{manifests} manifests, {len(used)} unique tile references resolved')

def main():
    config = ROOT / 'Sim' / 'Config'
    dest = config / 'DefaultEngine.ini'
    if not dest.exists():
        with dest.open('xb') as out, (config / 'Engine.template').open('rb') as src:
            shutil.copyfileobj(src, out)
        print('Created local DefaultEngine.ini')
    if '/Game/Maps/Observatory' not in dest.read_text(encoding='utf-8-sig'):
        raise ValueError('Check your local engine configuration against Engine.template')
    for name in ['Results', 'Sim/Saved']:
        (ROOT / name).mkdir(parents=True, exist_ok=True)
    scene = json.loads((ROOT / 'Data/scene.json').read_text(encoding='utf8'))
    paths = [CONTENT / 'Maps/Observatory.umap', TILES / 'Hybrid.json', TILES / 'Scenic.json',
             TILES / 'Hybrid/mask.json', ROOT / 'Data/rig.json', ROOT / 'Sim/Shaders/Fisheye.usf']
    paths += [ROOT / 'Data/Circuits' / (a['id'] + '.bin') for a in scene['aircraft']]
    for path in paths:
        if not path.is_file() or not path.stat().st_size:
            raise FileNotFoundError(path)
    check_tiles()
    print('Local scene files present. No engine, network or credentials used.')

if __name__ == '__main__':
    main()
