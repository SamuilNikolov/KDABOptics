"""Transfer local exposure times to a reference clock from independent timing marks."""
import argparse
import csv
from fractions import Fraction as Q
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

COLUMNS = ['role','camera_s','reference_low_s','reference_high_s']


def read_marks(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        data = csv.reader(f,strict=True)
        if next(data,None) != COLUMNS:
            raise ValueError('expected '+','.join(COLUMNS))
        fit,check,seen = [],[],set()
        for role,local,lo,hi in data:
            x,a,b = map(Q,(local,lo,hi))
            if role not in ('fit','check') or a>b or x in seen:
                raise ValueError('invalid, reversed or duplicate timing mark')
            seen.add(x)
            (fit if role=='fit' else check).append((x,a,b))
    if not 2<=len(fit)<=64 or len(check)<2:
        raise ValueError('expected 2 to 64 fit marks and at least two independent checks')
    return sorted(fit),sorted(check)


def local_times(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        data = csv.reader(f,strict=True)
        if next(data,None)!=['frame','exposure_s']:
            raise ValueError('expected frame,exposure_s')
        times = []
        for i,(index,t) in enumerate(data):
            x = Q(t)
            if index!=str(i) or (times and times[-1]>=x):
                raise ValueError('invalid frame or exposure order')
            times.append(x)
    if len(times)<2:
        raise ValueError('need at least two frames')
    return times


def bounds(fit):
    """All feasible affine rates and relevant extreme maps, using rational arithmetic."""
    low,high,candidates = [],[],set()
    for (x,a,b),(y,c,d) in combinations(fit,2):
        if y<=x or b<a or d<c:
            raise ValueError('expected ordered marks with valid intervals')
        low.append((c-b)/(y-x))
        high.append((d-a)/(y-x))
        candidates.update(((c-a)/(y-x),(d-b)/(y-x)))
    slow,fast = max(low),min(high)
    if slow>fast or slow<=0:
        raise ValueError('no consistent, strictly increasing clock calibration')
    rate = (slow+fast)/2
    extreme = []
    # For each rate the two intercept limits are piecewise linear. Extremes
    # occur at the rate endpoints or crossings between two matching limits.
    for k in sorted({slow,fast,rate,*candidates}):
        if slow<=k<=fast:
            lower = max(a-k*x for x,a,b in fit)
            upper = min(b-k*x for x,a,b in fit)
            if lower>upper:
                raise ArithmeticError('empty intercept interval')
            extreme.extend(((k,lower),(k,upper)))
            if k==rate:
                offset = (lower+upper)/2
    return rate,offset,extreme


def align(times,fit,checks,jitter_ms,budget_ms):
    """Evaluate the requested absolute and full-recording relative time budgets."""
    if jitter_ms<0 or budget_ms<=0:
        raise ValueError('supply nonnegative per-frame jitter and a positive timing budget')
    start,end = times[0],times[-1]
    if start<fit[0][0] or end>fit[-1][0] or any(not start<=x<=end for x,_,_ in checks):
        raise ValueError('fit marks must bracket video and checks must lie inside video')
    rate,offset,extreme = bounds(fit)
    held = []
    for x,a,b in checks:
        y = rate*x+offset
        held.append(dict(camera_s=float(x),predicted_s=float(y),inside=a<=y<=b,
                         outside_ms=float(1000*max(a-y,y-b,0))))
    output = []
    rounding = Q(0)
    for t in times:
        exact = rate*t+offset
        stamp = float(exact)
        if not isfinite(stamp) or (output and stamp<=output[-1]):
            raise ValueError('timestamps no longer distinguish frames')
        output.append(stamp)
        rounding = max(rounding,abs(Q(stamp)-exact)*1000)
    absolute = max(abs((k-rate)*t+b-offset) for k,b in extreme for t in (start,end))*1000
    relative = max(abs(k-rate) for k,_ in extreme)*(end-start)*1000
    absolute += jitter_ms+rounding
    relative += 2*(jitter_ms+rounding)
    accepted = (all(x['inside'] for x in held) and max(absolute,relative)<=budget_ms)
    return output,dict(frames=len(times),fit_marks=len(fit),checks=held,
                       reference_at_start_s=output[0],camera_start_s=float(start),
                       rate_ppm=float((rate-1)*1000000),jitter_ms=float(jitter_ms),
                       budget_ms=float(budget_ms),rounding_ms=float(rounding),
                       absolute_bound_ms=float(absolute),change_bound_ms=float(relative),
                       within_budget=accepted)


def process(exposures,marks,jitter_ms,budget_ms,out=None):
    if out is not None and out.exists():
        raise FileExistsError(out)
    times,result = align(local_times(exposures),*read_marks(marks),Q(jitter_ms),Q(budget_ms))
    encoded = json.dumps(result,indent=2,allow_nan=False)+'\n'
    if out is not None and result['within_budget']:
        with TemporaryDirectory(dir=out.parent) as tmp:
            dest = Path(tmp)/'aligned'
            dest.mkdir()
            (dest/'timing.json').write_text(encoded,encoding='utf8')
            with (dest/'exposures.csv').open('x',encoding='utf8',newline='') as f:
                table = csv.writer(f,lineterminator='\n')
                table.writerow(['frame','exposure_s'])
                table.writerows(enumerate(times))
            dest.rename(out)
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exposures',required=True,type=Path)
    p.add_argument('--marks',required=True,type=Path)
    p.add_argument('--budget-ms',required=True,type=Q)
    p.add_argument('--jitter-ms',required=True,type=Q)
    p.add_argument('--output',type=Path,help='new directory, only written after passing all checks')
    args = p.parse_args()
    result = process(args.exposures,args.marks,args.jitter_ms,args.budget_ms,args.output)
    print(json.dumps(result,indent=2,allow_nan=False))
    if not result['within_budget']:
        raise SystemExit(2)
