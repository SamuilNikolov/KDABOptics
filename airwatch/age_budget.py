"""Paired robustness to timing uncertainty over the original Lag918 measurements."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from . import lag_report as lag
from .check_archive import METRICS, read, rows, verify_files
from .reserve_protocol import PROJECT, digest, identifier, write_once
from .score import table

SOURCE = METRICS/'lag_918'
OUT = METRICS/'age_922'
KEYS = ('family','profile','delay_ms','axis','size')
RADII = (25,50,100)
MASKS = ('prompt','accurate')
FILES = ('patterns.csv','summary.csv')


def mask(quiet, t, results, bank):
    prompt = accurate = 0
    if quiet and t is not None and t <= 2.:
        for i, h in enumerate(bank):
            error, positive = results[h]
            if positive:
                prompt |= 1 << i
                if error <= 5.:
                    accurate |= 1 << i
    return prompt, accurate


def patterns(entries):
    counts = Counter()
    for family, releases in entries:
        for (profile,h,axis,size), quiet, t, _, values, _ in releases:
            p, a = mask(quiet, t, values, lag.assumptions(h))
            counts[family,profile,h,axis,size,p,a] += 1
    for k,n in sorted(counts.items()):
        yield dict(zip((*KEYS,*MASKS,'stations'), (*k,n), strict=True))


def key(r):
    return r['family'], r['profile'], int(r['delay_ms']), r['axis'], int(r['size'])


def summary(data, reference):
    groups = defaultdict(dict)
    for r in data:
        k = key(r)
        pair = p,a = tuple(int(r[x]) for x in MASKS)
        n = int(r['stations'])
        if n <= 0 or pair in groups[k] or not 0 <= a <= p <= 255 or a & ~p:
            raise ValueError('invalid response mask')
        for value in pair:
            if '01' in bin(value)[2:].rstrip('0'):
                raise ValueError('nonconvex response')
        groups[k][pair] = n
    ref = {(key(r),int(r['assumed_ms'])):r for r in reference}
    if len(ref) != len(reference):
        raise ValueError('duplicate timing reference')
    output = []
    for k, by in sorted(groups.items()):
        h = k[2]
        bank = lag.assumptions(h)
        n = sum(by.values())

        def both(j, *ages):
            required = sum(1 << bank.index(age) for age in set(ages))
            return sum(v for bits,v in by.items() if bits[j] & required == required)

        for age in bank:
            original = ref.pop((k,age),None)
            if (original is None or n != int(original['stations']) or
                    any(both(j,age) != int(original[name]) for j,name in enumerate(MASKS))):
                raise ValueError('different Lag918 endpoint')
        previous = both(1,h)
        for mode,low,high in [*((str(d),h-d,h+d) for d in RADII),('unknown',0,200)]:
            common = both(1,low,high)
            if common > both(1,h) or (mode != 'unknown' and common > previous):
                raise ValueError('non-nested timing results')
            previous = common
            output.append(dict(zip(KEYS,k),radius_ms=mode,low_ms=low,high_ms=high,
                               stations=n,prompt_both=both(0,low,high),accurate_exact=both(1,h),
                               accurate_low=both(1,low),accurate_high=both(1,high),
                               accurate_both=common,lost=both(1,h)-common))
    if ref:
        raise ValueError('missing timing comparison')
    return output


def audit(root=OUT):
    lag.audit(SOURCE)
    verify_files(root)
    m = read(root/'manifest.json')
    if (m['experiment'] != 'age922' or m['split'] != 'development'
            or m['source'] != read(SOURCE/'manifest.json')['lf_tables']
            or set(m['lf_tables']) != set(FILES) or m['radii_ms'] != list(RADII)):
        raise ValueError('changed age study')
    data = summary(rows(root/FILES[0]),rows(SOURCE/'summary.csv'))
    if rows(root/FILES[1]) != [{k:str(v) for k,v in r.items()} for r in data]:
        raise ValueError('changed age estimates')
    return sum(r['stations'] for r in data if r['radius_ms']=='unknown')


def publish(source, out, until):
    if not until.tzinfo or out.exists():
        raise ValueError('supply UTC deadline and a new directory')
    lag.audit(SOURCE)
    gate = read(METRICS/'gate_902'/'manifest.json')
    sim = lag.prior.original
    if read(source/'plan.json') != gate['plan'] or gate['plan'] != sim.design():
        raise ValueError('different station set')
    fleet = lag.Fleet()
    hashes = []

    def cases():
        for spec,record in lag.local_replay.collect(source,list(sim.tasks()),sim.validate):
            if datetime.now(timezone.utc) >= until:
                raise TimeoutError('stopped before age budget deadline')
            hashes.append(identifier([spec,record]))
            yield spec['family'],lag.earlier.station(fleet,spec,record,lag.timing.estimate,lag.timing.METHODS)

    data = list(patterns(cases()))
    if identifier(hashes) != gate['rows']:
        raise ValueError('different station receipts')
    totals = summary(data,rows(SOURCE/'summary.csv'))
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        for name, entries in zip(FILES,(data,totals),strict=True):
            path = folder/name
            table(path,entries)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(folder/'manifest.json',dict(
            experiment='age922',split='development',source=read(SOURCE/'manifest.json')['lf_tables'],
            radii_ms=RADII,code=lag.fingerprint_file(PROJECT/'airwatch/age_budget.py'),
            lf_tables={name:digest(folder/name) for name in FILES}))
        print('Verified opportunities',audit(folder))
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    a = p.parse_args()
    if any(vars(a).values()):
        if not all(vars(a).values()):
            p.error('use --source, --publish and --until together')
        publish(a.source,a.publish,a.until)
    else:
        print('Verified opportunities',audit())
