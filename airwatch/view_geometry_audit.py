"""Audit relative-camera results against the separately frozen local design and packets."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil

import numpy as np

from optics import Lens, axes
from .report_projection import CUT
from .view_geometry import CASES, CONDITIONS, PATHS, VIEWS, windows


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def calibrated(item, name):
    pose = item['views'][name]
    lens = Lens(None, dict(size=[1280, 720], principal_px=[639.5, 359.5], projection=1,
                           fit=1, fov=item['spec']['fov_deg'], k=[0.]*4))
    lens.eye = np.array(pose['eye'])
    lens.R = axes(*pose['aim'])
    return lens


def reference(lens, packets, key):
    """Use absolute positions from the archive and handle four-packet groups directly."""
    clock = 'nominal' if key in ('geometry', 'known_epoch') else key
    reports = packets[clock+'_reports']
    if key == 'geometry':
        reports = reports-packets['noise'][..., :3]
    if key in ('geometry', 'known_epoch'):
        optical = packets['nominal_xyz']
    else:
        frames = 30.*(packets['receipt_s']-packets[clock+'_estimate_s'])
        np.testing.assert_array_equal(frames, np.rint(frames))
        optical = packets['trajectory'][frames.astype(int)]
    anchor, framed = lens.project(optical)
    projected, inside = lens.project(reports)
    if not framed.all():
        raise ValueError('unexpected image loss')
    valid = inside & packets['kept']
    masks = []
    means = []
    for start in range(0, 12, 4):
        subset = slice(start, start+4)
        kept = valid[:, :, subset]
        masks.append(np.packbits(kept, axis=-1, bitorder='little')[..., 0])
        total = np.zeros((*valid.shape[:2], 2))
        for t in range(start, start+4):
            delta = projected[:, :, t]-anchor[:, t]
            total[valid[:, :, t]] += delta[valid[:, :, t]]
        n = kept.sum(axis=-1)
        means.append(total*(1000./lens.f)/np.where(n >= 2, n, np.nan)[..., None])
    return np.stack(means, axis=2), np.stack(masks, axis=2)


def audit(args):
    def guard():
        dirs = (args.root, args.root.parent, args.output.parent, *args.stop_dir)
        if (args.until.tzinfo is None or datetime.now(timezone.utc) >= args.until
                or any((path/'STOP').exists() for path in dirs)
                or shutil.disk_usage(args.output.parent).free < 17.1*1024**3):
            raise InterruptedError('check deadline, stop files and available storage')

    if (args.output.suffix != '.npz' or args.output.exists() or not args.output.resolve().is_relative_to(
            (Path(__file__).resolve().parents[1]/'Results').resolve())):
        raise ValueError('use a fresh private NPZ under Results')
    guard()
    frozen = json.loads((args.root/'design.local.json').read_bytes())
    design = frozen['content']
    raw = json.dumps(design, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    if (frozen['proof'] != args.proof or sha256(raw).hexdigest() != args.proof
            or design['parameters']['arms'] != [list(k) for k in CASES]
            or len(design['flights']) != len(PATHS)):
        raise ValueError('mismatched design')
    archive = dict(design=args.proof, conditions=CONDITIONS, views=VIEWS,
                   axes_order='flight,condition,arm,view,history,window[,coordinate]',
                   arm_axis=[k for k, _ in CASES], shift_m=[m for _, m in CASES],
                   units='1000 * pixel offset / focal length in pixels', cutoff=CUT)
    source = Path(__file__)
    names = ('view_geometry', 'view_geometry_audit', 'view_panel_stats', 'report_projection',
             'novel_motion', 'pixel_clock')
    archive.update({k+'_sha256': digest(source.with_name(k+'.py')) for k in names})
    archive['optics_sha256'] = digest(source.parents[1]/'optics.py')
    residuals, support = [], []
    peak = 0.
    for i, item in enumerate(design['flights']):
        guard()
        path = args.root/f'packets{i:02d}.npz'
        if digest(path) != item['packets']:
            raise ValueError('packet source changed')
        with np.load(path, allow_pickle=False) as data:
            packets = dict(data)
        lenses = [calibrated(item, v) for v in VIEWS]
        for key in CONDITIONS:
            guard()
            delta, mask = windows(i, key)
            for j, lens in enumerate(lenses):
                expected, codes = reference(lens, packets, key)
                observed = delta[:, j]
                np.testing.assert_array_equal(mask[:, j], codes)
                np.testing.assert_allclose(observed, expected, rtol=0., atol=1.e-8, equal_nan=True)
                np.testing.assert_array_equal(np.linalg.norm(observed, axis=-1) >= CUT,
                                              np.linalg.norm(expected, axis=-1) >= CUT)
                peak = max(peak, float(np.nanmax(abs(observed-expected))))
            residuals.append(delta)
            support.append(mask)
    guard()
    shape = (len(PATHS), len(CONDITIONS), *mask.shape)
    archive.update(delta=np.reshape(residuals, (*shape, 2)), masks=np.reshape(support, shape),
                   max_abs_difference=peak)
    with args.output.open('xb') as f:
        np.savez_compressed(f, **archive)
    with np.load(args.output, allow_pickle=False) as stored:
        for key, value in archive.items():
            np.testing.assert_array_equal(value, stored[key])
    print('Verified', int(np.prod(shape)), 'decisions. Maximum residual component difference', peak)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--proof', required=True)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    audit(parser.parse_args())
