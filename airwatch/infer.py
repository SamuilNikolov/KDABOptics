"""Visual-only detail inference. Nothing in this module reads replay or report data."""
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from .images import Sweep, SCALES, extract, fill_batch, fill_grouped, detail_patch
from .recordings import WORK, MODELS

DEFAULT = Path(__file__).with_name('detail.onnx')


class Network:
    """Fixed batch, no resizing or conversion of the surrounding scene on the accelerator."""
    def __init__(self, path=None, backend='auto', *, grouped=False):
        self.grouped = grouped
        path = Path(path) if path else DEFAULT if DEFAULT.exists() else WORK/'detail.onnx'
        if backend=='auto':
            backend = 'cpu' if find_spec('onnxruntime') else 'opencv'
        self.backend = backend
        if backend=='opencv':
            self.net = cv2.dnn.readNetFromONNX(np.fromfile(path,dtype=np.uint8))
            self.providers = ['OpenCV']
        else:
            import onnxruntime as ort
            if backend not in ['coreml','cpu','cuda']:
                raise ValueError(backend)
            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            options.inter_op_num_threads = 1
            options.add_session_config_entry('session.intra_op.allow_spinning','0')
            providers = ['CPUExecutionProvider']
            if backend!='cpu':
                name = {'coreml':'CoreMLExecutionProvider','cuda':'CUDAExecutionProvider'}[backend]
                if name not in ort.get_available_providers():
                    raise RuntimeError(f'{name} unavailable. Choose cpu or opencv.')
                providers.insert(0, (name,{'ModelFormat':'MLProgram','MLComputeUnits':'ALL',
                                           'RequireStaticInputShapes':'1'}) if backend=='coreml' else name)
            self.net = ort.InferenceSession(str(path),options,providers=providers)
            self.providers = self.net.get_providers()
            if self.providers[0] != (name if backend!='cpu' else 'CPUExecutionProvider'):
                raise RuntimeError('requested provider failed to initialize')
        self.buf = np.zeros((8,2,56,96),'f')

    def __call__(self, patches):
        return self._batches(patches,None)

    def _batches(self, patches, planes):
        results = []
        for start in range(0,len(patches),len(self.buf)):
            sample = patches[start:start+len(self.buf)]
            if planes is None:
                self.buf[:len(sample)] = sample
            else:
                prepare = fill_grouped if self.grouped else fill_batch
                prepare(self.buf,planes,sample)
            if self.backend=='opencv':
                self.net.setInput(self.buf)
                out = self.net.forward()
            else:
                out = self.net.run(None,{'patches':self.buf})[0]
            results.append(out[:len(sample)].copy())
        if len(results)==1:
            return results[0]
        return np.concatenate(results) if results else np.empty((0,15),'f')


def classify_windows(net,planes,params):
    if type(net) is Network:
        return net._batches(params,planes)
    # Keep support for alternate backends implementing only the callable interface.
    return net([extract(planes,*p) for p in params])


@dataclass
class Box:
    center: np.ndarray
    anchor: np.ndarray
    width: float
    height: float
    prob: np.ndarray
    orientation: np.ndarray

    def distance(self, other):
        return np.linalg.norm((self.center-other.center)*[1,2]) / max(self.width,other.width)


def decode(params, rows):
    scores = np.exp(rows[:,:6]-rows[:,:6].max(axis=1,keepdims=True))
    scores /= scores.sum(axis=1,keepdims=True)
    for (x,y,w),row,score in zip(params, rows[:,6:], scores):
        if not np.isfinite(row).all() or score[0]>.60:
            continue
        span = float(np.exp(np.clip(row[4]/4,-.65,.65))*w)
        yield Box(np.array([x,y])+w*row[:2]/8,np.array([x,y])+w*row[2:4]/6,
                  span,float(np.exp(np.clip(row[5]/2,-1.,1.))*span/4),
                  score[1:], row[6:]*[12.,6.,7.]+[0,3,0])


def fuse(boxes):
    w = np.maximum(.02,[b.prob.sum() for b in boxes])**3
    w /= w.sum()
    def avg(attr):
        return np.dot(w, [getattr(b,attr) for b in boxes])
    return Box(*map(avg,('center','anchor','width','height','prob','orientation')))


