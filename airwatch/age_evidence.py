"""Reduce local camera replays to signed scores for timing-model development."""
from itertools import groupby

from flight import Fleet
from .age_bridge import BASE,observe
from .age_exposures import MODES,ADDITIONAL,Exposures,evaluate
from .freshness_trials import draw

KEYS = tuple('bridge_'+m for m in BASE)+tuple('rays_'+m for m in MODES+ADDITIONAL)


def reduce_event(first,update,audit,camera):
    """Single-history interface. No identifiers, condition, targets or labels."""
    simple = observe(first,update,audit)
    full = evaluate(first,update,audit,camera,extended=True)
    sign = 1 if first['estimate']>0. else -1
    scores = simple['scores'].tolist()
    scores.extend(full['scores'][m] if full else 0. for m in MODES+ADDITIONAL)
    return dict(sign=sign,signal=simple['signal'],disagreement=simple['disagreement'],
                projected=simple['supported'],linked=full is not None,scores=scores)


def reduce_rows(source,cache,stop=None):
    fleet = Fleet()
    for (seed,name),rows in groupby(source,key=lambda r:(r['seed'],r['name'])):
        if stop and stop():
            raise TimeoutError('stopped between recordings')
        camera = Exposures(draw(name,seed,cache,fleet)[5])
        for row in rows:
            events = row['events']
            for j,h in ((0,0.),(2,3.5)):
                observed = {}
                eligible = {}
                for key,event in events.items():
                    observed[key] = None
                    eligible[key] = False
                    if event:
                        observed[key] = reduce_event(event['first'],event['updates'][j],
                                                     event['audit'],camera)
                        eligible[key] = event['verified'] and not event['early']
                yield dict(seed=seed,name=name,case=row['case'],direction=row['direction'],
                           horizon=h,observed=observed,eligible=eligible)
