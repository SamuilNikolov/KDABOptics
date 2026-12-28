"""Versioned local measurements. No field imagery, flight records or machine paths in exports."""
from contextlib import contextmanager
import csv
from datetime import datetime,timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

SCHEMA=1
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE takes(
 id INTEGER PRIMARY KEY, capture TEXT NOT NULL, trajectory TEXT NOT NULL,
 aircraft TEXT NOT NULL, weather TEXT NOT NULL, detector TEXT NOT NULL,
 width_px INTEGER NOT NULL, frames_processed INTEGER NOT NULL, input_sha256 TEXT UNIQUE NOT NULL,
 camera_json TEXT NOT NULL, settings_json TEXT NOT NULL, seed_hex TEXT NOT NULL);
CREATE TABLE states(
 take_id INTEGER REFERENCES takes, tick INTEGER, t_s REAL NOT NULL, status TEXT NOT NULL,
 predicted_type TEXT,
 truth_e_m REAL,truth_n_m REAL,truth_u_m REAL,truth_ve_mps REAL,truth_vn_mps REAL,truth_vu_mps REAL,
 estimated_e_m REAL,estimated_n_m REAL,estimated_u_m REAL,
 estimated_ve_mps REAL,estimated_vn_mps REAL,estimated_vu_mps REAL,
 along_error_m REAL, horizontal_error_m REAL, height_error_m REAL, along_speed_error_mps REAL,
 PRIMARY KEY(take_id,tick)) WITHOUT ROWID;
CREATE TABLE observations(
 take_id INTEGER, draw INTEGER, packet INTEGER, tick INTEGER NOT NULL,
 snapshot_s REAL NOT NULL, delivered INTEGER NOT NULL, status TEXT NOT NULL,
 age_true_s REAL NOT NULL, exposure_minus_snapshot_s REAL NOT NULL,
 frame_reading_s REAL NOT NULL, age_reading_s REAL NOT NULL, change_reading_s REAL NOT NULL,
 noise_e_m REAL NOT NULL,noise_n_m REAL NOT NULL,noise_u_m REAL NOT NULL,
 report_minus_image_m REAL, optical_forward_mps REAL,
 FOREIGN KEY(take_id,tick) REFERENCES states,
 PRIMARY KEY(take_id,draw,packet)) WITHOUT ROWID;
CREATE TABLE outcomes(
 take_id INTEGER REFERENCES takes, draw INTEGER, method TEXT, onset TEXT, shift_m INTEGER,
 lower_m REAL, upper_m REAL,
 decision TEXT NOT NULL CHECK(decision IN ('missing','unsupported','conflict','unresolved','inside','ahead','behind')),
 CHECK((lower_m IS NULL AND upper_m IS NULL AND decision IN ('missing','unsupported','conflict'))
    OR (lower_m IS NOT NULL AND upper_m IS NOT NULL AND lower_m<=upper_m
       AND decision IN ('unresolved','inside','ahead','behind'))),
 PRIMARY KEY(take_id,draw,method,onset,shift_m)) WITHOUT ROWID;
CREATE TABLE field_frames(clip TEXT, frame INTEGER, video_s REAL NOT NULL,
 PRIMARY KEY(clip,frame)) WITHOUT ROWID;
CREATE TABLE field_sources(clip TEXT, channel TEXT, input_sha256 TEXT NOT NULL,
 units_json TEXT NOT NULL, PRIMARY KEY(clip,channel)) WITHOUT ROWID;
CREATE TABLE field_measurements(clip TEXT, frame INTEGER, channel TEXT,
 values_json TEXT NOT NULL, FOREIGN KEY(clip,frame) REFERENCES field_frames,
 FOREIGN KEY(clip,channel) REFERENCES field_sources,
 PRIMARY KEY(clip,frame,channel)) WITHOUT ROWID;
CREATE VIEW paired AS
 SELECT t.capture,t.trajectory,t.aircraft,t.weather,t.detector,t.seed_hex,
        o.*,CASE WHEN o.decision IN ('missing','unsupported','conflict') THEN 0 ELSE 1 END AS usable,
        CASE WHEN o.shift_m=0 THEN o.decision IN ('ahead','behind') END AS false_alert,
        CASE WHEN o.shift_m<0 THEN o.decision='behind'
             WHEN o.shift_m>0 THEN o.decision='ahead' END AS correct_direction
 FROM outcomes o JOIN takes t ON t.id=o.take_id;
