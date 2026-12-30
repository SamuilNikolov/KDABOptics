"""Compare fixed-camera measurements across five archived render and exposure settings."""
import json

import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS, GRID
from .projection_encounter import CUT, code_blocks
from .projection_sky import ARMS, PROFILES, SKIES, compare
from .report_projection import LOCK, MIN_COUNT
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,ev REAL,status TEXT,top INTEGER,second INTEGER,present BLOB,slots BLOB,reason BLOB,
 masks BLOB,codes BLOB,UNIQUE(profile,config,sky));
"""


def record(src, encounters, radio, vec, i, passage, config, profile, sig, seed, sky, camera,
           status, top, second, present):
    details = vec.execute("""SELECT config,profile,sky,seed,source,aircraft,start_s
        FROM takes WHERE id=? AND rig='fixed'""", (i,)).fetchone()
    identity = radio.execute('SELECT aircraft,start_s,kept FROM passages WHERE id=?', (passage,)).fetchone()
    link = radio.execute("SELECT passage,model,sky,source FROM takes WHERE id=? AND rig='fixed'", (i,)).fetchone()
    if (not details or not identity or details[:5] != (config, profile, sky, seed, sig)
            or details[5:] != identity[:2] or link != (passage, profile, sky, sig)):
        raise ValueError('incompatible recording or report schedule')
    grid = vec.execute('SELECT t_s FROM targets WHERE config=? ORDER BY tick', (config,)).fetchall()
    np.testing.assert_allclose(np.ravel(grid), GRID, atol=1e-7, rtol=0.)
    lens = json.loads(camera)
    ev = lens['cameras']['cam0'].pop('ev')
    if not np.isfinite(ev):
        raise ValueError('missing exposure')
    expected = 'empty' if not top else 'short' if top < MIN_COUNT else 'ambiguous' if top == second else 'used'
    if status != expected or not 0 <= second <= top <= LOCK:
        raise ValueError('prefix mismatch')
    frames = unpack(present, (480,), 'u1')
    s, r = src.execute("SELECT slots,reason FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
    times = unpack(s, (DRAWS, 12), '<i2')
    reason = unpack(r, times.shape, 'u1')
    ok = times >= 0
    if (np.any(times[ok] < LOCK) or np.any(times[ok] >= len(frames)) or not frames[times[ok]].all()
            or np.any(ok != (reason == 0)) or np.any((reason != 1) != unpack(identity[2], times.shape, 'u1'))):
        raise ValueError('inconsistent exposures or dropped reports')
    codes = []
    for axis, offset in ARMS:
        key = (i, axis, offset)
        a, b = src.execute("""SELECT pairs,delta FROM trials WHERE id=? AND clock='shared'
            AND axis=? AND shift=?""", key).fetchone()
        c, d = encounters.execute("""SELECT mask,code FROM blocks WHERE id=? AND clock='shared'
            AND axis=? AND shift=?""", key).fetchone()
        mask = unpack(a, (DRAWS, 3), 'u1')
        code = code_blocks(mask, unpack(b, (*mask.shape, 2), '<f8'))
        if not codes:
            common = mask
        np.testing.assert_array_equal(common, mask)
        np.testing.assert_array_equal(mask, unpack(c, mask.shape, 'u1'))
        np.testing.assert_array_equal(code, unpack(d, code.shape, 'u1'))
        codes.append(code)
    data = (i, passage, config, profile, sig, seed, sky, ev, status, top, second, present,
            s, r, pack(common, 'u1'), pack(codes, 'u1'))
    return data, (lens, passage, seed, *identity[:2])


def panel(db, cells):
    """Rows are settings. Columns are ordered configurations to compare within each row."""
    masks, codes, slots, status, groups, seeds = [], [], [], [], [], []
    for cell in cells:
        m, c, t, z = [], [], [], []
        for column, i in enumerate(cell):
            passage, seed, lock, x, y, s = db.execute(
                'SELECT passage,seed,status,masks,codes,slots FROM views WHERE id=?', (i,)).fetchone()
            m.append(unpack(x, (DRAWS, 3), 'u1'))
            c.append(unpack(y, (len(ARMS), DRAWS, 3), 'u1'))
            t.append(unpack(s, (DRAWS, 12), '<i2'))
            z.append(lock)
            if not masks:
                groups.append(passage)
                seeds.append(seed)
            elif (passage, seed) != (groups[column], seeds[column]):
                raise ValueError('unpaired passage')
        masks.append(m)
        codes.append(np.stack(c, axis=1))
        slots.append(t)
        status.append(z)
    if len(set(groups)) != 9 or len(set(seeds)) != 5:
        raise ValueError('incomplete passages')
    return tuple(np.asarray(x) for x in (masks, codes, slots, status, groups, seeds))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as src, read(a.encounters) as encounters,
          read(a.clock) as radio, read(a.vectors) as vec):
        prior = inherit(db, encounters, 'projection_encounter_v1',
                        dict(arms=ARMS, skies=SKIES, profiles=PROFILES, clock='shared', cut=CUT,
                             shape=[len(ARMS), DRAWS, 3], codes=['missing', 'quiet', 'warning'],
                             slots='30 Hz index', masks='chronological low bit first', numpy=np.__version__),
                        ('source', 'projection_encounter', 'projection_encounter_study', 'report_projection',
                         'report_projection_study', 'pixel_clock', 'projection_terms', 'projection_anchors',
                         'turn_study'))
        hashes = meta(db)['hashes']
        original = meta(src)
        if (original['study'] != 'report_projection_v1' or prior['settings']['cut'] != CUT
                or original['hashes']['source'] != hashes['clock']
                or original['hashes']['vectors'] != hashes['vectors']):
            raise ValueError('different clock or trajectory')
        base, exposures, images, ids = {}, {}, {}, {}
        for args in src.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera,
                status,top,second,available FROM views ORDER BY id"""):
            stop()
            data, match = record(src, encounters, radio, vec, *args)
            i, _, config, profile, sig, _, sky, ev = data[:8]
            if (match != base.setdefault(config, match) or ev != exposures.setdefault(sky, ev)
                    or (sig, data[11]) != images.setdefault((config, sky), (sig, data[11]))):
                raise ValueError('mismatched lens, exposure or camera source')
            ids[profile, sky, config] = i
            db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', data)
        if (len(base) != 11 or len(ids) != 110 or len(set(x[0] for x in images.values())) != 55
                or set(exposures) != set(SKIES)):
            raise ValueError('incomplete set of recordings')
        for profile in PROFILES:
            stop()
            cells = [[ids[profile, sky, config] for config in sorted(base)] for sky in SKIES]
            for k, row in compare(*panel(db, cells)):
                sky = SKIES[k]
                rows.append(dict(profile=profile, clock='shared', sky=sky, ev=round(exposures[sky], 6), **row))
        if len(rows) != len(ARMS)*len(SKIES)*len(PROFILES):
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_sky_v1', ('source', 'encounters', 'clock', 'vectors'),
            ('projection_sky', 'projection_sky_study', 'projection_encounter', 'projection_encounter_study',
             'projection_terms', 'projection_anchors', 'report_projection', 'report_projection_study',
             'pixel_clock', 'turn_study'), run)
