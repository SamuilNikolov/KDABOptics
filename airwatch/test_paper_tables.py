"""Verify the typeset numerical rows against public camera results, without external packages."""
import csv
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
LABELS = {'None': ('control', 0), '25 m ahead': ('along', 25), '25 m behind': ('along', -25),
          '25 m right': ('right', 25), '25 m left': ('right', -25), '100 m right': ('right', 100)}


def rows(stem, **where):
    with (ROOT/'docs/metrics'/(stem+'.csv')).open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['profile'] == 'guarded' and r['clock'] == 'shared' and all(
                    r[k] == str(v) for k, v in where.items()):
                yield r


def record(stem, **where):
    r, = rows(stem, **where)
    return r


def table(stem, panel=None):
    src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
    _, rest = src.split(r'\label{tab:'+stem+'}')
    body = rest.split(r'\end{tabular}', 1)[0].split(r'\midrule', 1)[1]
    if panel is not None:
        prefix, a, b = body.split(r'\multicolumn{4}{@{}l}{\emph{')
        if prefix.strip() or not a.startswith('A. Unshifted reports') or not b.startswith('B. Reports shifted 25~m forward'):
            raise ValueError('unexpected image point comparison')
        body = {'A': a, 'B': b}[panel]
    result = {}
    for line in body.splitlines():
        if '&' in line:
            label, *values = (v.strip() for v in line.strip().removesuffix('\\\\').split('&'))
            if label in result:
                raise ValueError('repeated table label')
            result[label] = tuple(values)
    return result


