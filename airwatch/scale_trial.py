"""Ablate causal uncertainty scaling on known single tracks in analytical scenes."""
from .displacement import Offset
from .phase_inputs import BEGIN,CASES,displacement
from .phase_replay import packets
from .prior_scatter import PriorScatter
from .residual_scale import ResidualScale

METHODS = ('nominal','roughness','residual','minimum')


def decisions(stream,hz):
    prior = PriorScatter(hz)
    residual = ResidualScale(hz)
    monitor = Offset(report_hz=hz)
    streak = dict.fromkeys(METHODS,0)
    for packet in stream:
        a,b = prior.push(packet),residual.push(packet)
        if packet.stamp<BEGIN:
            continue
        if packet.observation is None or packet.point is None:
            raise ValueError('this study assumes an uninterrupted optical track')
        sample = monitor.step(packet.stamp,packet.observation,packet.point,fit=False)
        if 'time_score' not in sample:
            streak = dict.fromkeys(METHODS,0)
            continue
        scales = dict(nominal=1.,roughness=a or 1.,residual=b or 1.,
                      minimum=min(a or 1.,b or 1.))
        for name,scale in scales.items():
            streak[name] = streak[name]+1 if sample['time_score']>4.*scale else 0
        if (streak['nominal']>=2)!=sample['time_guarded']:
            raise ValueError('nominal comparator changed')
        yield dict(t=packet.available,calibrated=b is not None,scales=scales,
                   active={k:v>=2 for k,v in streak.items()})


def summarize(samples):
    """An existing response needs a new crossing to receive credit after onset."""
    before = [s for s in samples if s['t']<0]
    after = [s for s in samples if s['t']>=0]
    if not before or not after:
        raise ValueError('expected observations on both sides')
    for name in METHODS:
        active = before[-1]['active'][name]
        first = None
        for s in after:
            if s['active'][name] and not active:
                first = s['t']
                break
            active = s['active'][name]
        yield dict(method=name,early=any(s['active'][name] for s in before),
                   delay_s=first,scale=after[0]['scales'][name],calibrated=after[0]['calibrated'])


def trial(scene,hz,sign,cases=CASES):
    for case in cases:
        delta = displacement(scene,case,sign)
        results = list(decisions(packets(scene,delta),hz))
        for row in summarize(results):
            yield dict(case=case,**row)