def refine_anchors(search,image,tracks,mode):
    """One extra eight-window batch. Keep centers, widths and type features frozen."""
    boxes = [tr.history[-1][1] for tr in tracks[:4]]
    if not boxes:
        return 0
    params = [(*b.center,b.width*s) for b in boxes for s in (.90,1.12)]
    if mode=='control':
        scale = search.scale
        params_in = [((x+.5)*scale-.5,(y+.5)*scale-.5,w*scale) for x,y,w in params]
        patches = [extract(search.planes,*p) for p in params_in]
    elif mode=='native':
        patches = [detail_patch(image,search.planes[1],search.scale,*p) for p in params]
    else:
        raise ValueError('unknown anchor mode')
    rows = search.net(patches)
    changed = 0
    for i,box in enumerate(boxes):
        pair = slice(2*i,2*i+2)
        votes = list(decode(params[pair],rows[pair]))
        if len(votes)!=2 or not all(b.prob.sum()>.65 and b.distance(box)<.18 and
                                    np.linalg.norm(b.anchor-box.anchor)<.15*box.width for b in votes):
            continue
        if np.linalg.norm(votes[0].anchor-votes[1].anchor)>.08*box.width:
            continue
        box.anchor = (votes[0].anchor+votes[1].anchor)*.5
        changed += 1
    return changed


def search_image(image,scale):
    """At exact 3:1 reduction every linear sample is already a pixel center."""
    if scale==1.:
        return image
    method = cv2.INTER_LINEAR
    if scale==1/3 and image.shape[:2]==(2160,3840) and image.dtype==np.uint8:
        method = cv2.INTER_NEAREST_EXACT
    return cv2.resize(image,None,fx=scale,fy=scale,interpolation=method)


class DetailDetector:
    def __init__(self, net, scale=1., mode='basic', *, reference_sweep=False):
        if reference_sweep and (mode!='rank' or scale!=1.):
            raise ValueError('reference sweep requires native resolution and rank mode')
        self.net = net
        self.scale = scale
        self.reference_sweep = reference_sweep
        self.sweep = Sweep(mode)

    def detect(self, image, t):
        image = search_image(image,self.scale)
        search = self.sweep.update(image,t)
        self.planes = self.sweep.raw if self.sweep.raw is not None else search
        if search is None:
            return []
        planes = self.planes if self.sweep.mode in ('rank','slow','slow_search') else search
        responsive = self.sweep.mode!='basic'
        scales = (45,64,96,144,216,324) if responsive else SCALES
        if self.reference_sweep and image.shape[1]!=1280:
            # Rank peaks at the reference resolution. Both network passes and
            # outline sampling still use the original native-resolution planes.
            h,w = search[1].shape
            sx = w/1280
            residual = cv2.resize(search[1],(1280,max(1,round(h/sx))),interpolation=cv2.INTER_AREA)
            sy = h/residual.shape[0]
            peaks = self.sweep.peaks(residual,limit=5,sensitive=True)
            points = [((x+.5)*sx-.5,(y+.5)*sy-.5) for x,y in peaks]
            scales = tuple(width*sx for width in scales)
        else:
            points = self.sweep.peaks(search[1],limit=5,sensitive=responsive)
        params = [(*p,w) for p in points for w in scales]
        if not params:
            return []
        rows = classify_windows(self.net,planes,params)
        found = sorted(decode(params,rows),key=lambda b:-b.prob.sum())
        clusters = []
        for box in found:
            group = next((g for g in clusters if g[0].distance(box)<.32),None)
            if group is None:
                clusters.append([box])
            else:
                group.append(box)
        estimates = [fuse(c) for c in clusters if c[0].prob.sum()>.65]
        if not estimates:
            return []
        # Second look around the estimated centre at native sensor detail.
        redo = [(b.center[0],b.center[1],b.width*s) for b in estimates[:4] for s in (.90,1.12)]
        for box in decode(redo,classify_windows(self.net,planes,redo)):
            group = min(clusters,key=lambda c:c[0].distance(box))
            if group[0].distance(box)<.30:
                group.extend([box,box])
        output = [fuse(g) for g in clusters if g[0].prob.sum()>.65 and len(g)>=3]
        if self.scale!=1.:
            for b in output:
                b.center = (b.center+.5)/self.scale-.5
                b.anchor = (b.anchor+.5)/self.scale-.5
                b.width /= self.scale
                b.height /= self.scale
        return output


