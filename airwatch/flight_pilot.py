"""Acquire an engineering flyby in the local offscreen player. No classifier or radio."""
import argparse
import ctypes
import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import time
from types import SimpleNamespace

import cv2
import numpy as np
import psutil

from optics import axes
from sitegeo import ROOT, llh
from .novel_motion import FPS, PILOT, TIMES, flight, matches, optical_metadata, point_camera
from .pixel_capture import Trial, aperture, stations
from .reserve_protocol import digest, write_once


def reserves(launch=False):
    """Leave disk space for the host and guard physical and committed memory separately."""
    if shutil.disk_usage(ROOT).free < (17.5 if launch else 17.15)*1024**3:
        raise InterruptedError('disk reserve')
    if psutil.virtual_memory().available < (1024 if launch else 384)*1024**2:
        raise InterruptedError('physical memory reserve')
    if hasattr(ctypes, 'windll'):
        class Memory(ctypes.Structure):
            _fields_ = [('size', ctypes.c_ulong), ('load', ctypes.c_ulong)]+[
                (s, ctypes.c_ulonglong) for s in ('ram', 'free', 'commit', 'remaining', 'v', 'u', 'x')]
        state = Memory()
        state.size = ctypes.sizeof(state)
        if (not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state))
                or state.remaining < (6. if launch else 1.)*1024**3):
            raise InterruptedError('commit reserve')


def files():
    sources = ('airwatch/novel_motion.py', 'airwatch/flight_pilot.py', 'airwatch/pixel_capture.py',
               'session_guard.py', 'stream.py', 'weather_studio.py', 'tower_weather.py', 'bridge.py',
               'studio_profile.py', 'optics.py', 'sitegeo.py', 'Sim/KDABOptics.uproject',
               'Sim/Binaries/Win64/UnrealEditor-KDABOptics.dll',
               'Sim/Binaries/Win64/UnrealEditor-OpticsImaging.dll')
    return {k: digest(ROOT/k) for k in sources}


def valid_camera(meta, eye, heading, pitch, fov):
    c = meta['cameras']['cam0']
    desired = axes(heading, pitch)
    actual = np.asarray([c[k] for k in ('forward', 'right', 'up')])
    return (meta.get('active_sensors') == 1 and meta['edge'] == 1280
            and meta['settled'] and meta.get('site_settled', True) and c.get('height') == 720
            and c.get('projection') == 1 and c.get('fit') == 1 and abs(c['fov']-fov) < .0001
            and np.linalg.norm(np.subtract(c['enu'], eye)) < .025 and np.max(abs(actual-desired)) < .003)


