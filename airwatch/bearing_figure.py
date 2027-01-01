"""Ground-plane projection of a lateral shift and extra report age, in metres."""
import argparse
from math import cos, radians, sin
from pathlib import Path

from .paper_figure_style import WIDTH_IN, save, style


def projection(degrees, lateral, speed=70., extra_s=.1):
    """Oriented ray, normal, shifted report, perpendicular foot and signed distance."""
    theta = radians(degrees)
    ray = -sin(theta), cos(theta)
    normal = cos(theta), sin(theta)
    report = lateral, -speed*extra_s
    along = sum(x*y for x, y in zip(report, ray))
    foot = tuple(along*u for u in ray)
    z = sum(x*y for x, y in zip(report, normal))
    return ray, normal, report, foot, z


def render(destination):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Arc
    from matplotlib.ticker import FuncFormatter

    ink, gray, blue, rust = '#142938', '#445968', '#004f78', '#963a0a'
    with plt.rc_context(style()):
        fig = plt.figure(figsize=(WIDTH_IN, 2.64))
        fig.text(.017, .923, 'A   Horizontal projection on approach', weight='bold', size=9.5, color=ink)
        fig.text(.538, .923, 'B   Distance from the bearing plane', weight='bold', size=9.5, color=ink)
        ax = fig.add_axes([.008, .035, .46, .846])
        ax.set_aspect('equal')
        ax.set(xlim=(-24, 39), ylim=(-25, 20))
        ax.axis('off')
        ray, normal, q, foot, z = projection(39, 25)
        def segment(p, r, color, width=1., ls='-'):
            ax.plot(*zip(p, r), lw=width, ls=ls, color=color, solid_capstyle='round')
        def arrow(p, r, color):
            ax.annotate('', xy=r, xytext=p, arrowprops=dict(
                arrowstyle='-|>', shrinkA=0., shrinkB=0., color=color, lw=1.1, mutation_scale=8))
        def mark(x, y, label, align='center', color=ink, **kwargs):
            ax.text(x, y, label, color=color, ha=align, va='center', **kwargs)
        p = (0., 0.)
        # Aircraft ahead is moving toward the station. The ray is oriented toward the course.
        arrow(tuple(-29*x for x in ray), tuple(20*x for x in ray), gray)
        arrow(p, (0., 17.), ink)
        ax.add_patch(Arc(p, 18, 18, theta1=90, theta2=129, color=gray, lw=.8))
        mark(-4.4, 12.1, '39°')
        mark(-13.8, 17.1, 'To camera', 'right', gray)
        mark(1.2, 16., 'Course', 'left')
        arrow(p, (25., 0.), blue)
        arrow((25., 0.), q, rust)
        mark(12.5, 2.45, '25 m right', color=blue)
        mark(26.5, -3.4, '7 m', 'left', rust)
        mark(-1.6, -2.4, 'Aircraft', 'right')
        mark(26.5, -8.6, 'Older report', 'left', rust)
        segment(foot, q, rust, 1.15, '--')
        corners = [(foot[0]+1.7*(a*ray[0]+b*normal[0]), foot[1]+1.7*(a*ray[1]+b*normal[1]))
                   for a, b in ((1, 0), (1, 1), (0, 1))]
        ax.plot(*zip(*corners), color=gray, lw=.75)
        mark((foot[0]+q[0])/2+1.6, (foot[1]+q[1])/2-2.1, f'{z:.2f} m', color=rust, rotation=39)
        ax.plot(*p, 'o', ms=3.6, color=ink)
        ax.plot(*q, 's', ms=3.5, color=rust)
        mark(6.6, -17.8, 'Bearing', 'right', gray)
        segment((7.5, -17.8), (13.7, -17.8), gray, .6)

        plot = fig.add_axes([.563, .29, .41, .56])
        angles = [j/4 for j in range(241)]
        for offset, age, label, color, line in [
                (25, 0., 'No extra age', ink, '-'),
                (25, .1, 'Right, +100 ms', rust, '--'),
                (-25, .1, 'Left, +100 ms', blue, '-.')]:
            series = [abs(projection(a, offset, extra_s=age)[-1]) for a in angles]
            plot.plot(angles, series, label=label, color=color, ls=line, lw=1.35)
        plot.set(xlim=(0., 60.), ylim=(5., 28.), xticks=[0, 15, 30, 45, 60], yticks=[5, 10, 15, 20, 25])
        plot.set_ylabel('Absolute distance (m)', labelpad=5)
        plot.set_xlabel('Clockwise angle from oriented bearing to course', labelpad=4)
        plot.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x:g}°'))
        plot.spines[['right', 'top']].set_visible(False)
        plot.tick_params(length=0, pad=3, colors=gray)
        plot.grid(axis='y', color='#d7dfe3', linewidth=.6)
        plot.plot(39, z, 's', ms=3.6, color=rust)
        plot.annotate('39°', (39, z), xytext=(-3, -11), textcoords='offset points', color=rust)
        plot.legend(frameon=False, loc='upper center', ncol=3, handlelength=1.8, handletextpad=.45,
                    columnspacing=1.0, bbox_to_anchor=(.5, -.31))
        save(fig, destination)
        plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    render(parser.parse_args().output)
