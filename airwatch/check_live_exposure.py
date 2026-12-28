"""Check public exposure and fragment tables with the standard library alone."""
from pathlib import Path
from math import isfinite

from check_live_pair import load_table


def verify(folder):
    tracks=load_table(folder/'live_fragments.csv')
    profiles=load_table(folder/'live_stages.csv')
    projected=load_table(folder/'fragment_challenge.csv')

    def key(row):
        return row['shot'],row['sky'],int(row['take'])
    def identity(row):
        return *key(row),int(row['rank'])
    earlier=[r for p in ('','scale_') for r in load_table(folder/(p+'live_group_audit.csv'))]
    lookup={identity(r):r for r in tracks}
    if len(lookup)!=len(tracks) or len(tracks)!=52:
        raise ValueError('incorrect lock manifest')
    for row in earlier:
        saved=lookup[identity(row)]
        if any(saved[k]!=v for k,v in row.items()):
            raise ValueError('previously published lock changed')
    times={key(r):r for r in profiles}
    before=set(map(key,earlier))
    if len(times)!=len(profiles) or len(times)!=9 or set(times)&before:
        raise ValueError('incorrect timing manifest')
    if set(map(key,tracks))!=set(times)|before:
        raise ValueError('unmatched profile or trial')
    for k,r in times.items():
        n=int(r['frames'])
        fields=('search_ms','associate_ms','primary_ms','backup_ms','gates_ms','other_ms')
        costs=[float(r[name]) for name in fields]
        if (not all(isfinite(v) and v>=0 for v in costs)
                or not 0<=int(r['late_100'])<=n<=480
                or not 0<float(r['output_hz'])<=30.1
                or sum(costs)>float(r['slower_mean_ms'])+.004
                or (r['profile']=='Primary 811' and float(r['backup_ms'])!=0.)):
            raise ValueError('bad processing measurements')
    for r in tracks:
        if not (0<=int(r['correct'])<=int(r['labels'])<=int(r['matched'])
                and 0<=int(r['unsupported'])<=int(r['solved'])):
            raise ValueError('invalid baseline')
        for rule in ('image','stereo'):
            boundary=r[rule+'_slot']
            if boundary and not int(r['lock'])<=int(boundary)<480:
                raise ValueError('backdated decision')
            for name,field in (('kept','solved'),('labels','labels')):
                left=int(r[rule+'_'+name])
                if (not 0<=left<=int(r[field]) or (not boundary and left!=int(r[field]))
                        or (boundary==r['lock'] and left)):
                    raise ValueError('inconsistent suppression')
        if int(r['image_kept'])>int(r['stereo_kept']):
            raise ValueError('stereo requires both image checks')
    if len({(r['case'],r['range_m'],r['sigma_px']) for r in projected})!=len(projected) or len(projected)!=30:
        raise ValueError('bad challenge manifest')
    for r in projected:
        if not 0<=int(r['stereo'])<=int(r['image'])<=int(r['runs']):
            raise ValueError('invalid challenge counts')
    for unknown in (False,True):
        group=[r for r in tracks if (r['subject']=='unknown')==unknown]
        print('unknown' if unknown else 'supported',len(group),'locks',
              {k:sum(int(r[k]) for r in group) for k in ('solved','image_kept','stereo_kept')})


if __name__=='__main__':
    verify(Path(__file__).resolve().parents[1]/'docs/metrics')
