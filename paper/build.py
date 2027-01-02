"""Build the working LaTeX paper and outline from public sources and aggregate tables."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
FIGURES = {'response': 'airwatch.projection_figure', 'bearing': 'airwatch.bearing_figure',
           'sign': 'airwatch.projection_sign_figure', 'ideal': 'airwatch.view_geometry_figure'}
SECTIONS = ('abstract', 'introduction', 'observation', 'design', 'statistics', 'results',
            'discussion', 'conclusion')


def build(output, *, cached=False, source_only=False):
    if output.exists():
        raise FileExistsError('choose a new output directory')
    source = output/'source'
    (source/'sections').mkdir(parents=True)
    (source/'figures').mkdir()
    files = ['main.tex', 'outline.tex', 'references.tex']+[f'sections/{k}.tex' for k in SECTIONS]
    for name in files:
        shutil.copyfile(HERE/name, source/name)
    for name, module in FIGURES.items():
        dest = 'figures/'+name+'.pdf'
        subprocess.run([sys.executable, '-B', '-m', module, str(source/dest)], cwd=PROJECT, check=True)
        files.append(dest)
    package = output/'PLANS-LaTeX.zip'
    with zipfile.ZipFile(package, 'x') as z:
        for name in files:
            # Keep local paths, file times and platform permissions out of the bundle.
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, (source/name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(package) as z:
        if z.testzip() is not None or any(z.read(name) != (source/name).read_bytes() for name in files):
            raise ValueError('incomplete package')
    if source_only:
        return
    flags = ['--untrusted', '--keep-logs']
    if cached:
        flags.append('--only-cached')
    for stem in ('outline', 'main'):
        subprocess.run(['tectonic', *flags, '--outdir', str(output), stem+'.tex'], cwd=source, check=True)
        log = (output/(stem+'.log')).read_text(encoding='utf8', errors='replace')
        if any(s in log for s in ('Overfull ', 'Missing character:', 'undefined references',
                                  'undefined citations', 'LaTeX Font Warning:', 'multiply defined')):
            raise ValueError('inspect unresolved typesetting warnings for '+stem)
        if not (output/(stem+'.pdf')).is_file():
            raise ValueError('missing compiled document')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path, help='fresh directory for PDFs and source bundle')
    p.add_argument('--cached', action='store_true', help='use local TeX packages only')
    p.add_argument('--source-only', action='store_true', help='package the sources without running TeX')
    args = p.parse_args()
    build(args.output.resolve(), cached=args.cached, source_only=args.source_only)
