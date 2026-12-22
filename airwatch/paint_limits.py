"""Audit saved Full HD paint decisions. No inference or video decoding.

Widths are native pixels. Projected width includes misses. Box width and location
errors exist only on matches. Margins are the saved top two silhouette scores'
difference, including unaccepted candidates. Bins include their lower endpoint.
Abstention codes describe observed flags, not inferred causes.
"""
import argparse
from collections import Counter, defaultdict
from itertools import product

import numpy as np

from .decision_timeline import rows
from .capture_control import conditions, verify_source
from .material_trials import AIRFRAMES, COATS, PASSES, setup, verify
from .recordings import MODELS, Recording, evaluation_labels, read
from .score import table
from .sensor_delta import camera, config, measure, validate_clock
from .weather_data import ROOT

WIDTHS = (90, 120, 150, 180, 240)
MARGINS = (.10, .18, .30, .40)


def band(value, cuts):
    i = int(np.searchsorted(cuts, value, side='right'))
    return f'[{cuts[i-1] if i else 0},{cuts[i] if i < len(cuts) else "inf"})'


def abstention(o, confirmations):
    flags = []
    if o.get('clutter_check'):
        flags.append('clutter_' + o['clutter_check'])
    if o.get('startup_withheld'):
        flags.append('startup_withheld')
    if confirmations and 'independent_hits' in o and o['independent_hits'] < confirmations:
        flags.append('below_confirmations')
    if o['candidate'] is None:
        flags.append('no_candidate')
    return '+'.join(flags) or 'unknown'


def margin(o):
    if o['candidate'] is None:
        return None
    scores = o['model_scores']
    if (set(scores) != set(MODELS) or not np.isfinite(list(scores.values())).all()
            or o['candidate'] not in scores or scores[o['candidate']] != max(scores.values())):
        raise ValueError('inconsistent candidate scores')
    first, second = sorted(scores.values(), reverse=True)[:2]
    return first - second


def exposures(rec, frames, ticks, truth, actor, confirmations):
    """Join by the evaluator's exact track ID, even with multiple equal labels."""
    tracks = []
    angles, decisions = measure(rec, frames, ticks, truth, matched_tracks=tracks)
    for (i, t, label), ident, angle in zip(decisions, tracks, angles, strict=True):
        observations = frames[i]['observations']
        by_id = {o['track']: o for o in observations}
        if None in by_id or len(by_id) != len(observations):
            raise ValueError('missing or duplicate track ID')
        projected = float(truth['size'][i, 0])
        if not np.isfinite(projected) or projected <= 0:
            raise ValueError('invalid projected width')
        row = dict(frame=i, tick=t, track=ident, prediction=label, projected_px=projected,
                   projected_band=band(projected, WIDTHS))
        if ident is None:
            yield dict(**row, outcome='missed', width_band='missed', margin_band='missed')
            continue
        o = by_id[ident]
        if o['type_method'] != 'silhouette' or (label and label != o['candidate']):
            raise ValueError('expected consistent silhouette decisions')
        gap = margin(o)
        twin_gap = None
        if gap is not None:
            other, = [name for name in AIRFRAMES if name != actor]
            twin_gap = o['model_scores'][actor] - o['model_scores'][other]
        width = o['width_px']
        center = np.linalg.norm(o['center_px'] - truth['center'][i])
        anchor = np.linalg.norm(o['anchor_px'] - truth['anchor'][i])
        if width <= 0 or not np.isfinite([width, center, anchor, angle]).all():
            raise ValueError('invalid matched location')
        yield dict(**row, outcome='correct' if label == actor else 'wrong' if label else 'abstained',
                   reason='' if label else abstention(o, confirmations),
                   candidate=o['candidate'], margin=gap, twin_gap=twin_gap,
                   margin_band='no_candidate' if gap is None else band(gap, MARGINS),
                   width_px=width, width_band=band(width, WIDTHS),
                   center_px=center, center_fraction=center / projected, anchor_px=anchor,
                   angle_deg=angle, retained=o.get('retained', False), rechecked=o.get('rechecked', False))


