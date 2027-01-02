"""Fault cases for the optional offline typeset comparison. No external tools needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from warnings import catch_warnings, simplefilter
from zipfile import ZipFile

from paper import verify_release as release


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
