"""Post-hoc review of filtering unsupported very weak proposals. Reuse track identities unchanged."""
from approach_report import base,summarize
from sitegeo import save_json,read_json
import range_score

from guarded_motion import retained

def check(src):
    source=src/'paired'
    dst=src/'guarded'
    dst.mkdir(exist_ok=True)
    save_json(dst/'plan.json',read_json(source/'plan.json'))
    data=read_json(source/'run.json')
    data['analysis']='Post-hoc filter on already computed detections. Costs are inherited.'
    save_json(dst/'run.json',data)
    for i in range(30):
        window=read_json(source/f'{i:02d}.json')
        for row in window['rows']:
            row['objects']=[o for o in row['objects'] if retained(o)]
        save_json(dst/f'{i:02d}.json',window)
    range_score.score(dst,src)
    save_json(dst/'comparison.json',summarize(src,'guarded'))

if __name__=='__main__':
    for src in (base/'transfer8000',base/'transfer0',base):
        check(src)
