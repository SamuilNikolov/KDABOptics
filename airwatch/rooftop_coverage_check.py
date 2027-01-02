"""Regression check of counting only, on simulated unshifted comparison masks."""
from contextlib import closing
import csv
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sqlite3
import zlib

from .rooftop_coverage import History, summarize
from .rooftop_manifest import PrivateParser, require


def counts(mask, codes):
    require(len(mask) == len(codes) == 288)
    require(max(mask) <= 15 and max(codes) <= 2)
    usable = [m.bit_count() >= 2 for m in mask]
    require(usable == [code != 0 for code in codes])
    return [sum(usable[i:i+3]) for i in range(0, 288, 3)]


def check(db, reference):
    results = []
    for row in reference:
        if row['axis'] != 'control':
            continue
        profile, clock = row['profile'], row['clock']
        require(profile in ('guarded', 'bundled') and int(row['shift_m']) == 0
                and clock in ('shared', 'receipt', 'nominal', 'late100'))
        records = db.execute("""SELECT id,passage,mask,code FROM views JOIN blocks USING(id)
            WHERE profile=? AND clock=? AND axis='control' AND shift=0 ORDER BY id""", (profile, clock))
        histories = []
        for camera, passage, mask, codes in records:
            for n in counts(zlib.decompress(mask), zlib.decompress(codes)):
                # One observed count, copied to both margins. No field timing or session model.
                histories.append(History(str(passage), str(camera), 'independent', n, n))
        result = summarize(histories)
        x = result['nominal']
        expected = [sum(int(row[f'seen{i}_warn{j}']) for j in range(i+1)) for i in range(4)]
        require(result['optical_encounters'] == int(row['scheduled']) == 5280
                and x == result['bounded'] and x['by_count'] == expected
                and x['windows'] == int(row['blocks_usable'])
                and x['equal_flight']['groups'] == 9 and x['equal_session']['groups'] == 55)
        results.append(dict(profile=profile, clock=clock, usable=x['windows'],
                            distribution=x['by_count'], pooled=x['pooled'],
                            equal_passage=x['equal_flight']))
    require(len(results) == len({(x['profile'], x['clock']) for x in results}) == 8)
    return results


def main(argv=None):
    parser = PrivateParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('proof', type=Path)
    args = parser.parse_args(argv)
    try:
        table = Path(__file__).resolve().parents[1]/'docs/metrics/projection_encounter.csv'
        proof = json.loads(args.proof.read_text(encoding='utf-8'))
        require(proof['study'] == 'projection_encounter_v1')
        with args.archive.open('rb') as f:
            require(file_digest(f, 'sha256').hexdigest() == proof['source'])
        # Git can change line endings in the public table.
        raw = table.read_bytes().replace(b'\r\n', b'\n')
        require(proof['csv'] in {sha256(x).hexdigest() for x in (raw, raw.replace(b'\n', b'\r\n'))})
        uri = args.archive.resolve().as_uri()+'?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db, table.open(encoding='utf-8') as f:
            rows = check(db, csv.DictReader(f))
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error, csv.Error, zlib.error, RecursionError):
        print('Invalid or incompatible simulation archive, provenance or reference table.')
        return 1
    print(json.dumps(rows, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
