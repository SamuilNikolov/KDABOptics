"""Check the manuscript's page references after layout changes. The CLI uses pypdf."""
from pathlib import Path
import re
import unicodedata


HERE = Path(__file__).resolve().parent
ROMAN = ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII')
TABLES = tuple('Table '+n for n in ROMAN[:6])
FIGURES = tuple('Fig. '+str(i) for i in range(1, 5))
LINK = re.compile(r'\[([^\[\]]+)\]\(([^()\s]*manuscript\.pdf)#page=([^)]*)\)')


def find_pages(pages, pattern):
    return [i for i, body in enumerate(pages, 1) for _ in re.finditer(pattern, body, re.M)]


def locations(pages, name):
    """Distinguish a typeset caption from a reference, including a reference to one panel."""
    if name.startswith('Table '):
        caption = '^'+name.upper()+r'\s*$'
        mention = r'\b'+name+r'\b'
    else:
        caption = '^'+re.escape(name)+r'\.\s'
        mention = r'\b'+re.escape(name)+r'[A-C]?\b'
    cues = find_pages(pages, caption)
    uses = find_pages([re.sub(caption, '', body, flags=re.M) for body in pages], mention)
    if len(cues) != 1 or not uses or uses[0] >= cues[0]:
        raise ValueError(f'Check reference and caption order visually for {name}: {uses}, {cues}')
    return uses[0], cues[0]


def describe(positions):
    def numbers(names, column):
        values = [str(positions[k][column]) for k in names]
        return ', '.join(values[:-1])+' and '+values[-1]
    return (f'The first references to Tables I–VI are on pages {numbers(TABLES, 0)}, '
            f'with the tables on pages {numbers(TABLES, 1)}. '
            f'Figures 1–4 are introduced on pages {numbers(FIGURES, 0)} '
            f'and appear on pages {numbers(FIGURES, 1)}.')


def sections(pages):
    """Allow a link to a later page of a subsection, including its last partial page."""
    main = (HERE/'main.tex').read_text(encoding='utf8')
    parts = re.findall(r'\\section\{([^}]+)\}\s*\\input\{(sections/\w+)\}', main)
    starts = []
    for numeral, (title, filename) in zip(ROMAN, parts, strict=True):
        # Small caps in the two-column PDF may introduce spaces inside words.
        pattern = r'^'+numeral+r'\.\s*'+r'\s*'.join(re.escape(c) for c in title.upper() if c != ' ')
        page, = find_pages(pages, pattern)
        starts.append((numeral, page))
        src = (HERE/(filename+'.tex')).read_text(encoding='utf8')
        for index, name in enumerate(re.findall(r'\\subsection\{([^}]+)\}', src)):
            letter = chr(ord('A')+index)
            page, = find_pages(pages, '^'+letter+r'\s*\.\s*'+re.escape(name))
            starts.append((numeral+'-'+letter, page))
    refs, = find_pages(pages, r'^REFERENCES\s*$')
    if [n for _, n in starts] != sorted(n for _, n in starts):
        raise ValueError('unexpected section order')
    return {key: range(a, b+1) for (key, a), (_, b) in zip(starts, starts[1:]+[('references', refs)])}


def check_links(markdown, count, positions, spans):
    checked = 0
    for label, target, number in LINK.findall(markdown):
        if '://' in target:
            continue
        if not number.isdecimal() or not 1 <= int(number) <= count:
            raise ValueError(f'Invalid page for {label}')
        page = int(number)
        name = label.replace('Figure ', 'Fig. ')
        if name.startswith(('Table ', 'Fig. ')) and (name not in positions or positions[name][1] != page):
            raise ValueError(f'Caption link points to the wrong page for {label}')
        for section in re.findall(r'\b[IVX]+-[A-Z]\b', label):
            if page not in spans.get(section, ()):
                raise ValueError(f'Section link points to the wrong page for {label}')
        if (label == 'abstract' and page != 1) or (label == 'conclusion' and page not in spans['VII']):
            raise ValueError(f'Heading link points to the wrong page for {label}')
        checked += 1
    return checked


def normalize(text):
    return re.sub(r'\bTa-\s*\n\s*ble\b', 'Table', unicodedata.normalize('NFKC', text))


def main():
    from pypdf import PdfReader

    pages = [normalize(p.extract_text()) for p in PdfReader(HERE/'manuscript.pdf').pages]
    positions = {key: locations(pages, key) for key in TABLES+FIGURES}
    report = describe(positions)
    print(report)
    if report not in (HERE/'README.md').read_text(encoding='utf8'):
        raise ValueError('Update page references in paper/README.md')
    spans = sections(pages)
    checked = 0
    for root in (HERE.parent, HERE, HERE.parent/'docs'):
        for file in root.glob('*.md'):
            body = file.read_text(encoding='utf8')
            try:
                checked += check_links(body, len(pages), positions, spans)
            except ValueError as exc:
                raise ValueError(f'{file.name}: {exc}') from exc
    print(f'Checked {checked} page links, {len(spans)} headings and {len(positions)} captions.')


if __name__ == '__main__':
    main()
