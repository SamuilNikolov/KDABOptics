"""Cumulative first responses with one warning or two scheduled warnings."""
import argparse
import csv
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/projection_confirm.csv'


def series(path=SOURCE):
    result = {}
    with path.open(encoding='utf8', newline='') as f:
        for r in csv.DictReader(f):
            if (r['profile'], r['clock'], r['horizon_s']) != ('guarded', 'shared', '8'):
                continue
            if (r['shape'], r['shift_m']) not in (('control', '0'), ('step', '25')):
                continue
            gap = int(r['lag_s'])
            key = r['axis'], gap
            n = int(r['quiet'])
            counts = [0]+[int(r[f'by_{s}s']) for s in range(1, 9)]
            if (key in result or n != 3523 or int(r['scheduled']) != 5280 or counts != sorted(counts)
                    or counts[gap] or counts[-1] != int(r['response'])
                    or not counts[-1] <= int(r['opportunities']) <= n):
                raise ValueError('inconsistent onset data')
            result[key] = [100.*x/n for x in counts]
    if set(result) != {(k, g) for k in ('control', 'along', 'right') for g in (0, 1, 4)}:
        raise ValueError('missing conditions')
    return result


def render(output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    data = series()
    ink = '#142d3e'
    muted = '#405b70'
    plt.rcParams.update({'font.size': 8.5, 'axes.titlesize': 9, 'axes.titleweight': 'bold',
                         'svg.fonttype': 'path', 'pdf.fonttype': 42, 'axes.edgecolor': '#82909a'})
    fig, panels = plt.subplots(1, 3, figsize=(8.55, 4.12))
    fig.subplots_adjust(left=.069, right=.985, bottom=.298, top=.742, wspace=.34)
    fig.text(.017, .919, 'How much does a second warning cost?', weight='bold', color=ink, size=13)
    fig.text(.017, .855, 'Optical tracks from rendered footage and simulated 1 Hz reports. Each curve uses 3,523 quiet starts.',
             color=muted, size=9)
    titles = ('A   Unchanged reports', 'B   25 m forward step', 'C   25 m rightward step')
    for ax, axis, title, ymax in zip(panels, ('control', 'along', 'right'), titles, (20, 20, 100), strict=True):
        ax.set_title(title, loc='left', color=ink, pad=9)
        ax.set_ylim(-.036*ymax, 1.035*ymax)
        ax.set_yticks(range(0, ymax+1, ymax//4))
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.set_xlim(-.12, 8.22)
        ax.set_xticks(range(9))
        ax.tick_params(length=0, pad=4, colors=ink)
        ax.grid(axis='y', color='#d7dfe3', linewidth=.6)
        ax.spines[['left', 'right', 'top']].set_visible(False)
        for gap, color, marker, style, text in (
                (0, '#45596a', 'o', '-', 'One warning'),
                (1, '#006c89', 's', '--', 'Two warnings 1 s apart'),
                (4, '#a7450a', '^', '-.', 'Two warnings 4 s apart')):
            ax.step(range(9), data[axis, gap], where='post', color=color, label=text,
                    lw=1.35, linestyle=style, marker=marker, markersize=3.35, markeredgewidth=.8,
                    markerfacecolor='white' if gap else color)
    fig.text(.525, .202, 'Seconds after onset', ha='center', color=ink)
    fig.legend(*panels[0].get_legend_handles_labels(), loc='lower center', frameon=False,
               ncol=3, bbox_to_anchor=(.52, .095), handlelength=3.)
    fig.text(.017, .065, 'A counts first warnings. B and C count first warnings ahead of the matched control. '
             'C uses a wider scale.', color=muted, size=8)
    fig.text(.017, .022, 'Of 5,280 histories, 1,512 lacked a baseline and 245 already warned. '
             'Time excludes camera delivery and processing.', color=muted, size=8)
    with output.open('xb') as f:
        fig.savefig(f, format=output.suffix[1:], dpi=220, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.suffix not in ('.pdf', '.png', '.svg'):
        parser.error('use .png, .svg or .pdf')
    render(args.output)