CREATE VIEW samples AS
 SELECT t.capture,t.trajectory,t.aircraft,t.weather,t.detector,o.*,s.t_s,s.predicted_type,
        s.along_error_m,s.horizontal_error_m,s.height_error_m,s.along_speed_error_mps
 FROM observations o JOIN takes t ON t.id=o.take_id
 JOIN states s ON s.take_id=o.take_id AND s.tick=o.tick;
"""


def encode(x):
    return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':'))


def insert(db,table,rows):
    if table not in ('metadata','takes','observations','states','outcomes','field_frames',
                     'field_sources','field_measurements'):
        raise ValueError('unknown table')
    size=len(db.execute(f'PRAGMA table_info({table})').fetchall())
    db.executemany(f"INSERT INTO {table} VALUES ({','.join('?'*size)})",rows)


def validate(db):
    if (db.execute('PRAGMA integrity_check').fetchone()!=('ok',)
            or db.execute('PRAGMA foreign_key_check').fetchone() is not None):
        raise ValueError('database integrity')
    for query in (
        "SELECT 1 FROM states WHERE (status='missing')!=(estimated_e_m IS NULL)",
        'SELECT 1 FROM observations GROUP BY take_id,draw HAVING count(*)!=10',
        'SELECT 1 FROM outcomes GROUP BY take_id,draw HAVING count(*)!=49',
        'SELECT 1 FROM states GROUP BY take_id HAVING count(*)!=131',
        "SELECT 1 FROM observations WHERE (status='dropped')!=(delivered=0)",
        'SELECT 1 FROM takes t WHERE (SELECT count(*) FROM states WHERE take_id=t.id)!=131',
        'SELECT 1 FROM takes t WHERE (SELECT count(*) FROM observations WHERE take_id=t.id)!=2560',
        'SELECT 1 FROM takes t WHERE (SELECT count(*) FROM outcomes WHERE take_id=t.id)!=12544'):
        if db.execute(query).fetchone():
            raise ValueError(query)


@contextmanager
def create(path,metadata):
    """Publish a new database only after complete inserts and integrity checks."""
    path=Path(path)
    if path.exists():
        raise FileExistsError(path)
    with TemporaryDirectory(dir=path.parent) as tmp:
        local=Path(tmp)/'records.sqlite'
        db=sqlite3.connect(local)
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute(f'PRAGMA user_version={SCHEMA}')
            db.executescript(DDL)
            insert(db,'metadata',[(k,encode(v)) for k,v in metadata.items()])
            insert(db,'metadata',[('created_utc',encode(datetime.now(timezone.utc).isoformat()))])
            yield db
            validate(db)
            db.commit()
        finally:
            db.close()
        # Keep the new database on its original volume and never replace a previous run.
        if path.exists():
            raise FileExistsError(path)
        local.rename(path)


def add_field(db,clip,times,channels):
    """Join each selected channel to the local video clock. No UTC assumption."""
    if (not clip or not len(times) or not all(isfinite(v) for v in times)
            or any(b<=a for a,b in zip(times,times[1:]))):
        raise ValueError('expected ordered frame times')
    insert(db,'field_frames',[(clip,n,float(v)) for n,v in enumerate(times)])
    for channel,path,frame_key,time_key,units in channels:
        source=Path(path).read_bytes()
        rows=list(csv.DictReader(source.decode('utf-8-sig').splitlines(),strict=True))
        if not rows or not channel:
            raise ValueError('empty field channel')
        insert(db,'field_sources',[(clip,channel,sha256(source).hexdigest(),encode(units))])
        items=[]
        for row in rows:
            ix=float(row.pop(frame_key))
            stamp=float(row.pop(time_key))
            if (not ix.is_integer() or ix<0 or ix>=len(times) or not isfinite(stamp)
                    or abs(stamp-times[int(ix)])>.00051 or set(row)!=set(units) or None in row.values()):
                raise ValueError('field data do not match the supplied frames or schema')
            raw={k:(None if v=='' else v if units[k]=='label' else float(v)) for k,v in row.items()}
            items.append((clip,int(ix),channel,encode(raw)))
        insert(db,'field_measurements',items)
