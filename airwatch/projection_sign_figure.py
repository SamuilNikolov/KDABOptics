"""Correct direction at the first warning on the nine simulated passages."""
import argparse
from fractions import Fraction
from pathlib import Path

from .paper_figure_style import WIDTH_IN, save, style
from .projection_vector_schedule import GROUPS, TABLE, passage_summary, rates, read, summarize


def series(rows, groups):
    """Keep pass-specific denominators with the two signed contrasts."""
    counts, _, _, ranges = summarize(rows, groups)
    values, equal, _ = passage_summary(groups)
    data = []
    for row in sorted(values, key=lambda x: rates(x)[2]):
        n, _, _, fw, fc, rw, rc = row
        _, _, joint, _, _, conditional = rates(row)
        data.append((str(n), f'{fc}/{fw}', f'{rc}/{rw}', joint, conditional))
    _, f, r = counts
    data.append(('Pooled', f"{f['C']:,}/{f['any_warning']:,}", f"{r['C']:,}/{r['any_warning']:,}",
                 ranges[2][0], ranges[5][0]))
    data.append(('Equal passage weights', '', '', equal[2], equal[5]))
    if any(not -40 <= x <= 80 for row in data for x in row[3:]):
        raise ValueError('difference outside the plotted range')
    return data


def label(value):
    """Always use an explicit sign for nonzero gaps and round exact ties to even."""
    q = round(100*Fraction(value))
    sign = '−' if q < 0 else '+' if q > 0 else ''
    return f'{sign}{abs(q)//100}.{abs(q)%100:02d}'


def render(destination):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    data = series(read(TABLE), read(GROUPS))
    ink, gray, blue, rust = '#142938', '#445968', '#004f78', '#963a0a'
    with plt.rc_context(style()):
        fig = plt.figure(figsize=(WIDTH_IN, 2.63))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set(xlim=(0, 520), ylim=(11.2, -2.65))
        ax.axis('off')

        def text(x, y, value, align='center', color=ink, bold=False, size=8.15):
            ax.text(x, y, value, va='center', ha=align, color=color,
                    weight='bold' if bold else 'normal', size=size)

        text(4, -2, 'Correct signs / warnings', 'left', bold=True, size=9.5)
        for x, title in zip((22, 71, 126), ('Replays', 'Forward', 'Rightward'), strict=True):
            text(x, -1.02, title, color=gray)
        starts = (174, 353)
        for x0, title in zip(starts, ('A   Per scheduled replay', 'B   Among warned replays'), strict=True):
            text(x0-7, -2, title, 'left', bold=True, size=9.5)
            for tick in range(-40, 81, 20):
                x = x0+tick+40
                text(x, -1.02, (f'{tick:+}' if tick else '0').replace('-', '−'), color=gray)
                ax.vlines(x, -.53, 10.83, colors='#d8e0e5' if tick else '#71828a',
                          linewidth=.5 if tick else .8)
        ax.hlines([-.53, 8.68, 10.83], 4, 516, color='#8c9da6', lw=.55)
        for i, (name, f, r, joint, conditional) in enumerate(data):
            summary = i >= len(data)-2
            y = i+.3*summary
            if summary:
                text(4, y, name, 'left', bold=True)
            else:
                text(22, y, name)
            text(71, y, f)
            text(126, y, r)
            for x0, gap in zip(starts, (joint, conditional), strict=True):
                x = x0+40+float(gap)
                color = blue if gap > 0 else rust if gap < 0 else gray
                ax.plot([x0+40, x], [y, y], color=color, lw=1.55)
                ax.plot(x, y, 's' if gap < 0 else 'o', ms=4, color=color,
                        mfc='white' if gap < 0 else color, mew=.9)
                text(x0+157, y, label(gap), 'right', bold=summary)
        save(fig, destination)
        plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    render(parser.parse_args().output)
