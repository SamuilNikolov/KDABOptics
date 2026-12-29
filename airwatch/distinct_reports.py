"""Causal confirmation on separate packet opportunities without holding a missing vote."""
import numpy as np

from .rolling_evidence import PRE,HORIZON

# Each row defines the evidence stream, minimum votes and trailing opportunities.
RULES={'repeat_window':('agree2',2,2),'repeat_either':('either',2,2),
       'consecutive':('current_only',2,2),'two_of_three':('current_only',2,3),
       'two_of_four':('current_only',2,4),'three_of_four':('current_only',3,4)}


def confirm(votes,required,span):
    """Require a decisive current vote. A conflicting reading resets the run."""
    if (votes.ndim!=2 or not np.isin(votes,[-1,0,1,2,3]).all()
        or not 2<=required<=span<=4):
        raise ValueError('invalid votes or horizon')
    out=np.where(votes==3,3,2).astype(np.int8)
    support=np.zeros_like(out)
    for t in range(votes.shape[1]):
        latest=votes[:,t]
        agree=latest<=1
        count=agree.astype(np.int8)
        for j in range(t-1,max(-1,t-span),-1):
            x=votes[:,j]
            agree&=(x==latest)|(x>1)
            count+=agree&(x==latest)
        yes=count>=required
        out[yes,t]=latest[yes]
        support[:,t]=count
    return out,support


def summary(outputs,target,packet_vote,base,elapsed):
    """Assess post-change outputs without resetting the online rule at the change."""
    if not (outputs.shape==packet_vote.shape==base.shape and outputs.shape[1]==PRE+HORIZON
            and elapsed.shape==(len(outputs),HORIZON) and target in (-1,0,1)):
        raise ValueError('mismatched comparisons')
    post=outputs[:,PRE:]
    reference=base[:,PRE:]
    right=post==target
    wrong=(post<=1)&~right
    idx=np.arange(HORIZON)
    def n(x):
        return int(x.sum())
    def reached(x):
        return x.any(1)
    hit=reached(right)
    bad=reached(wrong)
    other=reached(reference==target)
    error=reached((reference<=1)&(reference!=target))
    delay=elapsed[hit,right[hit].argmax(1)]
    first=right.argmax(1)
    # Count distinct packet-level votes agreeing with a first confirmation.
    # This diagnostic is limited to the changed portion of the sequence.
    supporting=((packet_vote[:,PRE:]==target)&(idx<=first[:,None])).sum(1)
    out=dict(trials=len(outputs),correct=n(hit),censored=n(~hit),any_wrong=n(bad),
          wrong_first=n(wrong[:,0]),no_decision=n(~hit&~bad),both=n(hit&bad),
          correct_without_error=n(hit&~bad),without_two_current=n(hit&(supporting<2)),
          new_correct=n(hit&~other),lost_correct=n(other&~hit),new_wrong=n(bad&~error),
          lost_wrong=n(error&~bad),conditional_median_s=round(float(np.median(delay)),5) if len(delay) else None)
    for k in range(HORIZON):
        out['by_'+str(k+1)]=n(hit&(first<=k))
    return out
