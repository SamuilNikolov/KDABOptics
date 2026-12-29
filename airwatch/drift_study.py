"""Freeze a matched KDAB ramp study using the measured rolling optical estimates."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import zlib

import numpy as np

from .anchor_comparison import write
from .distinct_reports import confirm
from .distinct_study import read
from .drift import AGES_MS, POLICIES, SEED, STARTS, cluster, measure, ramps
from .epoch_path_study import CLOCKS
from .field_scale import digest
from .frozen_pairs import create
from .moving_audit import px
from .path_fallback import vote
from .rolling_evidence import N, WINDOW, decode, marks

DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,offset_s REAL,
 burst_u REAL,kept TEXT,clustered TEXT,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,clock TEXT,loss TEXT,start_j INTEGER,
 hidden_ms INTEGER,rate_m_per_step INTEGER,plateau_m INTEGER,delta_m TEXT,
 UNIQUE(clock,loss,start_j,hidden_ms,rate_m_per_step,plateau_m));
CREATE TABLE traces(test INTEGER REFERENCES tests,id INTEGER REFERENCES takes,
 packet BLOB,consecutive BLOB,two_of_three BLOB,three_of_four BLOB,
 PRIMARY KEY(test,id)) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM traces JOIN tests USING(test) JOIN takes USING(id);
"""


def pack(array):
    if array.shape != (256,N-WINDOW+1) or not np.isin(array, [-1,0,1,2,3]).all():
        raise ValueError('bad trace')
    return zlib.compress(array.astype(np.int8).tobytes(), 1)


def unpack(blob):
    return np.frombuffer(zlib.decompress(blob), np.int8).reshape(256,N-WINDOW+1)


def input_data(db, src):
    takes = list(src.execute('SELECT * FROM takes ORDER BY id'))
    db.executemany('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)', takes)
    histories = list(src.execute('SELECT * FROM histories ORDER BY id,draw'))
    rows = list(src.execute("""SELECT id,draw,j,receipt_s,base_age_s,primary_s,aux_error_s,
                missing_draw,noise_m,kept,station_m,relative_s,speed_mps,reported_m,tick
                FROM packets ORDER BY id,draw,j"""))
    if (len(takes) != 15 or [h[:2] for h in histories] != [(k[0],d) for k in takes for d in range(256)]
            or [r[:3] for r in rows] != [(i,d,j) for i,d,_ in histories for j in range(N)]):
        raise ValueError('schedule mismatch')
    values = np.asarray([r[3:] for r in rows], float).reshape(len(histories),N,-1)
    t, base, primary, aux, missing, noise, keep, station, frame, speed, reported, tick = values.transpose(2,0,1)
    kept = keep.astype(bool)
    u = np.tile(np.random.default_rng(SEED).random(256), len(takes))
    burst = cluster(kept, u)
    np.testing.assert_array_equal(kept.sum(1), burst.sum(1))
    for a in (kept, burst):
        np.testing.assert_array_equal(a, np.tile(a[:256], (len(takes),1)))
    def bits(a):
        return ''.join('1' if b else '0' for b in a)
    db.executemany('INSERT INTO histories VALUES (?,?,?,?,?,?)',
                   ((*h,float(v),bits(m),bits(b)) for h,v,m,b in zip(histories,u,kept,burst,strict=True)))
    data = dict(receipt=t, base=base, primary=primary, aux=aux, missing=missing, noise=noise,
                station=station, frame=frame, speed=speed, reported=reported,
                eligible=np.isfinite(tick+station+frame+speed) & (speed>=8.))
    return takes, data, {'random':kept, 'burst':burst}


def report_position(takes, data, extra, axis):
    epoch = data['receipt'] - data['base'] - extra
    position = np.empty_like(epoch)
    for i, take in enumerate(takes):
        _,start,actor,point,_ = px.reference(take[3])
        if (start,actor) != (take[7],take[6]):
            raise ValueError('trajectory mismatch')
        s = slice(256*i,256*(i+1))
        position[s] = (point(start+epoch[s].ravel()) @ axis).reshape(256,N)
    return position + data['noise']


