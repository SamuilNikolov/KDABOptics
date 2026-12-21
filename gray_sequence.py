"""Lossless per-clip optical input store. No report, position or identity fields."""
import struct,zlib
import numpy as np
from pathlib import Path

# Plane order is the live 3 by 2 atlas. Successive differences are modulo 256.
class Writer:
    def __init__(self,path,edge):
        self.path=Path(path)
        self.edge=edge
        self.last=None
        self.count=0
    def __enter__(self):
        self.file=self.path.with_suffix('.part').open('wb')
        self.file.write(struct.pack('<8sII',b'KDGRAY01',self.edge,0))
        return self
    def append(self,gray):
        assert gray.shape==(self.edge*2,self.edge*3) and gray.dtype==np.uint8
        data=gray if self.last is None else gray-self.last
        compressed=zlib.compress(data,1)
        crc=zlib.crc32(gray)
        self.file.write(struct.pack('<II',len(compressed),crc))
        self.file.write(compressed)
        self.last=gray
        self.count+=1
        return crc
    def __exit__(self,kind,err,tb):
        try:
            if kind is None:
                self.file.seek(12)
                self.file.write(struct.pack('<I',self.count))
        finally:self.file.close()
        if kind is None:self.path.with_suffix('.part').replace(self.path)

def read(path):
    with Path(path).open('rb') as f:
        magic,edge,n=struct.unpack('<8sII',f.read(16))
        if magic!=b'KDGRAY01' or not 64<=edge<=1536 or not 1<=n<=256:raise ValueError('invalid gray sequence parameters')
        size=6*edge*edge
        prior=None
        for _ in range(n):
            length,crc=struct.unpack('<II',f.read(8))
            if not 0<length<size*2:raise ValueError('invalid frame size')
            decoder=zlib.decompressobj()
            raw=decoder.decompress(f.read(length),size+1)
            if not decoder.eof or decoder.unused_data or len(raw)!=size:raise ValueError('invalid compressed image')
            data=np.frombuffer(raw,np.uint8).reshape((2*edge,3*edge))
            prior=data if prior is None else prior+data
            if zlib.crc32(prior)!=crc:raise ValueError('inconsistent image')
            prior.flags.writeable=False
            yield prior
        if f.read(1):raise ValueError('unexpected additional data')
