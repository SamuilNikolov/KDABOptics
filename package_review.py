"""Build private release artifacts from an already verified overnight capture."""
from pathlib import Path
import hashlib
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
from review_integrity import links, OUT

ROOT = Path(__file__).resolve().parent
DEST = ROOT / 'dist'
NIGHT = OUT.parent

def bundle(name, files):
    items = sorted(set(p.resolve() for p in files))
    path = DEST / (name + '.zip')
    with ZipFile(path, 'w') as z:
        for p in items:
            assert p.is_file() and p.stat().st_size, p
            mode = ZIP_STORED if p.suffix in {'.mp4', '.mkv', '.jpg', '.png', '.laz'} else ZIP_DEFLATED
            z.write(p, p.relative_to(ROOT).as_posix(), compress_type=mode, compresslevel=1)
    with ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError('Corrupt archive ' + name)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    print(path.name, len(items), path.stat().st_size, digest, flush=True)
    return digest + '  ' + path.name + '\n'

def main():
    DEST.mkdir(exist_ok=True)
    files = {(OUT / ref).resolve() for ref in links()}
    assert all(p.is_relative_to(NIGHT.resolve()) for p in files)
    movies = sorted(p for p in files if p.suffix == '.mkv')
    assert len(movies) == 8
    files.difference_update(movies)
    for name in ('*.html','*.md','*.csv','camera_records.json','*.png'):
        files.update(OUT.glob(name))
    for name in ('film.json','timestamps.csv','trial.json','bench.json','SensorRGB.json','Live.mp4'):
        files.update(NIGHT.rglob(name))
    allowed = {'.html','.md','.csv','.json','.mp4','.png','.jpg'}
    if any(p.suffix.lower() not in allowed for p in files):
        raise ValueError('Unrecognized file in gallery')
    sums = [bundle('KDAB-Review', files)]
    for p in movies:
        sums.append(bundle('Sensor-'+p.parent.parent.name, [p]))
    lidar = ROOT / 'Data' / 'Lidar'
    sums.append(bundle('KDAB-Lidar', [*lidar.glob('*.laz'), *lidar.glob('*.npy')]))
    (DEST/'SHA256SUMS.txt').write_text(''.join(sums), encoding='ascii', newline='\n')

if __name__ == '__main__':
    main()
