"""Score delayed report versus camera comparisons using original exposure and receiver clocks."""
from .arrival import ArrivalQueue,compare


def trial(events,hold_ms,hz,start,end,report_id,actor,labels):
    """Known labels are used only after the optical comparison emits its decisions.

    A response is credited only in the measurement interval and when the
    decision reaches the consumer before the end of that interval.
    """
    q = ArrivalQueue(hold_ms/1000.)
    first = measurement = None
    usable = early = historical = wrong = unknown = gaps = after = 0
    for frame in compare(events,q,hz):
        t = frame['t']
        delivered = frame['delivery']['decision_s']
        if frame['delivery']['simulated_flush']:
            raise ValueError('supply timer ticks through the last deadline')
        if t>=end:
            continue
        for check in frame['integrity']:
            if check['report_id']!=report_id:
                continue
            ref = labels[t].get(check['track'])
            if ref!=actor:
                wrong += int(bool(ref))
                unknown += int(not ref)
                continue
            d = check.get('displacement',{})
            alarm = d.get('time_guarded',False)
            if check.get('packet_t',t)<start:
                early += int(alarm)
                continue
            gaps += int(check['status']=='report_gap')
            usable += int('time_score' in d)
            if not alarm:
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
                pre_alarm=early,history_only=historical,wrong_link=wrong,unknown_link=unknown,
                gaps=gaps,late_alarms=after,**{k:q.counts[k] for k in
                ('reports_released','frames_released','frame_late','report_late',
                 'frame_reordered','report_reordered')})
