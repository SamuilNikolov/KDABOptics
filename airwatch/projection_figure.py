"""Reproduce the two-sided response and coverage plot from the public tables."""
import argparse
import csv
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/projection_thresholds.csv'


def series(path):
    rows = {}
    with path.open(newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if (r['profile'], r['clock']) != ('guarded', 'shared'):
                continue
            key = r['rule'], r['axis'], int(r['shift_m'])
            n, ok, warn = (int(r[k]) for k in ('scheduled', 'available', 'warnings'))
            if key in rows or not 0 <= warn <= ok <= n or n != 15840 or not ok:
                raise ValueError('inconsistent counts or unsupported point')
            rows[key] = ok, warn, n
    levels = sorted({m for _, _, m in rows})
    if len(levels) != 17 or len(rows) != 66 or levels != [-x for x in reversed(levels)]:
        raise ValueError('incomplete treatment grid')
    data = {}
    for axis in ('along', 'right'):
        for rule in ('fixed', 'train99'):
            records = [rows[rule, axis if m else 'control', m] for m in levels]
            data[axis, rule] = [100.*w/a for a, w, _ in records]
            support = [100.*a/n for a, _, n in records]
            if data.setdefault((axis, 'coverage'), support) != support:
                raise ValueError('a threshold changed coverage')
    return levels, data


def render(path, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    levels, data = series(path)
    plt.rcParams.update({'font.size': 8, 'axes.titlesize': 9, 'axes.titleweight': 'bold',
                         'svg.fonttype': 'path', 'pdf.fonttype': 42, 'axes.edgecolor': '#82909a'})
    fig, panels = plt.subplots(1, 3, figsize=(7.16, 2.92), sharey=True)
    fig.subplots_adjust(left=.072, right=.985, bottom=.32, top=.80, wspace=.15)
    for ax, rule, label, measure in zip(panels, ('fixed', 'train99', 'coverage'),
            ('A   Fixed threshold', 'B   Calibrated threshold', 'C   Coverage'),
            ('Warnings / usable', 'Warnings / usable', 'Usable / scheduled'), strict=True):
        ax.set_title(label, loc='left', color='#142938', pad=21)
        ax.text(0., 1.055, measure, transform=ax.transAxes, color='#415664')
        ax.set_ylim(-3, 104)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.set_xlim(-106, 106)
        ax.set_xticks([-100, -50, 0, 50, 100])
        ax.tick_params(length=0, pad=4, colors='#2a434e')
        ax.grid(axis='y', color='#d7dfe3', linewidth=.6)
        ax.axvline(0., color='#8796a2', linewidth=.65, linestyle=':')
        ax.spines[['left', 'right', 'top']].set_visible(False)
        for k, color, marker, style, text in (
                ('right', '#ba4a09', 's', '-', 'Across track  (+ right)'),
                ('along', '#065d85', 'o', '--', 'Along track  (+ forward)')):
            ax.plot(levels, data[k, rule], label=text, marker=marker, markersize=3.0,
                    linewidth=1.35, linestyle=style, color=color, markeredgewidth=.4)
    fig.text(.53, .16, 'Injected horizontal displacement (m)', ha='center', color='#142938')
    fig.legend(*panels[0].get_legend_handles_labels(), loc='lower center', frameon=False,
               ncol=2, bbox_to_anchor=(.53, .004))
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