class Flyby(Trial):
    def __init__(self, path, stop, spec, eye, sky):
        super().__init__(path, None, sky)
        self.stop, self.spec, self.eye = stop, spec, np.asarray(eye, float)
        self.position, self.velocity, self.attitude = flight(spec, stations()[0])
        self.heading, self.pitch = point_camera(self.eye, self.position)

    def flags(self, args):
        # The local capture process owns this stream. No optical inference is run here.
        return super().flags(args)+['-OpticsStreamTruth']

    def configure(self, sub, packets, profile):
        import studio_profile
        import tower_weather as weather
        stamps = [self.send(kind, key, **data) for kind, key, data in packets[:3]]
        self.send('response', 'cam0', **studio_profile.camera_response(True))
        lon, lat, height = map(float, llh(self.eye))
        self.send('replay', 'fleet', seconds=self.spec.start_s, rate=0.)
        self.send('rig', 'rig', lon=lon, lat=lat, h=height, heading=self.heading, pitch=0., roll=0.)
        self.send('camera', 'cam0', forward=0., right=0., up=0., heading=0., pitch=self.pitch, roll=0.)
        self.send('lens', 'cam0', ev=packets[3][2]['ev'], fov=self.spec.fov_deg)
        self.send('format', 'cam0', projection=1, fit=1, aspect=16./9., fov=self.spec.fov_deg)
        end = time.monotonic()+40.
        stable = 0
        while stable < 12:
            self.stop()
            m = sub.read(10., first_eye_only=True).meta
            if m.get('rejected'):
                raise ValueError('rejected camera control')
            ready = valid_camera(m, self.eye, self.heading, self.pitch, self.spec.fov_deg)
            stable = stable+1 if ready and weather.acknowledged(profile, m, stamps) else 0
            if time.monotonic() > end:
                camera = m['cameras']['cam0']
                print('Last field, fit, height and clock', camera.get('fov'), camera.get('fit'),
                      camera.get('height'), m.get('time_s'), flush=True)
                raise TimeoutError('camera or weather did not settle')
        return stamps, m

    def place(self, i, scene):
        lon, lat, h = map(float, llh(self.position[i]))
        heading, pitch, roll = map(float, self.attitude[i])
        # Each seek clears the previous override. Send one target state at the
        # new instant, so that no wall-clock interpolation is possible.
        seek = self.send('replay', 'fleet', seconds=scene, rate=0.)
        pose = self.send('truth', self.spec.actor, lon=lon, lat=lat, h=h,
                         heading=heading, pitch=pitch, roll=roll)
        self.send('animation', self.spec.actor, gear=self.spec.gear, rpm=self.spec.rpm)
        return seek, pose

    def exposure(self, sub, i, scene):
        seek, pose = self.place(i, scene)
        end = time.monotonic()+8.
        ready = 0
        while ready < 2:
            self.stop()
            if time.monotonic() > end:
                raise TimeoutError('unconfirmed exposure at slot '+str(i))
            frame = sub.read(6., first_eye_only=True)
            stable = matches(frame.meta, self.spec.actor, seek, pose, scene, self.position[i],
                             self.attitude[i], self.spec.gear, self.spec.rpm)
            ready = ready+1 if stable else 0
        return frame, seek, pose

    def capture(self, sub, args):
        import tower_weather as weather
        self.stop()
        start = time.monotonic()
        profile = weather.recipe(self.weather)
        stamps, first = self.configure(sub, weather.packets(profile), profile)
        camera = first['cameras']['cam0']
        lut = weather.response(profile)
        target = self.path/'optical'
        target.mkdir()
        index = []
        print('Calibrated, starting independent pose checks', flush=True)
        with (target/'frames.mjpg').open('xb') as images, (self.path/'reference.local.jsonl').open('x') as log:
            for i, t in enumerate(TIMES):
                self.stop()
                scene = self.spec.start_s+float(t)
                frame, seek, pose = self.exposure(sub, i, scene)
                m = frame.meta
                if (not weather.acknowledged(profile, m, stamps)
                        or not valid_camera(m, self.eye, self.heading, self.pitch, self.spec.fov_deg)
                        or optical_metadata(1280, camera, []) != optical_metadata(1280, m['cameras']['cam0'], [])):
                    raise ValueError('camera or weather changed during capture')
                bgr = weather.apply_response(aperture(frame.bgr, m), lut)
                ok, jpg = cv2.imencode('.jpg', bgr, [cv2.IMWRITE_JPEG_QUALITY, 96])
                if not ok:
                    raise RuntimeError('frame encoding failed')
                index.append([i, images.tell(), len(jpg), frame.serial])
                images.write(jpg)
                ref = dict(slot=i, serial=frame.serial, captured=frame.captured, published=frame.published,
                           received=frame.received, seek=seek, pose_time=pose, requested_s=scene,
                           enu=self.position[i].tolist(), velocity=self.velocity[i].tolist(),
                           hpr=self.attitude[i].tolist(), frame=m['frame'], time_s=m['time_s'],
                           poses=m['poses'], aircraft=m['aircraft'])
                log.write(json.dumps(ref, allow_nan=False, separators=(',', ':'))+'\n')
                if i % 60 == 0:
                    print('Verified slot', i, 'in', round(time.monotonic()-start, 1), 's', flush=True)
        write_once(target/'capture.json', optical_metadata(1280, camera, index))
        write_once(self.path/'scene.local.json', dict(camera=camera, weather=first['weather'],
                   precipitation=first['precipitation'], nominal_hz=FPS, duration_s=time.monotonic()-start))


def record(output, until, stop_dirs, spec, eye, sky, protocol):
    import bridge
    import weather_studio as studio

    def stop():
        if (datetime.now(timezone.utc)+timedelta(seconds=150) >= until or
                any((folder/'STOP').exists() for folder in (output, output.parent, *stop_dirs))):
            raise InterruptedError('stop requested or deadline approaching')
        reserves()

    if until.tzinfo is None or datetime.now(timezone.utc)+timedelta(minutes=14) >= until:
        raise ValueError('need a deadline with UTC offset and room for startup and shutdown')
    if output.exists() or not output.resolve().is_relative_to((ROOT/'Results').resolve()):
        raise ValueError('fresh private results directory required')
    stop()
    reserves(launch=True)
    cv2.setNumThreads(1)
    job = Flyby(output, stop, spec, eye, sky)
    output.mkdir(parents=True)
    setup = dict(protocol=protocol, spec=asdict(spec), sky=sky, eye=job.eye.tolist(),
                 heading=job.heading, pitch=job.pitch, hashes=files())
    write_once(output/'request.local.json', setup)
    studio.output = output
    bridge.limits['fov'] = (4, 240)
    opts = SimpleNamespace(mode='view', edge=1280, cube=1024, grid=2, hz=30, cap=30, field=8.,
                           low_lag=True, detail=True, subject=None, active=1, light_check=False,
                           hybrid=False, seconds=250, start=spec.start_s)
    studio.run(opts, job)
    stop()
    if files() != setup['hashes']:
        raise ValueError('capture implementation changed during trial')
    names = ('request.local.json', 'scene.local.json', 'reference.local.jsonl',
             'optical/capture.json', 'optical/frames.mjpg')
    write_once(output/'complete.local.json', {k: digest(output/k) for k in names})
    print('Completed private acquisition', datetime.now(timezone.utc).isoformat(), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--until', type=datetime.fromisoformat, required=True)
    p.add_argument('--stop-dir', type=Path, action='append', default=[])
    a = p.parse_args()
    record(a.output, a.until, a.stop_dir, PILOT, stations()[0], 'high-noon', 'flyby_pilot_v1')
