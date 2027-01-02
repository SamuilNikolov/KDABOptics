"""Fault cases for the optional offline typeset comparison. No external tools needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from warnings import catch_warnings, simplefilter
from zipfile import ZipFile

from paper import verify_release as release
from paper import verify_navigation as navigation


class ReadingGuideTests(unittest.TestCase):
    def test_caption_needs_a_prior_reference(self):
        pages = ['See Fig. 2B and Fig. 1.', 'Fig. 1. Response', 'Fig. 2. Bearing']
        self.assertEqual(navigation.locations(pages, 'Fig. 1'), (1, 2))
        self.assertEqual(navigation.locations(pages, 'Fig. 2'), (1, 3))
        for bad in (pages[1:], pages[:1], pages+pages[1:], ['Fig. 1. Response\nSee Fig. 1A.']):
            with self.assertRaisesRegex(ValueError, 'caption order'):
                navigation.locations(bad, 'Fig. 1')

    def test_table_across_lines_and_roman_numerals(self):
        pages = [navigation.normalize('Table VI and (Ta-\nble V).'), 'TABLE V\nHeading', 'TABLE VI\nHeading']
        self.assertEqual(navigation.locations(pages, 'Table V'), (1, 2))
        self.assertEqual(navigation.locations(pages, 'Table VI'), (1, 3))
        with self.assertRaisesRegex(ValueError, 'Table V'):
            navigation.locations(['Table VI only', 'TABLE V\nHeading'], 'Table V')

    def test_links_follow_caption_or_section(self):
        def verify(label, number):
            return navigation.check_links(f'[{label}](../paper/manuscript.pdf#page={number})', 12,
                                          {'Fig. 2': (3, 5), 'Table IV': (5, 9)},
                                          {'V-L': range(10, 12), 'VI-C': range(11, 12), 'VII': [12]})
        for label, page in [('Figure 2', 5), ('Table IV', 9), ('Section V-L', 10),
                            ('Sections V-L and VI-C', 11), ('conclusion', 12)]:
            self.assertEqual(verify(label, page), 1)
        for label, page in [('Fig. 2', 3), ('Table IV', 5), ('Section V-L', 9), ('Table VI', 7),
                            ('Sections V-L and VI-C', 10), ('conclusion', 11), ('abstract', 2),
                            ('methods', 0), ('paper', 13), ('methods', 'x')]:
            with self.subTest(label=label, page=page), self.assertRaises(ValueError):
                verify(label, page)

    def test_page_lists_in_guide(self):
        places = [(3, 6), (3, 6), (3, 8), (5, 9), (5, 10), (5, 11),
                  (3, 4), (3, 5), (4, 8), (5, 10)]
        targets = dict(zip(navigation.TABLES+navigation.FIGURES, places, strict=True))
        guide = (release.HERE/'README.md').read_text(encoding='utf8')
        self.assertIn(navigation.describe(targets), guide)
        targets['Table VI'] = (6, 11)
        self.assertNotIn(navigation.describe(targets), guide)


class PublishedPagesTests(unittest.TestCase):
    def test_letter_pages(self):
        info = (b'Pages:  2\nPage   1 size: 612 x 792 pts (letter)\nPage 1 rot: 0\n'
                b'Page   2 size: 612 x 792 pts (letter)\nPage 2 rot: 0\n')
        self.assertEqual(release.layout(info, 12), 2)
        for bad in (info.replace(b'2 rot: 0', b'2 rot: 90'), info.replace(b'792', b'842'),
                    info.replace(b'Pages:  2', b'Pages:  3'), b''):
            with self.assertRaises(ValueError):
                release.layout(bad, 12)
        with self.assertRaises(ValueError):
            release.layout(info, 1)

    def test_archive_extracted_to_new_directory(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            release.unpack(release.HERE, folder)
            made = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}
            self.assertEqual(made, release.MEMBERS)

    def test_unknown_archive_path_rejected(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            with ZipFile(folder/'PLANS-LaTeX.zip', 'x') as out:
                out.writestr('../other.tex', 'not in project')
            with self.assertRaisesRegex(ValueError, 'unexpected'):
                release.unpack(folder, folder/'output')
            self.assertFalse((folder/'output').exists())

    def test_missing_and_duplicate_members(self):
        names = sorted(release.MEMBERS)
        for contents in (names[:-1], names+[names[-1]]):
            with TemporaryDirectory() as work, catch_warnings():
                folder = Path(work)
                simplefilter('ignore', UserWarning)
                with ZipFile(folder/'PLANS-LaTeX.zip', 'x') as out:
                    for entry in contents:
                        out.writestr(entry, b'')
                with self.assertRaisesRegex(ValueError, 'unexpected'):
                    release.unpack(folder, folder/'output')
                self.assertFalse((folder/'output').exists())

    def test_stale_second_page(self):
        with patch.object(release, 'pages', return_value=2), patch.object(
                release, 'render', side_effect=[b'a', b'a', b'b', b'c']):
            with self.assertRaisesRegex(ValueError, 'differs from archive on page 2'):
                release.compare(Path('download.pdf'), Path('checked.pdf'), 12)
        with patch.object(release, 'pages', side_effect=[1, 2]):
            with self.assertRaisesRegex(ValueError, 'page count'):
                release.compare(Path('old.pdf'), Path('rebuilt.pdf'), 12)


if __name__ == '__main__':
    unittest.main()
