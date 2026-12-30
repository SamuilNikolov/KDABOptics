"""Compare every tied optical candidate on identical packets and exposures."""
import numpy as np

from .projection_anchors import ARMS, BITS
from .projection_encounter import code_blocks
from .projection_terms import paired
from .report_projection import evaluate


def intersect(slots, reasons):
    """Missing track and different nearest exposures are separate exclusions."""
    if (slots.ndim != 3 or slots.shape[-1] != 12 or not slots.size
            or reasons.shape != slots.shape or np.any((slots >= 0) != (reasons == 0))):
        raise ValueError('incompatible associations')
    valid = (reasons == 0).all(0)
    same = (slots == slots[0]).all(0)
    consistent = (reasons == reasons[0]).all(0)
    code = np.where(~consistent, 9, np.where(valid & ~same, 10, reasons[0])).astype('u1')
    return np.where(code == 0, slots[0], -1), code


def consensus(calls):
    """0 missing, 1 all quiet, 2 all warning, 3 mixed. Keep the candidate set fixed."""
    if (calls.ndim != 4 or not calls.size or calls.shape[1] != len(ARMS)
            or calls.shape[-1] != 3 or not np.isin(calls, (0, 1, 2)).all()
            or np.any((calls > 0) != (calls[:1, :1] > 0))):
        raise ValueError('incompatible evidence')
    return np.where((calls == calls[0]).all(0), calls[0], 3).astype('u1')


def compare(lens, reports, associations):
    """Every candidate retains its own anchors. Membership is fixed before scoring."""
    slots, reasons, anchors = (np.stack(t) for t in zip(*associations, strict=True))
    common, why = intersect(slots, reasons)
    vectors, membership = zip(*(evaluate(lens, reports, xy, why)[:2] for xy in anchors))
    mask = membership[0][0]
    if np.any(np.stack(membership) != mask):
        raise ValueError('different packets across candidates or arms')
    calls = np.array([[code_blocks(mask, v) for v in group] for group in vectors])
    return common, why, mask, vectors, calls, consensus(calls)


def summarize(profile, sky, original, motion, single, joint, full, common, ties, groups, seeds, counts):
    """Decompose loss of coverage, changed observations and the all-warning condition."""
    n = len(joint)
    if (joint.ndim != 4 or joint.shape[1] != len(ARMS) or joint.shape[-1] != 3
            or full.shape != joint[:, 0].shape or full.shape != common.shape
            or np.any(full > 15) or np.any((full & common) != common)
            or ties.shape != (n,) or ties.dtype.kind != 'b' or groups.shape != (n,)
            or seeds.shape != groups.shape):
        raise ValueError('bad masks or groups')
    tied = ties[:, None, None]
    for x, support, limit in ((original, ~tied & (BITS[full] >= 2), 2),
                              (motion, BITS[full] >= 2, 2), (single, BITS[common] >= 2, 2),
                              (joint, BITS[common] >= 2, 3)):
        if (x.shape != joint.shape or not np.isin(x, range(limit+1)).all()
                or np.any((x > 0) != support[:, None]) or np.any(x[~ties] != original[~ties])):
            raise ValueError('invalid support or changed non-tie')
    if (np.any((full == common)[:, None] & (motion != single))
            or np.any((joint != 3) & (joint != single)) or np.any(full[~ties] != common[~ties])):
        raise ValueError('unmatched alternative')
    before = tied & (motion[:, 0] > 0)
    after = tied & (joint[:, 0] > 0)
    ctrl = joint[:, 0]
    for j, (axis, m) in enumerate(ARMS):
        def event(x):
            return (x[:, j] == 2) & ((x[:, 0] != 2) if m else True)
        base, selected, matched, final = map(event, (original, motion, single, joint))
        selected_tie = selected & tied
        matched_tie = matched & tied
        final_tie = final & tied
        flags = dict(original_usable=original[:, 0] > 0, original_event=base,
                     motion_usable=before, common_usable=after, dropped=before & ~after,
                     changed_mask=after & (full != common),
                     motion_event=selected_tie, dropped_event=selected_tie & ~after,
                     mask_loss=selected_tie & after & ~matched, mask_gain=matched_tie & ~selected,
                     matched_event=matched_tie, matched_control=after & (single[:, 0] == 2),
                     matched_warning=after & (single[:, j] == 2),
                     control_quiet=after & (ctrl == 1), control_mixed=after & (ctrl == 3),
                     control_warn=after & (ctrl == 2), all_quiet=after & (joint[:, j] == 1),
                     mixed=after & (joint[:, j] == 3), all_warn=after & (joint[:, j] == 2),
                     set_event=final_tie, from_quiet=final_tie & (ctrl == 1),
                     from_mixed=final_tie & (ctrl == 3), set_loss=matched_tie & ~final,
                     set_gain=final_tie & ~matched, shared=matched_tie & final,
                     total_usable=joint[:, 0] > 0, total_event=final)
        yield dict(profile=profile, sky=sky, clock='shared', axis=axis, shift_m=m, recordings=n,
                   ties=int(ties.sum()), scheduled=before.size, tie_scheduled=int(ties.sum())*before[0].size,
                   common_passages=len(np.unique(groups[after.any(-1).any(-1)])), **counts,
                   **{k: int(v.sum()) for k, v in flags.items()},
                   pooled_pp=round(100.*(final.mean()-matched.mean()), 6),
                   **paired(matched, final, groups, seeds),
                   **{'full_'+k: v for k, v in paired(selected, final, groups, seeds).items()})
