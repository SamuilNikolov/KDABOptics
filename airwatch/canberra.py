"""Independent sparse image-only check of one licensed Canberra landing."""
import argparse
import csv
import json
from pathlib import Path
import sys

from .footage_score import score
from .primary_score import verify
from .primary_support import filtered


DIGEST = 'b3dfb376dffe26d5f930042d0804bf4aef525022f146b81e657603c38f1aaf5c'
# Manual xyxy, native 1280x720, frame indices start at zero. Marked without predictions.
# Omit 270, 870, 1050 and 1110 for major occlusion. See docs/FOOTAGE.md.
BOXES = {
    30:(662,329,693,343),90:(692,320,727,336),150:(708,315,744,334),
    210:(697,320,738,340),330:(687,331,762,353),390:(689,323,775,355),
    450:(744,309,842,345),510:(781,313,888,369),570:(768,344,889,407),
    630:(676,349,815,398),690:(579,315,750,379),750:(518,291,734,374),
    810:(509,284,801,387),930:(418,288,716,403),990:(378,277,629,380)}
LABELS = {i:('sky' if i<210 else 'terrain' if i<690 else 'ground','B737 family',box)
          for i,box in BOXES.items()}


def load(folder,model):
    path = folder/f'cbr-{model}.jsonl'
    with path.open(encoding='utf8') as source:
        rows = list(map(json.loads,source))
    stats = json.loads((folder/f'cbr-{model}-stats.json').read_bytes())
    key = verify(rows,stats)
    if key[0]!=DIGEST or key[1]!=[1280,720]:
        raise ValueError('not the annotated original')
    return key,rows,stats


def study(folder):
    reference,source,_ = load(folder,'primary')
    for method in ('primary','supported','pan','treeline'):
        key,rows,stats = load(folder,method)
        if key!=reference:
            raise ValueError('timestamps changed')
        if method=='supported' and list(filtered(source,'previous'))!=rows:
            raise ValueError('inconsistent support replay')
        for cut in (.5,.25):
            for group,data in score(rows,LABELS,cut).items():
                yield dict(method=method,iou=cut,group=group,targets=data['frames'],
                           localized=data['localized'],missed=data['miss'],unmatched=data['unmatched'],
                           sampled=len(rows),elapsed_s=round(stats['elapsed_s'],3))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    results = list(study(p.parse_args().folder))
    writer = csv.DictWriter(sys.stdout,fieldnames=list(results[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(results)
