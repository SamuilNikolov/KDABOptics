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

    def test_citations_and_cross_references(self):
        def source(name):
            text = (PAPER / name).read_text(encoding='utf8')
            return re.sub(r'(?<!\\)%.*', '', text)

        # Expand the section files in their actual reading order.
        text = re.sub(r'\\input\{([^}]+)\}', lambda m: source(m[1] + '.tex'), source('main.tex'))
        groups = re.findall(r'\\cite(?:\[[^]]*\])?\{([^}]+)\}', text)
        first_use = list(dict.fromkeys(k.strip() for group in groups for k in group.split(',')))
        self.assertTrue(first_use)
        self.assertEqual(re.findall(r'\\bibitem\{([^}]+)\}', text), first_use)
        labels = re.findall(r'\\label\{([^}]+)\}', text)
        self.assertEqual(len(labels), len(set(labels)))
        self.assertEqual(set(re.findall(r'\\(?:eq)?ref\{([^}]+)\}', text)), set(labels))
        # A top float can still move ahead of its first reference during typesetting.
        # Check the PDF separately after building.
        for prefix, env in (('fig:', 'figure'), ('tab:', 'table')):
            ordered = [k for k in labels if k.startswith(prefix)]
            uses = [k for k in re.findall(r'\\ref\{([^}]+)\}', text) if k.startswith(prefix)]
            self.assertTrue(ordered)
            self.assertEqual(list(dict.fromkeys(uses)), ordered)
            for key in ordered:
                caption = text.index(r'\label{' + key + '}')
                start = text.rfind(r'\begin{' + env, 0, caption)
                self.assertLess(text.index(r'\ref{' + key + '}'), start, key)

    def test_publisher_identifiers(self):
        citations = (PAPER / 'references.tex').read_text(encoding='utf8')
        notes = (PAPER / 'README.md').read_text(encoding='utf8').split(
            '## References checked for this version', 1)[1]
        identifiers = re.findall(r'doi:\s*(10\.\d+/[^\s]+)\.\s*$', citations, re.M)
        self.assertTrue(identifiers)
        self.assertEqual(len(set(identifiers)), len(identifiers))
        self.assertCountEqual(identifiers, re.findall(r'https://doi.org/([^)]+)', notes))

    def test_download_matches_public_sources(self):
        sources = {'main.tex', 'outline.tex', 'references.tex'}
        sources.update('sections/' + p.name for p in (PAPER / 'sections').glob('*.tex'))
        figures = {'figures/response.pdf', 'figures/bearing.pdf', 'figures/sign.pdf', 'figures/ideal.pdf'}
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
