"""Draw the planned-geometry sensitivity figure from reproducible aggregate counts."""
import argparse
import csv
from pathlib import Path

if __package__:
    from .paper_figure_style import WIDTH_IN, save, style
else:
    from paper_figure_style import WIDTH_IN, save, style

SOURCE = Path(__file__).resolve().parents[1]/'docs/metrics/view_geometry.csv'
TIMING = ('geometry', 'known_epoch', 'nominal', 'late100', 'receipt')
VIEWS = ('near', 'oblique')


def series(source=SOURCE):
    lookup = {}
    with source.open(encoding='utf8', newline='') as f:
        for r in csv.DictReader(f):
            key = r['condition'], r['view'], r['axis'], int(r['shift_m'])
            n, valid, control, flags, new, cleared, same = (int(r[k]) for k in (
                'scheduled', 'usable', 'control_warning', 'warning', 'new', 'cleared', 'paired'))
            if (key in lookup or n != 2880 or not 0 <= cleared <= control <= valid <= n
                    or same != valid or valid != int(r['control_usable'])
                    or not 0 <= new <= valid-control or flags != control+new-cleared
                    or not 0 <= flags <= valid or (key[2] == 'control' and (new or cleared))):
                raise ValueError('inconsistent paired counts')
            lookup[key] = (control, new, n, valid)
    expected = {(c, v, k, m) for c in TIMING for v in VIEWS for k, m in
                [('control', 0), ('along', -25), ('along', 25), ('right', -25), ('right', 25)]}
    if set(lookup) != expected:
        raise ValueError('missing or extra condition')
    out = {}
    for c in TIMING:
        for v in VIEWS:
            ctrl, _, n, usable = lookup[c, v, 'control', 0]
            out[c, v, 0] = 100.*ctrl/n
            for m in (-25, 25):
                other, new, _, support = lookup[c, v, 'along', m]
                if (other, support) != (ctrl, usable):
                    raise ValueError('different control windows')
                out[c, v, m] = 100.*new/n
    return out


def render(source, dest):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    data = series(source)
    labels = ['Geometry only', 'Known epoch', 'Nominal age', 'Extra 100 ms', 'Receipt time']
    with plt.rc_context(style()):
        fig, panels = plt.subplots(1, 3, figsize=(WIDTH_IN, 3.18), sharey=True)
        fig.subplots_adjust(left=.145, right=.985, top=.81, bottom=.20, wspace=.14)
        for ax, shift, title in zip(panels, (0, 25, -25),
                ('A   No displacement', 'B   25 m forward', 'C   25 m behind'), strict=True):
            ax.set_title(title, loc='left', color='#142938', pad=20)
            metric = 'Warnings' if not shift else 'New warnings'
            ax.text(0., 1.045, metric+' per scheduled window', transform=ax.transAxes, color='#415664')
            ax.set_xlim(0., 122.)
            ax.set_xticks([0., 50., 100.])
            ax.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
            ax.set_ylim(4.5, -.5)
            ax.set_yticks(range(5), labels)
            ax.set_axisbelow(True)
            ax.grid(axis='x', color='#d7dfe3', linewidth=.55)
            ax.tick_params(length=0, pad=4, colors='#2a434e')
            ax.spines[['left', 'top', 'right']].set_visible(False)
            for view, offset, color, label in (('near', -.19, '#004f78', 'Near axis (5.4–13.6°)'),
                                              ('oblique', .19, '#963a0a', 'Oblique (30.7–49.9°)')):
                values = [data[k, view, shift] for k in TIMING]
                ys = [j+offset for j in range(len(values))]
                ax.barh(ys, values, height=.255, edgecolor=color, linewidth=.55,
                        color=color if view == 'near' else '#fff1df', label=label,
                        hatch=None if view == 'near' else '////')
                for y, rate in zip(ys, values, strict=True):
                    ax.text(rate+2., y, f'{rate:.1f}', color='#142938', va='center',
                            bbox=dict(facecolor='white', edgecolor='none', pad=.2))
        fig.legend(*panels[0].get_legend_handles_labels(), loc='lower center', frameon=False,
                   ncol=2, bbox_to_anchor=(.60, .006))
        fig.text(.028, .052, 'Exact image positions', fontweight='bold', color='#142938')
        save(fig, dest)
        plt.close(fig)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--source', type=Path, default=SOURCE)
    opts = p.parse_args()
    if opts.output.suffix not in ('.pdf', '.png', '.svg'):
        p.error('use .png, .svg or .pdf')
    render(opts.source, opts.output)
