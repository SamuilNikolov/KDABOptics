"""Cross-check large unshifted estimates and incorrect lateral signs by window."""
from collections import Counter
import math
import struct
import zlib

from .distinct_study import read
from .trial_archive import execute, inherit


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,sky TEXT,profile TEXT,signature TEXT);
CREATE TABLE overlaps(id INTEGER REFERENCES views,clock TEXT,shift INTEGER,history INTEGER,block INTEGER,
 mask INTEGER,large INTEGER,wrong INTEGER,warned INTEGER,sign_fixed INTEGER,reference_large INTEGER,
 PRIMARY KEY(id,clock,shift,history,block)) WITHOUT ROWID;
"""


def joint(mask, code, control, shifted, ref, ref_shifted, shift):
    """The control and shift must be evaluated on exactly the same reports."""
    if shift not in (-25, 25) or not 0 <= mask <= 15 or code not in (0, 1, 2):
        raise ValueError('invalid comparison')
    values = (control, shifted, ref, ref_shifted)
    if mask.bit_count() < 2:
        if code or not all(math.isnan(x) for x in values):
            raise ValueError('unexpected measurement')
        return None
    if not code or not all(math.isfinite(x) for x in values):
        raise ValueError('paired estimate unavailable')
    large = abs(control) >= 25.
    wrong = shifted*shift < 0.
    return large, wrong, code == 2, wrong and ref_shifted*shift > 0., abs(ref) >= 25.


def summary(profile, clock, shift, obs):
    """Count repeated optical and reporting evidence without identifying the records."""
    tab = Counter()
    takes, passages, histories, blocks, exposures = set(), set(), set(), set(), set()
    for i, g, j, b, slots, flags in obs:
        large, wrong, warned, fixed, ref_large = flags
        tab['paired'] += 1
        tab['wrong'] += wrong
        tab['large'] += large
        tab['both'] += large and wrong
        tab['wrong_corrected'] += fixed
        tab['large_warned'] += large and warned
        tab['large_removed'] += large and not ref_large
        if large:
            if len(slots) < 2 or min(slots) < 0 or len(slots) != len(set(slots)):
                raise ValueError('missing or duplicated contributing exposure')
            takes.add(i)
            passages.add(g)
            histories.add((i, j))
            blocks.add((i, b))
            exposures.update((i, s) for s in slots)
            tab['uses'] += len(slots)
    return dict(profile=profile, clock=clock, shift_m=shift, scheduled=15840, paired=tab['paired'],
                large=tab['large'], large_warned=tab['large_warned'], large_removed=tab['large_removed'],
                wrong=tab['wrong'], wrong_corrected=tab['wrong_corrected'], both=tab['both'],
                large_passages=len(passages), large_recordings=len(takes), large_histories=len(histories),
                large_blocks=len(blocks), large_exposure_uses=tab['uses'], large_distinct_exposures=len(exposures))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.paired) as source, read(a.anchors) as anchors:
        inherit(db, source, 'projection_display_reference_v1',
                dict(large_m=25., units='m', thresholds_inclusive=True),
                ('anchors', 'projection_display_reference', 'projection_display_reference_study'))
        views = source.execute('SELECT * FROM views ORDER BY id').fetchall()
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
        for profile in ('guarded', 'bundled'):
            chosen = [v for v in views if v[4] == profile]
            if len(chosen) != 55 or len({v[1] for v in chosen}) != 9:
                raise ValueError('unknown panel')
            for clock in ('shared', 'receipt', 'nominal', 'late100'):
                for shift in (-25, 25):
                    stop()
                    items = []
                    for i, g, *_ in chosen:
                        key = i, clock
                        data = anchors.execute('SELECT slots FROM exposures WHERE id=? AND clock=?', key).fetchone()
                        slots = struct.unpack('<1152h', zlib.decompress(data[0]))

                        def arm(axis, m):
                            mask, code, x, y = source.execute(
                                'SELECT mask,measured_code,measured_m,reference_m FROM windows '
                                'WHERE id=? AND clock=? AND axis=? AND shift=?', (*key, axis, m)).fetchone()
                            values = [struct.unpack('<288d', zlib.decompress(v)) for v in (x, y)]
                            return zlib.decompress(mask), zlib.decompress(code), *values

                        mask, code, control, ref = arm('control', 0)
                        other, _, moved, exact = arm('right', shift)
                        if mask != other or len(mask) != 288 or len(code) != 288:
                            raise ValueError('membership changed')
                        for k, bits in enumerate(mask):
                            flags = joint(bits, code[k], control[k], moved[k], ref[k], exact[k], shift)
                            if flags is None:
                                continue
                            j, b = divmod(k, 3)
                            used = tuple(slots[4*k+r] for r in range(4) if bits & (1 << r))
                            items.append((i, g, j, b, used, flags))
                            if flags[0] or flags[1]:
                                db.execute('INSERT INTO overlaps VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                           (i, clock, shift, j, b, bits, *flags))
                    rows.append(summary(profile, clock, shift, items))
                db.commit()


if __name__ == '__main__':
    execute(__doc__, 'projection_display_overlap_v1', ('paired', 'anchors'),
            ('projection_display_overlap', 'projection_display_reference',
             'projection_display_reference_study'), run)
