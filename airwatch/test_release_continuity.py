from unittest import TestCase

from .release_continuity import episodes,measure_episode,gap_rows,summarize,reconcile


def sample(i,t,state='correct'):
    label = {'correct':'DA62','wrong':'DA42'}.get(state)
    return i,t,state,label


class ContinuityTests(TestCase):
    def test_visibility_and_clock_gaps_split_episodes(self):
        samples = [sample(0,1.),sample(1,1.1),sample(3,1.13),sample(4,1.25)]
        self.assertEqual([len(e) for e in episodes(samples)],[2,1,1])
        with self.assertRaises(ValueError):
            measure_episode(samples,'DA62')
        for bad in [sample(0,2.),sample(1,1.),sample(1,float('nan'))]:
            with self.assertRaises(ValueError):
                list(episodes([samples[0],bad]))

    def test_bounded_recovery_excludes_leading_and_trailing_losses(self):
        states = ['miss','correct','abstain','miss','wrong','correct','abstain']
        samples = [sample(i,i*.03,s) for i,s in enumerate(states)]
        r = measure_episode(samples,'DA62')
        self.assertEqual((r['first_correct_ms'],r['tail_ms'],r['longest_recovery_ms']),(30,30,120))
        self.assertEqual((r['interruptions'],r['missed'],r['withheld'],r['wrong']),(1,2,2,1))
        observations = {(i,'DA62'):dict(track=7,candidate=leader,model_scores={'DA42':1-v,'DA62':v})
                        for i,leader,v in [(2,'DA62',.54),(4,'DA42',.43)]}
        gap, = gap_rows(samples,'DA62',observations)
        self.assertEqual((gap['leader_right'],gap['leader_wrong'],gap['tracks'],gap['frames']),(1,1,1,3))
        self.assertAlmostEqual(gap['diamond_margin_median'],-.03)
        observations[2,'DA62']['candidate'] = 'DA42'
        with self.assertRaises(ValueError):
            list(gap_rows(samples,'DA62',observations))

    def test_never_answered_is_not_zero_latency(self):
        def row(states):
            sequence = [sample(i,i*.05,s) for i,s in enumerate(states)]
            return dict(group='g',role='target',arm='baseline',**measure_episode(sequence,'DA62'))
        missing = row(['miss','abstain'])
        good = row(['abstain']+['correct']*5)
        self.assertIsNone(missing['tail_ms'])
        self.assertIsNone(missing['longest_recovery_ms'])
        result, = summarize([missing,good])
        self.assertEqual((result['never_correct'],result['never_sustained']),(1,1))
        self.assertEqual((result['first_correct_ms_median'],result['sustained_ms_median']),(50,250))
        self.assertIsNone(next(summarize([missing]))['sustained_ms_median'])

    def test_inconsistent_state_or_audit_fails_closed(self):
        with self.assertRaises(ValueError):
            measure_episode([(0,0,'miss','DA42')],'DA62')
        r = dict(clip='flight',role='target',arm='baseline',visible=3,missed=1,withheld=1,correct=1,wrong=0)
        s = dict(scope='flight',role='target',arm='baseline',projected=3,missed=1,abstained=1,correct=1,wrong=0)
        reconcile([r],[s])
        for bad in ([],[s,s],[dict(s,missed=0)]):
            with self.assertRaises(ValueError):
                reconcile([r],bad)
