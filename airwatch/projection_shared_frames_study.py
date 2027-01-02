"""Join the two previous comparisons by recording, history and exposure in memory."""
import argparse
from collections import Counter
import csv
from pathlib import Path

import numpy as np

from .distinct_study import read as archive
from .projection_frame_support_study import unpack
from .projection_shared_frames import COLUMNS, TABLE, USES, WINDOWS, read, require, summarize
from .projection_vector_first_study import checked_archives
from .projection_vector_overlap import flags, validation
from .projection_vector_overlap_study import exposures, verify, visit


def collect(keys, slots, present, large):
    """Count use within each recording before dropping all exposure and history keys."""
    patterns, uses = Counter(), Counter()
    individual = [Counter() for _ in COLUMNS]
    for key, frames, mask, big in zip(keys, slots, present, large, strict=True):
        validation(key)
        require(big.shape == (3,) and mask.shape == frames.shape == (12,))
        require((mask.reshape(3, 4).sum(axis=1)[big] >= 2).all())
        cutoff = '-'
        lateral = frames[mask & big.repeat(4)]
        require(len(lateral) == len(set(lateral)) and (lateral >= 0).all())
        individual[0].update(lateral)
        if all(flags(key)):
            require(len(set(key[::4])) == 1)
            cutoff = key[0]
            prefix, decision = exposures(cutoff, frames, mask)
            individual[1].update(prefix)
            individual[2].update(decision)
            common = set(prefix).intersection(lateral)
            require(common == (set(decision) if big[(int(cutoff)-6)//4] else set()))
            individual[3].update(common)
        patterns[cutoff, *(str(int(v)) for v in big)] += 1
    for s in set(individual[0]) | set(individual[1]):
        uses[tuple(c[s] for c in individual)] += 1
    return patterns, uses


def reconstruct(root):
    histories, exposures_used, locations = Counter(), Counter(), Counter()
    usable = warned = 0
    with (checked_archives(root) as (dbs, views, stop),
          archive(root/'projection-anchors-v1.sqlite') as anchors,
          archive(root/'pixel-clock-v1.sqlite') as radio):
        verify(dbs, views, anchors, radio, root)
        clause = " WHERE id=? AND clock='shared' AND axis='control' AND shift=0"
        for view, passage, *_ in views:
            stop()
            keys, slots, keep = visit(dbs, anchors, radio, view, passage)
            mask, z, signed = dbs[3].execute('SELECT mask,z_m,signed_m FROM measurements'+clause, (view,)).fetchone()
            expected = (unpack(mask, 'u1', 96, 3)[..., None] & [1, 2, 4, 8]) != 0
            require(np.array_equal(keep, expected.reshape(96, 12)))
            size = expected.sum(axis=-1)
            x = unpack(signed, '<f8', 96, 3)
            require(np.array_equal(np.isfinite(x), size >= 2))
            raw = unpack(z, '<f8', 96, 3, 4)
            np.testing.assert_allclose(x[size >= 2], (-np.nansum(raw, axis=2)/np.maximum(1, size))[size >= 2],
                                       rtol=0., atol=1e-8)
            delta, = dbs[0].execute('SELECT delta FROM trials'+clause, (view,)).fetchone()
            warning = np.linalg.norm(unpack(delta, '<f8', 96, 3, 2), axis=-1) >= 5
            big = np.abs(x) >= 25.
            require(not (big & ~warning).any())
            usable += int((size >= 2).sum())
            warned += int(warning.sum())
            triple = any(all(flags(k)) for k in keys)
            locations.update(large=int(big.any()), triple=int(triple), common=int(big.any() and triple))
            cells, uses = collect(keys, slots, keep, big)
            histories.update(cells)
            exposures_used.update(uses)
    require(usable == 11102 and warned == 756)
    require(locations['large'] == locations['triple'] == 1)
    require(bool(locations['common']) == any(k[0] != '-' and '1' in k[1:] for k in histories))

    def export(counter, names):
        return [dict(zip(names, key, strict=True), count=n) for key, n in sorted(counter.items())]
    return export(histories, ('cutoff', *WINDOWS)), export(exposures_used, COLUMNS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh folder for two anonymous frequency tables')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    print(dict(summarize(*data)))
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, USES), data, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            require(read(name) == [{k: str(v) for k, v in row.items()} for row in rows])


if __name__ == '__main__':
    main()
