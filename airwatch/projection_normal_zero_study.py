"""Score zero and the original scalar estimate without altering any warning or pair."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

from .distinct_study import read as archive
from .field_scale import digest
from .projection_normal_study import visit
from .projection_normal_zero import KEYS, TABLE, comparison, prior, read, report, require
from .projection_vector_first_study import checked_archives
from .trial_archive import meta


def reconstruct(root):
    decisions, outcomes = defaultdict(Counter), defaultdict(Counter)
    with (checked_archives(root) as (dbs, views, stop),
          archive(root/'pixel-clock-v1.sqlite') as radio):
        require(digest(root/'pixel-clock-v1.sqlite') == meta(dbs[3])['hashes']['clock'])
        for view, passage, *_ in views:
            stop()
            samples = defaultdict(list)
            visit(dbs, radio, view, passage, decisions[passage], samples)
            for arm, groups in samples.items():
                for group in groups:
                    outcomes[passage].update((arm, *comparison(error, target)) for _, target, error, _ in group)
    positions = {(int(r['scheduled']), int(r['control_warn'])): i
                 for i, r in enumerate(read('projection_vector_ellipse_groups'), 1)}
    require(len(positions) == len(decisions) == 9)
    original, rows = {}, []
    for passage, c in decisions.items():
        scheduled = sum(n for k, n in c.items() if k[0] == 'control')
        warned = sum(n for k, n in c.items() if k[0] == 'control' and k[1].isdigit())
        pos = positions[scheduled, warned]
        original.update({(str(pos), *k): n for k, n in c.items()})
        rows.extend(dict(zip(KEYS, (pos, *k), strict=True), encounters=n) for k, n in outcomes[passage].items())
    require(original == {tuple(r[k] for k in prior.KEYS): int(r['encounters']) for r in read(prior.TABLE)})
    return sorted(rows, key=lambda row: tuple(row[k] for k in KEYS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh file for frequency counts')
    args = parser.parse_args()
    rows = reconstruct(args.archives)
    report(rows)
    if args.write:
        with args.write.open('x', encoding='utf8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=(*KEYS, 'encounters'), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    else:
        require(read(TABLE) == [{k: str(v) for k, v in row.items()} for row in rows])


if __name__ == '__main__':
    main()
