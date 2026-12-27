"""Score the buffered replay at the unchanged 1 Hz deadlines."""
import argparse
from pathlib import Path

from . import yaw_buffer_trials as study
from .receiver_results import save
from .sparse_yaw_results import results


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder,study,('baseline','yaw','consensus','retain','strict')))
