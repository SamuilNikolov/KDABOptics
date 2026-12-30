"""Within-recording score ordering for disjoint calibration indices and equal masks."""
import numpy as np

from .projection_axes import ARMS, BITS, RULES


INDICES = np.arange(96)
PEERS = ((INDICES[:, None]//16 != INDICES//16) & (INDICES[:, None] % 16 != INDICES % 16))


def rank(delta, masks):
    """Inputs have axes arm, history, four-receipt block and finally coordinate."""
    if (masks.shape != (len(ARMS), 96, 3) or masks.dtype != np.uint8 or np.any(masks > 15)
            or delta.shape != (*masks.shape, 2) or np.any(np.isinf(delta))
            or np.any(np.isfinite(delta) != (BITS[masks] >= 2)[..., None])):
        raise ValueError('invalid comparison panel')
    active = (masks == masks[:1]) & (BITS[masks] >= 2)
    ok = active.transpose(0, 2, 1)
    bits = masks.transpose(0, 2, 1)
    pair = ok[..., None] & ok[..., None, :] & PEERS
    pair &= bits[..., None] == bits[..., None, :]
    # Put the two schedules on separate axes. Sum the second axis only.
    counts = dict(matched=active, peers=pair.sum(axis=-1).transpose(0, 2, 1))
    by_score = []
    for j, x in enumerate((np.linalg.norm(delta, axis=-1), abs(delta[..., 0]), abs(delta[..., 1]))):
        a = x.transpose(0, 2, 1)
        b = a[:1, :, None, :]
        win = pair & (a[..., None] > b)
        tie = pair & (a[..., None] == b)
        credit = win.astype('i1')*2+tie
        if not j:
            reference = credit
        if int(credit[0].sum()) != int(pair[0].sum()):
            raise ValueError('unbalanced self-comparison')
        change = credit-reference
        by_score.append((win.sum(-1), tie.sum(-1), (change > 0).sum(-1), (change < 0).sum(-1),
                         np.maximum(change, 0).sum(-1), np.maximum(-change, 0).sum(-1)))
    for k, values in zip(('wins', 'ties', 'increased', 'decreased', 'gain2', 'loss2'),
                         zip(*by_score, strict=True), strict=True):
        counts[k] = np.stack(values).transpose(0, 1, 3, 2)
    return counts


def rounded(value):
    return round(float(value), 8) if np.isfinite(value) else None


def grouped(earned, diff, peers, groups, seeds):
    """Numerators are twice the credit. Denominators count ordered pairs."""
    if not (earned.shape == diff.shape == peers.shape and groups.shape == seeds.shape == (len(peers),)):
        raise ValueError('mismatched passage labels')
    fractions, changes, aircraft = [], [], []
    labels = np.unique(groups)
    for k in labels:
        select = groups == k
        ids = np.unique(seeds[select])
        if len(ids) != 1:
            raise ValueError('multiple aircraft seeds in passage')
        n = int(peers[select].sum())
        if n:
            fractions.append(earned[select].sum()/(2*n))
            changes.append(50.*diff[select].sum()/n)
            aircraft.append(ids[0])
    x = np.asarray(changes)
    row = dict(passages=len(labels), supported=len(x), equal=rounded(np.mean(fractions)) if len(x) else None,
               equal_pp=rounded(x.mean()) if len(x) else None,
               higher=int((x > 0).sum()), lower=int((x < 0).sum()), tied=int((x == 0).sum()))
    for name, ids in [('passage', np.arange(len(x))), ('seed', np.array(aircraft))]:
        estimates = [x[ids != k].mean() for k in np.unique(ids) if (ids != k).any()]
        row['omit_'+name+'_low_pp'] = rounded(min(estimates)) if estimates else None
        row['omit_'+name+'_high_pp'] = rounded(max(estimates)) if estimates else None
    return row


def summarize(profile, clock, point, items, groups, seeds):
    data = {k: np.stack([r[k] for r in items]).astype(int) for k in items[0]}
    for i, (axis, m) in enumerate(ARMS):
        peers = data['peers'][:, i]
        use = peers > 0
        n = int(peers.sum())
        matches = int(data['matched'][:, i].sum())
        for j, rule in enumerate(RULES):
            wins, ties, higher, lower, gain, loss = [
                data[k][:, j, i] for k in ('wins', 'ties', 'increased', 'decreased', 'gain2', 'loss2')]
            credit = 2*wins+ties
            if not j:
                ref = credit
            diff = credit-ref
            if (np.any(wins+ties > peers) or np.any(gain-loss != diff)
                    or np.any(higher+lower > peers) or np.any((gain < higher) | (loss < lower))):
                raise ValueError('inconsistent score ordering counts')
            yield dict(profile=profile, clock=clock, point=point, axis=axis, shift_m=m, rule=rule,
                       scheduled=use.size, matched=matches, comparable=int(use.sum()),
                       no_peer=matches-int(use.sum()), pairs=n, wins=int(wins.sum()), ties=int(ties.sum()),
                       losses=n-int(wins.sum()+ties.sum()), increased=int(higher.sum()), decreased=int(lower.sum()),
                       gain2=int(gain.sum()), loss2=int(loss.sum()),
                       pooled=rounded(credit.sum()/(2*n)) if n else None,
                       history_weighted=rounded((credit[use]/(2*peers[use])).mean()) if n else None,
                       difference_pp=rounded(50.*diff.sum()/n) if n else None,
                       **grouped(credit, diff, peers, groups, seeds))
