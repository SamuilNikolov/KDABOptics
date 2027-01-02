"""Tabulate repeat panels by pooled control result and number of passages meeting the limit."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import struct
import sys
import zlib

from .projection_frame_support import METRICS


RULES = ('fixed', 'original', 'other_passages')
FIELDS = ('rule', 'pooled_pass', 'passages_passing', 'panels')


def require(ok):
    if not ok:
        raise ValueError('incompatible control archive or passage counts')


def group(totals):
    """Use one nine-passage panel per repeat. Do not mix in the original panel."""
    require(len(totals) == 9)
    histogram = Counter()
    for k in range(1, 65):
        counts = [v[k] for v in totals.values()]
        require(all(0 <= w <= n and n > 0 for n, w in counts))
        individual = sum(20*w <= n for n, w in counts)
        pooled = int(20*sum(w for n, w in counts) <= sum(n for n, w in counts))
        histogram[pooled, individual] += 1
    return histogram


def unpack(code, counts):
    """Check all archived usable and warning counts against the three-state decisions."""
    data = zlib.decompress(code)
    require(len(data) == 3*3*65*288 and max(data) <= 2)
    values = struct.unpack('<'+str(3*3*65*6)+'h', zlib.decompress(counts))
    for j in range(3*3*65):
        block = data[j*288:(j+1)*288]
        pair = 288-block.count(0), block.count(2)
        require(pair == values[6*j:6*j+2])
        rule, i = divmod(j, 3*65)
        if i < 65:
            yield rule, i, pair


def aggregate(source, proof):
    provenance = json.loads(proof.read_text(encoding='utf8'))
    require(provenance['study'] == 'projection_common_transfer_v1')
    require(sha256(source.read_bytes()).hexdigest() == provenance['source'])
    parent = (METRICS/'projection_common_transfer.csv').read_bytes().replace(b'\r\n', b'\n')
    require(provenance['csv'] in {sha256(s).hexdigest() for s in (parent, parent.replace(b'\n', b'\r\n'))})
    db = sqlite3.connect(source.resolve().as_uri()+'?mode=ro&immutable=1', uri=True)
    try:
        require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)])
        meta = {k: json.loads(v) for k, v in db.execute('SELECT key,value FROM meta')}
        s = meta['settings']
        require(meta['study'] == provenance['study'] and s['shape'] == [3, 3, 65, 96, 3])
        require(tuple(s['rules']) == RULES and s['arms'] == [['control', 0], ['along', 25], ['right', 25]])
        require(s['fields'] == ['usable', 'warnings', 'matched', 'quiet', 'gained', 'cleared'])
        require(s['repeats'] == 64 and s['dtype'] == 'u1' and s['cut'] == 5)
        totals = [{g: [[0, 0] for _ in range(65)] for g in range(1, 10)} for _ in RULES]
        views = 0
        for g, code, counts in db.execute(
                "SELECT passage,code,counts FROM views JOIN results USING(id) WHERE clock='shared'"):
            require(g in totals[0])
            views += 1
            for j, k, (n, w) in unpack(code, counts):
                totals[j][g][k][0] += n
                totals[j][g][k][1] += w
        require(views == 55)
    finally:
        db.close()
    for rule, rows in zip(RULES, totals, strict=True):
        for (pooled, individual), count in sorted(group(rows).items()):
            yield rule, pooled, individual, count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('proof', type=Path)
    args = parser.parse_args()
    rows = list(aggregate(args.archive, args.proof))
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(FIELDS)
    writer.writerows(rows)
