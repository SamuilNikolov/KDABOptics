"""Check the downloadable paper sources without TeX or private observations."""
from pathlib import Path
import re
import unittest
import zipfile


PAPER = Path(__file__).resolve().parents[1] / 'paper'


class PaperPackage(unittest.TestCase):
    def assert_pdf(self, data, name):
        self.assertTrue(data.startswith(b'%PDF-'), name)
        self.assertTrue(data.rstrip().endswith(b'%%EOF'), name)

    def test_public_documents(self):
        for name in ('manuscript.pdf', 'outline.pdf'):
            self.assert_pdf((PAPER / name).read_bytes(), name)

    def test_download_matches_public_sources(self):
        sources = {'main.tex', 'outline.tex', 'references.tex'}
        sources.update('sections/' + p.name for p in (PAPER / 'sections').glob('*.tex'))
        figures = {'figures/response.pdf', 'figures/ideal.pdf'}
        with zipfile.ZipFile(PAPER / 'PLANS-LaTeX.zip') as archive:
            self.assertCountEqual(archive.namelist(), sources | figures)
            self.assertIsNone(archive.testzip())
            for entry in archive.infolist():
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
            for name in sources:
                self.assertEqual(archive.read(name), (PAPER / name).read_bytes(), name)
            for name in figures:
                self.assert_pdf(archive.read(name), name)
                self.assertNotIn(b'/CreationDate', archive.read(name))

    def test_all_inputs_reachable_from_entry_points(self):
        with zipfile.ZipFile(PAPER / 'PLANS-LaTeX.zip') as archive:
            pending = ['main.tex', 'outline.tex']
            visited = set()
            while pending:
                name = pending.pop()
                if name in visited:
                    continue
                visited.add(name)
                data = archive.read(name)
                if name.endswith('.tex'):
                    src = re.sub(r'(?<!\\)%.*', '', data.decode('utf8'))
                    for tex in re.findall(r'\\input\{([^}]+)\}', src):
                        pending.append(tex if tex.endswith('.tex') else tex + '.tex')
                    pending.extend(re.findall(r'\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}', src))
            self.assertEqual(visited, set(archive.namelist()))
