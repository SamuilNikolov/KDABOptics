"""Forward step and ramp responses in two analytical views."""
import argparse
import csv
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/view_onset.csv'


def series(path=SOURCE):
    out = {}
    with path.open(newline='', encoding='utf8') as f:
        for row in csv.DictReader(f):
            if (row['axis'], row['shift_m']) != ('along', '25') or row['condition'] not in ('nominal', 'late100'):
                continue
            key = row['shape'], row['view'], row['condition']
            n = int(row['scheduled'])
            x = [0]+[int(row[f'incremental_{s}s']) for s in range(1, 9)]
            if (key in out or n != 960 or x != sorted(x) or x[-1] != int(row['incremental'])
                    or not x[-1] <= int(row['followed']) <= int(row['quiet']) <= n):
                raise ValueError('inconsistent cumulative counts')
            out[key] = [100.*value/n for value in x]
    if set(out) != {(s, v, t) for s in ('step', 'ramp') for v in ('near', 'oblique')
                    for t in ('nominal', 'late100')}:
        raise ValueError('incomplete onset curves')
    return out


def render(output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    data = series()
    ink = '#172d3a'
    plt.rcParams.update({'font.size': 8, 'axes.titlesize': 9, 'axes.titleweight': 'bold',
                         'svg.fonttype': 'path', 'pdf.fonttype': 42, 'axes.edgecolor': '#82909a'})
    fig, panels = plt.subplots(1, 2, figsize=(7.16, 3.89), sharey=True)
    fig.subplots_adjust(left=.095, right=.985, bottom=.298, top=.745, wspace=.105)
    fig.text(.025, .925, 'First warning after a 25 m forward displacement', weight='bold', color=ink, size=12)
    fig.text(.025, .86, 'Exact image points on ten simulated paths. Each curve includes 960 paired report histories.',
             color='#365267', size=8.5)
    for ax, kind, title in zip(panels, ('step', 'ramp'), ('A   Immediate step', 'B   Six-second ramp'), strict=True):
        ax.set_title(title, loc='left', color=ink, pad=8)
        ax.set_ylim(-3., 92.)
        ax.set_yticks(range(0, 91, 15))
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.set_xlim(-.12, 8.15)
        ax.set_xticks(range(9))
        ax.tick_params(length=0, pad=4, colors=ink)
        ax.grid(axis='y', color='#d7dfe3', linewidth=.6)
        ax.spines[['left', 'right', 'top']].set_visible(False)
        ax.axvline(4, color='#91a5b1', lw=.8, zorder=1, linestyle=':')
        for view, color, marker, label in [('oblique', '#006489', 'o', 'Oblique'),
                                            ('near', '#a64312', 's', 'Near axis')]:
            for condition, style, text in [('nominal', '-', 'nominal age'), ('late100', '--', '100 ms older')]:
                ax.step(range(9), data[kind, view, condition], color=color, where='post', lw=1.2,
                        marker=marker, markersize=3.1, markeredgewidth=.8, linestyle=style,
                        markerfacecolor=color if style == '-' else 'white', label=label+' · '+text)
    panels[0].set_ylabel('Incremental warnings / scheduled', color=ink, labelpad=5)
    fig.text(.54, .195, 'Time since displacement began (s)', ha='center', color=ink)
    fig.legend(*panels[0].get_legend_handles_labels(), loc='lower center', frameon=False,
               ncol=2, bbox_to_anchor=(.54, .047), handlelength=3.)
    fig.text(.54, .025, 'A first warning counts only if it precedes the matched control on the same reports.',
             ha='center', color='#365267', size=7.6)
    with output.open('xb') as f:
        fig.savefig(f, format=output.suffix[1:], dpi=240, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.suffix not in ('.pdf', '.png', '.svg'):
        parser.error('use .png, .svg or .pdf')
    render(args.output)
