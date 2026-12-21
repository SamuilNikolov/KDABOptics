"""Offline verification of the project documentation and optional v1 archives."""
from pathlib import Path
from zipfile import ZipFile
import argparse
import csv
import hashlib
import json
import posixpath
import re

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / 'docs' / 'metrics'

def require(ok, what):
    if not ok:
        raise ValueError(what)

def rows(name):
    with (METRICS / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def check_docs():
    links = 0
    for path in [*ROOT.glob('*.md'), *(ROOT / 'docs').glob('*.md')]:
        if path.name in {'OVERNIGHT.md', 'PROGRESS.md'}:
            continue
        for target in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8-sig')):
            if '://' in target or target.startswith('#'):
                continue
            dst = path.parent / target.partition('#')[0]
            require(dst.exists() and dst.resolve().is_relative_to(ROOT), (path, target))
            links += 1
    print(f'{links} checked local documentation links')
    cases = json.loads((METRICS / 'camera_records.json').read_text(encoding='utf8'))['cases']
    presets = json.loads((METRICS / 'capture_presets.json').read_text(encoding='utf8'))
    require(len(presets) == 13 and set(presets) == {c['run'] for c in cases}, 'capture presets')
    require(sum(len(c['cameras']) for c in cases) == len(rows('camera_records')) == 43, 'camera count')
    require(len(rows('reel_inventory')) == 67, 'reel count')
    require(sum(int(r['decoded_frames']) for r in rows('reel_inventory')) == 88551, 'frame count')
    require(all(r['identical'] == 'True' for r in rows('chapter_proof')), 'chapter mismatch')
    require(sum(int(r['count']) for r in rows('chapter_proof')) == 8296, 'chapter size')
    for prefix, total, holds in [('M6_', 2705, 0), ('M7_', 1082, 4), ('R5_', 2706, 180)]:
        group = [r for r in rows('roof_metrics') if r['run'].startswith(prefix)]
        require(sum(int(r['video_frames']) for r in group) == total, prefix + ' frames')
        require(sum(int(r['held']) for r in group) == holds, prefix + ' holds')
    print('Camera counts, capture inventory, chapter records and playback holds agree')
    return cases

def check_downloads(folder, cases):
    base = 'Results/Overnight/Review/'
    names = set()
    manifest = METRICS / 'SHA256SUMS.txt'
    for line in manifest.read_text(encoding='ascii').splitlines():
        expected, name = line.split()
        require(Path(name).name == name, name)
        p = folder / name
        if name != 'KDAB-Review.zip' and not p.exists():
            print('Optional file absent', name)
            continue
        with p.open('rb') as f:
            require(hashlib.file_digest(f, 'sha256').hexdigest() == expected, name)
        with ZipFile(p) as z:
            names.update(z.namelist())
        print('Verified SHA-256', name)
    for item in cases:
        for key in ('video','film','times','metadata'):
            require(posixpath.normpath(base + item[key]) in names, item[key])
    for row in rows('reel_inventory') + rows('array_inventory'):
        require(posixpath.normpath(base + row['video']) in names, row['video'])
    for row in rows('chapter_proof'):
        require('Results/Overnight/' + row['source'] in names, row['source'])
    print('All camera records, reels, native arrays and chapter sources resolve')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path, help='Folder containing original ZIP downloads')
    args = parser.parse_args()
    cases = check_docs()
    if args.archives:
        check_downloads(args.archives, cases)
