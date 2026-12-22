"""Compare one and two OpenCV threads on identical decoded development frames.

Smoke test from the repository root with a fresh output name:
python -m airwatch.paired_timing --name TimingSmoke --max-clips 1 --limit 90
"""
import argparse
from itertools import islice
import json
import platform
from time import perf_counter

import cv2
import numpy as np

from .images import SWEEPS
from .infer import Network
from .recordings import Recording, STORE, WORK
from .run import Analyzer
from .score import runway_view, table
from .shape import CROP_MODES

GROUPS = ('WX_Heavy', 'M4', 'M6')
THREADS = (1, 2)


def recordings(groups):
    for group in dict.fromkeys(groups):
        if group not in GROUPS:
            raise ValueError('development groups only')
        files = sorted(STORE.glob(group + '_*/*/Live.mp4'))
        if not files:
            raise FileNotFoundError(group)
        for path in files:
            yield path.parent


def samples(rec, stride):
    last = -np.inf
    for i, frame in rec.frames(stride):
        stamp = rec.scene[i]
        if stamp > last:
            last = stamp
            yield i, stamp, frame


def threads(n):
    cv2.setNumThreads(n)
    if cv2.getNumThreads() != n:
        raise RuntimeError(f'OpenCV did not select {n} threads')


def compare(rec, engines, *, block=8, warmup=30, limit=0, stride=1, reverse=False):
    """Alternate AB/BA blocks. Both engines consume every frame in scene order."""
    stream = islice(samples(rec, stride), limit or None)
    rows = []
    while batch := list(islice(stream, block)):
        order = THREADS[::-1] if reverse else THREADS
        times, outputs = {}, {}
        for n in order:
            threads(n)
            engine = engines[n]
            times[n], outputs[n] = [], []
            for _, stamp, frame in batch:
                start = perf_counter()
                result = engine.step({0: rec.crop(frame)}, stamp)
                times[n].append((perf_counter() - start) * 1000)
                outputs[n].append(result)
        for j, (i, stamp, _) in enumerate(batch):
            # Compare every public field and observation order, including warmup.
            a, b = (json.dumps(outputs[n][j], sort_keys=True, allow_nan=False) for n in THREADS)
            rows.append(dict(frame=i, t=stamp, warmup=len(rows) < warmup, first=order[0],
                             ms1=times[1][j], ms2=times[2][j], exact=a == b,
                             observations1=len(outputs[1][j]), observations2=len(outputs[2][j])))
        reverse = not reverse
    if len(rows) <= warmup:
        raise ValueError('no measured frames after warmup')
    return rows


def summarize(rows, n):
    warm = [r[f'ms{n}'] for r in rows if r['warmup']]
    measured = [r[f'ms{n}'] for r in rows if not r['warmup']]
    mismatches = [r['frame'] for r in rows if not r['exact']]
    median, p95, p99 = np.percentile(measured, [50, 95, 99])
    return dict(opencv_threads=n, warmup_frames=len(warm), warmup_total_ms=round(sum(warm), 3),
                timed_frames=len(measured), ms50=round(median, 3), ms95=round(p95, 3),
                ms99=round(p99, 3), over_30hz_budget=sum(ms > 1000 / 30 for ms in measured),
                compared_frames=len(rows), observations=sum(r[f'observations{n}'] for r in rows),
                mismatches=len(mismatches), first_mismatch=mismatches[0] if mismatches else None)


def run(args):
    clips = list(islice(recordings(args.groups), args.max_clips or None))
    nets = {}
    for n in THREADS:
        threads(n)
        nets[n] = Network(args.weights, backend=args.backend)
    folder = WORK / 'weather' / args.name
    folder.mkdir(parents=True, exist_ok=False)
    settings = dict(vars(args), providers=nets[1].providers, opencv=cv2.__version__,
                    platform=platform.platform(), arch=platform.machine())
    (folder / 'params.json').write_text(json.dumps(settings, indent=2), encoding='utf8')
    summary, frames = [], []
    for k, clip in enumerate(clips):
        key = clip.relative_to(STORE).as_posix()
        rec = Recording(clip)
        runway = runway_view(rec.lenses[0]) if args.centerline else None
        engines = {}
        for n in THREADS:
            threads(n)
            engines[n] = Analyzer(rec.lenses, nets[n], runway, args.method, args.normalize,
                                  args.segment, args.outline, args.sweep, args.crop_mode, args.history,
                                  pair=args.pair, recheck=args.recheck, confirmations=args.confirmations,
                                  clutter_check=args.clutter_check)
        rows = compare(rec, engines, block=args.block, warmup=args.warmup, limit=args.limit,
                       stride=args.stride, reverse=bool(k % 2))
        frames.extend(dict(clip=key, **row) for row in rows)
        for n in THREADS:
            report = dict(clip=key, **summarize(rows, n))
            summary.append(report)
            print(report, flush=True)
    table(folder / 'frames.csv', frames)
    table(folder / 'summary.csv', summary)
    if any(r['mismatches'] for r in summary):
        raise SystemExit(f'Output mismatch. See {folder / "frames.csv"}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name', required=True, help='fresh directory name inside Results/Recognition/weather')
    p.add_argument('--groups', nargs='+', choices=GROUPS, default=['WX_Heavy'])
    p.add_argument('--max-clips', type=int, default=0, help='first N clips overall, zero for all')
    p.add_argument('--limit', type=int, default=0, help='frames per clip including warmup, zero for all')
    p.add_argument('--warmup', type=int, default=30, help='initial frames excluded per clip')
    p.add_argument('--block', type=int, default=8, help='frames per AB or BA block, 1 to 32')
    p.add_argument('--stride', type=int, default=1)
    p.add_argument('--backend', default='cpu')
    p.add_argument('--weights')
    p.add_argument('--segment')
    p.add_argument('--outline')
    p.add_argument('--pair', nargs=2, metavar=('MASK', 'HEAD'))
    p.add_argument('--sweep', choices=SWEEPS, default='basic')
    p.add_argument('--crop-mode', choices=CROP_MODES, default='native')
    p.add_argument('--history', type=float, default=1.2)
    p.add_argument('--recheck', action='store_true')
    p.add_argument('--confirmations', type=int, default=0)
    p.add_argument('--clutter-check', action='store_true')
    p.add_argument('--normalize', action='store_true')
    p.add_argument('--method', choices=['silhouette', 'ridge', 'cnn', 'jet-hog'], default='silhouette')
    p.add_argument('--centerline', action='store_true')
    args = p.parse_args()
    if not args.name.isidentifier():
        p.error('use a fresh identifier as the output name')
    if not 1 <= args.block <= 32 or args.stride < 1 or min(args.warmup, args.max_clips) < 0:
        p.error('invalid block, stride, warmup or clip count')
    if args.limit and args.limit <= args.warmup:
        p.error('frame limit must exceed warmup')
    previous = cv2.getNumThreads()
    try:
        run(args)
    finally:
        cv2.setNumThreads(previous)


if __name__ == '__main__':
    main()
