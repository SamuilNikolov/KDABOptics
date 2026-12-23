"""Screen the transverse component separately from a large three-dimensional report jump."""
import math


def screen(event,prior):
    """Keep the original test and require evidence of a resolvable projected change.

    Both projections contain the same noisy positions. This is a conservative
    consistency filter, not a test of independent sensor probabilities. Its
    thresholds are development settings, not calibrated confidence levels.
    """
    visual = event['visual']
    if visual['status']!='available':
        return dict(status=visual['status'],supported=False)
    if prior is not None and not 1.<=prior<=4.:
        raise ValueError('invalid noise prior')
    sigma = event['noise_m']
    predicted = visual['projected_report_m']
    observed = visual['magnitude_m']
    z = visual['score']
    diff = visual['vector_difference_m']
    if (not all(0<=x<math.inf for x in (predicted,observed,z,diff,event['scatter']))
            or not 0<sigma<math.inf or bool(observed)!=bool(z)):
        raise ValueError('invalid jump geometry')
    adjusted_sigma = sigma*max(1.,event['scatter'],prior or 1.)
    # Original optical statistic combines nominal report variance and
    # the propagated bearing variance. Replace the first term only.
    optical_sigma = observed/z if z else sigma
    total = math.sqrt(max(0.,optical_sigma**2-sigma**2)+adjusted_sigma**2)
    projected_score = predicted/adjusted_sigma
    visual_score = observed/total
    # A large radial component cannot increase the tolerance for transverse
    # disagreement. Require that the report change is itself resolved.
    tolerance = max(3.*sigma,.35*predicted)
    if not event['transverse_supported']:
        status = 'original_withheld'
    elif projected_score<4.:
        status = 'weak_projected_step'
    elif visual_score<4.:
        status = 'weak_optical_step'
    elif diff>tolerance:
        status = 'direction_or_size_conflict'
    else:
        status = 'supported'
    return dict(status=status,supported=status=='supported',projected_score=projected_score,
                visual_score=visual_score,tolerance_m=tolerance,report_scale_m=adjusted_sigma)
