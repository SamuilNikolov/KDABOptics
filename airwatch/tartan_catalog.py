"""Exact split-design diagnostics for the public TartanAviation vision catalog."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import json
from math import comb, isfinite
from pathlib import Path
import re


EXPECTED_CSV = '84c5b4e8e9ae553386cb4e484bd829d0b81a033f881547bdee91ea1b9a76fbf7'
EXPECTED_CATALOG = '2205ff39d5c970c29ddff799cadda353f96dfb8428b5afff82182641814001bf'
WEATHER = ('rain', 'snow', 'mist', 'fog', 'haze')


@dataclass(frozen=True)
class Recording:
    name: str
    time: datetime
    sky: str
    visibility: float
    flags: frozenset


def parse(text):
    source = csv.DictReader(StringIO(text), strict=True)
    if source.fieldnames != ('video_name aircraft visibility mist fog haze sky_cover_l1 '
                             'cloud_height_l1 rain snow').split():
        raise ValueError('unexpected metadata schema')
    records = {}
    for r in source:
        if None in r or None in r.values():
            raise ValueError('incomplete or extended row')
        name = r['video_name']
        if (not re.fullmatch(r'[0-9]+_[0-9]{4}(?:-[0-9]{2}){5}', name)
                or name in records or any(r[k] not in ('TRUE', 'FALSE') for k in WEATHER)):
            raise ValueError('unexpected recording or flag')
        time = datetime.strptime(name.split('_')[1], '%Y-%m-%d-%H-%M-%S')
        sky, visibility = r['sky_cover_l1'], float(r['visibility'])
        if sky not in ('CLR', 'FEW', 'SCT', 'BKN', 'OVC') or not isfinite(visibility) or visibility < 0:
            raise ValueError('invalid sky or visibility')
        flags = frozenset(k for k in WEATHER if r[k] == 'TRUE')
        records[name] = Recording(name, time, sky, visibility, flags)
    if not records:
        raise ValueError('empty catalog')
    return list(records.values())


def verified(path, catalog):
    meta, text = catalog.read_bytes(), path.read_bytes()
    if sha256(meta).hexdigest() != EXPECTED_CATALOG or sha256(text).hexdigest() != EXPECTED_CSV:
        raise ValueError('input differs from the reviewed data release')
    objects = json.loads(meta)['distribution']
    entry, = [e for e in objects if e['name'] == 'weather_stats.csv']
    if {r['name'] for r in objects if r['name'].startswith('kagc/raw/')} != {
            'kagc/raw/2021.zip', 'kagc/raw/2022.zip'}:
        raise ValueError('review the raw archive years')
    if entry['sha256'] != EXPECTED_CSV:
        raise ValueError('catalog digest mismatch')
    return parse(text.decode('utf-8-sig'))


def split(items, active, unit, k):
    """Sample k distinct units uniformly. Active is a subset of recording names."""
    keys = {'file': lambda x: x.name, 'start': lambda x: x.time, 'date': lambda x: x.time.date()}
    key = keys[unit]
    units = {key(r) for r in items}
    n = len(units)
    if not 0 < k < n or not active <= {r.name for r in items}:
        raise ValueError('need a proper holdout with known members')
    selected = [r for r in items if r.name in active]
    total = comb(n, k)
    active_units = {key(r) for r in selected}
    by_day = Counter(day for day, u in {(r.time.date(), key(r)) for r in selected})
    if sum(by_day.values()) != len(active_units):
        raise ValueError('split unit spans multiple dates')
    empty = n-len(active_units)
    miss = comb(empty, k)
    one = sum(comb(empty+m, k)-miss for m in by_day.values())

    def overlap(group):
        if not selected:
            return None
        sizes = Counter(g for g, u in {(group(r), key(r)) for r in items})
        # Conditional on the queried file's unit being held out, its group is
        # clean only when all remaining units of the group are held out too.
        return sum((1-Fraction(comb(k-1, sizes[group(r)]-1), comb(n-1, sizes[group(r)]-1))
                    for r in selected), Fraction(0))/len(selected)

    dates = Counter(day for day, u in {(r.time.date(), key(r)) for r in items})
    clean = sum((Fraction(comb(k, dates[day]), comb(n, dates[day])) for day in by_day), Fraction(0))
    return dict(unit=unit, population=n, held_out=k, condition_units=len(active_units),
                no_condition=Fraction(miss, total), one_condition_date=Fraction(one, total),
                two_or_more_dates=Fraction(total-miss-one, total),
                same_start=overlap(lambda r: r.time), same_date=overlap(lambda r: r.time.date()),
                expected_whole_dates=clean)


def summarize(records):
    groups = {'all': records}
    groups.update({flag: [r for r in records if flag in r.flags] for flag in WEATHER})
    groups['no_weather_flag'] = [r for r in records if not r.flags]
    groups['visibility_le_5_mi'] = [r for r in records if r.visibility <= 5]
    groups['broken_or_overcast'] = [r for r in records if r.sky in ('BKN', 'OVC')]
    for name, members in groups.items():
        days = Counter(r.time.date() for r in members)
        starts = Counter(r.time for r in members)
        for unit, held in [('file', 110), ('start', 101), ('date', 11)]:
            out = split(records, {r.name for r in members}, unit, held)
            row = dict(condition=name, files=len(members), starts=len(starts), dates=len(days),
                       max_files_one_date=max(days.values(), default=0),
                       files_sharing_start=sum(x for x in starts.values() if x > 1),
                       files_with_catalog_year=sum(r.time.year in (2021, 2022) for r in members))
            for key, x in out.items():
                row[key] = float(x) if isinstance(x, Fraction) else x
            yield row


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('weather_stats', type=Path)
    p.add_argument('catalog', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    rows = list(summarize(verified(args.weather_stats, args.catalog)))
    with args.output.open('x', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
