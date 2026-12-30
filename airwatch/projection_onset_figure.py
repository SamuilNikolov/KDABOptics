"""Reproduce the two onset curves from the public 1 Hz replay table."""
import argparse
import csv
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/projection_onset.csv'


def series(path):
    data = {}
    with path.open(newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if (r['profile'], r['clock'], r['rule'], r['shift_m']) != ('guarded', 'shared', 'fixed', '25'):
                continue
            key = r['shape'], r['axis']
            n = int(r['scheduled'])
            if key in data or n != 5280 or n != sum(int(r[k]) for k in ('no_baseline', 'already_warning', 'quiet')):
                raise ValueError('duplicate cell or unexpected denominator')
            counts = [0]+[int(r[f'incremental_{j}s']) for j in range(1, 9)]
            balanced = [0.]+[float(r[f'balanced_{j}s']) for j in range(1, 9)]
            if (counts[-1] != int(r['incremental']) or counts[-1] > int(r['followed'])
                    or not 0 <= int(r['followed']) <= int(r['quiet']) <= n
                    or any(not 0. <= a <= b <= 1. for a, b in zip(balanced, balanced[1:]))
                    or any(a > b for a, b in zip(counts, counts[1:]))):
                raise ValueError('invalid cumulative response')
            data[key] = [100.*v/n for v in counts], [100.*v for v in balanced]
    if set(data) != {(s, a) for s in ('step', 'ramp') for a in ('along', 'right')}:
        raise ValueError('incomplete onset grid')
    return data


def render(path, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    data = series(path)
    plt.rcParams.update({'font.size': 8, 'axes.titlesize': 9, 'axes.titleweight': 'bold',
                         'svg.fonttype': 'path', 'pdf.fonttype': 42, 'axes.edgecolor': '#82909a'})
    fig, panels = plt.subplots(1, 2, figsize=(7.16, 3.12), sharey=True)
    fig.subplots_adjust(left=.099, right=.985, bottom=.335, top=.87, wspace=.11)
    for ax, shape, title in zip(panels, ('step', 'ramp'),
            ('A   Immediate 25 m step', 'B   Six-second ramp to 25 m'), strict=True):
        ax.set_title(title, loc='left', color='#142938', pad=9)
        ax.set_ylim(-3, 73)
        ax.set_yticks(range(0, 71, 10))
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.set_xlim(-.12, 8.15)
        ax.set_xticks(range(9))
        ax.tick_params(length=0, pad=4, colors='#2a434e')
        ax.grid(axis='y', color='#d7dfe3', linewidth=.6)
        ax.spines[['left', 'right', 'top']].set_visible(False)
        for axis, color, marker, label in (('right', '#ba4a09', 's', 'Rightward'),
                                             ('along', '#065d85', 'o', 'Forward')):
            pooled, balanced = data[shape, axis]
            ax.step(range(9), pooled, where='post', label=label+' · pooled', color=color,
                    marker=marker, markersize=3.1, markeredgewidth=.4, linewidth=1.3)
            ax.step(range(9), balanced, where='post', label=label+' · equal passage weight',
                    color=color, linestyle='--', linewidth=1.05, marker=marker, markersize=2.8,
                    markeredgewidth=.7, markerfacecolor='white')
    panels[0].set_ylabel('Incremental warnings / scheduled', color='#142938', labelpad=5)
    fig.text(.54, .19, 'Time since displacement began (s)', ha='center', color='#142938')
    fig.legend(*panels[0].get_legend_handles_labels(), loc='lower center', frameon=False,
               ncol=2, bbox_to_anchor=(.54, -.005), handlelength=3.)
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
