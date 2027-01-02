"""Exercise the public manuscript checks without TeX, numerical packages or private archives."""
from pathlib import Path
import sys
import unittest


CHECKS = (
    'paper_package', 'published_pages', 'paper_tables', 'paper_audit', 'paper_overview',
    'projection_figure', 'bearing_figure', 'projection_onset_figure', 'projection_support_figure',
    'projection_control_limits',
    'projection_epoch_support', 'projection_true_time_summary', 'projection_true_time_joint',
    'projection_true_time_repeats', 'projection_timing_selection', 'rooftop_nearest', 'rooftop_phase',
    'projection_frame_support', 'projection_frame_phase', 'projection_clock_rules', 'projection_vector_sign',
    'projection_anchor_groups', 'projection_balance', 'rooftop_paired', 'rooftop_track', 'rooftop_score',
    'rooftop_projection', 'rooftop_landmarks', 'rooftop_direction', 'rooftop_first_sign', 'rooftop_warning',
    'projection_course', 'projection_course_interval', 'projection_vector_first', 'projection_vector_schedule',
    'projection_vector_ellipse', 'projection_vector_overlap', 'projection_shared_frames', 'projection_vector_axes',
    'projection_vector_reversal', 'projection_vector_span', 'projection_vector_followup',
    'projection_vector_support', 'projection_vector_component', 'projection_normal', 'projection_normal_zero',
    'projection_normal_reference', 'projection_normal_control',
    'rooftop_distance', 'rooftop_reference', 'rooftop_review', 'rooftop_ranking',
    'projection_reference_precision', 'view_localization', 'view_localization_summary', 'view_gaps',
    'projection_pick', 'projection_recorded', 'projection_donor', 'projection_omit', 'projection_omit_windows',
    'projection_omit_all', 'projection_omit_nearest', 'projection_omit_score', 'projection_omit_mix',
    'projection_age_decision', 'projection_age_calibration', 'rooftop_sources', 'projection_concentration',
)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    loader = unittest.TestLoader()
    tests = unittest.TestSuite()
    for name in CHECKS:
        group = loader.loadTestsFromName('airwatch.test_'+name)
        if not group.countTestCases():
            raise RuntimeError('No checks found for '+name)
        tests.addTests(group)
    result = unittest.TextTestRunner().run(tests)
    if not result.wasSuccessful() or result.skipped:
        return 1
    from airwatch.paper_overview import overview
    print(overview(), end='\n\n')
    print('Public checks passed for the published comparisons, figure inputs and LaTeX package.')
    print('Private observations were not replayed. The PDFs were not recompiled.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
