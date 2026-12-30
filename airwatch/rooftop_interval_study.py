"""Verify the arbitrary-timestamp solver on archived image-time assignments, without positions."""
from collections import Counter

import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS, RECEIPTS
from .projection_interval import RATE, WIDE
from .report_projection import CLOCKS, FPS, LOCK, MAX_GAP
from .rooftop_interval import partition
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE boundaries(id INTEGER REFERENCES views,clock TEXT,pieces BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def verify(times, requests, receipts, reference):
    """Match each complete selection and retain a grid representative for each region."""
    regions = partition(times, requests, receipts, lock=LOCK*RATE//FPS,
                        tolerance=round(MAX_GAP*RATE), start=WIDE[0], end=WIDE[-1])
    selected = {}
    pieces = []
    for r in regions:
        frames = tuple(-1 if j is None or j == -1 else times[j]*FPS//RATE for j in r.slots)
        low, high = r.left4, r.right4
        if low != high:
            low += 1
            high -= 1
        first, last = (low+3)//4, high//4
        if first > last:
            raise ValueError('archived grid omits a region')
        pieces.append((r.left4, r.right4, first))
        for tick in range(first, last+1):
            if tick in selected:
                raise ValueError('overlapping intervals')
            selected[tick] = frames
    if tuple(selected) != WIDE or list(selected.values()) != reference:
        raise ValueError('different selections')
    return pieces


def replay(original, radio, source, row, name):
    i, passage = row[:2]
    frames = original.execute('SELECT slot FROM observations WHERE id=? ORDER BY slot', (i,)).fetchall()
    times = tuple(slot*RATE//FPS for slot, in frames)
    age, kept = radio.execute("""SELECT age_s,kept FROM clocks JOIN passages ON passage=passages.id
                             WHERE passage=? AND scenario=? AND arm=?""", (passage, *CLOCKS[name])).fetchone()
    age = unpack(age, (DRAWS, 12), '<f8')
    kept = unpack(kept, age.shape, 'u1')
    if not np.allclose(age*RATE, np.rint(age*RATE), rtol=0., atol=1e-10) or (kept > 1).any():
        raise ValueError('bad timing units')
    a, b = source.execute('SELECT slots,reason FROM comparisons WHERE id=? AND clock=?', (i, name)).fetchone()
    chosen = unpack(a, (len(WIDE), DRAWS, 12), '<i2')
    reason = unpack(b, chosen.shape, 'u1')
    if not np.array_equal(chosen >= 0, reason == 0) or not np.all((reason == 1) == (kept == 0)):
        raise ValueError('missing reports changed')
    receipts = tuple(int(v*RATE) for v in RECEIPTS)
    targets = np.rint((RECEIPTS-age)*RATE).astype(int).tolist()
    pieces = []
    for j in range(DRAWS):
        q = tuple(t if k else None for t, k in zip(targets[j], kept[j], strict=True))
        ref = list(map(tuple, chosen[:, j].tolist()))
        for region in verify(times, q, receipts, ref):
            pieces.append((j, *region))
    return pieces, Counter(replays=DRAWS, regions=len(pieces), assignments=chosen.size,
                           dropped=int((reason == 1).sum()), paired=int((chosen >= 0).sum()),
                           unmatched=int((reason > 1).sum()), differences=0)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.original) as original, read(a.clock) as radio, read(a.source) as source:
        parent = inherit(db, source, 'projection_interval_v1',
                         dict(ticks_per_s=RATE, offsets=WIDE, quarter_ticks=True, tolerance_s=MAX_GAP,
                              region_fields=('draw', 'left4', 'right4', 'tick')),
                         ('original', 'clock', 'projection_interval', 'report_projection',
                          'pixel_clock', 'turn_study'))
        if (parent['settings']['offsets'] != list(WIDE) or parent['settings']['ticks_per_s'] != RATE
                or RATE != 240 or FPS != 30 or MAX_GAP != .05 or LOCK != 60):
            raise ValueError('different archived timing experiment')
        for profile in ('guarded', 'bundled'):
            views = source.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            if len(views) != 55 or len({v[1] for v in views}) != 9:
                raise ValueError('wrong view panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', views)
            for name in ('shared', 'late100'):
                total = Counter()
                for row in views:
                    stop()
                    pieces, counts = replay(original, radio, source, row, name)
                    total.update(counts)
                    db.execute('INSERT INTO boundaries VALUES (?,?,?)', (row[0], name, pack(pieces, '<i2')))
                rows.append(dict(profile=profile, clock=name, **total))
                db.commit()
                print('Verified', profile, name, flush=True)


if __name__ == '__main__':
    execute(__doc__, 'rooftop_interval_v1', ('source', 'clock', 'original'),
            ('rooftop_interval', 'rooftop_interval_study', 'projection_interval', 'report_projection',
             'pixel_clock', 'turn_study'), run)
