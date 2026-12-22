"""Read the sensor area only. Labels are generated separately for scoring and offline training."""
import csv
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import cv2
import numpy as np

from optics import lens_from_record
from sitegeo import ROOT

STORE = ROOT / 'Results' / 'Overnight'
WORK = ROOT / 'Results' / 'Recognition'
MODELS = ('C172P','DA42','DA62','A320neo','B739')
SPAN = np.array([10.9728, 13.55, 14.60, 35.8, 35.8])


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def prefetch_one(frames):
    """Overlap the next file read with the current step. Never skip or read two ahead."""
    end = object()
    try:
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='video-reader') as pool:
            pending = pool.submit(next,frames,end)
            while (item := pending.result()) is not end:
                pending = pool.submit(next,frames,end)
                yield item
                del item
    finally:
        # On a short replay, finish any outstanding read before closing its generator.
        close = getattr(frames,'close',None)
        if close is not None:
            close()


class Recording:
    def __init__(self, directory):
        self.path = Path(directory)
        meta = read(self.path / 'trial.json')
        film = read(self.path / 'film.json')
        records = dict(edge=meta['edge'], cameras=meta['lenses'])
        self.lenses = {i:lens_from_record(records, i, True) for i in film['camera_indices']}
        self.windows = {}
        if len(self.lenses) == 1:
            eye, lens = next(iter(self.lenses.items()))
            self.windows[eye] = (0,0,lens.w,lens.h)
        elif self.path.parent.name.startswith('M4_') and film['camera_indices']==[0,1]:
            # M4 left detail cell only. Match rooftop_trials.Film's pixel-centred resize.
            cam = records['cameras']['cam0'].copy()
            if (meta['edge'],cam['height'],cam['projection']) != (1280,720,1):
                raise ValueError('unrecognized M4 layout')
            scale = 944/1280
            cam.update(cx=(cam['cx']+.5)*scale-.5,cy=(cam['cy']+.5)*scale-.5,
                       height=531,f_px=cam['f_px']*scale)
            self.lenses = {0:lens_from_record(dict(edge=944,cameras={'cam0':cam}),0,True)}
            self.windows[0] = (16,96,944,531)
        else:
            # The renderer packs six eyes with gutters. Only the active apertures carry pixels.
            cases = read(ROOT / 'docs/metrics/camera_records.json')['cases']
            row = next(c for c in cases if c['run']==self.path.parent.name)
            for c in row['cameras']:
                self.windows[c['eye']] = tuple(c[k] for k in ('video_x','video_y','width','height'))
        with (self.path / 'timestamps.csv').open(encoding='utf-8-sig') as f:
            lookup = {int(float(r['serial'])):r for r in csv.DictReader(f)}
        self.serials = film['serials']
        self.times = np.array([float(lookup[s]['capture']) for s in self.serials])
        self.scene = np.array([float(lookup[s]['scene_s']) for s in self.serials])
        self.fps = film['output_fps']

    def frames(self, step=1, *, single_decoder=False, decoder_threads=None):
        if step<1:
            raise ValueError('step must be positive')
        if decoder_threads is not None and (single_decoder or type(decoder_threads)!=int or
                                            not 1<=decoder_threads<=4):
            raise ValueError('request one to four decoder threads or the legacy single decoder')
        threads = 1 if single_decoder else decoder_threads
        source = str(self.path / 'Live.mp4')
        # Bound the decoded frame pool during large, serial offline comparisons.
        cap = (cv2.VideoCapture(source,cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,threads])
               if threads is not None else cv2.VideoCapture(source))
        if not cap.isOpened():
            raise OSError(self.path)
        try:
            for i in range(len(self.serials)):
                if not cap.grab():
                    raise IOError(f'early end at frame {i}')
                if i % step:
                    continue
                ok, frame = cap.retrieve()
                if not ok:
                    raise IOError(i)
                yield i, frame
        finally:
            cap.release()

    def crop(self, frame, eye=0):
        x,y,w,h = self.windows[eye]
        if x<0 or y<0 or x+w>frame.shape[1] or y+h>frame.shape[0]:
            raise ValueError('video dimensions do not match sensor layout')
        return frame[y:y+h,x:x+w]


def evaluation_labels(rec, eye=0, *, actor=None, fleet=None, hull=None):
    """Never called in recognition. Project each underlying exposure, including held frames."""
    from flight import Fleet
    from passage_fit import envelope
    from optics import axes
    name = actor if actor is not None else read(rec.path/'trial.json')['actor']
    state = (Fleet().at(rec.scene) if fleet is None else fleet)[name]
    lens = rec.lenses[eye]
    pos = state[:,:3]
    delta = pos-lens.eye
    rot = np.stack([axes(*a) for a in state[:,3:]])
    if hull is None:
        hull = envelope(name)
    verts = hull @ rot + pos[:,None,:]
    px, good = lens.project(verts)
    anchor, _ = lens.project(pos)
    low, high = px.min(1), px.max(1)
    distance = np.linalg.norm(delta,axis=1)
    bearing = np.degrees(np.arctan2(delta[:,0],delta[:,1]))
    return dict(model=name, state=state, center=(low+high)/2, size=high-low, anchor=anchor,
                distance=distance, visible=good.all(1), partial=good.any(1),
                aspect=(state[:,3]-bearing)%360-180,
                scale=SPAN[MODELS.index(name)]*lens.f/distance)
