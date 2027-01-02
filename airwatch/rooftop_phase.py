"""Exact timing-only design calculation for twelve periodic rooftop position epochs."""
import argparse
from dataclasses import dataclass
from fractions import Fraction

from .rooftop_schedule import SECOND, TOLERANCE


@dataclass(frozen=True)
class Design:
    fps: Fraction
    camera_us: int
    epoch_us: int

    def __post_init__(self):
        if (type(self.fps) not in (int, Fraction) or self.fps <= 0 or
                any(type(x) is not int or x < 0 for x in (self.camera_us, self.epoch_us))):
            raise ValueError('use a positive rational rate and nonnegative integer allowances')

    @property
    def period(self):
        return Fraction(SECOND, self.fps)

    @property
    def margin(self):
        return TOLERANCE - self.camera_us - self.epoch_us

    @property
    def guaranteed(self):
        """Every phase meets the separation test assuming all frames are available."""
        return 2*self.margin >= self.period

    def mask(self, phase):
        """Exposure train at phase + k*period, target epochs at i seconds."""
        if type(phase) not in (int, Fraction):
            raise ValueError('exact phase required')
        period = self.period
        result = 0
        for i in range(12):
            offset = (phase-i*SECOND) % period
            if min(offset, period-offset) <= self.margin:
                result |= 1 << i
        return result

    def cells(self):
        """Open intervals suffice for length. Use mask() at a specific boundary."""
        period = self.period
        edges = {Fraction(0), period}
        if 0 <= self.margin < period/2:
            for i in range(12):
                for sign in (-1, 1):
                    edges.add((i*SECOND + sign*self.margin) % period)
        cuts = sorted(edges)
        for start, end in zip(cuts, cuts[1:]):
            yield start, end, self.mask((start+end)/2)

    def phase_fractions(self):
        """Relative phase lengths with 0, 1, 2 and 3 windows passing."""
        dist = [Fraction(0)]*4
        for a, b, mask in self.cells():
            valid = sum(((mask >> i) & 15).bit_count() >= 2 for i in (0, 4, 8))
            dist[valid] += (b-a)/self.period
        return tuple(dist)

    def summary(self):
        pair = min(Fraction(1), max(Fraction(0), 2*self.margin/self.period))
        dist = self.phase_fractions()
        window = sum(i*x for i, x in enumerate(dist))/3
        # A hypothetical fresh, uniform phase for each report, independent of all others.
        independent = 1-(1-pair)**4-4*pair*(1-pair)**3
        return pair, window, dist[0], dist[3], independent, independent**3


EXAMPLES = tuple(Design(fps, 25_000, epoch) for fps, epoch in
                 ((24, 10_000), (25, 10_000), (Fraction(30_000, 1001), 10_000),
                  (30, 10_000), (60, 10_000), (30, 5_000), (30, 15_000), (60, 20_000)))


def row(d):
    data = [str(d.fps), str(d.camera_us), str(d.epoch_us), str(d.margin)]
    data.extend(f'{100*float(p):.2f}' for p in d.summary())
    return '| '+' | '.join(data)+' |'


def rate(text):
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise argparse.ArgumentTypeError('specify a rate such as 30 or 30000/1001') from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fps', type=rate, help='regular frames per second, e.g. 30000/1001')
    parser.add_argument('--camera-us', type=int, help='exposure half width in microseconds')
    parser.add_argument('--epoch-us', type=int, help='position epoch half width in microseconds')
    args = parser.parse_args(argv)
    designs = EXAMPLES
    if any(v is not None for v in vars(args).values()):
        if any(v is None for v in vars(args).values()):
            parser.error('specify --fps, --camera-us and --epoch-us together')
        try:
            designs = (Design(args.fps, args.camera_us, args.epoch_us),)
        except ValueError as exc:
            parser.error(str(exc))
    print('Ideal timing only. Continuous uniform initial phase, complete track and fixed report age.')
    print('Fractions in percent. Independent phases are a hypothetical comparison.')
    print('| fps | Camera (us) | Epoch (us) | Margin (us) | Pair | Window | None | All three | '
          'Independent window | Independent all |')
    for d in designs:
        print(row(d))
    if len(designs) == 1:
        print('All phases meet separation:', designs[0].guaranteed)


if __name__ == '__main__':
    main()
