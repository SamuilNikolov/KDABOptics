"""Paired age sensitivity, in percentage points of the eligible sample."""
import argparse
import csv
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/projection_age_pairs.csv'
DISPLAY = [('along', 25, '25 m forward'), ('along', -25, '25 m behind'),
           ('right', -25, '25 m left'), ('right', 25, '25 m right'), ('control', 0, 'Unshifted')]


def series(source=SOURCE):
    out = {}
    totals = {}
    with source.open(encoding='utf8', newline='') as f:
        for r in csv.DictReader(f):
            profile = r['profile']
            key = profile, r['axis'], int(r['shift_m'])
            n = int(r['eligible'])
            points = [int(r[k]) for k in ('varying_min', 'common_min', 'net', 'common_max', 'varying_max')]
            baseline, older, gain, loss, ga, la, gp, lp, both = [int(r[k]) for k in (
                'original', 'older', 'gained', 'lost', 'gain_all', 'loss_all', 'gain_any', 'loss_any', 'both_signs')]
            if (key in out or n <= 0 or int(r['scheduled']) != 15840
                    or n + int(r['no_support']) + int(r['changed_mask']) != 15840
                    or n != totals.setdefault(profile, n)
                    or r['endpoint'] != ('new' if key[-1] else 'warning')
                    or not 0 <= loss <= baseline <= n or not 0 <= gain <= n-baseline
                    or not 0 <= ga <= gain <= gp <= n or not 0 <= la <= loss <= lp <= n
                    or not max(0, gp+lp-n) <= both <= min(gp-ga, lp-la)
                    or older-baseline != gain-loss or points[2] != gain-loss
                    or points[0] != ga-lp or points[-1] != gp-la or points != sorted(points)):
                raise ValueError('inconsistent paired age results')
            rates = [100*x/n for x in points]
            for side, index in [('low', 0), ('high', -1)]:
                if abs(float(r[side+'_pooled_pp'])-rates[index]) > 5.1e-7:
                    raise ValueError('incorrect percentage-point conversion')
            out[key] = rates
    if set(out) != {(p, axis, m) for p in ('guarded', 'bundled') for axis, m, _ in DISPLAY}:
        raise ValueError('incomplete paired age table')
    return out, totals


def render(source, dest):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    data, totals = series(source)
    styles = {'font.size': 8, 'axes.titlesize': 9, 'axes.titleweight': 'bold', 'pdf.fonttype': 42}
    dark, blue, rust = '#193141', '#06608a', '#b7490a'
    with plt.rc_context(styles):
        fig, panels = plt.subplots(1, 2, figsize=(7.16, 3.5), sharey=True)
        fig.subplots_adjust(left=.174, right=.97, top=.81, bottom=.29, wspace=.16)
        for ax, profile, label in zip(panels, ('guarded', 'bundled'), ('A   Guarded', 'B   Silhouette')):
            ax.set_title(label, loc='left', color=dark, pad=20)
            ax.text(0., 1.055, f'{totals[profile]:,} eligible windows', transform=ax.transAxes, color=dark)
            if max(abs(x) for key, series_ in data.items() if key[0] == profile for x in series_) > 4:
                raise ValueError('update plot range')
            ax.set_xlim(-4.2, 4.2)
            ax.set_xticks([-4, -2, 0, 2, 4])
            ax.set_ylim(4.5, -.5)
            ax.set_yticks(range(5), [name for _, _, name in DISPLAY])
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, pad=4, colors=dark)
            ax.grid(axis='x', color='#d7dfe3', linewidth=.6)
            ax.axvline(0., color='#85939d', linewidth=.85)
            ax.axhline(3.5, color='#afbcc3', ls='--', linewidth=.65)
            for y, (axis, m, _) in enumerate(DISPLAY):
                a, b, point, c, d = data[profile, axis, m]
                ax.plot([a, d], [y-.17]*2, color=blue, linewidth=1.15, marker='|', markersize=4)
                ax.plot([b, c], [y+.17]*2, color=rust, linewidth=1.65, marker='|', markersize=4)
                ax.plot(point, y, marker='o', markeredgecolor='white', markeredgewidth=.55,
                        color=dark, markersize=4.5, zorder=5)
        handles = [Line2D([], [], color=blue, linewidth=1.15, marker='|', label='Offset per report'),
                   Line2D([], [], color=rust, linewidth=1.65, marker='|', label='Common offset'),
                   Line2D([], [], color=dark, linestyle='none', marker='o', markersize=4, label='Zero offset')]
        fig.text(.56, .14, 'Change in warning yield with 100 ms of additional report age (percentage points)',
                 ha='center', color=dark)
        fig.legend(handles=handles, loc='lower center', frameon=False, ncol=3, bbox_to_anchor=(.55, .013))
        with dest.open('xb') as f:
            fig.savefig(f, format=dest.suffix[1:], dpi=240, facecolor='white')
        plt.close(fig)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--source', type=Path, default=SOURCE)
    opts = p.parse_args()
    if opts.output.suffix not in ('.pdf', '.png'):
        p.error('supply a .png or .pdf output')
    render(opts.source, opts.output)
