"""Compare past-image time spans at fixed delivery rate. Every observation is image-only."""
from proposals import ImageTracker,Patches

class CadenceTracker(ImageTracker):
    """Interleave patch proposals. Each lane sees every nth frame. All feed one image tracker."""
    def __init__(self,model,stride=3):
        if type(stride)!=int or stride not in (1,2,3):raise ValueError('unsupported temporal spacing')
        super().__init__(model,adaptive=True)
        self.lanes=[self.propose]+[Patches(adaptive=True) for _ in range(stride-1)]
        self.warmup=7*stride

    def step(self,bgr):
        self.propose=self.lanes[self.i%len(self.lanes)]
        return super().step(bgr)
