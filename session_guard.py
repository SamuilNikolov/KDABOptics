"""Serialize local CLI labs and avoid touching an existing service's logs."""
import socket
import uuid
from pathlib import Path
from contextlib import contextmanager
from functools import wraps

class TrialCompletion:
    """Opt in only on offline capture trials, each with its own release signal."""
    def __init__(self):
        key=uuid.uuid4().hex
        folder=Path(__file__).resolve().parent/'Sim/Saved/TrialSignals'
        folder.mkdir(exist_ok=True,parents=True)
        self.marker=folder/(key+'.complete')
        self.option='-OpticsTrialKey='+key

    def finish(self,job,timeout):
        created=False
        try:
            if job.poll() is None:
                try:
                    self.marker.touch(exist_ok=False)
                    created=True
                except OSError:
                    # The independent wall clock limit remains in effect.
                    pass
            return job.wait(timeout=timeout)
        finally:
            if created and job.poll() is not None:self.marker.unlink(missing_ok=True)

@contextmanager
def claim():
    import msvcrt
    # A one-byte process lock protects startup before Unreal has opened its
    # own port. A leftover lock file is harmless after process exit.
    folder=Path(__file__).resolve().parent/'Sim/Saved'
    folder.mkdir(exist_ok=True,parents=True)
    with (folder/'KDABLab.lock').open('a+b') as owner:
        owner.seek(0)
        try:msvcrt.locking(owner.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as e:raise RuntimeError('An optics lab is already starting or running from this project') from e
        # Also check for an Editor instance or an older game winding down.
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as endpoint:
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                endpoint.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            try:endpoint.bind(('127.0.0.1',49008))
            except OSError as e:raise RuntimeError('The simulator already owns the local aircraft input port') from e
        yield

def one_session(func):
    @wraps(func)
    def invoke(*args,**kwargs):
        with claim():return func(*args,**kwargs)
    return invoke
