"""Separate elapsed motion and optical error in the current-frame comparison, offline only."""
import argparse
from bisect import bisect_left
from collections import defaultdict
from math import hypot, sqrt, isclose
from pathlib import Path
from tempfile import TemporaryDirectory

from . import exposure_pair_report as parent
from .check_archive import read,rows,verify_files,METRICS
from .exposure_pair import normalize

OUT = METRICS/'balance_924'
SOURCE = parent.OUT
STAT = ('same_sq','motion_sq','cross','current_sq')


def decompose(eye,ray,at_frame,at_report):
    """Project both differences onto the plane normal to the same measured ray."""
    u = normalize(ray)
    def project(point,base):
        d = [x-y for x,y in zip(point,base,strict=True)]
        along = sum(x*v for x,v in zip(d,u,strict=True))
        return [x-along*v for x,v in zip(d,u)]
    same = project(at_frame,eye)
    elapsed = project(at_report,at_frame)
    direct = project(at_report,eye)
    term = 2*sum(a*b for a,b in zip(same,elapsed))
    output = hypot(*same)**2,hypot(*elapsed)**2,term,hypot(*direct)**2
    if not isclose(sum(output[:3]),output[3],abs_tol=1e-8):
        raise ValueError('projection mismatch')
    return output


def measurements(source,data):
    from flight import Fleet
    from .block_camera import measurements as schedule
    from .step_replay import verified_clip
    from .reserve_protocol import digest
    fleet = Fleet()
    grouped = defaultdict(list)
    for row in data:
        grouped[row['clip'],int(row['seed'])].append(row)
    for name,h in sorted(read(SOURCE/'manifest.json')['clips'].items()):
        if digest(source/(name+'.json'))!=h:
            raise ValueError('changed source clip')
        clip = verified_clip(source,name)
        frames = clip['optical']
        stamps = [f['t'] for f in frames]
        actor = clip['actor']
        positions = fleet.at(stamps)[actor][:,:3]
        for seed in range(12):
            _,clock,points,*_ = schedule(fleet,clip,dict(clip=name,seed=seed,profile='nominal'))
            for r in grouped[name,seed]:
                if r['status']!='verified':
                    continue
                i = int(r['packet'])
                j = bisect_left(stamps,clock[i])
                obs = frames[j]['observations'][clip['targets'][j].index(actor)]
                result = decompose(clip['eye'],obs['ray_enu'],positions[j],points[i])
                if round(sqrt(result[3])*1000)!=int(r['current']):
                    raise ValueError('different reference error')
                yield r,result


def summaries(items):
    by = defaultdict(list)
    for r,result in items:
        clip = r['clip']
        weather,phase,actor = clip.rsplit('_',2)
        for scope in ('all',clip,actor,phase,weather):
            by[scope].append((r,result))
    for scope,entries in sorted(by.items()):
        n = len(entries)
        mean = {field:sum(v[j] for _,v in entries)/n for j,field in enumerate(STAT)}
        raw = sum(int(r['current'])<=1000 for r,v in entries)
        same = sum(round(sqrt(v[0])*1000)<=1000 for r,v in entries)
        gained = sum(int(r['current'])<=1000<round(sqrt(v[0])*1000) for r,v in entries)
        lost = sum(round(sqrt(v[0])*1000)<=1000<int(r['current']) for r,v in entries)
        yield dict(scope=scope,verified=n,**mean,improved=sum(v[3]<v[0] for r,v in entries),
                   current=raw,same=same,gained=gained,lost=lost)


def audit(root=OUT):
    parent.audit()
    verify_files(root)
    meta = read(root/'manifest.json')
    if (meta['source']!=read(SOURCE/'manifest.json')['lf_tables'] or meta['split']!='development'
            or meta['experiment']!='balance924' or set(meta['lf_tables'])!={'summary.csv'}):
        raise ValueError('incorrect reference')
    ref = {r['scope']:r for r in rows(SOURCE/'summary.csv') if r['method']=='current'}
    data = rows(root/'summary.csv')
    expected = set(ref)-{k for k in ref if k.endswith('diamonds')}
    totals = {}
    for r in data:
        s = r['scope']
        if s not in expected:
            raise ValueError('unknown scope')
        expected.remove(s)
        n,raw,same,g,l,i = (int(r[k]) for k in ('verified','current','same','gained','lost','improved'))
        a,b,c,d = (float(r[k]) for k in STAT)
        if (n!=int(ref[s]['verified']) or raw!=int(ref[s]['within_m']) or not 0<=g<=min(raw,i)
                or not 0<=l<=min(same,n-i) or not 0<=same<=n or raw-same!=g-l or g+same>n
                or min(a,b,d)<0 or not abs(c)<=2*sqrt(a*b)+1.e-8 or not isclose(a+b+c,d,abs_tol=1.e-8)):
            raise ValueError('inconsistent camera statistics')
        totals[s] = (n,raw,same,g,l,i,a*n,b*n,c*n,d*n)
    if expected:
        raise ValueError('missing groups')
    clips = read(SOURCE/'manifest.json')['clips']
    for k,v in totals.items():
        members = [t for t in clips if k=='all' or t==k or k in t.rsplit('_',2)]
        for j,value in enumerate(v):
            if not isclose(sum(totals[t][j] for t in members),value,abs_tol=1.e-7):
                raise ValueError('different pooled counts')
    return totals['all'][0]


def publish(source,out):
    from .pass_protocol import fingerprint_file
    from .reserve_protocol import digest,write_once
    from .score import table
    if out.exists():
        raise FileExistsError(out)
    parent.audit()
    data = list(summaries(measurements(source,rows(SOURCE/'errors.csv'))))
    with TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)/'tables'
        root.mkdir()
        path = root/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(root/'manifest.json',dict(experiment='balance924',split='development',
                  source=read(SOURCE/'manifest.json')['lf_tables'],code=fingerprint_file(Path(__file__)),
                  lf_tables={path.name:digest(path)}))
        print('Verified samples',audit(root))
        root.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    a = p.parse_args()
    if bool(a.source)!=bool(a.publish):
        p.error('supply both --source and --publish')
    if a.source:
        publish(a.source,a.publish)
    else:
        print('Verified samples',audit())
