"""Score delayed report versus camera comparisons using original exposure and receiver clocks."""
from collections import deque

from .arrival import ArrivalQueue,compare
from .displacement import Offset


class Support:
    """Audit the packet-bearing samples in the current and preceding persistence vote."""
    def __init__(self,hz):
        model = Offset(report_hz=hz)
        self.window,self.gap = model.window,model.max_gap
        self.clear()

    def clear(self):
        self.track = None
        self.points = deque()
        self.prior = False

    def check(self,row,correct):
        d = row.get('displacement',{})
        if d.get('status')!='measured':
            if row.get('support')=='competing' or d:
                self.clear()
            return False,False
        t = row['packet_t']
        if self.track!=row['track'] or self.points and t-self.points[-1][0]>self.gap:
            self.clear()
        self.track = row['track']
        self.points.append((t,correct))
        while t-self.points[0][0]>self.window+1.e-7:
            self.points.popleft()
        current = 'time_score' in d and all(ok for _,ok in self.points)
        joint = current and self.prior
        self.prior = current and d['time_score']>4.
        return current,joint


def trial(events,hold_ms,hz,start,end,report_id,actor,labels):
    """Known labels are used only after the optical comparison emits its decisions.

    A response is credited only in the measurement interval and when the
    decision reaches the consumer before the end of that interval.
    """
    q = ArrivalQueue(hold_ms/1000.)
    first = measurement = raw = None
    history = Support(hz)
    raw_in_time = unsupported = False
    epoch = None
    usable = early = historical = wrong = unknown = gaps = after = 0
    for frame in compare(events,q,hz):
        t = frame['t']
        delivered = frame['delivery']['decision_s']
        if frame['delivery']['simulated_flush']:
            raise ValueError('supply timer ticks through the last deadline')
        if t>=end:
            continue
        if frame.get('epoch')!=epoch:
            history.clear()
            epoch = frame.get('epoch')
        for check in frame['integrity']:
            if check['report_id']!=report_id:
                if check['track']==history.track and check['report_id'] is None:
                    history.clear()
                continue
            ref = labels[t].get(check['track'])
            if ref!=actor:
                wrong += int(bool(ref))
                unknown += int(not ref)
            current,joint = history.check(check,ref==actor)
            d = check.get('displacement',{})
            alarm = d.get('time_guarded',False)
            if check.get('packet_t',t)<start:
                early += int(alarm)
                continue
            gaps += int(check['status']=='report_gap')
            usable += int(current)
            if not alarm:
                continue
            if raw is None:
                raw = t-start
                raw_in_time = delivered<end
                unsupported = not joint
            # An unverified first response cannot be repaired by a later vote.
            if unsupported or not joint:
                continue
            if measurement is None:
                measurement = t-start
            if delivered>=end:
                after += 1
                continue
            historical += int(check['support']=='history_only')
            if first is None:
                first = delivered-start
    return dict(hold_ms=hold_ms,measurement_s=measurement,alert_s=first,usable=usable,
                raw_s=raw,raw_in_time=raw_in_time,unsupported=unsupported,
                pre_alarm=early,history_only=historical,wrong_link=wrong,unknown_link=unknown,
                gaps=gaps,late_alarms=after,**{k:q.counts[k] for k in
                ('reports_released','frames_released','frame_late','report_late',
                 'frame_reordered','report_reordered')})