class Track:
    def __init__(self, ident):
        self.ident = ident
        self.history = []

    def push(self, t, box):
        self.history.append((t,box))
        while self.history[0][0]<t-3.:
            self.history.pop(0)

    def cost(self, t, box):
        stamp,last = self.history[-1]
        dt = t-stamp
        loc = last.center
        if len(self.history)>2:
            prev,b = self.history[-min(6,len(self.history))]
            loc = loc+(last.center-b.center)*min(2.,dt/(stamp-prev))
        d = np.linalg.norm((loc-box.center)*[1,1.4])/last.width
        ratio = abs(np.log(box.width/last.width))
        if d>.28+dt*1.5 or ratio>.65:
            return 1e4
        return d+.35*ratio

    def distribution(self):
        now = self.history[-1][0]
        scores = np.stack([b.prob for t,b in self.history if t>now-1.2])
        return scores.mean(axis=0)


def gap_matches(tracks,boxes,last,t,*,limit=.45):
    """Associate isolated detections across a short camera outage, never an ordinary miss."""
    if last is None or not .35<=t-last<=limit or not boxes:
        return []
    # Only use uninterrupted, recent image motion. Do not consult type or report data.
    pairs = []
    for tr in tracks:
        if tr.history[-1][0]!=last:
            continue
        recent = [(s,b) for s,b in tr.history if s>=last-.6]
        if len(recent)<8 or last-recent[0][0]<.3:
            continue
        times = np.array([s-last for s,b in recent])
        if np.max(np.diff(times))>.1:
            continue
        centers = np.stack([b.center for s,b in recent])
        width = np.median([b.width for s,b in recent])
        offsets = times-times.mean()
        velocity = (offsets@centers)/(offsets@offsets)
        origin = centers.mean(axis=0)-times.mean()*velocity
        err = np.linalg.norm(centers-origin-times[:,None]*velocity,axis=1)
        if np.percentile(err,90)>.06*width:
            continue
        projected = origin+(t-last)*velocity
        candidates = [i for i,b in enumerate(boxes)
                      if np.linalg.norm(b.center-projected)<.4*width]
        if len(candidates)!=1:
            continue
        i, = candidates
        b = boxes[i]
        if (b.prob.sum()<.73 or abs(np.log(b.width/width))>.2
                or np.linalg.norm((b.center-projected)*[1,1.4])>.15*width):
            continue
        # A competing track, even one too short to fit, makes this association unsafe.
        if any(other is not tr and other.cost(t,b)<1e3 for other in tracks):
            continue
        pairs.append((tr,i))
    return [(tr,i) for tr,i in pairs if sum(j==i for _,j in pairs)==1]


class Tracker:
    def __init__(self,*,bridge_gaps=False,retry_gap=False):
        if retry_gap and not bridge_gaps:
            raise ValueError('retry requires gap association')
        self.tracks = []
        self.counter = 0
        self.bridge_gaps = bridge_gaps
        self.retry_gap = retry_gap
        self.pending = None
        self.last = None

    def step(self,t,boxes):
        linked = gap_matches(self.tracks,boxes,self.last,t) if self.bridge_gaps else []
        if self.retry_gap and self.last is not None:
            # A long interruption can leave the first residual exactly zero.
            # Keep one private attempt, with no prediction on the empty frame.
            pending,self.pending = self.pending,None
            if pending and 0<t-self.last<=.067 and not self.tracks:
                origin,tracks = pending
                linked = gap_matches(tracks,boxes,origin,t,limit=.50)
            if not boxes and self.tracks and .35<=t-self.last<=.45:
                self.pending = self.last,self.tracks
        self.last = t
        self.tracks = [tr for tr in self.tracks if 0<t-tr.history[-1][0]<.35]
        unmatched = set(range(len(boxes)))
        if self.tracks and boxes:
            cost = np.array([[tr.cost(t,b) for b in boxes] for tr in self.tracks])
            for i,j in zip(*linear_sum_assignment(cost)):
                if cost[i,j]<1e3:
                    self.tracks[i].push(t,boxes[j])
                    unmatched.remove(j)
        # A gap of at least 350 ms expired all previous tracks in the normal assignment.
        for tr,i in linked:
            tr.push(t,boxes[i])
            self.tracks.append(tr)
            unmatched.remove(i)
        for i in sorted(unmatched):
            if boxes[i].prob.sum()<.73:
                continue
            self.counter += 1
            tr = Track(self.counter)
            tr.push(t,boxes[i])
            self.tracks.append(tr)
        return [tr for tr in self.tracks if len(tr.history)>=3 and tr.history[-1][0]==t]
