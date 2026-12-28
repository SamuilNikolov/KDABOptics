"""Join paired-model replays to matched 1 Hz histories and measured service times."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .analysis_export import capture,metadata
from .analysis_store import create
from .moving_audit import px,schedule
from .paired_models import PROFILES,verify
from .reserve_protocol import identifier,digest

PAIR_TABLES="""
CREATE TABLE source_pairs(
 pair_id INTEGER NOT NULL, input_sha256 TEXT NOT NULL,
 take_id INTEGER UNIQUE NOT NULL REFERENCES takes, profile TEXT NOT NULL,
 run_order INTEGER NOT NULL CHECK(run_order IN (1,2)),
 PRIMARY KEY(pair_id,profile), UNIQUE(input_sha256,profile), UNIQUE(pair_id,run_order));
CREATE TABLE service(
 take_id INTEGER NOT NULL REFERENCES takes, slot INTEGER NOT NULL, registered INTEGER NOT NULL,
 registration_s REAL, first_camera_s REAL, second_camera_s REAL, association_s REAL,
 service_s REAL NOT NULL, fifo_delay_s REAL NOT NULL,
 PRIMARY KEY(take_id,slot)) WITHOUT ROWID;
CREATE VIEW matched_states AS
 SELECT a.pair_id,t.weather,t.trajectory,t.aircraft,x.tick,x.t_s,
        x.status AS baseline,y.status AS candidate,
        x.predicted_type AS baseline_type,y.predicted_type AS candidate_type,
        x.along_error_m AS baseline_m,y.along_error_m AS candidate_m,
        x.height_error_m AS baseline_height_m,y.height_error_m AS candidate_height_m,
        x.along_speed_error_mps AS baseline_speed_mps,y.along_speed_error_mps AS candidate_speed_mps
 FROM source_pairs a JOIN source_pairs b USING(pair_id)
 JOIN takes t ON a.take_id=t.id
 JOIN states x ON a.take_id=x.take_id
 JOIN states y ON b.take_id=y.take_id AND y.tick=x.tick
 WHERE a.profile='bundled' AND b.profile='guarded';
CREATE VIEW matched_decisions AS
 SELECT a.pair_id,t.weather,t.trajectory,t.aircraft,x.draw,x.method,x.onset,x.shift_m,
        x.decision AS baseline,y.decision AS candidate,
        x.lower_m AS baseline_lo_m,x.upper_m AS baseline_hi_m,
        y.lower_m AS candidate_lo_m,y.upper_m AS candidate_hi_m
 FROM source_pairs a JOIN source_pairs b USING(pair_id)
 JOIN takes t ON a.take_id=t.id
 JOIN outcomes x ON a.take_id=x.take_id
 JOIN outcomes y ON b.take_id=y.take_id AND y.draw=x.draw AND y.method=x.method
   AND y.onset=x.onset AND y.shift_m=x.shift_m
 WHERE a.profile='bundled' AND b.profile='guarded';
"""


def load_pair(db,path,pair_id,config,axis):
    identity=json.loads((path/'pair.json').read_text())
    expected=list(PROFILES if pair_id%2 else reversed(PROFILES))
    if identity['config_sha256']!=identifier(config) or identity['order']!=expected:
        raise ValueError('configuration or execution order changed')
    records=[]
    for profile in PROFILES:
        folder=path/profile
        if ((folder/'complete').read_text()!='registered/'+profile
                or digest(folder/'motion.json')!=identity['outputs'][profile]):
            raise ValueError('incomplete or modified model output')
        records.append(json.loads((folder/'motion.json').read_text()))
    verify(*records)
    for n,(profile,record) in enumerate(zip(PROFILES,records)):
        take=2*pair_id-1+n
        capture(db,take,path/profile,axis,pair_name=path.name)
        db.execute('INSERT INTO source_pairs VALUES (?,?,?,?,?)',
                   (pair_id,identity['input_sha256'],take,profile,expected.index(profile)+1))
        samples=record['samples']
        timing=schedule(samples)
        costs=np.array([row['seconds'] for row in samples])
        if costs.shape!=(len(samples),5) or not np.isfinite(costs).all() or np.min(costs)<0.:
            raise ValueError('invalid service times')
        db.executemany('INSERT INTO service VALUES (?,?,?,?,?,?,?,?,?)',
                       ((take,row['slot'],int(row['available']),*map(float,parts),float(delay))
                        for row,parts,delay in zip(samples,costs,timing[:,-1]-timing[:,2],strict=True)))


def audit(db,n):
    if (db.execute('SELECT count(*) FROM matched_states').fetchone()[0]!=n*131
            or db.execute('SELECT count(*) FROM matched_decisions').fetchone()[0]!=n*12544):
        raise ValueError('unmatched states or decisions')
    if db.execute("""
      SELECT 1 FROM source_pairs a JOIN source_pairs b USING(pair_id)
      JOIN observations x ON a.take_id=x.take_id
      JOIN observations y ON b.take_id=y.take_id AND y.draw=x.draw AND y.packet=x.packet
      WHERE a.profile='bundled' AND b.profile='guarded'
      AND (x.tick,x.snapshot_s,x.delivered,x.age_true_s,x.frame_reading_s,x.age_reading_s,
           x.change_reading_s,x.noise_e_m,x.noise_n_m,x.noise_u_m)
       != (y.tick,y.snapshot_s,y.delivered,y.age_true_s,y.frame_reading_s,y.age_reading_s,
           y.change_reading_s,y.noise_e_m,y.noise_n_m,y.noise_u_m) LIMIT 1""").fetchone():
        raise ValueError('unmatched perturbations')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    config=json.loads((a.folder/'manifest.json').read_text())
    pairs=sorted([path.parent for path in a.folder.glob('*/pair.json')],key=lambda x:identifier(x.name))
    if (a.output.suffix!='.sqlite' or not pairs or config['order_sha256']!=identifier([x.name for x in pairs])
            or (a.until is not None and a.until.tzinfo is None)):
        p.error('need all configured pairs, an output .sqlite file and an offset on any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [a.output.parent,a.folder,*a.stop_dir])
                or (a.until is not None and datetime.now(timezone.utc)>=a.until)):
            raise InterruptedError('stopped')
    axis=px.pair.basis()[0]
    info=metadata(axis)
    info.update(study='paired_models_v1',model_weight_hash=config['model_sha256'],replay=config)
    info['implementation_sha256']['paired_store']=digest(Path(__file__))
    with create(a.output,info) as db:
        db.executescript(PAIR_TABLES)
        for i,path in enumerate(pairs,1):
            stop()
            load_pair(db,path,i,config,axis)
            print(i,'/',len(pairs),flush=True)
        stop()
        audit(db,len(pairs))


if __name__=='__main__':
    main()
