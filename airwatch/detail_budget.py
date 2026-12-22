"""Optical sampling and storage bounds for one centered rectilinear detail camera."""
import math


def budget(edge,fov,plate):
    """The fixed extra degree in OpticsDisplay.cpp dilutes the source samples."""
    if (type(edge)!=int or edge<=0 or edge%16 or type(plate)!=int or plate<=0
            or not 0<fov<=22):
        raise ValueError('expected 16:9 gate, square source and narrow lens')
    coverage = math.tan(math.radians(fov/2))/math.tan(math.radians((fov+1)/2))
    # Sensor atlas is float16 RGBA. Each static and moving color+depth plate
    # is float32 RGBA. Readback is one BGRA8 square per delivered frame.
    return dict(edge=edge,fov=fov,plate=plate,gate_samples=round(plate*coverage,2),
                source_per_pixel=round(plate*coverage/edge,4),
                min_plate_64=math.ceil(edge/coverage/64)*64,
                two_plates_mib=round(2*plate**2*16/2**20,2),
                atlas_mib=round(6*edge**2*8/2**20,2),
                one_eye_mib=round(edge**2*8/2**20,2),
                copy_mib_s_30=round(30*edge**2*4/2**20,2))


if __name__=='__main__':
    for edge,plate in [(1280,2048),(1920,2048),(1920,2240),(3840,4096),(3840,4480)]:
        for fov in (8.,6.5):
            print(budget(edge,fov,plate))
