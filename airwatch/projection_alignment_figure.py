"""Plot individual event stability for the fixed 1 Hz shared-age replay."""
import argparse
import csv
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/projection_alignment.csv'
B = (0., .25, .5, 1.)
ARMS = (('control', 0), ('along', 25), ('right', 25))


def series(source=SOURCE):
    values = {}
    with source.open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            arm = r['axis'], int(r['shift_m'])
            if (r['profile'], r['clock']) != ('guarded', 'shared') or arm not in ARMS:
                continue
            key = arm, float(r['budget'])
            n, t, p = (int(r[k]) for k in ('nominal', 'timing_only', 'joint'))
            if (key in values or int(r['scheduled']) != 15840 or not 0 <= p <= t <= n
                    or t-p != int(r['lost']) or n == 0):
                raise ValueError('inconsistent nominal and persistent counts')
            values[key] = n, t, p
    if set(values) != {(arm, b) for arm in ARMS for b in B}:
        raise ValueError('missing or extra budget')
    result = []
    for arm in ARMS:
        n, t, p = zip(*(values[arm, b] for b in B))
        if len(set(n)) != 1 or len(set(t)) != 1 or p[0] != t[0] or sorted(p, reverse=True) != list(p):
            raise ValueError('incompatible budgets')
        result.append((n[0], p))
    return result


def render(source, dest):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    values = series(source)
    styles = dict(fontsize=9, color='#243f54')
    with plt.rc_context({'font.size': 9, 'pdf.fonttype': 42, 'axes.edgecolor': '#a1afb9'}):
        fig, axes = plt.subplots(1, 3, figsize=(9.2, 3.92), sharey=True)
        fig.subplots_adjust(left=.078, right=.985, bottom=.26, top=.702, wspace=.14)
        fig.text(.017, .925, 'Which warnings persist under image alignment and timing uncertainty?',
                 fontsize=13.2, weight='bold', color='#102c43')
        fig.text(.018, .857, 'Simulated 1 Hz reports   /   Guarded tracker   /   All exposure choices within ±25 ms',
                 **styles)
        titles = ['Unshifted warnings', '25 m forward, new', '25 m right, new']
        for ax, title, (n, counts), color in zip(axes, titles, values,
                                                  ['#657888', '#ae490c', '#075c82'], strict=True):
            ax.set_title(title, fontsize=10, color='#102c43', weight='bold', loc='left', pad=12)
            scores = [100*x/n for x in counts]
            bars = ax.bar(range(4), scores, color=color, width=.68)
            ax.bar_label(bars, labels=[f'{p:.1f}%' for p in scores], fontsize=8.5, color='#102c43', padding=2)
            ax.set_xticks(range(4), ['0', '0.25', '0.50', '1.00'])
            ax.set_yticks([0., 25., 50., 75., 100.])
            ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
            ax.set_ylim(0, 115)
            ax.set_axisbelow(True)
            ax.grid(axis='y', color='#dbe3e9', linewidth=.55)
            ax.spines[['left', 'top', 'right']].set_visible(False)
            ax.tick_params(length=0, pad=5, colors='#314a5c', labelsize=8.5)
            ax.text(.5, -.26, f'{n:,} original events', transform=ax.transAxes,
                    ha='center', color='#314a5c', fontsize=8.5)
        fig.text(.5, .059, 'Allowed image translation  (1 unit = focal length in pixels / 1,000)',
                 ha='center', **styles)
        with dest.open('xb') as f:
            fig.savefig(f, format=dest.suffix[1:], dpi=200)
        plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.suffix not in ('.pdf', '.png'):
        parser.error('expected a PDF or PNG output')
    render(SOURCE, args.output)