def run(a, db, stop, out):
    db.executescript(DDL)
    with read(a.source) as src, read(a.controls) as controls:
        def meta(handle):
            return {k:json.loads(v) for k,v in handle.execute('SELECT * FROM meta')}
        parent, ref, hashes = meta(src), meta(controls), meta(db)['hashes']
        if (parent['study'] != 'rolling_study_v1' or ref['study'] != 'distinct_reports_v1'
                or any(hashes[k] != ref['hashes'][k] for k in
                       ('source','transition_clock','rolling_evidence','distinct_reports'))
                or any(hashes[k] != parent['hashes'][k] for k in
                       ('flight','pixel_audit','moving_audit'))):
            raise ValueError('mismatched schedule or estimator')
        settings = dict(seed=SEED, encoding='zlib int8 [draw,decision] C order',
                        starts=STARTS, policies=POLICIES, hidden_ms=AGES_MS, clocks=CLOCKS)
        db.executemany('INSERT INTO meta VALUES (?,?)', [('parent',json.dumps(parent)),
                        ('settings',json.dumps(settings))])
        takes, x, patterns = input_data(db, src)
        axis = np.array(parent['settings']['axis'])
        for start in STARTS:
            for ms in AGES_MS:
                stop()
                extra = np.broadcast_to((np.arange(N) >= start)*(ms/1000.), x['base'].shape)
                report = report_position(takes, x, extra, axis)
                control = (start,ms)==(6,500)
                if control:
                    np.testing.assert_allclose(report, x['reported'], atol=1.e-8, rtol=0.)
                for clock in CLOCKS:
                    tag = marks(x['base'], extra, x['aux'], x['missing'], x['primary'], clock)
                    age = np.where(np.isfinite(tag), tag, x['primary']+.5)
                    width = np.where(np.isfinite(tag), .07, .57)
                    center = report - x['station'] + x['speed'] * (x['frame']+age)
                    radius = x['speed'] * width
                    for loss, keep in patterns.items():
                        stop()
                        interval = np.stack((center-radius, center+radius),axis=-1)
                        interval[~(x['eligible'] & keep)] = np.nan
                        for rate, plateau, delta in ramps(start):
                            case = dict(clock=clock, loss=loss, start_j=start, hidden_ms=ms,
                                        rate_m_per_step=rate, plateau_m=plateau)
                            idx = db.execute('INSERT INTO tests VALUES (NULL,?,?,?,?,?,?,?)',
                                (*case.values(),json.dumps(delta.tolist()))).lastrowid
                            packet = vote(interval,delta)
                            streams = {'packet':packet}
                            for name, params in POLICIES.items():
                                result = confirm(packet,*params)[0]
                                streams[name] = result
                                out.append(dict(**case, method=name,
                                    **measure(result,x['receipt'],start,delta)))
                            if control and loss=='random' and rate==0:
                                cols = 'packet_vote,consecutive,two_of_three,three_of_four'
                                rows = list(controls.execute('SELECT '+cols+""" FROM results
                                    WHERE clock=? AND event='stable' ORDER BY id,draw""", (clock,)))
                                for actual, frozen in zip(streams.values(),zip(*rows),strict=True):
                                    np.testing.assert_array_equal(actual, decode(frozen))
                            def batches():
                                for i, take in enumerate(takes):
                                    s = slice(256*i,256*(i+1))
                                    yield (idx,take[0],*(pack(v[s]) for v in streams.values()))
                            db.executemany('INSERT INTO traces VALUES (?,?,?,?,?,?)',batches())
                db.commit()
                print('Finished first change',start,'age ms',ms,flush=True)
        if (len(out)!=3648 or db.execute('SELECT count(*) FROM traces').fetchone()!=(18240,)):
            raise ValueError('incomplete comparisons')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source','controls','output','csv'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a = p.parse_args()
    proof = a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    files = dict(source=a.source, controls=a.controls, flight=Path(__file__).resolve().parents[1]/'flight.py')
    for k in ('drift','drift_study','rolling_evidence','path_fallback','distinct_reports','distinct_study',
              'epoch_path_study','moving_audit','pixel_audit','transition_clock','anchor_comparison','frozen_pairs'):
        files[k] = Path(__file__).with_name(k+'.py')
    out = []
    create(a,'drift_study_v1',files,lambda db,stop:run(a,db,stop,out))
    write(a.csv,out)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
