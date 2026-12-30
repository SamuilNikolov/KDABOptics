"""Paired warning times on ten analytical trajectories with exact image points."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path

import numpy as np

from .pixel_clock import DRAWS, RECEIPTS, SEED, noise
from .projection_onset import DURATION, ONSET, STATUS, decide, rolling, summarize
from .report_projection import CUT
from .view_geometry import CASES, CONDITIONS, PATHS, SEED_OFFSET, VIEWS, check, geometry, trial
from .view_geometry_lag import transitions
from .view_panel_stats import contrast


ARMS = (('control', 'control', 0),) + tuple(
    (shape, axis, m) for shape in ('step', 'ramp') for axis, m in CASES[1:])


def transient(reports, epoch):
    """Apply the displacement at measurement time. Preserve position errors."""
    if (reports.shape != (len(CASES), DRAWS, 12, 3) or epoch.shape != (DRAWS, 12)
            or not np.isfinite(epoch).all() or np.any(epoch[:, :4] >= ONSET)
            or np.any(epoch[:, 4:] <= ONSET) or np.any(epoch > RECEIPTS)):
        raise ValueError('invalid schedule')
    progress = dict(step=(epoch >= ONSET).astype(float), ramp=np.clip((epoch-ONSET)/DURATION, 0., 1.))
    out = [reports[0]]
    shift = [np.zeros_like(epoch)]
    for shape, axis, m in ARMS[1:]:
        fraction = progress[shape]
        target = reports[CASES.index((axis, m))]
        out.append(reports[0]+fraction[..., None]*(target-reports[0]))
        shift.append(m*fraction)
    return np.stack(out), np.stack(shift)


def capture(i, clock):
    path, lenses = geometry(i)
    draws = noise(SEED_OFFSET+i)
    epoch = RECEIPTS-(.6 if clock == 'late100' else .5)-draws.jitter
    fixed, optical = trial(path, draws, clock)
    reports, amount = transient(fixed, epoch)
    result = []
    for lens in lenses:
        anchor, visible = lens.project(optical)
        if not visible.all():
            raise ValueError('optical point outside planned view')
        scores, masks, outside = rolling(lens, reports, anchor, (~draws.retained).astype('u1'))
        status, first, last = decide(scores, masks, CUT)
        # Receipt 7 s (index 4) is the first possible follow-up after the 6 s onset.
        index = first.astype(int)+3
        magnitude = np.where(first > 0, np.take_along_axis(amount, index[..., None], axis=-1)[..., 0],
                             np.nan)
        result.append(dict(status=status, first_s=first, last_s=last, trigger_m=magnitude,
                           scores=scores, masks=masks, outside=outside))
    return dict(epoch_s=epoch, kept=draws.retained, displacement_m=amount,
                **{k: np.stack([r[k] for r in result]) for k in result[0]})


def by_time(state, time, horizon):
    if (state.shape != time.shape or state.ndim != 3 or state.shape[1] != 2 or not 1 <= horizon <= 8
            or np.any(state >= len(STATUS)) or np.any(time > 8)
            or not np.array_equal(time > 0, state >= 4)):
        raise ValueError('inconsistent paired histories')
    return (state == STATUS.index('incremental')) & (time <= horizon), state >= 2


def comparison(event, baseline, types):
    """Preserve the paired history axis. The last singleton is a single decision horizon."""
    if (event.shape != baseline.shape or np.any(event & ~baseline)
            or event.dtype.kind != 'b' or baseline.dtype.kind != 'b'):
        raise ValueError('invalid quiet baseline')
    new = event[..., None]
    common = np.broadcast_to(baseline.all(axis=1, keepdims=True)[..., None], new.shape)
    return contrast(dict(new=new, common=common, common_warn=common & new), types)[0]


def tables(data):
    totals, differences, lag = [], [], []
    groups = np.repeat(np.arange(len(PATHS)), DRAWS)
    for j, (shape, axis, m) in enumerate(ARMS):
        key = dict(shape=shape, axis=axis, shift_m=m)
        for k, condition in enumerate(CONDITIONS):
            status, first, last, amount = [data[name][k, :, :, j] for name in
                                           ('status', 'first_s', 'last_s', 'trigger_m')]
            for v, view in enumerate(VIEWS):
                row = summarize(status[:, v].ravel(), first[:, v].ravel(), last[:, v].ravel(),
                                amount[:, v].ravel(), groups)
                totals.append(dict(key, condition=condition, view=view, **row))
            if not j:
                continue
            for horizon in (4, 8):
                event, quiet = by_time(status, first, horizon)
                row = comparison(event, quiet, data['aircraft_group'])
                differences.append(dict(key, condition=condition, horizon_s=horizon, **row))
        if not j:
            continue
        for horizon in (4, 8):
            def extract(name):
                idx = CONDITIONS.index(name)
                return by_time(data['status'][idx, :, :, j], data['first_s'][idx, :, :, j], horizon)
            a, base = extract('nominal')
            b, late = extract('late100')
            for v, view in enumerate(VIEWS):
                row = transitions(a[:, v, :, None], b[:, v, :, None], (base & late)[:, v, :, None])
                lag.append(dict(key, view=view, horizon_s=horizon, **row))
    return {'view_onset.csv': totals, 'view_onset_contrast.csv': differences, 'view_onset_lag.csv': lag}


def calculate():
    records = [capture(i, c) for c in CONDITIONS for i in range(len(PATHS))]
    data = {k: np.stack([r[k] for r in records]).reshape(len(CONDITIONS), len(PATHS), *r0.shape)
            for k, r0 in records[0].items()}
    if data['scores'].shape != (5, 10, 2, 9, DRAWS, 9):
        raise ValueError('incomplete panel')
    modules = ['view_onset', 'projection_onset', 'view_geometry', 'view_geometry_lag', 'view_panel_stats',
               'report_projection', 'pixel_clock', 'novel_motion']
    data.update(seed=SEED+SEED_OFFSET+np.arange(len(PATHS)), aircraft_group=np.arange(len(PATHS)) % 5,
                design=np.array(PATHS), condition=CONDITIONS, view=VIEWS, outcome=STATUS, arms=ARMS,
                receipts_s=RECEIPTS, cutoff=CUT, onset_s=ONSET, ramp_s=DURATION,
                score_units='1000 pixels / focal length', score_axes='clock path view arm history decision',
                code=modules, numpy=np.__version__,
                code_sha256=[sha256(Path(__file__).with_name(k+'.py').read_bytes()).hexdigest()
                             for k in modules])
    return tables(data), data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='fresh private directory under Results')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    directory = root/'docs'/'metrics'
    result, data = calculate()
    if args.write:
        directory = args.write.resolve()
        if not directory.is_relative_to((root/'Results').resolve()):
            parser.error('write private output only under Results')
        directory.mkdir(parents=True, exist_ok=False)
        archive = directory/'view-onset.local.npz'
        with archive.open('xb') as f:
            np.savez_compressed(f, **data)
        with np.load(archive, allow_pickle=False) as copy:
            for name, x in data.items():
                np.testing.assert_array_equal(copy[name], x)
        for name, rows in result.items():
            with (directory/name).open('x', encoding='utf8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
    check(directory, result)
    print('Verified', data['scores'].size, 'analytical checks and', sum(map(len, result.values())), 'rows.')


if __name__ == '__main__':
    main()
