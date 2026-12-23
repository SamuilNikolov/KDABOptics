"""Separate conditional precision, support, coverage and matched spatial signs."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .parallax_campaign import design
from .parallax_trial import FIELDS,MODES,SHIFTS,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles

COUNTS = ('stations','absent','ambiguous','inconsistent','verified','unknown','wrong','open','false_any',
          'false_component','raw','wrong_raw','matched','signed','reverse','narrow','within25','within5')
QUANTITIES = ('width','mid_error')


def excludes(interval):
    low,high = interval
    return low is not None and low>0. or high is not None and high<0.


class Group:
    def __init__(self):
        self.count = Counter()
        self.width,self.error = [],[]

    def add(self,r,index):
        c = self.count
        c['stations'] += 1
        if 'link' not in r:
            c[r['status']] += 1
            return
        c[r['link']] += 1
        sign = r['signs'][index]
        c['raw'] += int(sign!=0)
        if r['link']!='verified':
            c['wrong_raw'] += int(sign!=0)
            return
        axis = FIELDS.index(SHIFTS[index][0])
        low,high = r['control'][axis]
        bad = any(map(excludes,r['control']))
        c['false_any'] += int(bad)
        c['false_component'] += int(excludes((low,high)))
        c['matched'] += int(not bad)
        correct = not bad and sign*r['truth'][index]>0.
        c['signed'] += int(correct)
        c['reverse'] += int(sign*r['truth'][index]<0.)
        if low is None or high is None:
            c['open'] += 1
            return
        # Shift adds a scalar to both endpoints. Its midpoint error against
        # the projected injection is exactly the matched control midpoint.
        width,error = high-low,abs(.5*(low+high))
        self.width.append(width)
        self.error.append(error)
        c['narrow'] += int(correct and width<=50.)
        c['within25'] += int(correct and error<=25.)
        c['within5'] += int(correct and error<=5.)

    def output(self):
        out = {k:self.count[k] for k in COUNTS}
        for key,x in zip(QUANTITIES,(self.width,self.error),strict=True):
            quantiles(out,key,x)
        return out


def strata(spec,ref):
    if 'clip' in spec:
        weather,phase,actor = spec['clip'].rsplit('_',2)
        return (weather,phase,actor,'frame'+str(spec['frame']))
    aspect = ref['aspect_deg']
    distance = ref['range_m']
    return (spec['phase'],spec['actor'],'near' if distance<1000 else 'middle' if distance<2500 else 'far',
            'nose' if aspect<45. else 'side' if aspect<135. else 'tail')


def summarize(receipts,hashes,roster):
    groups = defaultdict(Group)
    for spec,block in receipts:
        hashes.append(identifier([spec,block]))
        members = strata(spec,block['geometry'])
        roster.append(dict(**spec,groups=list(members),candidates=block['candidates'],
                           noise_m=block['report_noise_m'],**block['geometry']))
        for row in block['rows']:
            for policy,r in row['results'].items():
                scopes = ('all',)
                if row['profile']=='standard' and policy=='unique':
                    scopes += members
                for scope in scopes:
                    key = scope,row['layout'],row['metres'],row['profile'],policy
                    for i in range(len(SHIFTS)):
                        groups[key,i].add(r,i)
    for ((s,b,m,p,k),i),g in sorted(groups.items()):
        axis,dose = SHIFTS[i]
        yield dict(scope=s,layout=b,metres=m,profile=p,rule=k,axis=axis,dose=dose,**g.output())


def publish(mode,source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks = design(mode,source)
    if plan!=read(folder/'plan.json') or any(digest(source/(k+'.json'))!=v for k,v in plan.get('clips',{}).items()):
        raise ValueError('changed data or method')
    hashes,roster = [],[]
    data = list(summarize(local_replay.collect(folder,tasks,validate),hashes,roster))
    from .check_parallax import reconcile
    n = reconcile(plan,data,roster)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(hashes),roster=roster,
                   comparisons=n,report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=MODES)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.mode,a.source,a.folder,a.publish)
