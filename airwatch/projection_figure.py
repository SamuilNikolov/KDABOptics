"""Reproduce the two-sided response and coverage plot from the public tables."""
import argparse
import csv
from pathlib import Path

if __package__:
    from .paper_figure_style import WIDTH_IN, save, style
else:
    from paper_figure_style import WIDTH_IN, save, style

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

    levels, data = series(path)
    with plt.rc_context(style()):
        fig, panels = plt.subplots(1, 3, figsize=(WIDTH_IN, 2.78), sharey=True)
        try:
            draw(fig, panels, levels, data)
            save(fig, output)
        finally:
            plt.close(fig)


def draw(fig, panels, levels, data):
    from matplotlib.ticker import PercentFormatter

    fig.subplots_adjust(left=.072, right=.985, bottom=.32, top=.80, wspace=.15)
    for ax, rule, label, measure in zip(panels, ('fixed', 'train99', 'coverage'),
            ('A   Fixed threshold of 5', 'B   Calibrated 99th percentile', 'C   Coverage'),
            ('Warnings per usable window', 'Warnings per usable window',
             'Usable fraction of scheduled windows'), strict=True):
        ax.set_title(label, loc='left', color='#142938', pad=21)
        ax.text(0., 1.055, measure, transform=ax.transAxes, color='#415664')
        ax.set_ylim(-3, 104)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.set_xlim(-106, 106)
        ax.set_xticks([-100, -50, 0, 50, 100])
        ax.tick_params(length=0, pad=4, colors='#2a434e')
        ax.grid(axis='y', color='#c9d2d7', linewidth=.55)
        ax.axvline(0., color='#8796a2', linewidth=.65, linestyle=':')
        ax.spines[['left', 'right', 'top']].set_visible(False)
        for k, color, marker, line, text in (
                ('right', '#ad420c', 's', '-', 'Across track (positive to the right)'),
                ('along', '#004f78', 'o', '--', 'Along track (positive forward)')):
            ax.plot(levels, data[k, rule], label=text, marker=marker, markersize=3.35,
                    linewidth=1.15, linestyle=line, color=color, markeredgewidth=.75,
                    markerfacecolor='white' if k == 'along' else color)
    fig.text(.53, .16, 'Injected horizontal displacement (m)', ha='center', color='#142938')
    fig.legend(*panels[0].get_legend_handles_labels(), loc='lower center', frameon=False,
               ncol=2, bbox_to_anchor=(.53, .004))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--source', type=Path, default=SOURCE)
    args = parser.parse_args()
    if args.output.suffix not in ('.pdf', '.png', '.svg'):
        parser.error('use .png, .svg or .pdf')
    render(args.source, args.output)