def summarize(data, actor):
    counts = Counter(r['outcome'] for r in data)
    result = {k: counts[k] for k in ('correct', 'wrong', 'missed', 'abstained')}
    if sum(result.values()) != len(data):
        raise ValueError('unrecognized decision')
    withheld = [r.get('candidate') for r in data if r['outcome'] == 'abstained']
    result.update(visible=len(data), found=len(data) - counts['missed'],
                  answered=counts['correct'] + counts['wrong'],
                  withheld_candidate_correct=withheld.count(actor),
                  withheld_candidate_wrong=sum(c is not None and c != actor for c in withheld),
                  withheld_no_candidate=withheld.count(None),
                  retained=sum(bool(r.get('retained')) for r in data),
                  rechecked=sum(bool(r.get('rechecked')) for r in data))
    for key in ('projected_px', 'width_px', 'margin', 'center_px', 'center_fraction', 'anchor_px', 'angle_deg'):
        values = [r[key] for r in data if r.get(key) is not None]
        result[key + '_n'] = len(values)
        for q in (50, 95):
            result[key + f'_p{q}'] = round(float(np.percentile(values, q)), 6) if values else None
    return result


def validate_counts(summary, saved):
    for field in ('visible', 'found', 'answered', 'correct'):
        if int(saved[field]) != summary[field]:
            raise ValueError(f'{field} differs from matched.csv: {summary[field]} vs {saved[field]}')
    if int(saved['timed_frames']) != 540 or summary['visible'] != 540:
        raise ValueError('expected 540 timed and visible exposures')


def study(folder, *, normalized=False):
    params = read(folder / 'params.json')
    actors, phases = set(params['actors']), set(params['phases'])
    if not actors or not phases or actors.difference(AIRFRAMES) or phases.difference(PASSES):
        raise ValueError('expected Diamond material trials')
    clips = set(product(actors, phases, COATS))
    grouped = {}
    for name in ('ticks.csv', 'matched.csv'):
        entries = defaultdict(list)
        for r in rows(folder, name):
            if int(r['take']) != params['take']:
                raise ValueError('inconsistent recording take')
            entries[r['actor'], r['phase'], r['coat']].append(r)
        if set(entries) != clips:
            raise ValueError('incomplete or unexpected paint trials')
        grouped[name] = entries
    for actor, phase in sorted(product(actors, phases)):
        _, edge, norm, _ = config(folder, actor, phase)
        if edge != 1920 or norm != normalized:
            raise ValueError('unexpected Full HD search scale')
        reference = None
        for coat in COATS:
            key = actor, phase, coat
            args = setup(actor, phase, coat, params['take'], True, edge)
            rec = Recording(verify(args))
            info = read(rec.path/'trial.json')
            verify_source(info,int(args[args.index('--cube')+1]))
            settings = conditions(info)
            settings.pop('diamond_paint',None)
            validate_clock(rec.scene, rec.serials)
            if rec.fps != 30 or (rec.lenses[0].w, rec.lenses[0].h) != (1920, 1080):
                raise ValueError('expected 1920 x 1080 at 30 Hz')
            if reference is None:
                reference = rec
                reference_settings = settings
            if (settings != reference_settings or not np.array_equal(reference.scene, rec.scene)
                    or not np.allclose(camera(reference), camera(rec), atol=1.e-6, rtol=0)):
                raise ValueError('paint passes differ in settings, timing or calibration')
            frames = read(folder / f'{actor}_{phase}_{coat}.json')
            data = list(exposures(rec, frames, grouped['ticks.csv'][key], evaluation_labels(rec),
                                  actor, params.get('confirmations', 0)))
            saved, = grouped['matched.csv'][key]
            summary = summarize(data, actor)
            validate_counts(summary, saved)
            yield dict(run=folder.name, actor=actor, phase=phase, coat=coat), summary, data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs', nargs='+')
    a = p.parse_args()
    if not all(s.isidentifier() for s in [a.name, *a.runs]) or len(set(a.runs)) != len(a.runs):
        p.error('use local identifiers and distinct replay runs')
    reports = defaultdict(list)
    for run in a.runs:
        for meta, summary, data in study(ROOT / run):
            reports['summary'].append({**meta, **summary})
            reports['frames'].extend({**meta, **r} for r in data)
            for name, field in [('width', 'width_band'), ('projected', 'projected_band'),
                                ('margin', 'margin_band'), ('abstentions', 'reason')]:
                groups = defaultdict(list)
                for r in data:
                    if r.get(field):
                        groups[r[field]].append(r)
                for value, subset in groups.items():
                    reports[name].append({**meta, field: value, **summarize(subset, meta['actor'])})
            print(run, meta['actor'], meta['phase'], meta['coat'], summary['correct'], 'correct',
                  summary['wrong'], 'wrong', summary['abstained'], 'abstained', summary['missed'], 'missed')
    output = ROOT / a.name
    output.mkdir(exist_ok=False)
    for name, report in reports.items():
        table(output / (name + '.csv'), report)


if __name__ == '__main__':
    main()