class Tables(unittest.TestCase):
    def test_course_sensitivity(self):
        from . import projection_course as course
        totals, cells = course.summarize(course.read(course.TABLE), course.read(course.GROUPS))
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        original, retained = cells[0]['forward'], totals['forward_always']
        self.assertIn(f"Of {original} forward gains at zero, {retained} persisted at all nine angles", discussion)
        from . import projection_course_interval as intervals
        span = intervals.summarize(intervals.read(intervals.TABLE))
        large, small = span['forward'][10], span['forward'][1]
        self.assertEqual(large['sampled'], retained)
        self.assertEqual(span['right'][10]['W'], totals['quiet'])
        self.assertIn(rf"Only {large['W']} gains persisted throughout $\pm10^\circ$, "
                      rf"compared with {small['W']} throughout $\pm1^\circ$", discussion)
        self.assertEqual(totals['right_always'], totals['quiet'])
        self.assertIn(rf"All {totals['quiet']:,} rightward gains persisted throughout $\pm10^\circ$", discussion)
        self.assertIn(r"$0^\circ$, $\pm1^\circ$, $\pm2^\circ$, $\pm5^\circ$ or $\pm10^\circ$", discussion)
        lost, added = cells[-10]['forward_lost'], cells[-10]['forward_added']
        self.assertIn(f"counterclockwise removed {lost} forward gains and added {added}, a net decrease of {lost-added}",
                      discussion)

    def test_alignment_group_weights(self):
        from . import projection_omit_mix as mix
        x = mix.by_alignment(mix.read(mix.timing.TABLE))['forward']
        r = mix.summarize(mix.read(mix.TABLE))['forward']
        self.assertEqual(x['pooled'], r['pooled'][0])
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        self.assertIn(f"upper correction was closer in {x['upper_n']:,} windows and the lower in "
                      f"{x['lower_n']:,}", body)
        def signed(v):
            return '$'+format(float(100*v), '+.2f')+'$'
        self.assertIn(f"{signed(x['pooled'])} percentage points pooled and "
                      f"{signed(r['equal'][0])} with equal passage weights", body)
        self.assertIn(f"alignment groups equal weight changed it to {signed(x['balanced'])} points", body)

    def test_timing_and_displacement_direction(self):
        from . import projection_omit_nearest as timing, projection_omit_score as score
        x, groups, _ = timing.summarize(timing.read(timing.TABLE))
        y = timing.ordered(groups['exposure'])
        changes = score.summarize(score.read(score.TABLE))
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        self.assertIn(f"{x['lower_rear']}, {x['original_rear']} and {x['upper_rear']} at 25~m behind", body)
        self.assertEqual(changes['forward']['WQ'], 0)
        self.assertEqual(changes['rear']['QW'], 0)
        self.assertIn(f"upper correction warned in all {changes['forward']['QW']} forward disagreements", body)
        self.assertIn(f"only the lower in all {changes['rear']['WQ']} rearward disagreements", body)
        self.assertIn(f"In {y['common_quiet']:,} ", body)
        self.assertIn(f"{y['closer_forward']-y['farther_forward']} more forward warnings and "
                      f"{y['farther_rear']-y['closer_rear']} fewer rearward warnings", body)

    def test_paired_calibration_omissions(self):
        from . import projection_omit as age, projection_omit_all as joint
        x = age.summarize(age.read(age.TABLE))
        y = joint.summarize(joint.read(joint.TABLE))
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        self.assertIn(f"{x['scheduled']:,} omissions, {x['missing']} left fewer than three contributors", body)
        self.assertIn(f"{x['paired']['n']:,} comparisons", body)
        self.assertIn(f"{x['paired']['mae_ms']:.2f} to {x['omitted']['mae_ms']:.2f}~ms", body)
        self.assertEqual(x['paired']['mean_ms'], x['omitted']['mean_ms'])
        self.assertIn("at $" + f"{x['paired']['mean_ms']:.2f}$~ms", body)
        self.assertIn(f"{y['windows']:,} windows, {y['common']:,} retained the same reports", body)
        self.assertIn(f"{y['common_quiet']:,} also", body)
        self.assertIn(f"{y['lower_forward']}, {y['original_forward']} and {y['upper_forward']}", body)
        self.assertIn(f"{y['forward_persistent']} and {y['right_persistent']:,} persisted", body)

    def test_donor_calibration_counts(self):
        from .projection_donor import TABLE, read, verify
        data = verify(read(TABLE))
        main = (ROOT/'paper/sections/design.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        t, p = data['turn'], data['pool']
        self.assertIn(f"Of {sum(t.values())} combinations, {t['usable']} supplied estimates", main)
        self.assertIn(f"Three contributed to {p['three_aircraft']} corrections and four to {p['four_aircraft']}", main)
        self.assertIn(f"{sum(p.values())} pooled age estimates", outline)
        self.assertIn(r'3840\times2160', main)
        self.assertIn('Correspondence was known', main)

    def test_timing_control_selection(self):
        from .projection_timing_selection import TABLE, check_selection, read
        rows = check_selection(read(TABLE))
        results = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        raw, new = [[-int(rows['along',scope,rule+'_change']['original']) for rule in ('estimated','exact')]
                    for scope in ('raw','new')]
        self.assertIn(f'total warnings fell by {raw[0]} and {raw[1]}, respectively', results)
        self.assertIn(f'Counting only new warnings gave reductions of {new[0]} and {new[1]}', results)
        avg = {scope: rows['along',scope,'pooled_pp']['average'] for scope in ('raw','new','quiet_minus_new')}
        self.assertIn(f"averaged {avg['raw']:.2f} points for total forward warnings and "
                      f"{avg['new']:.2f} for new warnings", results)
        self.assertIn(f"increased the forward contrast for new warnings by {avg['quiet_minus_new']:.2f} "
                      "percentage points", discussion)
        for rule in ('estimated','exact'):
            for time in ('before','after'):
                self.assertEqual(rows['right','raw',rule+'_'+time], rows['right','raw','matched'])
        self.assertIn('every matched window warned at both ages under both rules in all repeats', discussion)

    def test_paired_timing_repeat_contrast(self):
        from .projection_true_time_repeats import TABLE, read, verify
        data = verify(read(TABLE))
        paragraph = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        r = data['along', 'pooled_pp']
        sizes = data['along', 'matched']
        ctr = data['control', 'pooled_pp']
        self.assertEqual(r['higher'], 64)
        self.assertIn(f"The {r['higher']} repeats retained {sizes['low']:,.0f} to {sizes['high']:,.0f} windows "
                      "with four quiet controls", paragraph)
        self.assertIn(f"positive in every repeat and averaged {r['average']:.2f} percentage points "
                      f"(standard deviation {r['sd']:.2f}), or {data['along', 'equal_pp']['average']:.2f} "
                      "points with equal passage weights", paragraph)
        self.assertEqual(ctr['tied'], 7)
        self.assertIn(f"negative in {ctr['lower']} repeats, zero in seven and positive in {ctr['higher']}", paragraph)

    def test_exposure_interval_age_support(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_age_pairs.csv').open(encoding='utf8') as f:
            data = {int(r['shift_m']): r for r in csv.DictReader(f)
                    if r['profile'] == 'guarded' and r['axis'] == 'along'}
        fwd, rear = data[25], data[-25]
        self.assertEqual(fwd['eligible'], rear['eligible'])
        self.assertIn(f"{int(fwd['eligible']):,} remained usable throughout", src)
        self.assertIn(f"from {fwd['original']} to {fwd['older']}, with {fwd['lost']} losses and "
                      f"{fwd['gained']} gains", src)
        notes = (ROOT/'paper/README.md').read_text(encoding='utf8')
        self.assertIn(f"net reductions of {-int(fwd['varying_max'])} to {-int(fwd['varying_min'])} and "
                      f"rearward increases of {rear['varying_min']} to {rear['varying_max']}", notes)

    def test_age_transitions_on_the_same_windows(self):
        from .projection_true_time_joint import JOINT, STATES, check, read
        cells = check(read(JOINT))
        labels = ('Neither', 'Gained', 'Lost', 'Both')
        counts = {}
        for label, a in zip(labels, STATES):
            row = [cells['along', 25, a, b] for b in STATES]
            counts[label] = row + [sum(row)]
        counts['Total'] = [sum(col) for col in zip(*counts.values())]
        self.assertEqual(table('epoch'), {k: tuple(f'{n:,}' for n in row)
                                          for k, row in counts.items()})
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        data = read(ROOT/'docs/metrics/projection_true_time_age.csv')
        ctrl, = [r for r in data if r['axis'] == 'control']
        self.assertIn(f"both ages left {int(ctrl['estimated_n']):,} windows", body)
        n = counts['Total'][-1]
        self.assertEqual(n, cells['control', 0, 'quiet', 'quiet'])
        self.assertIn(f'All four controls were quiet in {n:,} windows', body)
        net = counts['Lost'][-1] - counts['Gained'][-1] - counts['Total'][2] + counts['Total'][1]
        self.assertIn(f'The net losses differed by {net} warnings, or {100*net/n:.2f} percentage points', body)
        self.assertEqual(counts['Gained'][-1], 0)
        self.assertIn(f"{counts['Lost'][-1]} warnings were lost and none gained", body)
        self.assertIn(f"{counts['Total'][2]} were lost and {counts['Total'][1]} gained", body)
        from .projection_true_time_repeats import TABLE, verify
        self.assertAlmostEqual(100*net/n, verify(read(TABLE))['along', 'pooled_pp']['original'], places=7)
        for rule, totals in [('estimated', [counts[l][-1] for l in labels]),
                             ('exact', counts['Total'][:4])]:
            self.assertIn(f"from {ctrl[rule+'_before']} to {ctrl[rule+'_after']} using {rule}", body)
            _, gained, lost, both = totals
            self.assertIn(f'from {lost+both} to {gained+both} with {rule}', body)

    def test_replication_and_motion_overlap(self):
        design = (ROOT/'paper/sections/design.tex').read_text(encoding='utf8')
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/training_phase.csv').open(encoding='utf8') as f:
            groups = {r['group']: r for r in csv.DictReader(f)}
        inventory = groups['all']
        self.assertEqual(groups['no_overlap']['passages'], '0')
        self.assertEqual(inventory['passages'], groups['overlap']['passages'])
        self.assertEqual(int(inventory['ticks']), 131*int(inventory['passages']))
        self.assertIn(f"{int(inventory['within_50ms']):,} of the {int(inventory['ticks']):,} instants", design)
        with (ROOT/'docs/metrics/weather_grid_scores.csv').open(encoding='utf8') as f:
            grid = [r for r in csv.DictReader(f) if r['profile'] == 'guarded'
                    and r['grouping'] == 'all' and r['value'] == 'all']
        self.assertEqual(len({r['weather'] for r in grid}), 5)
        for r in grid:
            self.assertEqual((r['configurations'], r['passages'], r['types']),
                             (inventory['configs'], inventory['passages'], '5'))
        recordings = sum(int(r['configurations']) for r in grid)
        self.assertEqual(recordings, int(inventory['recordings']))
        with (ROOT/'docs/metrics/projection_ideal.csv').open(encoding='utf8') as f:
            timing, = [r for r in csv.DictReader(f) if (r['schedule'], r['contrast'], r['coordinates'],
                       r['lag_ms'], r['receipts']) == ('received', 'velocity', 'xyz', '100', '12')]
        histories = int(timing['draws'])
        schedules = int(inventory['passages'])*histories
        self.assertEqual(schedules, int(timing['sequences']))
        replays = recordings*histories
        windows = replays*int(timing['receipts'])//4
        self.assertEqual(windows, int(record('report_projection', axis='control', shift_m=0)['windows']))
        self.assertIn(f"{histories} histories of 12 scheduled receipts", design)
        self.assertIn(f"{schedules} distinct schedules", methods)
        self.assertIn(f"{recordings} recordings gave {replays:,} replays", methods)
        self.assertIn(f"{windows:,} scheduled windows per displacement", methods)

    def test_optical_supplement(self):
        body = (ROOT/'docs/OPTICAL_MEASUREMENT.md').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/single_replay.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(sorted(r['profile'] for r in rows), ['bundled', 'guarded'])
        for r in rows:
            self.assertEqual(r['shared'], r['archived'])
            self.assertEqual(r['common'], r['exact'])
            self.assertIn(f"{int(r['common']):,} exposures for each profile", body)
            n = r['common_locks']
            m = int(r['common_points'])
            if r['profile'] == 'guarded':
                self.assertIn(f"Guarded selected a track in {n} of {r['recordings']} recordings "
                              f"and retained {m:,}", body)
            else:
                self.assertIn(f"Silhouette selected a track in {n} and retained {m:,}", body)
        with (ROOT/'docs/metrics/training_phase.csv').open(encoding='utf8') as f:
            overall, = (r for r in csv.DictReader(f) if r['group'] == 'all')
        self.assertIn(f"{int(overall['training_frames']):,} cached examples from "
                      f"{overall['training_clips']} clips", body)

    def test_schedule_and_tracking_sensitivity(self):
        design = (ROOT/'paper/sections/design.tex').read_text(encoding='utf8')
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/single_replay.csv').open(encoding='utf8') as f:
            for r in csv.DictReader(f):
                self.assertEqual(r['exact'], r['common'])
                self.assertIn(f"{int(r['common']):,} exposure slots", design)
                self.assertIn(f"{int(r['left_n']) - int(r['common'])} first-camera exposures", body)
        with (ROOT/'docs/metrics/single_schedule.csv').open(encoding='utf8') as f:
            full = {r['axis']: r for r in csv.DictReader(f) if r['profile'] == 'guarded'
                    and r['group'] == 'all' and r['shift_m'] in ('0', '25')}
        a = full['control']
        self.assertIn(f"from {int(a['common_usable']):,} to {int(a['full_usable']):,}", body)
        counts = [int(full[k]['full_warnings']) for k in ('control', 'along', 'right')]
        self.assertIn(f"{counts[0]:,}, {counts[1]:,} and {counts[2]:,} warnings", body)
        with (ROOT/'docs/metrics/report_projection.csv').open(encoding='utf8') as f:
            alt = {r['axis']: r for r in csv.DictReader(f) if r['profile'] == 'bundled'
                   and r['clock'] == 'shared' and r['shift_m'] in ('0', '25')}
        c = alt['control']
        self.assertIn(f"{int(c['warnings']):,} unshifted warnings in {int(c['usable']):,}", body)
        for key in ('right', 'along'):
            r = alt[key]
            self.assertEqual(c['usable'], r['matched'])
            self.assertEqual(int(c['warnings']) + int(r['gained_alerts']) - int(r['lost_alerts']),
                             int(r['warnings']))
            self.assertIn(f"introduced {int(r['gained_alerts']):,}", body)

    def test_abstract(self):
        src = (ROOT/'paper/sections/abstract.tex').read_text(encoding='utf8')
        control = record('report_projection', axis='control', shift_m=0)
        right = record('report_projection', axis='right', shift_m=25)
        ahead = record('report_projection', axis='along', shift_m=25)
        n = int(control['usable'])
        unshifted = int(control['warnings'])
        quiet = n-unshifted
        self.assertIn(f"{control['recordings']} rendered image sequences of nine aircraft passages", src)
        self.assertEqual(int(control['passages']), 9)
        with (ROOT/'docs/metrics/training_phase.csv').open(encoding='utf8') as f:
            phase = {r['group']: r for r in csv.DictReader(f)}
        self.assertEqual(phase['overlap']['passages'], control['passages'])
        self.assertEqual(phase['no_overlap']['passages'], '0')
        self.assertIn('Portions of all nine trajectories appeared in the detector development data', src)
        self.assertIn('selected tracks from imagery alone', src)
        self.assertIn('A discrepancy alone cannot establish spoofing', src)
        self.assertIn('projected simulated 1~Hz reports', src)
        self.assertIn('magnitude of the mean image residual in windows of four scheduled receipts', src)
        scheduled = int(control['windows'])
        self.assertIn(f"Of {scheduled:,} windows, {n:,} supported a comparison.", src)
        def percent(row):
            return f"{100*int(row['warnings'])/scheduled:.1f}"+r'\%'
        self.assertIn(f"Warnings occurred in {percent(control)} of all scheduled windows without displacement, "
                      f"{percent(right)} with a 25~m shift to the aircraft's right and "
                      f"{percent(ahead)} with an equal forward shift.", src)
        body = src.split(r'\begin{abstract}')[1].split(r'\end{abstract}')[0].strip()
        self.assertLessEqual(len(body.replace('~', ' ').split()), 250)
        self.assertNotIn('\n\n', body)
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        self.assertIn('Our primary outcome was the fraction of scheduled windows that warned.', methods)
        self.assertIn('Unusable windows had no decision.', methods)
        for r in (right, ahead):
            self.assertEqual(int(r['windows']), scheduled)
            self.assertEqual(int(r['matched']), n)
            self.assertEqual(int(r['matched_control']), unshifted)
            self.assertEqual(unshifted+int(r['gained_alerts'])-int(r['lost_alerts']), int(r['warnings']))
        self.assertEqual(int(right['gained_alerts']), quiet)
        self.assertIn(f"The rightward shift triggered warnings in all {quiet:,} previously quiet windows.", src)
        self.assertIn(f"The forward shift introduced {int(ahead['gained_alerts']):,} warnings and cleared "
                      f"{int(ahead['lost_alerts']):,} of the {unshifted:,} unshifted warnings.", src)
        conclusion = (ROOT/'paper/sections/conclusion.tex').read_text(encoding='utf8')
        self.assertGreater(quiet/int(ahead['gained_alerts']), 11.)
        self.assertIn('over eleven times as many warnings', conclusion)

    def test_warning_and_sign_populations(self):
        results = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        intro = (ROOT/'paper/sections/introduction.tex').read_text(encoding='utf8')
        self.assertIn("A unique selection does not verify the aircraft's identity", intro)
        self.assertIn('selected a track from imagery alone and abstained on ties', intro)
        with (ROOT/'docs/metrics/projection_vector_sign_paired.csv').open() as f:
            pairs = list(csv.DictReader(f))
        total = sum(int(r['encounters']) for r in pairs)
        # All complete quiet controls warned after the rightward shift.
        # Restricting to forward warnings therefore selects both warnings.
        right = record('projection_encounter', axis='right', shift_m=25)
        ahead = record('projection_encounter', axis='along', shift_m=25)
        control = record('projection_encounter', axis='control', shift_m=0)
        self.assertEqual(total, int(control['complete']) - int(control['complete_warning']))
        for r in (right, ahead):
            self.assertEqual(total, int(r['full_quiet_control']))
            self.assertEqual(int(r['scheduled']) * 3, int(record(
                'report_projection', axis=r['axis'], shift_m=25)['windows']))
        self.assertEqual(total, int(right['full_new']))
        paired = [r for r in pairs if r['forward_warn'] == '1']
        n = sum(int(r['encounters']) for r in paired)
        self.assertEqual(n, int(ahead['full_new']))
        forward, lateral = (sum(int(r['encounters']) for r in paired if r[k] == '1')
                            for k in ('forward_correct', 'right_correct'))
        self.assertIn(f'Of {total:,} complete quiet controls, {n} warned for the forward shift '
                      f'and all {total:,} for the rightward shift', results)
        self.assertIn(f'In the {n} encounters with new warnings under both shifts, the final fit '
                      f'gave the correct sign in {forward} forward and {lateral} rightward trials', results)

    def test_first_warning_on_the_full_schedule(self):
        from .projection_vector_schedule import TABLE, GROUPS, read, summarize
        (c, f, r), _, _, rates = summarize(read(TABLE), read(GROUPS))
        def source(section):
            return (ROOT/'paper/sections'/(section+'.tex')).read_text(encoding='utf8')
        def ratio(row):
            return f"{row['C']:,} of {row['any_warning']:,}"
        def percent(i):
            return f"{float(rates[i][0]):.2f}"+r"\%"
        self.assertIn(f"Of {c['scheduled']:,} encounters, {c['any_warning']} warned without displacement",
                      (ROOT/'paper/outline.tex').read_text(encoding='utf8'))
        self.assertIn('At the first warning the fitted component along the shift had the correct sign '
                      f"in {ratio(r)} rightward trials and {ratio(f)} forward trials. Across all "
                      f"{c['scheduled']:,} replays these counts represent {percent(1)} and {percent(0)}, "
                      'respectively. They include trials in which unshifted reports also warned.',
                      source('conclusion'))
        self.assertIn('even in partial encounters', source('statistics'))
        self.assertIn(f"Of {c['scheduled']:,} replays, {c['complete']:,} were complete, {c['incomplete']} "
                      f"partial and {c['unobserved']:,} lacked a usable window. Unshifted reports triggered "
                      f"{c['any_warning']} encounter warnings, {c['complete_warning']} in complete and "
                      f"{c['incomplete_warning']} in partial replays", source('results'))
        self.assertIn(f"At the first warning the fitted sign was correct in {ratio(f)} forward trials "
                      f"({percent(3)}) and {ratio(r)} rightward trials ({percent(4)}). In "
                      f"{f['earlier']+f['same']} and {r['earlier']+r['same']} trials, respectively, the "
                      f"control warned at or before that decision. A warning with the correct sign occurred "
                      f"in {percent(0)} and {percent(1)} of all replays, respectively.", source('results'))
        self.assertEqual(round(rates[3][0]), round(rates[4][0]))
        self.assertIn("The fitted component along the shift had the correct sign at about "
                      f"{round(rates[3][0])}" r"\% of first warnings in either direction. "
                      f"Across {c['scheduled']:,} replays, a warning with the correct sign occurred in "
                      f"{percent(1)} for the rightward shift and {percent(0)} for the forward shift.",
                      source('abstract'))
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn('Correct sign at first warning, among warned encounters & '
                      f"{f['C']:,}/{f['any_warning']:,} ({percent(3)}) & "
                      f"{r['C']:,}/{r['any_warning']:,} ({percent(4)})", outline)
        self.assertIn(f"Correct sign at first warning, all {c['scheduled']:,} encounters & "
                      f"{f['C']:,} ({percent(0)}) & {r['C']:,} ({percent(1)})", outline)

    def test_intervals_at_first_warning(self):
        from .projection_vector_ellipse import GROUPS, RULES, TABLE, passages, read, totals
        counts = totals(read(TABLE))
        data, _ = passages(read(GROUPS), counts)
        c, f, r = (counts[k] for k in ('control', 'forward', 'right'))
        main = ROOT/'paper/sections'
        method = (main/'statistics.tex').read_text(encoding='utf8')
        results = (main/'results.tex').read_text(encoding='utf8')
        discussion = (main/'discussion.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn(r'\lambda=-2\ln(0.05)', method)
        self.assertIn(r'\pm\sqrt{\lambda\mathbf u^\mathsf{T}C\mathbf u}', method)
        self.assertIn('fixed cutoff and omits optical and timing errors', method)
        self.assertIn('no guarantee of nominal coverage', discussion)
        rule = RULES[0]
        self.assertEqual(r[rule, 'origin'], r['warn'])
        self.assertEqual((f['warn'], r['warn']), tuple(int(record('projection_encounter',
                         axis=a, shift_m=25)['any_warning']) for a in ('along', 'right')))
        self.assertIn(f"All {r['warn']:,} rightward warning ellipses excluded the origin, yet "
                      f"{r[rule, 'Z']:,} spanned zero on the shift axis.", outline)
        peak = max(data, key=lambda row: row[8])
        self.assertIn(f"projected intervals contained zero in {f[rule, 'Z']:,} forward and "
                      f"{r[rule, 'Z']:,} rightward trials. Only {f[rule, 'P']} and {r[rule, 'P']} intervals, "
                      f"respectively, lay wholly above zero. The ellipses excluded the origin at all "
                      f"{r[rule, 'origin']:,} rightward warnings and at {c[rule, 'origin']} of {c['warn']} "
                      f"control warnings.", results)
        self.assertEqual(peak[8], peak[10])
        self.assertEqual(peak[8], peak[12])

    def test_overlap_at_same_cutoffs(self):
        from . import projection_shared_frames as shared
        from .projection_vector_overlap import GROUPS, TABLE, USES, read, reuse, summarize
        by_set = summarize(read(TABLE), read(GROUPS))
        used = reuse(read(USES), by_set)
        overlap = shared.summarize(read(shared.TABLE), read(shared.USES))
        main = by_set['selected']
        pooled = main+by_set['remaining']
        n = pooled[1, 1, 1]
        self.assertEqual((main['same'], main['recordings'], main['histories'], main['peak']), (n, 1, n, n))
        self.assertEqual(n, main['triple_control_quiet'])
        self.assertEqual(n, main['forward', 'triple', 'zero', 'Q']+main['forward', 'triple', 'below', 'Q'])
        remaining = main['right', 'triple', 'zero', 'W']
        self.assertEqual(n-remaining, main['right', 'triple', 'above', 'W'])
        self.assertEqual(n-remaining, 1)
        forward = pooled['forward', 'measured', 'below']
        right = pooled['right', 'measured', 'below']
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        results = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        self.assertIn(f"One recording supplied {n} of {right} wholly negative rightward intervals.", outline)
        self.assertEqual(overlap['common_window'], n)
        self.assertEqual(overlap['shared'], used['exposures'])
        self.assertEqual(overlap['only_prefix'], 0)
        self.assertEqual(overlap['large'], n+overlap['later'])
        self.assertIn("\\subsection{Magnitude and sign of a lateral discrepancy}\n\\label{sec:lateral}", results)
        self.assertIn(f"Of {forward} forward and {right} rightward intervals wholly below zero, {n} in each set "
                      "came from the same replays of one recording. In each replay all three streams first warned "
                      "together and the control ellipse excluded the origin. "
                      f"All {overlap['shared']} exposures used in these fits also contributed to the "
                      f"{overlap['large']} large unshifted estimates in Section~" + r"\ref{sec:lateral}.", results)
        self.assertIn(f"cleared every control and forward warning. All {n} rightward warnings persisted, but "
                      f"{remaining} projected intervals now contained zero and only one lay above it.", results)

    def test_same_fit_different_axes(self):
        from math import cos, radians, sin
        from .projection_vector_axes import TABLE, read, summarize
        counts, _ = summarize(read(TABLE))
        c, r, lft = (counts[arm] for arm in ('control', 'right', 'left'))
        sections = ROOT/'paper/sections'
        methods = (sections/'statistics.tex').read_text(encoding='utf8')
        results = (sections/'results.tex').read_text(encoding='utf8')
        discussion = (sections/'discussion.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn('25~m leftward shifts', methods)
        self.assertIn('the same fit and ellipse onto the normal to the mean observed bearing', methods)
        for arm in (lft, r):
            for step in ('prefix', 'normal'):
                self.assertEqual(arm['lost', step]+arm['gained', step], 0)
        self.assertEqual(r['normal', 'P'], r['warn'])
        self.assertEqual(r['course', 'P'], r['warn']-r['lost', 'course'])
        conclusion = (sections/'conclusion.tex').read_text(encoding='utf8')
        self.assertIn(f"At all {r['warn']:,} first warnings for the rightward shift, the component across "
                      "the mean bearing had the correct sign. Projecting the same estimates across the course "
                      f"reversed {r['lost','course']:,} signs.", conclusion)
        self.assertIn(f"correct at all {r['warn']:,} rightward and {lft['normal','P']:,} of "
                      f"{lft['warn']:,} leftward warnings. Projecting the same fits across the aircraft "
                      f"course reversed {r['lost','course']:,} correct signs for rightward shifts and "
                      f"{lft['lost','course']:,} for leftward shifts. It also corrected "
                      f"{lft['gained','course']} leftward signs. Across the bearing, the interval excluded "
                      f"zero at {c['warn']-c['normal_interval','Z']} of {c['warn']} control warnings.", results)
        self.assertIn(f"All {r['warn']:,} rightward fits had the correct sign across the mean bearing. "
                      f"Projecting them across the course reversed {r['lost','course']:,} signs.", outline)
        projection = 25*cos(radians(10))-150*sin(radians(10))
        self.assertIn(r"25\cos 10^\circ-150\sin 10^\circ\approx"+f"{projection:.2f}", discussion)

    def test_lateral_signs_on_identical_encounters(self):
        from .projection_vector_reversal import TABLE, read, summarize

        _, c, _, _, _ = summarize(read(TABLE))
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        self.assertIn(r'Shifts of $\pm25$~m give $e\pm25$, so both signs are correct '
                      r'exactly when $|e|<25$.', discussion)
        self.assertEqual(c[0, 'B']+c[2, 'gain']-c[2, 'loss'], c[2, 'B'])
        self.assertIn(f"Of {c['n']:,} encounters identified as complete in retrospect, "
                      f"{c[0, 'B']:,} gave both signs correctly at 6~s and "
                      f"{c[2, 'B']:,} at 14~s.", discussion)

    def test_lateral_interval_support_at_update(self):
        from .projection_vector_support import TABLE, WIDTHS, read, summarize, widths

        pooled, _, _ = summarize(read(TABLE))
        low, mid = widths(read(WIDTHS), pooled)[8, 'nominal']
        c = pooled[8, 'nominal']
        self.assertGreater(low, 25)
        self.assertEqual((c['n'], c['point'], c['wide'], c['both']), (3657, 3208, 3657, 0))
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn("Both projected intervals exclude zero on their respective sides only "
                      "if $|e|+w<25$. No update qualified. The common half width $w$ was "
                      f"at least {low:.2f}~m (median {mid:.2f}~m).", discussion)
        self.assertIn("No pair of projected intervals supported both signs "
                      f"(minimum half width {low:.2f}~m).", outline)

    def test_specified_component_after_eight_seconds(self):
        from .projection_vector_component import TABLE, WIDTHS, read, summarize

        pooled, _, _, _, _ = summarize(read(TABLE), read(WIDTHS))
        ellipse, component = [pooled['ordinary', r] for r in ('ellipse', 'component')]
        for key in ('n', 'point'):
            self.assertEqual(ellipse[key], component[key])
        self.assertGreater(component['both'], ellipse['both'])
        self.assertGreater(component['miss'], ellipse['miss'])
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn(r"Replacing $\sqrt{\lambda}$ by $\Phi^{-1}(0.975)$ for this component "
                      f"alone gave {component['both']} qualifying pairs. The intervals missed "
                      f"the imposed values in {component['miss']} updates, up from "
                      f"{ellipse['miss']}.", discussion)
        self.assertIn(f"Intervals for the lateral component alone did so in {component['both']}.",
                      outline)

    def test_exploratory_update_method_and_pair_selection(self):
        from .projection_vector_followup import DELAYS, TABLE, read, summarize

        total, _ = summarize(read(TABLE))
        _, window, delay = DELAYS
        method = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        section = method.split(r'\subsection{Horizontal displacement over an encounter}')[1]
        section = section.split(r'\emph{Distance.}')[0]
        self.assertIn("For each complete encounter we fitted a constant horizontal displacement",
                      section)
        self.assertIn("all pairs through that window, including isolated earlier pairs", section)
        self.assertIn(r"The fit did not use $\mathbf u$.", section)
        self.assertIn("We added 25~m leftward shifts for an exploratory comparison with rightward "
                      f"shifts. We refitted each stream {delay}~s after their common first warning "
                      f"using all pairs to date. An update required a new pair in the last {window}~s "
                      "but no repeat warning.", section)
        self.assertEqual(total[delay]['updated']+total[delay]['held']+total[delay]['past_end'],
                         total[0]['updated'])

    def test_follow_up_without_complete_encounters_required(self):
        from .projection_vector_followup import TABLE, rate, read, summarize

        total, _ = summarize(read(TABLE))
        initial, update = total[0], total[8]
        self.assertEqual(update['unavailable'], 0)
        self.assertEqual(initial['updated'], update['updated']+update['held']+update['past_end'])
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        scheduled = rate(update['both'], update['n'])
        conditional = rate(update['both'], update['updated'])
        self.assertIn(f"The shifts first warned together in {initial['updated']:,} replays. "
                      f"Both signs were correct in {initial['both']:,}. After 8~s, "
                      f"{update['past_end']} replays had ended and {update['held']} lacked a new pair "
                      f"in the last 4~s. Of {update['updated']:,} updates, {update['control']} "
                      "had a control warning by then. Fitting all pairs to date gave both signs "
                      f"correctly in {update['both']:,} "
                      rf"({scheduled}\% of {update['n']:,} replays).", discussion)
        self.assertIn(f"Both lateral signs were correct at {initial['both']:,} of {initial['updated']:,} "
                      f"first warnings. Eight seconds later both were correct in {update['both']:,} "
                      rf"of {update['updated']:,} updates ({conditional}\%) or {scheduled}\% "
                      f"of all {update['n']:,} replays.", outline)

    def test_lateral_signs_at_fixed_pair_count(self):
        from .projection_vector_span import CHOICES, TABLE, read, summarize

        c, _, _, groups, _ = summarize(read(TABLE), read(CHOICES))
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        self.assertGreater(c['spread'], c['all'])
        without_last = c-groups[-1]
        self.assertLess(without_last['spread'], without_last['all'])
        self.assertIn("With $k$ pairs at 6~s, the last $k$ at 14~s gave both signs "
                      f"correctly in {c['late']:,} cases. Spacing $k$ pairs evenly by rank from "
                      f"first to last (nearest rank, ties earlier) gave {c['spread']:,}. "
                      f"The mean span rose from {c['early_s']/c['count']:.2f} to "
                      f"{c['span_s']/c['count']:.2f}~s. "
                      "Omitting the last passage reversed the advantage over all pairs.", discussion)

    def test_bearing_normal_distance(self):
        from . import projection_normal as p
        from . import projection_normal_zero as baseline
        totals, _ = p.summarize(p.read(p.TABLE))
        summary = p.verify(p.read(p.SUMMARY), totals)
        paired, _ = baseline.summarize(p.read(baseline.TABLE))
        main = ROOT/'paper/sections'
        methods = (main/'statistics.tex').read_text(encoding='utf8')
        results = (main/'results.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn(r'\hat d_\perp=-\frac{\sum_i z_i}{\|\mathbf B\|}', methods)
        self.assertIn(r'by exactly $\mathbf m^\mathsf{T}\mathbf h$', methods)
        c, r, f = (summary[arm, 'scalar'] for arm in ('control', 'right', 'forward'))
        self.assertEqual(r, summary['left', 'scalar'])
        self.assertEqual(paired['right'], paired['left'])
        self.assertEqual(paired['right']['zero_within'], 0)
        self.assertIn(r"projection onto $\mathbf m$ was "+f"{r['median_abs_target_m']:.2f}~m. "
                      r"The median absolute error of $\hat d_\perp$ was "+
                      f"{r['median_abs_error_m']:.2f}~m", results)
        x, y = p.rates(totals['right'], 'scalar')
        n = f"{paired['right']['scalar_within']:,} of {paired['right']['warn']:,}"
        self.assertIn(f"within 5~m at {n} first warnings ({x:.2f}"+r"\%), or "+
                      f"{y:.2f}"+r"\% of scheduled replays. Reporting zero never met this criterion.", results)
        self.assertIn(f"within 5~m at {n} warnings for either lateral shift", outline)
        self.assertIn(f"In the {paired['control']['warn']} control warnings the median and 90th percentile "
                      f"absolute errors were {c['median_abs_error_m']:.2f} and {c['p90_abs_error_m']:.2f}~m.", results)
        a = paired['forward']
        self.assertEqual(a['zero_within'], a['warn'])
        self.assertIn(f"forward shift the median absolute projection was {f['median_abs_target_m']:.2f}~m. "
                      f"The estimate was closer to the projected shift than zero at {a['scalar']} of "
                      f"{a['warn']:,} warnings. Reporting zero was within 5~m at all {a['warn']:,} warnings "
                      r"and $\hat d_\perp$ at "+f"{a['scalar_within']}.", results)
        self.assertIn(f"zero met this criterion at all {a['warn']:,} forward warnings", outline)

    def test_two_transverse_targets(self):
        from . import projection_normal_reference as ref
        totals, groups = ref.summarize(ref.read(ref.TABLE))
        stats = ref.verify(ref.read(ref.SUMMARY), totals)
        results = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        right, left, forward = (stats[arm, 'report_error'][0][1]
                                for arm in ('right', 'left', 'forward'))
        self.assertEqual(right, left)
        self.assertIn(r'median absolute error against $d_\perp$ was '+
                      f'{right:.2f}~m for either lateral shift and {forward:.2f}~m forward.', results)
        f = totals['forward']
        zero = f['report_target', 'within']
        self.assertIn(f"forward shift {f['report_error', 'within']:,} estimates were within "
                      r"5~m of $d_\perp$, compared with "+f"{zero} for zero.", results)
        self.assertIn(f'original position error in the target reduced this count to {zero}', outline)
        tail = totals['control']['warn'] - totals['control']['report_error', 'within']
        for arm, c in totals.items():
            self.assertEqual(c['warn'] - c['report_error', 'within'], tail)
            self.assertEqual(c['report_error', 4] + c['report_error', -4], tail)
            self.assertEqual([g[arm]['warn'] - g[arm]['report_error', 'within'] for g in groups],
                             [g['control']['warn'] - g['control']['report_error', 'within'] for g in groups])
        self.assertIn(f'only in the same {tail} replays of one recording. '
                      f'All {tail} errors exceeded 25~m.', results)

    def test_selection_of_first_warning_distances(self):
        from . import projection_normal_control as p
        totals, _ = p.summarize(p.read(p.TABLE))
        f = totals['forward']
        all_warnings, within, large, *_ = p.metrics(f, 'all', 'report')
        kept, ok, tail, _, scheduled, lost, _ = p.metrics(f, 'before', 'report')
        self.assertEqual(kept, f['later']+f['absent'])
        self.assertEqual(kept, ok)
        self.assertEqual(tail, 0)
        self.assertEqual(large+lost, f['earlier']+f['same'])
        self.assertEqual(within, ok+lost)
        self.assertEqual(f['scheduled'], int(record('projection_encounter', axis='along', shift_m=25)['scheduled']))
        main = ROOT/'paper/sections'
        methods = (main/'statistics.tex').read_text(encoding='utf8')
        self.assertIn('We retained all first warnings. For both primary shifts we repeated the analysis '
                      'after excluding replays with earlier or simultaneous control warnings.', methods)
        discussion = (main/'discussion.tex').read_text(encoding='utf8')
        self.assertIn(f'For the forward shift, {kept} of {all_warnings:,} first warnings preceded any '
                      f'observed control warning. All {ok} estimates were within 5~m of '+r'$d_\perp$ ('+
                      p.display(scheduled)+r'\% of replays). This restriction excluded '+
                      f'{lost} estimates within tolerance and all {large} errors over 25~m. '
                      'A live observer lacks the paired control.', discussion)
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn(f'The estimate was within 5~m at {within:,}, including all {ok} preceding '
                      'any observed control warning.', outline)

    def test_reference_precision_at_first_warning(self):
        from . import projection_reference_precision as p
        totals, _ = p.summarize(p.read(p.TABLE))
        exact, centered, all_centers = (totals['forward', k] for k in (0, 100, 200))
        self.assertGreater(exact['measured'], centered['measured'])
        self.assertGreater(centered['measured'], all_centers['measured'])
        self.assertEqual(exact['within'], all_centers['within'])
        self.assertEqual(all_centers['measured'], all_centers['both'])
        self.assertEqual(all_centers['measured']+all_centers['zero']+all_centers['rank_open'], exact['warn'])
        text = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        self.assertIn(r'reference interval of half width $E=\sum_i\epsilon_i/\|\mathbf B\|$', text)
        self.assertIn(r'For the simulated 25~m forward shift, $\hat d_\perp$ was closer to $d_\perp$ than zero at '
                      f"{exact['measured']:,} of {exact['warn']:,} first warnings.", text)
        self.assertIn(r'With hypothetical bounds $\epsilon_i=1$~m', text)
        self.assertIn(r'The resulting intervals span $[d_\perp-2E,d_\perp+2E]$. '
                      f"The estimate was closer throughout in {all_centers['measured']} cases. "
                      f"Zero was closer in {all_centers['zero']}. "
                      f"The other {all_centers['rank_open']} comparisons were unresolved. "
                      f"All {all_centers['within']:,} estimates within 5~m still met that tolerance.", text)
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn('Bound the uncertainty in independent positions at the report epochs '
                      'before comparing the estimate with zero.', outline)

    def test_direction_at_warning_and_common_cutoffs(self):
        from .projection_vector_first import TABLE, GROUPS, TIMES, read, summarize
        cells, joint, _ = summarize(read(TABLE), read(GROUPS))
        def source(section):
            return (ROOT/'paper/sections'/(section+'.tex')).read_text(encoding='utf8')
        f, r = cells['forward'], cells['right']
        n = f['n']
        a, b, c = [cells[t]['n'] for t in TIMES]
        six = joint['six']['CC'] + joint['six']['CI']
        later = joint['later']['CC'] + joint['later']['IC']
        self.assertIn('each displaced stream through each window close (6, 10 and 14~s)', source('statistics'))
        self.assertIn(f"{f['first']} forward and {r['first']} rightward signs were correct. "
                      f"All {n} rightward trials warned at 6~s. Forward warnings first occurred at 6, 10 and 14~s "
                      f"in {a}, {b} and {c} trials. At 6~s the forward fit gave {six} correct signs. "
                      f"At the first forward warning the rightward fit gave {later}", source('results'))
        self.assertIn(f"The forward warning came later in {b+c} of the {n} pairs. Comparing both fits at 6~s "
                      f"reduced the forward advantage from {f['first']-r['first']} correct signs to "
                      f"{six-r['first']}", source('discussion'))
        self.assertGreater(f['first'], r['first'])
        self.assertLess(f['final'], r['final'])
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        self.assertIn(f"In {n} pairs, first warnings gave {f['first']} correct forward and "
                      f"{r['first']} correct rightward signs. The forward warning came later "
                      f"in {b+c}.", outline)

    def test_outline_populations_and_column_order(self):
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        w = record('report_projection', axis='control', shift_m=0)
        c = record('projection_encounter', axis='control', shift_m=0)
        usable, warned = int(w['usable']), int(w['warnings'])
        scheduled = int(w['windows'])
        self.assertIn(f"Of {scheduled:,} scheduled windows, {usable:,} were usable. "
                      f"The {warned} unshifted warnings represent {100*warned/scheduled:.1f}"
                      rf"\% of scheduled and {100*warned/usable:.1f}\% of usable windows.", outline)
        self.assertIn(f"Of {int(c['scheduled']):,} encounters, {c['any_warning']} warned without displacement "
                      f"and {int(c['unobserved']):,} lacked a usable window", outline)
        axes = ('along', 'right')
        windows = [record('report_projection', axis=a, shift_m=25) for a in axes]
        encounters = [record('projection_encounter', axis=a, shift_m=25) for a in axes]
        self.assertEqual(len({c['full_quiet_control'], *(r['full_quiet_control'] for r in encounters)}), 1)
        cells = [[s.strip() for s in line.removesuffix('\\\\').split('&')]
                 for line in outline.splitlines() if '&' in line]
        self.assertEqual(len(cells), 7)
        self.assertEqual(cells[0], ['Effect of a 25~m displacement', 'Forward', 'Rightward'])
        self.assertEqual(cells[1], [f'Warnings in {scheduled:,} scheduled windows',
                                   *(rf"{x:,} ({100*x/scheduled:.1f}\%)"
                                     for x in (int(r['warnings']) for r in windows))])
        self.assertEqual(cells[2], [f'New warnings in {usable-warned:,} quiet windows',
                                   *(f"{int(r['gained_alerts']):,}" for r in windows)])
        self.assertEqual(cells[3][0], 'Correct sign at first warning, among warned encounters')
        self.assertEqual(cells[4][0], f"Correct sign at first warning, all {int(c['scheduled']):,} encounters")
        self.assertEqual(cells[5], [f"New warnings in {int(c['full_quiet_control']):,} complete quiet encounters",
                                   *(f"{int(r['full_new']):,}" for r in encounters)])
        with (ROOT/'docs/metrics/projection_ideal.csv').open() as f:
            row, = [r for r in csv.DictReader(f) if (r['schedule'], r['coordinates'], r['contrast'],
                    r['receipts'], r['lag_ms']) == ('received', 'xyz', 'velocity', '12', '100')]
        self.assertEqual(int(row['passages'])*int(row['draws']), int(row['sequences']))
        self.assertEqual(int(w['recordings'])*int(row['draws']), int(c['scheduled']))
        self.assertIn(f"{w['recordings']} recordings of nine nearly head-on passages", outline)
        self.assertIn(f"{row['sequences']} simulated report histories", outline)
        self.assertIn('Each comparison assumed equal prior probabilities', outline)
        self.assertIn('For the proposed MicaPlex rooftop test', outline)
        self.assertIn('A discrepancy alone cannot establish spoofing', outline)

    def test_paired_repeat_contrasts(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para = src.split(r'\subsection{Direction and magnitude of the displacement}')[1].split(r'\subsection')[0]
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_repeats.csv').open(encoding='utf8') as f:
            data = [r for r in csv.DictReader(f) if r['clock'] == 'shared' and r['endpoint'] == 'window_event']

        def result(axis, scale):
            r, = [v for v in data if v['axis'] == axis and v['scale'] == scale]
            self.assertEqual(int(r['repeats']), 64)
            self.assertEqual(int(r['scheduled']), n)
            self.assertAlmostEqual(float(r['sd']), float(r['mcse'])*8, places=6)
            return r

        control = record('report_projection', axis='control', shift_m=0)
        n = int(control['windows'])
        self.assertEqual(int(control['warnings']), float(result('control', 'count')['original']))
        for axis in ('right', 'along'):
            old = record('report_projection', axis=axis, shift_m=25)
            new = int(old['gained_alerts'])
            self.assertEqual(int(old['matched']), int(control['usable']))
            self.assertEqual(new, float(result(axis, 'count')['original']))
            self.assertIn(f'introduced {new:,}', para)
            if axis == 'along':
                self.assertIn(f"cleared {old['lost_alerts']}", para)
        count = result('right_minus_along', 'count')
        pooled = result('right_minus_along', 'pooled_pp')
        equal = result('right_minus_along', 'equal_pp')
        for scale in ('count', 'pooled_pp', 'equal_pp'):
            for field in ('original', 'average'):
                diff = float(result('right', scale)[field])-float(result('along', scale)[field])
                self.assertAlmostEqual(diff, float(result('right_minus_along', scale)[field]), places=6)
        for field in ('original', 'average', 'sd', 'low', 'high', 'mcse'):
            self.assertAlmostEqual(100*float(count[field])/n, float(pooled[field]), places=6)
        self.assertIn(f"{pooled['repeats']} further sets", methods)
        for body in (para, outline):
            self.assertIn(f"{float(pooled['original']):.2f} percentage points of scheduled windows", body)
            self.assertIn(f"{pooled['repeats']} repeats", body)
            self.assertIn(f"{float(pooled['average']):.2f} points (standard deviation {float(pooled['sd']):.2f})", body)
            self.assertIn(f"{float(equal['average']):.2f} points", body)
        self.assertIn(f"standard deviation {float(equal['sd']):.2f}", para)
        with (ROOT/'docs/metrics/projection_mix.csv').open(encoding='utf8') as f:
            mix = {r['measure']: r for r in csv.DictReader(f) if r['clock'] == 'shared'}
        self.assertEqual(int(control['passages']), 9)
        for k in ('original', 'low', 'high'):
            self.assertEqual(float(mix['positive'][k]), 9.)
            self.assertEqual(float(mix['no_quiet'][k]), 0.)
        self.assertIn('every passage in all 64 repeats', para)
        abstract = (ROOT/'paper/sections/abstract.tex').read_text(encoding='utf8')
        self.assertIn('each of the nine nearly head-on passages', abstract)
        self.assertIn('on all nine passages', outline)
        for k in ('original', 'average', 'sd'):
            self.assertEqual(mix['pooled_difference'][k], pooled[k])
            self.assertEqual(mix['equal_difference'][k], equal[k])
        low, high = (float(mix['pooled_difference_omit_'+k]['original']) for k in ('min', 'max'))
        self.assertIn(f'from {low:.2f} to {high:.2f} points', para)
        self.assertIn(f'{low:.2f}--{high:.2f} after single omissions', outline)
        quiet = [float(mix[key+'_quiet']['average']) for key in ('pooled', 'equal')]
        self.assertIn('from '+r'\% to '.join(f'{v:.2f}' for v in quiet)+r'\%', para)

    def test_signed_distances_on_control_warnings(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        body = src.split(r'\subsection{Magnitude and sign of a lateral discrepancy}')[1].split(r'\begin{figure*}')[0]
        q = dict(axis='control', shift_m=0)
        all_rows = record('projection_display_reference', subset='all', **q)
        warned = record('projection_display_reference', subset='warned', **q)
        large = record('projection_display_reference', subset='large_warned', **q)
        overlap = record('projection_display_overlap', shift_m=-25)
        left = record('projection_bearing_signs', shift_m=-25)
        self.assertEqual(overlap['paired'], all_rows['paired'])
        self.assertEqual(overlap['wrong'], left['wrong_sign'])
        self.assertEqual(overlap['large_recordings'], left['affected_recordings'])
        self.assertEqual(overlap['large_recordings'], '1')
        self.assertEqual(overlap['large'], large['paired'])
        self.assertEqual(large['paired'], all_rows['large_removed'])
        self.assertEqual(large['reference'], '0')
        for k in ('large_removed', 'wrong', 'wrong_corrected', 'both', 'large_warned'):
            self.assertEqual(overlap[k], overlap['large'])
        n = int(overlap['large'])
        claim = f'{n} unshifted warnings with an apparent lateral discrepancy of at least 25~m'
        conclusion = (ROOT/'paper/sections/conclusion.tex').read_text(encoding='utf8')
        self.assertIn(f'A single recording accounted for all {claim}', conclusion)
        self.assertIn(f"These windows drew on {overlap['large_distinct_exposures']} distinct exposures", conclusion)
        self.assertIn(f"Replacing the measured image points by the projected aircraft origin cleared "
                      f"all {n} warnings.", conclusion)
        self.assertIn(f'{n} estimates of magnitude at least 25~m', body)
        self.assertIn(f"{overlap['large_distinct_exposures']} distinct exposures from one recording", body)
        self.assertIn(f'cleared all {n} warnings', body)
        self.assertIn(f"{float(all_rows['measured_p90_abs_m']):.2f}~m overall", body)
        self.assertEqual(warned['paired'], all_rows['measured'])
        self.assertEqual(warned['paired'], record('report_projection', **q)['warnings'])
        self.assertIn(f"{warned['paired']} warnings", body)
        for k in ('measured_p90_abs_m', 'reference_p90_abs_m'):
            self.assertIn(f"{float(warned[k]):.2f}~m", body)

    def test_primary(self):
        from .projection_balance import published
        actual = table('response')
        expected = {}
        paired = published()
        for label, (axis, m) in LABELS.items():
            r = record('report_projection', axis=axis, shift_m=m)
            n, w, new = (int(r[k]) for k in ('usable', 'warnings', 'gained_alerts'))
            scheduled = int(r['windows'])
            self.assertEqual(scheduled, 55*96*3)
            v = paired['guarded', 'shared', axis, m]
            counts = (int(r['matched']), new, int(r['lost_alerts']))
            self.assertEqual(counts, (v['matched'], v['gain'], v['loss']))
            self.assertEqual(v['displaced'], w)
            expected[label] = (f'{n:,}', f'{w:,}', f'{100*w/scheduled:.1f}', f'{100*w/n:.1f}',
                               *(f'{x:,}' if m else '---' for x in counts))
        self.assertEqual(actual, expected)
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        v = paired['guarded', 'shared', 'along', 25]
        self.assertIn(f"introduced {v['gain']} and cleared {v['loss']}, a net increase of {v['raw_change']}", body)
        v = paired['guarded', 'shared', 'right', 100]
        self.assertIn(f"removed {v['original_only']:,} usable windows and changed membership in "
                      f"{v['changed']:,} others", body)
        self.assertIn(f"The total rose by {v['raw_change']:,}. On identical reports the increase was "
                      f"{v['matched_change']:,}", body)
        self.assertIn(f"difference of {v['unmatched_change']:,} came from {v['unmatched_displaced']:,} displaced "
                      f"and {v['unmatched_original']:,} original warnings", body)

    def test_control_bound_and_transfer(self):
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        base = record('projection_common_threshold', axis='control', shift_m=0)
        ahead, right = [record('projection_common_threshold', axis=s, shift_m=25) for s in ('along', 'right')]
        budget = int(base['controls'])//20
        self.assertIn(f"{budget} warnings in {int(base['controls']):,} controls", discussion)
        self.assertIn(f"{budget+1}th largest", discussion)
        self.assertIn(f"{int(ahead['warnings']):,} forward ({float(ahead['response_pct']):.2f}"+r'\%)', discussion)
        self.assertIn(f"{int(right['warnings']):,} rightward", discussion)
        self.assertEqual(record('projection_common_threshold', axis='right', shift_m=100)['coverage_ok'], '0')
        with (ROOT/'docs/metrics/projection_common_weight.csv').open(encoding='utf8') as f:
            w = {r['measure']: r for r in csv.DictReader(f) if (r['clock'], r['rule'], r['sample'])
                 == ('shared', 'original', 'full')}
        pooled = w['pooled_pct']
        self.assertIn(f"{pooled['passed']} of {pooled['repeats']} repeats", discussion)
        for value in (pooled, w['passage_mean_pct']):
            self.assertIn(f"{float(value['average']):.2f}"+r'\%', discussion)

    def test_warning_unit(self):
        main = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_common_encounter.csv').open(encoding='utf8') as f:
            data = {r['measure']: r for r in csv.DictReader(f) if
                    (r['clock'], r['rule'], r['axis']) == ('shared', 'original', 'control')}
        for field, unit in [('complete_window_pct', 'window'), ('encounter_pct', 'encounter')]:
            value = float(data[field]['average'])
            self.assertIn(f'{value:.2f}'+r'\% per '+unit, main)
        n = data['complete_window_ok']['panels_true']
        self.assertEqual(n, data['complete']['repeats'])
        self.assertEqual(n, data['lost_at_encounter']['panels_true'])
        self.assertEqual(data['encounter_ok']['panels_true'], '0')
        self.assertIn(f'All {n} repeats met the limit per window and none per encounter', main)

    def test_recorded_frame_requirement(self):
        from .projection_recorded import TABLE, read, summarize
        groups, totals = summarize(read(TABLE))
        main = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        self.assertIn('nearest recorded frame lacked a measurement on the selected track', methods)
        para, = [p for p in main.split('\n\n') if p.startswith(r'\emph{Sensitivity to frame choice.}')]
        lost = groups['dropped']['windows']
        rescored = groups['rescored']['windows']
        excluded = totals['original_pairs']-totals['retained_pairs']
        self.assertIn(f'{excluded} pairs across {lost+rescored} usable windows', para)
        self.assertIn(f'{lost} windows unusable, including three control warnings', para)
        self.assertEqual(groups['dropped']['original_control'], 3)
        self.assertEqual(groups['rescored']['added_control'], 2)
        self.assertIn(f'Two of the {rescored} rescored controls acquired warnings', para)
        for axis in ('forward', 'right'):
            a, b = [totals[k+'_'+axis+'_gain'] for k in ('original', 'retained')]
            self.assertIn(f'{a:,} to {b:,} {axis}', para)

    def test_exposure_ties(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_frame_tie.csv').open(encoding='utf8') as f:
            data = {(x['axis'], int(x['shift_m'])): x for x in csv.DictReader(f) if x['clock'] == 'shared'}
        control = data['control', 0]
        n = int(control['ties'])
        self.assertEqual(n, sum(int(control[key]) for key in ('gap_one', 'gap_two', 'gap_three')))
        self.assertIn(f"{int(control['matched_slots']):,} matched requests, {n:,} fell midway", body)
        with (ROOT/'docs/metrics/projection_midpoint.csv').open(encoding='utf8') as f:
            repeated = list(csv.DictReader(f))
        self.assertEqual(len(repeated), 9)
        for r in repeated:
            self.assertEqual(int(r['slots']), n)
            self.assertEqual(int(r['pairs']), int(r['once'])+int(r['reused']))
            self.assertIn(f"{int(r['pairs']):,} distinct exposure pairs", body)
        for m, label in ((25, 'forward'), (-25, 'behind')):
            result = data['along', m]
            old = record('report_projection', axis='along', shift_m=m)
            self.assertEqual(result['early_event'], old['gained_alerts'])
            self.assertEqual(result['usable'], old['usable'])
            self.assertIn(f"25~m {label} from {result['early_event']} to {result['late_event']}", body)

    def test_selected_distance_limits(self):
        main = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        self.assertIn(r's^2=|I|^{-2}\sum_{i,j\in I}K_{ij}', methods)
        with (ROOT/'docs/metrics/projection_display_repeats.csv').open(encoding='utf8') as f:
            repeats = {r['subset']: r for r in csv.DictReader(f) if r['clock'] == 'shared' and r['measure'] == 'pooled'}
        for key in ('warned', 'quiet'):
            r = record('projection_display_uncertainty', subset=key, stage='epoch', method='correlated', sample='full')
            self.assertIn(f"{r['outside']} of {int(r['paired']):,}", main)
            self.assertAlmostEqual(float(r['pooled_pct']), float(repeats[key]['original']), delta=6e-7)
            self.assertIn(f"{float(repeats[key]['average']):.2f}"+r'\%', main)
        diff = repeats['warned_minus_quiet']
        self.assertIn(f"from {float(diff['low']):.2f} to {float(diff['high']):.2f} percentage points", main)

    def test_reference(self):
        r = record('projection_anchors', axis='control', shift_m=0, subset='all')
        nn, ny, yn, yy = [int(r[k]) for k in ('neither', 'reference_only', 'measured_only', 'both')]
        cells = {'Quiet': (nn, ny, nn+ny), 'Warned': (yn, yy, yn+yy), 'Total': (nn+yn, ny+yy, nn+ny+yn+yy)}
        self.assertEqual(table('anchors', 'A'), {k: tuple(f'{n:,}' for n in v) for k, v in cells.items()})

    def test_forward_reference_point(self):
        from .projection_anchor_groups import published
        groups = published()
        a, b = (groups['forward', k] for k in ('selected', 'other'))
        total = {k: a[k]+b[k] for k in a}
        n = total['quiet_both']
        self.assertEqual(n, int(record('projection_anchors', axis='control', shift_m=0, subset='all')['neither']))
        lost, gained, both = (total[k] for k in ('lost', 'gained', 'new_both'))
        quiet = n-lost-gained-both
        counts = dict(Quiet=(quiet, gained, quiet+gained), Warned=(lost, both, lost+both),
                      Total=(quiet+lost, gained+both, n))
        self.assertEqual(table('anchors', 'B'), {k: tuple(f'{x:,}' for x in v) for k, v in counts.items()})
        text = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        body = text.split(r'\subsection{Contribution of the measured image point}')[1].split(r'\subsection')[0]
        self.assertIn(f"removed {lost} new forward warnings and added seven", body)
        self.assertEqual(gained, 7)
        for part in ('selected', 'other'):
            u = groups['control', part]
            self.assertIn(f"from {u['measured_control']} to {u['reference_control']}", body)
        for k in ('common_measured', 'common_reference'):
            self.assertIn(f"{a[k]} of {total[k]}", body)
        self.assertIn(f"added {total['measured_extra']} and {total['reference_extra']} warnings", body)
        self.assertIn(f"original {total['new_measured']} new forward warnings, {both} persisted", body)
        self.assertIn(f"With {total['new_reference']-both} gains, the total fell to {total['new_reference']}", body)

    def test_scores_common_support(self):
        expected = {}
        offsets = {k: v for k, v in LABELS.items() if abs(v[1]) <= 25}
        offsets.update({'25 m higher': ('up', 25), '25 m lower': ('up', -25)})
        for label, (axis, m) in offsets.items():
            counts = []
            for rule in ('norm', 'weighted', 'horizontal'):
                match = dict(axis=axis, shift_m=m, rule=rule)
                r = record('projection_weight', **match)
                check = record('projection_weight_margin', mode='nominal', **match)
                size = r['common_quiet'] if m else r['usable']
                n = r['common_response'] if m else r['raw']
                self.assertEqual(n, check['common_response'] if m else check['raw'])
                self.assertEqual(size, check['common_quiet'] if m else check['matched'])
                if not counts:
                    counts.append(size)
                self.assertEqual(counts[0], size)
                counts.append(n)
            expected[label] = tuple(f'{int(n):,}' for n in counts)
        self.assertEqual(table('scores'), expected)

    def test_oriented_distance_and_vector_populations(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        body = body.split(r'\subsection{Magnitude and sign of a lateral discrepancy}')[1].split(r'\subsection')[0]
        reference = record('projection_bearing', axis='control', shift_m=0)
        n = int(reference['usable'])
        self.assertIn(f"{n:,} usable Guarded windows", body)
        self.assertIn(f"{float(reference['p90_abs_m']):.2f}~m overall", body)
        for axis, m in (('control', 0), ('right', 25), ('right', -25), ('along', 25), ('along', -25)):
            r = record('projection_bearing', axis=axis, shift_m=m)
            parent = record('report_projection', axis=axis, shift_m=m)
            self.assertEqual(int(r['paired']), n)
            self.assertEqual(int(r['usable']), n)
            self.assertEqual(int(r['supported']), n)
            self.assertEqual(r['paired'], parent['matched'])
            self.assertEqual(r['usable'], parent['usable'])
            self.assertEqual((r['receding'], r['orientation_flips']), ('0', '0'))
            self.assertAlmostEqual(float(r['median_estimate_m'])-(m if axis == 'right' else 0),
                                   float(r['median_error_m']), places=5)
            if axis == 'right':
                signs = record('projection_bearing_signs', shift_m=m)
                self.assertEqual(int(r['correct_sign'])+int(signs['wrong_sign'])+int(signs['zero']), n)
                self.assertIn(f"{float(r['median_estimate_m']):+.2f}", body)
                self.assertIn(f"{float(r['median_abs_m']):.2f}", body)
                if m > 0:
                    self.assertEqual(int(r['correct_sign']), n)
                    for column in ('mae_m', 'equal_passage_mae_m', 'omit_min_m', 'omit_max_m'):
                        self.assertIn(f"{float(r[column]):.2f}", body)
                else:
                    self.assertIn(f"{int(r['correct_sign']):,} leftward", body)
            if axis == 'along' and m == 25:
                self.assertIn(f"{float(r['median_change_m']):+.2f}", body)

            fit = record('projection_vector', axis=axis, shift_m=m, fit='encounters')
            encounter = record('projection_encounter', axis=axis, shift_m=m)
            self.assertEqual(fit['histories'], encounter['scheduled'])
            self.assertEqual(fit['complete'], encounter['matched_full'])
            self.assertEqual(fit['estimated'], fit['complete'])
            self.assertEqual(fit['matched'], fit['estimated'])
            self.assertEqual(fit['singular'], '0')
            self.assertEqual(float(fit['max_spread_m']), 0.)
            if m == 0:
                limits = record('projection_vector_limits', baseline='measured', stage='measured')
                self.assertEqual(fit['error_median_m'], limits['error_median_m'])
                self.assertEqual(fit['condition_median'], limits['condition_median'])
                self.assertEqual(fit['complete'], limits['common'])

    def test_horizontal_vector_text(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        body = src.split(r'\subsection{Uncertainty in two horizontal components}')[1].split(r'\subsection')[0]
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        for stage in ('measured', 'epoch'):
            limits = record('projection_vector_limits', baseline='measured', stage=stage)
            self.assertIn(f"{float(limits['error_median_m']):.2f}~m", body)
            if stage == 'epoch':
                conclusion = (ROOT/'paper/sections/conclusion.tex').read_text(encoding='utf8')
                self.assertEqual(limits['common'], record('projection_encounter', axis='control', shift_m=0)['complete'])
                self.assertIn(f"exact bearings at the position epochs, median absolute errors on "
                              f"{int(limits['common']):,} complete unshifted encounters were "
                              f"{float(limits['parallel_median_m']):.2f}~m along the mean bearing and "
                              f"{float(limits['perpendicular_median_m']):.2f}~m across it.", conclusion)
                for field in ('parallel_median_m', 'perpendicular_median_m'):
                    for document in (body, outline):
                        self.assertIn(f"{float(limits[field]):.2f}", document)
            else:
                self.assertIn(f"{float(limits['condition_median']):.1f}", body)
            for method in ('ordinary', 'independent'):
                r = record('projection_vector_covariance', stage=stage, method=method)
                self.assertEqual(r['paired'], limits['common'])
                self.assertEqual(r['median_error_m'], limits['error_median_m'])
                self.assertEqual(r['tied'], r['paired'])
                self.assertEqual(int(r['outside'])-int(r['new'])+int(r['cleared']),
                                 int(record('projection_vector_covariance', stage=stage,
                                            method='ordinary')['outside']))
                n, k = int(r['paired']), int(r['outside'])
                self.assertIn(f'{n:,}', body)
                self.assertIn(f'{k:,}', body)
                self.assertIn(f'({100*k/n:.2f}'+r'\%)', body)
                if stage != 'epoch':
                    low, high = (float(r['passage_'+s+'_outside_pct']) for s in ('min', 'max'))
                    self.assertIn(f'{low:.2f}--{high:.2f}'+r'\%', body)

    def test_appearance_ties(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para = src.split('\n\n')[0]
        r = record('projection_prefix', category='tied', axis='control', shift_m=0)
        wait = record('projection_wait', sky='all', axis='control', shift_m=0)
        self.assertIn(f"{r['recordings']} ties", para)
        for k in ('identical', 'persistent', 'retied'):
            self.assertEqual(r[k], wait['ties'])
        self.assertEqual(wait['recovered'], '0')
        self.assertEqual(r['disjoint'], r['simultaneous'])
        self.assertEqual(r['disjoint'], r['union'])
        self.assertIn(f"all {r['disjoint']} such frames", para)
        self.assertIn(f"Ties excluded {int(r['scheduled']):,}", src.split('\n\n')[1])

    def test_control_window_attrition(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para, = [p for p in body.split('\n\n') if p.startswith('Ties excluded')]
        r = record('projection_support', axis='control', shift_m=0)
        base = record('report_projection', axis='control', shift_m=0)
        self.assertEqual(r['window_usable'], base['usable'])
        lost = int(r['scheduled']) - int(r['window_usable'])
        ties, packets, frames, track = (int(r['window_'+k]) for k in
                                        ('ambiguous', 'lost_report', 'no_exposure', 'no_track'))
        self.assertEqual(ties + packets + frames + track, lost)
        self.assertIn(f'Ties excluded {ties:,} of {lost:,} unavailable control windows', para)
        self.assertIn(f'packet loss in {packets} windows', para)
        self.assertEqual(frames, 9)
        self.assertIn(f'missing exposures in nine and missing track observations in {track}', para)
        pooled = 100*int(r['window_usable'])/int(r['scheduled'])
        balanced = 100*float(r['balanced_coverage'])
        self.assertIn(f'Coverage was {pooled:.1f}'+r'\% overall and '+f'{balanced:.1f}'+r'\%', para)

    def test_common_candidates(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para, = [p for p in src.split('\n\n') if 'the tied leaders shared exposures' in p]
        r = record('projection_set', sky='all', axis='along', shift_m=25)
        self.assertEqual(r['control_quiet'], '0')
        self.assertEqual(r['set_event'], r['from_mixed'])
        for k in ('common_usable', 'control_warn', 'control_mixed', 'from_mixed'):
            self.assertIn(f"{int(r[k]):,}", para)

    def test_fixed_assignment_bounds(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        prefix = record('projection_prefix', category='tied', axis='control', shift_m=0)
        primary = record('report_projection', axis='control', shift_m=0)
        tied = record('projection_set', sky='all', axis='control', shift_m=0)
        two, three = int(prefix['two']), int(prefix['more'])
        self.assertEqual((two, three), (12, 3))
        self.assertEqual(2*two + 3*three, int(tied['leaders']))
        choices = 2**two * 3**three
        self.assertIn(f'{choices:,}'.replace(',', '{,}'), body)

        def fixed(stem):
            with (ROOT/'docs/metrics'/(stem+'.csv')).open(encoding='utf8') as f:
                return {r['metric']: r for r in csv.DictReader(f)
                        if r.get('policy', 'recording') == 'recording'}

        shared = fixed('projection_selection')
        own = fixed('projection_selection_support')
        a, b = shared['control'], own['control']
        self.assertEqual(int(a['usable']), int(primary['usable']) + int(tied['common_usable']))
        self.assertEqual(a['usable'], b['common_usable'])
        self.assertEqual(a['low_total'], own['common_control']['low_total'])
        self.assertEqual(int(b['gains_within_rate']), 0)
        for data in (shared, own):
            self.assertEqual(int(data['control']['choices']), choices)
            self.assertEqual(data['control']['original'], primary['warnings'])
            contrast = data['right_minus_forward']
            self.assertEqual(contrast['low_positive'], primary['passages'])
            self.assertIn(f"at least {int(contrast['low_total']):,} more new warnings", body)
        for w, u in ((primary['warnings'], primary['usable']),
                     (a['low_total'], a['usable']), (b['low_warnings'], b['low_usable'])):
            rate = f'{100*int(w)/int(u):.2f}' + r'\%'
            self.assertIn(f'{int(w):,} of {int(u):,} ({rate})' if w != primary['warnings']
                          else f'{int(w):,} of {int(u):,} usable controls warned ({rate})', body)

    def test_age_and_displacement(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        para, = [p for p in src.split('\n\n') if p.startswith('At fixed image times')]
        timing = record('projection_age_equivalence')
        self.assertIn(f"{timing['changed']} of {int(timing['matched']):,}", para)
        self.assertEqual(timing['older_new'], timing['rearward_new'])
        self.assertIn(f"{timing['older_new']} warnings, {timing['shared_new']} in common", para)
        self.assertIn(f"{float(timing['offset_m_median']):.2f}~m over {int(timing['contributing_pairs']):,}", src)
        quiet = int(timing['older_new']) + int(timing['rearward_new']) - 2*int(timing['shared_new'])
        self.assertEqual((quiet, int(timing['changed']) - quiet), (4, 1))
        self.assertIn('four arose in previously quiet windows and one in a window that already warned', para)
        self.assertEqual(int(timing['horizontal_flip']), 0)
        self.assertEqual(timing['height_flip'], timing['changed'])
        self.assertIn('All five differences appeared when we also used the earlier height', para)
        abstract = (ROOT/'paper/sections/abstract.tex').read_text(encoding='utf8')
        self.assertIn('At fixed image times', abstract)
        self.assertIn(f"{timing['lag_ms']}~ms of additional report age", abstract)
        self.assertIn(f"{timing['changed']} of {int(timing['matched']):,} decisions", abstract)
        ideal, = [p for p in src.split('\n\n') if 'The ideal observer distinguished' in p]
        with (ROOT/'docs/metrics/projection_ideal.csv').open() as f:
            data = [v for v in csv.DictReader(f) if (v['coordinates'], v['schedule'], v['lag_ms'],
                    v['receipts']) == ('xyz', 'received', '100', '12')]
        for kind in ('original', 'velocity', 'at_70_mps'):
            r, = [v for v in data if v['contrast'] == kind]
            value = f"{float(r['correct_pct_mean']):.2f}" + r'\%'
            self.assertIn(value, ideal)
            if kind != 'at_70_mps':
                self.assertIn(value, outline)
            if kind == 'velocity':
                self.assertIn('Given the trajectory, nominal epochs and error covariance, an ideal observer '
                              'using positions alone distinguished these equally likely alternatives over '
                              f'twelve scheduled receipts with probability {value}.', abstract)
                low, high = [float(r['correct_pct_omit_passage_'+k]) for k in ('low', 'high')]
                self.assertIn(f"{low:.2f}--{high:.2f}"+r'\%', ideal)

    def test_independent_age_information(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        values = table('ageinfo')
        conclusion = (ROOT/'paper/sections/conclusion.tex').read_text(encoding='utf8')
        self.assertIn(rf"{values['Positions alone'][1]}\% under equal priors. Adding hypothetical age "
                      rf"measurements with 100~ms standard deviation raised this probability to "
                      rf"{values['With independent timing errors'][1]}\% for independent errors but only "
                      rf"{values['With a common timing offset'][1]}\% for a shared offset", conclusion)
        conditions = {'With independent timing errors': '0.0',
                      'With half the variance shared': '0.5',
                      'With a common timing offset': '1.0'}
        self.assertEqual(set(values), {'Positions alone', *conditions})
        with (ROOT/'docs/metrics/projection_time_information.csv').open(encoding='utf8') as f:
            data = [v for v in csv.DictReader(f) if (v['coordinates'], v['schedule'], v['lag_ms'],
                    v['sd_ms'], v['contrast']) == ('xyz', 'received', '100', '100', 'velocity')]
        self.assertEqual(len(data), 6)
        for i, size in enumerate((4, 12)):
            for label, fraction in conditions.items():
                r, = [v for v in data if v['receipts'] == str(size) and v['shared_variance'] == fraction]
                self.assertEqual(int(r['sequences'])*size, 9*96*12)
                self.assertEqual(int(r['empty']), 3 if size == 4 else 0)
                self.assertIn(f"{int(r['observations']):,} of {int(r['sequences'])*size:,} positions", body)
                self.assertEqual(values['Positions alone'][i], f"{float(r['position_pct_mean']):.2f}")
                combined = float(r['combined_pct_mean'])
                self.assertEqual(values[label][i], f'{combined:.2f}')
                if size == 12:
                    diff = combined - float(r['timing_pct_mean'])
                    self.assertGreaterEqual(diff, 0)
                    self.assertLess(diff, 0.011)
                    self.assertIn('within 0.011 percentage points', body)
                    if fraction != '0.5':
                        self.assertIn(f'{combined:.2f}' + r'\%', outline)

    def test_individual_and_shared_alignment_bounds(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        bounds = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        self.assertIn(r'$S_0<5-B$ and $S_d\geq5+B$', bounds)
        fwd = record('projection_alignment', axis='along', shift_m=25, budget=1.)
        right = record('projection_alignment', axis='right', shift_m=25, budget=1.)
        ctrl = record('projection_alignment', axis='control', shift_m=0, budget=1.)
        common = record('projection_retiming', axis='along', shift_m=25)
        for r in (fwd, right, ctrl):
            old = record('report_projection', axis=r['axis'], shift_m=r['shift_m'])
            self.assertEqual(r['nominal'], old['warnings' if r is ctrl else 'gained_alerts'])
            self.assertLessEqual(int(r['joint']), min(int(r['translation_only']), int(r['timing_only'])))
            self.assertEqual(int(r['timing_only']) - int(r['joint']), int(r['lost']))
        self.assertIn(f"Of {fwd['nominal']} new forward warnings, {common['all_offsets']} persisted", body)
        self.assertIn(f"per report, {fwd['timing_only']} forward warnings persisted", body)
        self.assertIn(f"{fwd['joint']} forward and {int(right['joint']):,} of "
                      f"{int(right['nominal']):,} rightward warnings", body)
        self.assertIn(f"{ctrl['joint']} of the {ctrl['nominal']} unshifted warnings", body)

        def offsets(kind):
            return record('projection_direction', axis='along', shift_m=25, count=kind)

        kept, added, total = map(offsets, ('retained', 'introduced', 'total'))
        self.assertEqual(kept['original'], fwd['nominal'])
        self.assertEqual(kept['invariant'], fwd['translation_only'])
        self.assertLess(int(kept['invariant']), int(kept['min']))
        self.assertLess(int(kept['min']) + int(added['min']), int(total['min']))
        for direction in ('left', 'right', 'up', 'down'):
            self.assertEqual(int(kept[direction]) + int(added[direction]), int(total[direction]))
        notes = (ROOT/'paper/README.md').read_text(encoding='utf8')
        self.assertIn(f"{kept['invariant']} of the {kept['original']} forward responses", notes)
        self.assertIn(f"at least {kept['min']} of the original responses", notes)
        self.assertIn(f"minimum count was {total['min']}", notes)

    def test_reference_instants_and_window_counts(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        self.assertIn('4, 8 and 12~s', methods)
        with (ROOT/'docs/metrics/projection_geometry.csv').open(encoding='utf8') as f:
            data = [r for r in csv.DictReader(f) if (r['profile'], r['factor'], r['shift_m'])
                    == ('guarded', 'ideal_scaled', '25')]

        def count(group, field):
            return sum(int(r[field]) for r in group)

        for axis in ('along', 'right'):
            group = [r for r in data if r['axis'] == axis]
            self.assertCountEqual([r['level'] for r in group],
                                  ['[0,2.5)', '[2.5,5)', '[5,10)', '[10,20)', '[20,inf)'])
            primary = record('report_projection', axis=axis, shift_m=25)
            n = count(group, 'reference_windows')
            self.assertEqual(n, 3*int(primary['recordings']))
            self.assertEqual(count(group, 'scheduled'), 96*n)
            self.assertEqual(count(group, 'gained'), int(primary['gained_alerts']))
            self.assertEqual(count(group, 'quiet_pairs'), int(primary['matched']) - int(primary['matched_control']))
            for field in ('min', 'max'):
                for quantity, fmt in (('range_m', ',.0f'), ('ideal_scaled', '.2f'), ('acute_deg', '.2f')):
                    if axis == 'right' and quantity == 'acute_deg':
                        continue
                    value, = {r[f'arm_{field}_{quantity}'] for r in group}
                    self.assertIn(format(float(value), fmt), body)
            low = [r for r in group if r['level'] in ('[0,2.5)', '[2.5,5)')]
            high = [r for r in group if r not in low and int(r['reference_windows'])]
            if axis == 'along':
                self.assertEqual([r['paired_passages'] for r in high], ['1'])
                self.assertIn(f"{count(high, 'reference_windows')} of {n} instants", body)
                for bins in (low, high):
                    self.assertIn(f"{count(bins, 'gained'):,} of {count(bins, 'quiet_pairs'):,}", body)
            else:
                self.assertEqual(count(low, 'reference_windows'), 0)

    def test_camera_sites_and_same_reports(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        body = body.split(r'\subsection{Camera placement and image error}')[1]
        outline = (ROOT/'paper/outline.tex').read_text(encoding='utf8')
        metrics = ROOT/'docs/metrics'

        def find(table, condition='nominal', axis='along', shift=25, **where):
            fields = dict(condition=condition, axis=axis, shift_m=str(shift), **where)
            with (metrics/f'view_{table}.csv').open(encoding='utf8') as f:
                row, = [r for r in csv.DictReader(f) if all(r[k] == v for k, v in fields.items())]
            return row

        pair = find('geometry_contrast')
        flights, n, common = (int(pair[k]) for k in ('flights', 'scheduled', 'common'))
        self.assertEqual((flights, n, int(pair['improved'])), (10, 10*96*3, 10))
        conclusion = (ROOT/'paper/sections/conclusion.tex').read_text(encoding='utf8')
        self.assertIn('On ten other paths, an oblique view improved detection of forward displacement '
                      'in analytical projections.', conclusion)
        self.assertIn('unseen approaches', conclusion)
        self.assertIn('independent positions at the report epochs', conclusion)
        self.assertEqual(int(pair['common_flights']), flights)
        near, oblique = (find('geometry', view=v) for v in ('near', 'oblique'))
        self.assertEqual({int(x['neither']) for x in (near, oblique)}, {37})
        self.assertIn(f"from {int(near['new']):,} near the axis to {int(oblique['new']):,}", body)
        self.assertIn(f"{float(pair['difference_pp']):.1f} percentage points over {n:,} windows", body)
        self.assertIn(f"{float(pair['omit_flight_low_pp']):.1f}--{float(pair['omit_flight_high_pp']):.1f}", body)
        self.assertIn(f"Packet loss precluded {near['neither']}", body)
        self.assertIn(f"Unshifted counts were {near['control_warning']} and {oblique['control_warning']}", body)
        self.assertIn(f"new forward warnings rose from {int(pair['common_near']):,} to "
                      f"{int(pair['common_oblique']):,}", body)
        self.assertIn(f"On {common:,} windows with identical reports and quiet controls", body)
        self.assertIn(f"{int(pair['common_near']):,} new warnings near the course axis and "
                      f"{int(pair['common_oblique']):,} at an oblique site in {common:,} windows "
                      "with quiet controls at both sites", outline)
        for axis, field in [('along', 'median_abs_change_m'), ('right', 'median_abs_m')]:
            r = find('geometry_contrast', axis=axis)
            self.assertEqual(int(r['common']), common)
            self.assertIn(f"from {int(r['common_near']):,} to {int(r['common_oblique']):,}", body)
            a, b = (find('bearing', axis=axis, view=v) for v in ('near', 'oblique'))
            self.assertEqual({int(a['paired']), int(b['paired'])}, {n-int(near['neither'])})
            self.assertIn(f"from {float(a[field]):.2f} to {float(b[field]):.2f}~m", body)
        delay = find('geometry', 'late100', view='oblique')
        raw = find('geometry', 'receipt', 'control', 0, view='oblique')
        self.assertIn(f"{int(delay['new']):,} of {n:,}", body)
        self.assertIn(f"{int(raw['warning']):,} unshifted warnings", body)
        left, right, older = (find('onset', c, view=v, shape='step')
                              for c, v in [('nominal', 'near'), ('nominal', 'oblique'), ('late100', 'oblique')])
        self.assertIn(f"{left['incremental_4s']} of {n//3} histories", body)
        self.assertIn(f"{right['incremental_4s']} obliquely", body)
        self.assertIn(f"reduced the latter count to {older['incremental_4s']}", body)

    def test_site_difference_with_bounded_image_error(self):
        from math import radians, tan
        from .view_localization_summary import TABLE, read, summarize

        paper = ROOT/'paper'
        methods = (paper/'sections/statistics.tex').read_text(encoding='utf8')
        body = (paper/'sections/results.tex').read_text(encoding='utf8')
        discussion = (paper/'sections/discussion.tex').read_text(encoding='utf8')
        outline = (paper/'outline.tex').read_text(encoding='utf8')
        px = 640/tan(radians(16.5/2))/1000
        self.assertIn('With reports fixed, we translated both mean residuals together in each window', methods)
        self.assertIn(f'$B=1$ ({px:.2f} pixels in a 1,280-pixel image)', methods)
        self.assertIn('subtracting all possible near-axis gains from the guaranteed oblique gains', methods)
        self.assertIn('assume correct association', discussion)
        self.assertIn('With $B=1$ and all images available', body)
        self.assertIn('All image positions in this figure are exact', body)
        panel = summarize(read(TABLE))
        early, late = (panel[c, 100] for c in ('nominal', 'late100'))
        self.assertIn(f"at least {early['oblique']['new_always']:,} new warnings in the oblique view "
                      f"and at most {early['near']['new_possible']} near the axis", body)
        self.assertIn(f"at least {float(early['low']):.2f} percentage points", body)
        self.assertIn(f"these limits fell to {late['oblique']['new_always']:,} and {late['near']['new_possible']}, "
                      f"giving at least {float(late['low']):.2f} points", body)
        self.assertIn(f"bounds on oblique control warnings were then {late['oblique']['control_always']} "
                      f"and {late['oblique']['control_possible']}", body)
        self.assertIn(f"A {px:.2f}-pixel error bound left a gain of at least {float(early['low']):.2f} "
                      f"percentage points over {early['near']['scheduled']:,} scheduled windows", outline)

    def test_shared_gaps_and_site_limits(self):
        from .view_gaps import TABLE, read, summarize

        panel = summarize(read(TABLE))
        early, late = (panel[c, 1, 1] for c in ('nominal', 'late100'))
        low, delayed = (sum(x['lo_counts']) for x in (early, late))
        for case in (early, late):
            self.assertEqual(sum(case['lo_counts']), case['oblique']['new_lo'] - case['near']['new_hi'])
        paper = ROOT/'paper'
        methods = (paper/'sections/statistics.tex').read_text(encoding='utf8')
        body = (paper/'sections/results.tex').read_text(encoding='utf8')
        discussion = (paper/'sections/discussion.tex').read_text(encoding='utf8')
        outline = (paper/'outline.tex').read_text(encoding='utf8')
        self.assertIn('up to one missing observation per four requests at each site', methods)
        self.assertIn('summed counts over all 96 histories before taking extrema', methods)
        self.assertIn(f"Allowing one gap per block left at least {early['near']['usable_lo']:,} usable windows.", body)
        self.assertIn(f"At $B=1$ the lower limit on the gain fell to {low} of {early['near']['scheduled']:,} windows "
                      f"at nominal age and {delayed} with the extra 100~ms "
                      f"({late['oblique']['control_lo']}--{late['oblique']['control_hi']} oblique control warnings)", body)
        self.assertEqual((early['positive'], late['positive']), (10, 7))
        self.assertIn('positive on all ten paths at nominal age and on seven with extra age', body)
        self.assertIn('Since histories share images, the limits need not be attainable together', discussion)
        self.assertIn(f'Allowing one gap per four requests lowered the bound to {low} windows.', outline)

    def test_joint_site_changes(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        folder = ROOT/'docs/metrics'
        with (folder/'view_direction.csv').open() as f:
            row, = [r for r in csv.DictReader(f) if (r['scope'], r['condition']) == ('within_age', 'nominal')]
        with (folder/'view_direction_cells.csv').open() as f:
            cells = {(x['near'], x['oblique']): int(x['windows']) for x in csv.DictReader(f)
                     if (x['scope'], x['condition']) == ('within_age', 'nominal')}
        self.assertEqual(len(cells), 16)
        self.assertEqual(sum(cells.values()), int(row['eligible']))
        kept = cells['right', 'both']
        lost = cells['right', 'forward']
        self.assertEqual((cells['neither', 'forward'], cells['neither', 'both']), (1, 0))
        gains = kept+lost+1
        self.assertEqual((gains, 0), (int(row['forward_gain']), int(row['forward_loss'])))
        self.assertEqual(gains, int(row['oblique_forward'])-int(row['near_forward']))
        self.assertIn(f'Of the {gains:,} windows that gained a forward warning, {kept:,} retained '
                      f'the rightward warning, {lost} lost it and one had none at either site', body)
        self.assertIn(f"Across all {int(row['matched']):,} usable windows", body)
        with (folder/'view_bearing.csv').open() as f:
            r, = [x for x in csv.DictReader(f)
                  if (x['view'], x['axis'], x['shift_m'], x['condition']) == ('oblique', 'along', '25', 'nominal')]
        self.assertEqual(r['paired'], row['matched'])
        self.assertEqual((r['orientation_flips'], r['wrong_orientation']), ('0', '0'))
        self.assertIn(r'median absolute change in~(\ref{eq:bearing}) for 25~m forward rose from ', body)
        self.assertIn(f"to {float(r['median_abs_change_m']):.2f}~m", body)

    def test_lateral_shifts_at_two_ages(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para, = [p for p in body.split('\n\n') if p.startswith('For the lateral comparison,')]
        folder = ROOT/'docs/metrics'
        with (folder/'view_lateral_age.csv').open() as f:
            data = {(x['site'], x['displacement']): x for x in csv.DictReader(f) if x['group'] == 'all'}
        a, b = data['oblique', 'opposed'], data['oblique', 'reinforced']
        self.assertEqual({r['eligible'] for r in data.values()}, {a['eligible']})
        self.assertIn(f"{int(a['eligible']):,} windows had four quiet controls", para)
        self.assertEqual((a['gained'], b['lost']), ('0', '0'))
        self.assertIn(f"removed {a['lost']} of {int(a['nominal']):,} warnings", para)
        self.assertIn(f"added {b['gained']} to the original {int(b['nominal']):,}", para)
        self.assertEqual((data['near', 'opposed']['lost'], data['near', 'reinforced']['gained']), ('1', '1'))
        self.assertEqual((data['near', 'opposed']['gained'], data['near', 'reinforced']['lost']), ('0', '0'))
        self.assertIn('one warning disappeared and one appeared', para)
        with (folder/'view_lateral_age_difference.csv').open() as f:
            rows_by_group = {x['group']: x for x in csv.DictReader(f) if x['site'] == 'oblique'}
        self.assertEqual([rows_by_group[g]['lower'] for g in ('all', 'approach', 'recession')], ['4', '2', '2'])
        self.assertTrue(all(x['higher'] == '0' for x in rows_by_group.values()))
        self.assertIn('four faster paths, two approaching and two receding', para)

    def test_oblique_score_margins(self):
        folder = ROOT/'docs/metrics'
        with (folder/'view_age_margin.csv').open() as f:
            data = [x for x in csv.DictReader(f) if x['site'] == 'oblique' and x['speed_mps'] != 'all']
        with (folder/'view_lateral_age.csv').open() as f:
            pooled = {x['displacement']: x for x in csv.DictReader(f)
                      if x['group'] == 'all' and x['site'] == 'oblique'}
        self.assertEqual(len(data), 4)
        expected = {}
        methods = (ROOT/'paper/sections/statistics.tex').read_text(encoding='utf8')
        for r in data:
            lo, hi = map(int, r['speed_mps'].split('-'))
            self.assertIn(f'{lo}--{hi}~m/s', methods)
            self.assertIn(f'{43*lo:,}--{43*hi:,}~m', methods)
            name = f"{lo}--{hi}, {r['displacement']}"
            expected[name] = (f"{int(r['eligible']):,}", f"{float(r['start_median']):.2f}",
                              f"{float(r['step_median']):.3f}", r['possible'], r['changed'])
            self.assertEqual(int(r['changed']), int(r['gained']) + int(r['lost']))
            self.assertEqual(int(r['possible']), int(r['changed']) + int(r['possible_unchanged']))
            self.assertEqual((r['paths'], r['paths_unchanged_both']), ('6', '6') if lo == 32 else ('4', '0'))
        self.assertEqual(table('margins'), expected)
        for sign in ('opposed', 'reinforced'):
            group = [r for r in data if r['displacement'] == sign]
            self.assertEqual({r['speed_mps'] for r in group}, {'32-44', '72-77'})
            for key in ('eligible', 'gained', 'lost', 'scheduled', 'paths'):
                self.assertEqual(sum(int(r[key]) for r in group), int(pooled[sign][key]))

    def test_epoch_and_request_have_different_errors(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        discussion = (ROOT/'paper/sections/discussion.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_clock_audit.csv').open() as f:
            data = {x['scope']: x for x in csv.DictReader(f)}
        fit = data['target_exclusion']
        self.assertEqual(fit['measured'], fit['scheduled'])
        self.assertIn(f"All {fit['measured']} age estimates were available", body)
        self.assertIn('signed mean error was $' + f"{float(fit['mean_ms']):.2f}$~ms", body)
        self.assertIn(f"mean absolute error was {float(fit['mae_ms']):.2f}~ms", body)
        self.assertIn(f"95th percentile of absolute error was {float(fit['abs_p95_ms']):.0f}~ms", body)
        a, b, c = [data['exposure_minus_'+s] for s in ('requested', 'epoch', 'older_epoch')]
        self.assertEqual({x['measured'] for x in (a, b, c)}, {a['measured']})
        for n in (a['measured'], a['within_25ms'], b['within_25ms']):
            self.assertIn(f'{int(n):,}', body)
        self.assertIn(f"were {float(a['mae_ms']):.2f} and {float(b['mae_ms']):.2f}~ms", body)
        self.assertIn(f"rose to {float(c['mae_ms']):.2f}~ms on the same exposures", body)
        rate = 100*int(b['within_25ms'])/int(b['measured'])
        self.assertIn(f'{rate:.1f}'+r'\% of simulated matches fell within 25~ms of the position epoch', discussion)

    def test_pair_counts_before_and_after_screening(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_epoch_support.csv').open() as f:
            cells = [x for x in csv.DictReader(f) if x['group'] == 'cell' and x['clock'] == 'shared']
        windows = [sum(int(x['windows']) for x in cells if int(x['pairs']) == k) for k in range(5)]
        scored = sum(k*n for k, n in enumerate(windows) if k >= 2)
        control = record('report_projection', axis='control', shift_m=0)
        with (ROOT/'docs/metrics/projection_clock_audit.csv').open() as f:
            requests, = [int(x['measured']) for x in csv.DictReader(f) if x['scope'] == 'exposure_minus_requested']
        self.assertEqual(sum(windows), int(control['windows']))
        self.assertEqual(sum(windows[2:]), int(control['usable']))
        self.assertEqual(requests, scored + windows[1])
        self.assertIn(f"Of {sum(windows):,} windows, {windows[0]:,} had no pair and {windows[1]:,} had one.", body)
        self.assertIn(f"The {sum(windows[2:]):,} usable windows contained {scored:,} pairs", body)

    def test_position_epoch_agreement_within_windows(self):
        body = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        with (ROOT/'docs/metrics/projection_epoch_support.csv').open() as f:
            data = {(x['clock'], x['group']): x for x in csv.DictReader(f) if x['group'] != 'cell'}
        good, every, partial, none = [data['shared', g] for g in ('usable', 'every', 'partial', 'none')]
        older = data['late100', 'none']
        self.assertIn(f"{int(good['usable']):,} usable windows contained {int(good['reports']):,} pairs", body)
        a, b, c, d = [int(x['windows']) for x in (every, partial, none, older)]
        self.assertEqual(a+b+c, int(good['usable']))
        self.assertIn(f"all pairs met it in {a:,} windows, some in {b:,} and none in {c:,}", body)
        self.assertIn(f"{none['control']} of {good['control']} control warnings", body)
        self.assertIn(f"{none['new_forward']} of {good['new_forward']} new forward warnings", body)
        self.assertIn(f"{d:,} windows had no pair within tolerance", body)

    def test_paired_sunset(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para, = [p for p in src.split('\n\n') if p.startswith('A 25~m forward shift introduced')]
        r = record('projection_sky', axis='along', shift_m=25, sky='sunset')
        self.assertIn(f"{r['previous']} warnings at noon and {r['event']} at sunset", para)
        self.assertIn(f"{r['unique_loss']} lacked a usable sunset comparison", para)
        self.assertIn(f"{int(r['both_timed']):,} windows", para)
        self.assertIn(f"{r['timed_reference']} warned at noon and {r['timed_current']} at sunset", para)

    def test_repeated_renderings(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para, = [p for p in src.split('\n\n') if p.startswith('Across all five scenes,')]
        stem = 'projection_sky_overlap'
        controls = record(stem, axis='control', shift_m=0)
        forward = record(stem, axis='along', shift_m=25)
        joint = record(stem, axis='right_without_forward', shift_m=25)
        matched, total, kept, every = map(int, (controls['eligible'], controls['scheduled'],
                                               joint['eligible'], joint['in_5']))
        self.assertEqual(kept, int(controls['in_0']))
        self.assertEqual(joint['eligible_passages'], '3')
        self.assertEqual(forward['in_0'], joint['in_5'])
        self.assertIn(f'{matched} of {total:,} windows matched', para)
        self.assertIn(f'In {matched-kept} windows the control warned', para)
        self.assertIn(f'leaving {kept} from three passages', para)
        self.assertIn(f'In {every} of these', para)
        self.assertIn(f'{100*every/total:.1f}'+r'\% of the schedule', para)
        self.assertIn(f"The {forward['occurrences']} forward warnings occurred in the other "
                      f"{kept-every} windows", para)

    def test_correlation_transfer_text(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        para, = [p for p in src.split('\n\n') if p.startswith('At the fixed norm threshold')]
        fixed = [record('projection_correlation', axis='control', rho=r) for r in (0.0, 0.9)]
        self.assertEqual(fixed[0]['usable'], fixed[1]['usable'])
        low, high = (int(r['warnings']) for r in fixed)
        self.assertIn(f"from {low:,} to {high:,} of {int(fixed[0]['usable']):,}", para)
        key = dict(train_rho=0.0, eval_rho=0.59049)
        control = record('projection_correlation_transfer', axis='control', **key)
        self.assertIn(f"from {int(control['previous']):,} to {int(control['event']):,}", para)
        ahead = record('projection_correlation_transfer', axis='along', shift_m=25, **key)
        self.assertIn(f"{int(ahead['both_quiet']):,} controls", para)
        a = int(ahead['previous']) - int(ahead['loss_eligibility'])
        b = int(ahead['event']) - int(ahead['gain_eligibility'])
        self.assertEqual(b-a, int(ahead['gain_both'])-int(ahead['loss_both']))
        self.assertIn(f"from {a:,} to {b:,}", para)

    def test_timing_intervals(self):
        src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
        block = src.split(r'\subsection{Warnings per encounter}')[1].split(r'\subsection')[0]
        onset = src.split(r'\subsection{Time to first warning}')[1].split(r'\subsection')[0]
        common = dict(start_ms=-125, end_ms=25)
        def pair(rel, name):
            return ' and '.join(f"{int(r[name]):,}" for r in rel)
        fixed = [record('projection_interval', unit='encounter', axis=x, shift_m=25, **common)
                 for x in ('along', 'right')]
        step = [record('projection_onset_interval', shape='step', axis=x, shift_m=25, deadline_s=4, **common)
                for x in ('along', 'right')]
        control = record('projection_onset_interval', shape='control', deadline_s=4, **common)
        self.assertIn(pair(fixed, 'persistent')+' persisted', block)
        self.assertIn(pair(step, 'event_all')+' rightward', onset.replace(' forward and', ' and'))
        self.assertIn(pair(step, 'moved')+' of these histories', onset)
        self.assertIn(f"{control['event_all']} of {control['event_zero']} warnings", onset)
        for r in step:
            self.assertIn(f"{int(r['event_zero']):,}", onset)
            self.assertIn(f"{int(r['event_all']):,}", onset)
        for r in fixed:
            self.assertIn(f"{int(r['nominal']):,}", block)
        self.assertIn('$[-125,+25]$~ms', onset)
        self.assertIn('$[-125,+25]$~ms', block)

    def test_calibrated_persistence(self):
        for axis, counts in [('along', (24, 239, 510)), ('up', (7654, 6458, 0))]:
            for rule, n in zip(('norm', 'weighted', 'horizontal'), counts, strict=True):
                row = record('projection_weight_margin', axis=axis, shift_m=25, rule=rule, mode='joint')
                self.assertEqual((int(row['common_quiet']), int(row['common_response'])), (9058, n))
