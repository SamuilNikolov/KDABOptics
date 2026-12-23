"""Verify published development tables and key comparisons using Python alone."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

METRICS = Path(__file__).resolve().parents[1]/'docs'/'metrics'
STUDIES = ('contrast_811','decisions_821','line_811','mount_811','native_pair_811',
           'native_pose_811','paired_paint_821','portable_series_811','rate_811','repeat_822',
           'reserve_811','row_811','row_flow_811','training_821','training_822','transfer_822',
           'uhd_serial_811','velocity_811')
COUNTS = ('correct','wrong','abstained','missed')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def rows(path):
    with path.open(encoding='utf8',newline='') as stream:
        return list(csv.DictReader(stream))


def verify_files(folder):
    tables = read(folder/'manifest.json')['lf_tables']
    expected = {p.name for p in folder.glob('*.csv')}
    if folder.name=='reserve_811':
        expected.remove('episodes.csv')  # separately derived from errors.csv
    if not expected or set(tables)!=expected:
        raise ValueError(f'unexpected table inventory in {folder.name}')
    for k,h in tables.items():
        content = (folder/k).read_bytes().replace(b'\r\n',b'\n')
        if sha256(content).hexdigest()!=h:
            raise ValueError(f'changed table {folder.name}/{k}')
    return len(tables)


def counts(r):
    result = tuple(int(r[k]) for k in COUNTS)
    if min(result)<0 or sum(result)!=int(r['projected']):
        raise ValueError('invalid opportunity counts')
    return result


def reserve(root):
    folder = root/'reserve_811'
    protocol = read(root/'reserve_protocol_811.json')
    body = json.dumps(protocol['plan'],sort_keys=True,separators=(',',':'),allow_nan=False)
    if not sha256(body.encode()).hexdigest()==protocol['sha256']==read(folder/'manifest.json')['frozen']:
        raise ValueError('reserved weather protocol mismatch')
    def key(r):
        return tuple(r[k] for k in ('clip','arm','role','reference','predicted'))
    errors = rows(folder/'errors.csv')
    assigned = Counter(key(r) for r in errors if r['role'] in ('target','secondary'))
    grouped = Counter()
    for r in rows(folder/'episodes.csv'):
        grouped[key(r)] += int(r['n'])
    if grouped!=assigned:
        raise ValueError('episode counts disagree with assignments')
    groups = rows(folder/'group.csv')
    if len(groups)!=8:
        raise ValueError('incomplete reserve comparison')
    for g in groups:
        if counts(g)[1]!=sum(1 for r in errors if all(g[k]==r[k] for k in ('group','arm','role'))):
            raise ValueError('inconsistent assigned errors')
    for role in ('target','secondary'):
        selection = [counts(r) for r in groups if r['arm']=='analyzer' and r['role']==role]
        yield role,tuple(map(sum,zip(*selection,strict=True)))


def verify_controls(root):
    native = rows(root/'native_pair_811/coverage.csv')
    reference = {(r['actor'],r['phase'],r['coat'],r['role']):counts(r)
                 for r in native if r['width']=='1920' and r['method']=='guarded'}
    rate = rows(root/'rate_811/coverage.csv')
    observed = {(r['actor'],r['phase'],r['coat'],r['role']):counts(r)
                for r in rate if r['mode']=='full30'}
    if not observed or any(reference.get(k)!=v for k,v in observed.items()):
        raise ValueError('full-rate control mismatch')
    for name in ('coverage.csv','timing.csv'):
        control = [r for r in rows(root/'row_811'/name) if r['mode']=='24']
        repeat = [dict(r,mode='24') for r in rows(root/'row_flow_811'/name) if r['mode']=='translation']
        if not control or control!=repeat:
            raise ValueError('translation control mismatch')
    final = rows(root/'transfer_822/rain.csv')
    lookup = {(r['actor'],r['policy']):r for r in final if r['phase']=='all'}
    checked = 0
    for r in rows(root/'repeat_822/decisions_totals.csv'):
        if r['first']=='Balanced' and r['second']=='Detect' and r['scope']!='landing_window':
            orig = lookup[r['scope'],r['policy']]
            if any(orig[k]!=r[k] for k in ('n',*COUNTS)):
                raise ValueError('decision check mismatch')
            checked += 1
    if checked!=30:
        raise ValueError('incomplete decision comparison')
    verify_paced(rows(root/'uhd_serial_811/paced.csv'))


def verify_paced(runs):
    if [(int(r['order']),r['grouped']) for r in runs]!=list(enumerate(('False','True','True','False'),1)):
        raise ValueError('unexpected paced run order')
    for r in runs:
        slots,processed,stale,injected,late,on_time = (
            int(r[k]) for k in ('slots','processed','stale','injected','late','on_time_correct'))
        correct = counts(dict(r,projected=processed))[0]
        if (slots!=540 or processed+stale!=slots or injected!=0 or stale<0
                or not 0<=late<=processed
                or not max(0,correct-late)<=on_time<=min(correct,processed-late)):
            raise ValueError('inconsistent paced UHD comparison')


def verify(root=METRICS):
    total = sum(verify_files(root/name) for name in STUDIES)
    summary = dict(reserve(root))
    verify_controls(root)
    return total,summary


if __name__=='__main__':
    n,results = verify()
    print(f'Checked {n} normalized tables across {len(STUDIES)} studies and reconciled the reserve episodes.')
    print('Guarded reserve',*COUNTS)
    for name,values in results.items():
        print(name,*values)
