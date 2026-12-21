"""Gate faint changes before computing patches, without changing the tracker input."""
from corroborate import Corroborated,pairs

def retained(o):
    return bool(o['support']) or o['peak']>3

class BeforePatches:
    """Retain all detections in tracker history, even when they do not reach inference."""
    def __init__(self,original,tracker,lenses,compact=False):
        self.original=original
        self.tracker=tracker
        self.lenses=lenses
        self.index=0
        self.compact=compact
    @property
    def history(self):return self.original.history
    @property
    def filtered(self):return self.original.filtered
    @property
    def overload(self):return self.original.overload
    def __call__(self,image):
        hits=self.original(image)
        self.tracker.step(self.index,hits)
        self.index+=1
        for q,partners in zip(hits,pairs(hits,self.lenses,self.compact),strict=True):
            q['support']=sorted(partners)
        return [q for q in hits if retained(q)]

class GuardedMotion(Corroborated):
    """Keep weak responses only if they have calibrated cross-lens support."""
    def __init__(self,model,lenses,compact=False):
        super().__init__(model,lenses)
        self.propose.detector=BeforePatches(self.propose.detector,self.tracker,lenses,compact)
    def step(self,image):
        hits,patches=self.propose(image)
        scores=self.model(patches)
        self.i+=1
        return [dict(q,score=score,route='network' if score>=self.threshold else 'paired_motion')
                for q,score in zip(hits,scores,strict=True) if score>=self.threshold or q['support']]
