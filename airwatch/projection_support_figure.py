"""Plot the disposition of nominally usable comparisons after a simulated shift."""
import argparse
import csv
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/projection_support.csv'
LEVELS = (-100, -60, -25, 25, 60, 100)


def series(path):
    rows = {}
    with path.open(newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if (r['profile'], r['clock']) != ('guarded', 'shared'):
                continue
            key = r['axis'], int(r['shift_m'])
            if key in rows:
                raise ValueError('duplicate condition')
            rows[key] = r
    base = int(rows['control', 0]['window_usable'])
    if base != 11102:
        raise ValueError('unexpected control denominator')
    data = {}
    for axis in ('along', 'right'):
        bars = []
        for m in LEVELS:
            if (axis, m) not in rows:
                raise ValueError('missing displacement')
            r = rows[axis, m]
            new, matched, different, lost, usable, regained = (int(r[k]) for k in (
                'new_warnings', 'same_mask', 'changed_mask', 'lost', 'window_usable', 'recovered'))
            counts = new, matched-new, different, lost
            if (min(counts) < 0 or sum(counts) != base or regained < 0
                    or matched+different+regained != usable):
                raise ValueError('inconsistent transition counts')
            bars.append(tuple(100.*v/base for v in counts))
        data[axis] = bars
    return data


def render(path, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    data = series(path)
    plt.rcParams.update({'font.size': 8, 'axes.titlesize': 9, 'axes.titleweight': 'bold',
                         'svg.fonttype': 'path', 'pdf.fonttype': 42, 'hatch.linewidth': .45})
    fig, panels = plt.subplots(1, 2, figsize=(7.16, 3.18))
    fig.subplots_adjust(left=.098, right=.965, bottom=.31, top=.80, wspace=.34)
    for ax, axis, title, direction in zip(panels, ('along', 'right'),
            ('A   Along track', 'B   Across track'),
            ('Negative behind, positive ahead', 'Negative left, positive right'), strict=True):
        ax.set_title(title, loc='left', color='#142938', pad=20)
        ax.text(0., 1.055, direction, transform=ax.transAxes, color='#415664')
        ax.set_xlim(0, 100)
        ax.set_ylim(5.58, -.58)
        ax.set_yticks(range(6), [f'{m:+d} m'.replace('-', '−') for m in LEVELS])
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.tick_params(length=0, pad=4, colors='#2a434e')
        ax.spines[:].set_visible(False)
        ax.axhline(2.5, color='#c8d1d6', linewidth=.6)
        start = [0.]*6
        for values, color, hatch, label in zip(zip(*data[axis]),
                ('#065d85', '#dce4e8', '#eda954', '#484f58'), (None, None, '////', None),
                ('Same reports, new warning', 'Same reports, other outcome',
                 'Different reports included', 'Insufficient pairs after shift'), strict=True):
            ax.barh(range(6), values, left=start, color=color, height=.69, hatch=hatch,
                    edgecolor='#574425' if hatch else 'none', linewidth=0., label=label)
            start = [x+y for x, y in zip(start, values)]
        for y, (v, *_) in enumerate(data[axis]):
            inside = v >= 18.
            ax.text(v-1.6 if inside else v+1.6, y, f'{v:.1f}%', fontsize=7,
                    color='white' if inside else '#142938', va='center', ha='right' if inside else 'left')
    fig.text(.53, .163, 'Share of the 11,102 usable control windows', ha='center', color='#142938')
    fig.legend(*panels[1].get_legend_handles_labels(), loc='lower center', frameon=False,
               ncol=2, bbox_to_anchor=(.53, -.011))
    with output.open('xb') as f:
        fig.savefig(f, format=output.suffix[1:], dpi=300, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--source', type=Path, default=SOURCE)
    args = parser.parse_args()
    if args.output.suffix not in ('.pdf', '.png', '.svg'):
        parser.error('use .png, .svg or .pdf')
    render(args.source, args.output)
