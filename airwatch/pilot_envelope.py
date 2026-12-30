"""Audit one completed development flight after optical decisions have been sealed."""
import argparse
import json
from pathlib import Path

import numpy as np


def envelope_box(lens, vertices, positions, rotations):
    """Project the static source hull at each realized pose. Reject clipped geometry."""
    xyz = vertices @ rotations + positions[:, None, :]
    uv, inside = lens.project(xyz)
    if not inside.all() or not np.isfinite(uv).all():
        raise ValueError('incomplete projected envelope')
    low, high = uv.min(axis=1), uv.max(axis=1)
    if np.any(high <= low):
        raise ValueError('degenerate envelope')
    return np.column_stack(((low+high)*.5, high-low))


def width_bound(rays, matrix, focal, radius):
    """An orientation-independent upper bound on the width of the reference sphere."""
    if (rays.ndim != 2 or rays.shape[1] != 3 or matrix.shape != (3, 3)
            or not np.isfinite(rays).all() or not np.isfinite(matrix).all()
            or not np.isfinite([radius, focal]).all() or min(focal, radius) <= 0):
        raise ValueError('invalid camera or source radius')
    z = rays @ matrix[0]
    depth = z-radius*np.linalg.norm(matrix[0])
    if (depth <= 0).any():
        raise ValueError('camera intersects the depth interval')
    slope = (rays @ matrix[1])/z
    scale = np.linalg.norm(matrix[1]-slope[:, None]*matrix[0], axis=1)
    return 2*focal*radius*scale/depth


def overlap(a, b):
    if (a.shape != b.shape or a.ndim != 2 or a.shape[1] != 4
            or any(not np.isfinite(x).all() or (x[:, 2:] <= 0).any() for x in (a, b))):
        raise ValueError('invalid boxes')
    high = np.minimum(a[:, :2]+a[:, 2:]/2, b[:, :2]+b[:, 2:]/2)
    low = np.maximum(a[:, :2]-a[:, 2:]/2, b[:, :2]-b[:, 2:]/2)
    intersection = np.prod(np.maximum(high-low, 0), axis=1)
    return intersection/(np.prod(a[:, 2:], axis=1)+np.prod(b[:, 2:], axis=1)-intersection)


def summary(profile, actor, arrays):
    full = arrays['reference']
    boxes = arrays[profile+'_boxes']
    names = arrays[profile+'_labels']
    anchor = np.linalg.norm(arrays[profile+'_anchor']-arrays['origin'], axis=1)
    iou = overlap(boxes, full)
    for label, keep in [('all', np.ones(len(names), bool)), ('DA42', names == 'DA42'),
                        ('withheld', names == '')]:
        if not keep.any():
            continue
        row = dict(profile=profile, subset=label, observations=int(keep.sum()),
                   correct=int((names[keep] == actor).sum()), called_DA42=int((names[keep] == 'DA42').sum()),
                   withheld=int((names[keep] == '').sum()))
        measures = dict(range_m=arrays['distance'], hull_width_px=full[:, 2],
                        hull_height_px=full[:, 3], box_width_px=boxes[:, 2], box_height_px=boxes[:, 3],
                        width_ratio=boxes[:, 2]/full[:, 2], height_ratio=boxes[:, 3]/full[:, 3],
                        iou=iou, anchor_px=anchor, DA42_bound_px=arrays['bound'],
                        width_over_bound=boxes[:, 2]/arrays['bound'])
        for key, x in measures.items():
            for kind, v in zip(('min', 'median', 'max'), np.percentile(x[keep], [0, 50, 100])):
                row[key+'_'+kind] = round(float(v), 6)
        row['above_bound'] = int((boxes[keep, 2] > arrays['bound'][keep]).sum())
        yield row


def audit(root, trace):
    from contact import paths
    from optics import axes, lens_from_record
    from passage_fit import envelope
    from .flight_pilot_check import verify
    from .novel_motion import PILOT, COUNT
    from .reserve_protocol import digest, identifier
    from .single_replay import read_trace
    from .single_schedule import choose

    sealed = read_trace(trace)
    payload = sealed['payload']
    if (payload['version'] != 'flight_inference_v1' or identifier(payload) != sealed['proof']
            or set(payload['traces']) != {'guarded', 'bundled'}
            or payload['source'] != {k: digest(root/'optical'/k) for k in ('capture.json', 'frames.mjpg')}):
        raise ValueError('unmatched pilot trace')
    arrays = {}
    slots = list(range(60, COUNT))
    for profile, frames in payload['traces'].items():
        if [t for t, _ in frames] != list(range(COUNT)):
            raise ValueError('incomplete pilot')
        lock, points = choose(frames)
        if lock.status != 'used' or list(points) != slots:
            raise ValueError('expected complete post-lock pilot observations')
        arrays[profile+'_anchor'] = np.array([points[t][:2] for t in slots])
        arrays[profile+'_boxes'] = np.array([points[t][2:6] for t in slots])
        arrays[profile+'_labels'] = np.array([points[t][-1] or '' for t in slots])

    # The reference side starts here. Neither trace is selected using simulator state.
    verify(root)
    actor = PILOT.actor
    lens = lens_from_record(json.loads((root/'optical/capture.json').read_bytes()), 0, True)
    if lens.model != 1 or actor != 'A320neo':
        raise ValueError('expected the rectilinear A320neo pilot')
    with (root/'reference.local.jsonl').open() as f:
        data = [json.loads(r)['aircraft'][actor] for r in f]
    pos = np.array([data[t]['enu'] for t in slots])
    rot = np.stack([axes(*data[t]['heading_pitch_roll']) for t in slots])
    a, d = envelope(actor), envelope('DA42')
    bound = width_bound(pos-lens.eye, lens.R, lens.f, np.linalg.norm(d, axis=1).max())
    reference = envelope_box(lens, a, pos, rot)
    diamond = envelope_box(lens, d, pos, rot)
    if (diamond[:, 2] > bound).any():
        raise ValueError('sphere bound violated')
    arrays.update(slot=np.array(slots), distance=np.linalg.norm(pos-lens.eye, axis=1),
                  position=pos, rotation=rot, origin=lens.project(pos)[0],
                  reference=reference, same_pose_DA42=diamond, bound=bound,
                  hull_source_sha256=np.array([digest(Path('SourceAssets')/paths[x]) for x in (actor, 'DA42')]),
                  source_sha256=np.array([digest(trace), digest(root/'complete.local.json'), digest(Path(__file__)),
                                          digest(Path('passage_fit.py')), digest(Path('mesh_audit.py'))]))
    rows = [r for p in ('guarded', 'bundled') for r in summary(p, actor, arrays)]
    return arrays, rows


if __name__ == '__main__':
    from .anchor_comparison import write
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'trace', 'archive', 'summary'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.archive.exists() or args.summary.exists() or args.archive.suffix != '.npz' or args.summary.suffix != '.csv':
        parser.error('fresh NPZ and CSV destinations required')
    arrays, rows = audit(args.root, args.trace)
    with args.archive.open('xb') as f:
        np.savez_compressed(f, **arrays)
    write(args.summary, rows)
