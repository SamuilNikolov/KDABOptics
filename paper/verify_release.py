"""Rebuild the archived project offline and compare the published pages in RGB."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import zipfile

from .build import FIGURES, HERE, SECTIONS


DOCUMENTS = (('outline', 'outline.pdf', 1), ('main', 'manuscript.pdf', 12))
TEX = {'main.tex', 'outline.tex', 'references.tex'} | {'sections/'+s+'.tex' for s in SECTIONS}
MEMBERS = TEX | {'figures/'+s+'.pdf' for s in FIGURES}


def unpack(paper, directory):
    with zipfile.ZipFile(paper/'PLANS-LaTeX.zip') as archive:
        if sorted(archive.namelist()) != sorted(MEMBERS):
            raise ValueError('unexpected or duplicate archive member')
        for name in sorted(MEMBERS):
            data = archive.read(name)
            if name in TEX and data != (paper/name).read_bytes():
                raise ValueError('source differs from archive in '+name)
            dest = directory/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as f:
                f.write(data)


def layout(output, limit):
    match = re.search(rb'^Pages:\s*(\d+)\s*$', output, re.M)
    if not match or not 1 <= int(match[1]) <= limit:
        raise ValueError('unexpected page count')
    n = int(match[1])
    for page in range(1, n+1):
        prefix = rb'^Page\s+'+str(page).encode()+rb'\s+'
        size = prefix+rb'size:\s+612(?:\.0+)? x 792(?:\.0+)? pts\b'
        rotation = prefix+rb'rot:\s+0\s*$'
        if not re.search(size, output, re.M) or not re.search(rotation, output, re.M):
            raise ValueError(f'expected upright US Letter on page {page}')
    return n


def pages(path, limit):
    result = subprocess.run(['pdfinfo', '-f', '1', '-l', str(limit), str(path)],
                            capture_output=True, check=True, timeout=30)
    return layout(result.stdout, limit)


def render(path, page):
    result = subprocess.run(['pdftoppm', '-r', '120', '-singlefile', '-f', str(page),
                             '-l', str(page), str(path)], capture_output=True, check=True, timeout=60)
    # Compare raw samples, independent of PDF metadata and compression.
    header = re.match(rb'P6\s+1020\s+1320\s+255\r?\n', result.stdout)
    if not header or len(result.stdout)-header.end() != 1020*1320*3:
        raise ValueError(f'incomplete RGB output on page {page}')
    return result.stdout[header.end():]


def compare(download, rebuilt, limit):
    n = pages(download, limit)
    if pages(rebuilt, limit) != n:
        raise ValueError(download.name+' differs in page count')
    for page in range(1, n+1):
        if render(download, page) != render(rebuilt, page):
            raise ValueError(f'{download.name} differs from archive on page {page}')
    return n


def verify(paper=HERE):
    with TemporaryDirectory() as work:
        directory = Path(work)
        unpack(paper, directory)
        for stem, pdf, limit in DOCUMENTS:
            result = subprocess.run(
                ['tectonic', '--untrusted', '--only-cached', '--keep-logs', stem+'.tex'],
                cwd=directory, env=dict(os.environ, TECTONIC_UNTRUSTED='1'),
                capture_output=True, timeout=120)
            if result.returncode:
                raise RuntimeError(f'Offline build of {stem}.tex failed. Check the Tectonic cache.')
            n = compare(paper/pdf, directory/(stem+'.pdf'), limit)
            print(f'{pdf}: {n} upright Letter page(s) match the archive at 120 dpi.')


if __name__ == '__main__':
    verify()
