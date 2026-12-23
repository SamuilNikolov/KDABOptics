"""Check complete denominators and measurement identities before accepting station data."""
import math

from .pass_interventions import CASES

FIXED = ('fixed_error','fixed_target','right_error','up_error')
REPORT = ('time','first_error','rolling_error','estimate_error','target','estimate')
FOLLOW = ('follow_time','follow_error')
JUMP = ('onset_delta','enu_error','altitude_jump_error','change_error')
FLAGS = ('rolling_aligned','aligned')


def numeric(x):
    return type(x) in (int,float) and math.isfinite(x)


def check(row,methods):
    size = len(CASES)
    if (set(row)!={'methods','fixed_time',*FIXED} or set(row['methods'])!=set(methods)
            or not 5.<=row['fixed_time']<5.15 or any(len(row[k])!=size for k in FIXED)):
        raise ValueError('incomplete station data')
    for i,(name,x) in enumerate(CASES):
        if (not all(numeric(row[k][i]) for k in FIXED)
                or abs(math.hypot(row['right_error'][i],row['up_error'][i])-row['fixed_error'][i])>1.e-6
                or not 0<=row['fixed_target'][i]<=(5.1*x if name=='ramp' else x)+1.e-6
                or name=='lateral' and row['fixed_target'][i]!=x
                or name=='radial' and row['fixed_target'][i]!=0.):
            raise ValueError('incorrect fixed-time projection')
    for method,r in row['methods'].items():
        fields = (*REPORT,*FOLLOW,*JUMP,*FLAGS)
        if (set(r)!={'early',*fields} or type(r['early']) is not bool
                or any(len(r[k])!=size for k in fields)):
            raise ValueError('incomplete station outputs')
        for i,(name,x) in enumerate(CASES):
            t,f,onset = (r[k][i] for k in ('time','follow_time','onset_delta'))
            for keys,v in ((REPORT,t),(FOLLOW,f),(JUMP,onset)):
                for k in keys:
                    y = r[k][i]
                    if ((v is None)!=(y is None) or y is not None and
                            (not numeric(y) or k not in ('onset_delta','altitude_jump_error') and y<0.)):
                        raise ValueError('inconsistent estimate availability')
            if (any(type(r[k][i]) is not bool for k in FLAGS)
                    or (t is None or name in ('control','radial')) and any(r[k][i] for k in FLAGS)
                    or t is not None and not .03<=t<9.
                    or f is not None and (t is None or not t+2.16<=f<min(9.,t+2.47))
                    or t is not None and t<=6.4 and f is None
                    or onset is not None and (method in ('peak','floor') or t is None
                                              or not .3<t-onset<2.)):
                raise ValueError('invalid decision clocks')
            if t is None:
                continue
            target,estimate,error = (r[k][i] for k in ('target','estimate','estimate_error'))
            if (abs(target-estimate)>error+1.e-6 or error>target+estimate+1.e-6
                    or target>(t*x if name=='ramp' else x)+1.e-6
                    or name=='radial' and target!=0.
                    or onset is None and error!=r['first_error'][i]
                    or onset is not None and abs(r['altitude_jump_error'][i])>r['enu_error'][i]+1.e-6):
                raise ValueError('inconsistent displacement components')
