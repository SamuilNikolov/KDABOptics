"""One optical integrity stream with independent source health and bounded blackout recovery."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .arrival import lines
from .first_bounds import First
from .gate_stream import CHOICES,Stream
from .gap_evidence import Packet
from .integrity import MAX_AGE
from .motion_stream import POLICY,Readout
from .occluded_change import AFTER,BEFORE,Occlusion
from .pose_stream import Monitor as PoseMonitor,PoseAssociations
from .rate_stream import velocity
from .refit_stream import History
from .rolling_contrast import Companion
from .sight_envelope import Monitor,RULES
from .source_health import Updates,Watch
from .track_stream import contributors
from .unified_stream import Unified,record


class Packets(Updates):
    def __init__(self,target):
        super().__init__(target)
        self.new = deque()

    def add(self,row):
        super().add(row)
        if row['id']==self.target:
            if len(self.new)>=512:
                raise ValueError('expected the configured 5 Hz target rate')
            self.new.append((row['t'],self.points[self.target][-1],velocity(row)))


class Session(Unified):
    """Attach an optional diagnostic without modifying the continuous-track policies."""
    def __init__(self,target,epoch,contrast=False,refit=False,bounds=False,gate=None,envelope=None,
                 motion_fit=False,pose=False):
        super().__init__(target,epoch)
        self.pose = PoseMonitor() if pose else None
        if pose:
            self.capture.links = PoseAssociations(5)
        if motion_fit and gate!=POLICY:
            raise ValueError('motion fit requires '+POLICY)
        self.gaps = Occlusion()
        self.companion = Companion() if contrast or refit or bounds or gate else None
        self.gate = Stream(gate) if gate is not None else None
        self.motion = Readout() if motion_fit else None
        self.envelope = Monitor(envelope) if envelope is not None else None
        self.refit = History() if refit or bounds else None
        self.bounds = First() if bounds else None

    def position(self,packet,association,frame,index):
        row = super().position(packet,association,frame,index)
        stamp,point,_ = packet
        if self.envelope is not None:
            row['envelope'] = self.envelope.push(stamp,frame['t'],point,frame['observations'])
        obs = association[0] if row['link_sequence'] is not None else None
        if self.pose is not None:
            row['pose'] = self.pose.push(row,obs)
        if self.companion is not None:
            measurement = Packet(stamp,frame['t'],point,index,obs,row['link_sequence'])
            row['contrast'] = self.companion.push(measurement,self.changes,
                                                   row['regions']['peak'],row['changes'])
            if self.gate is not None:
                row['gate'] = self.gate.push(measurement,row['regions']['peak'],row['contrast'])
                if self.motion is not None:
                    estimate = self.motion.push(measurement,self.gate,row['gate'])
                    if estimate is not None:
                        row['motion_fit'] = estimate
            if self.refit is not None:
                active = 'robust45' in row['contrast'].get('methods',{})
                fit = self.refit.push(measurement,active)
                if fit is not None:
                    row['refit'] = fit
                if self.bounds is not None:
                    limits = self.bounds.push(self.refit,fit)
                    if limits is not None:
                        row['first_bounds'] = limits
        if frame['t']-stamp>MAX_AGE or row['support']=='competing':
            self.gaps = Occlusion()
            return row
        # Continuous position windows reset on every missing observation.
        # Only the trajectory retains the underlying association's identity.
        epoch = self.trajectory.epoch if obs is not None else None
        gap = self.gaps.push(Packet(stamp,frame['t'],point,index,obs,epoch))
        if gap is not None:
            row['gap_check'] = dict(gap,association_epoch=epoch,
                                    links=contributors(self.support,BEFORE+AFTER+gap['missing']))
        return row


class Receiver(Watch):
    """Bound each camera session separately. Do not carry optical links over a timeout."""
    def __init__(self,target,hold_s=.25,*,contrast=False,refit=False,bounds=False,gate=None,envelope=None,
                 motion_fit=False,pose=False):
        super().__init__(target,hold_s)
        self.pose = pose
        self.motion_fit = motion_fit
        if motion_fit:
            if gate is not None and gate!=POLICY:
                raise ValueError('motion fit requires '+POLICY)
            gate = POLICY
        if gate is not None and gate not in CHOICES:
            raise ValueError('invalid release gate')
        self.gate = gate
        if envelope is not None and envelope not in RULES:
            raise ValueError('invalid sight envelope')
        self.envelope = envelope
        self.contrast = contrast
        self.refit = refit
        self.bounds = bounds
        self.feed = Packets(target)
        self.index = self.session = 0
        self.tracker = self.previous_frame = None

    def close_session(self,reason):
        if self.tracker is None:
            return
        out = dict(record(self.feed.target),decision_s=self.last,epoch=self.tracker.epoch,
                   kind='session_end',reason=reason,session=self.session,unfinished=[])
        self.tracker.finish(reason,out)
        self.tracker = self.previous_frame = None
        yield out

    def remove_unmatched(self,before=None):
        """Release missing exposures only after all timely matching frames are impossible."""
        q = self.feed.new
        while q and (before is None or q[0][0]+MAX_AGE+1.e-8<before):
            t,_,_ = q.popleft()
            self.counts['target_without_exposure'] += 1
            out = dict(record(self.feed.target),decision_s=self.last,kind='unobserved',
                       session=None,unfinished=[])
            for field in ('reports','velocity','height'):
                out[field].append(dict(id=self.feed.target,t=t,decision_s=self.last,epoch=None,
                                       status='no_exposure',support='none',link_sequence=None,simulated_flush=False))
            yield out

    def consume(self,frame):
        if self.tracker is not None:
            if frame.get('epoch')!=self.tracker.epoch:
                yield from self.close_session('epoch_change')
            elif frame['t']-self.previous_frame>=self.gaps['frame']-1.e-9:
                yield from self.close_session('camera_timeout')
        if self.tracker is None:
            yield from self.remove_unmatched(frame['t'])
            self.session += 1
            self.tracker = Session(self.feed.target,frame.get('epoch'),self.contrast,self.refit,
                                   self.bounds,self.gate,self.envelope,self.motion_fit,self.pose)
        self.previous_frame = frame['t']
        row = dict(record(self.feed.target,frame),kind='exposure',session=self.session,unfinished=[])
        self.tracker.frame(frame,self.feed,self.index,row)
        self.index += 1
        yield row

    def run(self,events):
        if self.closed:
            raise ValueError('cannot resume a closed receiver')
        for event in events:
            for f in self.advance(event):
                yield from self.consume(f)
            if self.tracker is not None and self.last>=self.deadline(self.previous_frame)+self.gaps['frame']-1.e-9:
                yield from self.close_session('camera_timeout')
            if self.tracker is None:
                yield from self.remove_unmatched(self.last-self.hold)
            if event['kind']=='tick':
                row = self.snapshot()
                if row:
                    yield dict(row,kind='source_health',session=self.session if self.tracker else None)
        yield from self.close_session('end_of_recording')
        yield from self.remove_unmatched()
        self.closed = True
        yield dict(kind='closed',id=self.feed.target,decision_s=self.last if self.started is not None else None,
                   counts=dict(self.counts),sessions=self.session,pending=len(self.pending),
                   pending_target=sum(key[1]==0 and key[2]==self.feed.target for key in self.pending))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--hold-ms',type=int,default=250)
    p.add_argument('--contrast',action='store_true',help='include development angle and block comparisons')
    p.add_argument('--refit',action='store_true',help='include contrast and experimental step estimates at Robust 4.5 indications')
    p.add_argument('--bounds',action='store_true',help='include refits and development ranges at the first indication per segment')
    p.add_argument('--gate',choices=CHOICES,metavar='POLICY',help='add one experimental release policy from RELEASE_GATE.md')
    p.add_argument('--motion-fit',action='store_true',help='include the '+POLICY+' gate and experimental step vector')
    p.add_argument('--pose',action='store_true',help='include signed body angle and frontal span histories')
    p.add_argument('--envelope',choices=tuple(RULES),help='conditional comparison with all current camera bearings')
    a = p.parse_args()
    receiver = Receiver(a.id,a.hold_ms/1000.,contrast=a.contrast,refit=a.refit,
                        bounds=a.bounds,gate=a.gate,envelope=a.envelope,motion_fit=a.motion_fit,pose=a.pose)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as f:
        for row in receiver.run(lines(f)):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
