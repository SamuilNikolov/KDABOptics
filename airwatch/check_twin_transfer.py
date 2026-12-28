"""Verify archived trial denominators across the camera comparisons."""
import csv
from pathlib import Path


def table(folder,name,keys):
    with (folder/('transfer_'+name+'.csv')).open(encoding='utf8',newline='') as f:
        rows=list(csv.DictReader(f))
    index={(r['shot'],r['sky'],*(r[k] for k in keys)):r for r in rows}
    if len(index)!=len(rows):
        raise ValueError('duplicate treatment')
    return index


def check(folder):
    motion=table(folder,'stereo_opening_motion',('mode','aged'))
    votes=table(folder,'joint_pair',('mode','rule'))
    confirm=table(folder,'stereo_confirmation',('rule',))
    wing=table(folder,'wing_trials',('mode',))
    veto=table(folder,'pair_labels',('eye','rule'))
    tables=[(votes,420,4),(confirm,420,4),(wing,480,6),(veto,480,6)]
    for rows,n,k in tables:
        if len(rows)!=9*k:
            raise ValueError('incomplete sample')
        for row in rows.values():
            good,bad,missing,paired,near=[int(row[k]) for k in (
                'correct','wrong','withheld' if 'withheld' in row else 'abstained','paired','near')]
            if (not 0<=good<=near<=paired<=n or min(bad,missing)<0
                    or good+bad+missing!=paired or int(row['slots'])!=n
                    or int(row.get('unpaired',n-paired))!=n-paired):
                raise ValueError('invalid classification partition')
    if len(motion)!=36:
        raise ValueError('incomplete motion results')
    for shot in ('twin42','twin62','jet739'):
        for sky in ('high-noon','cold-front','backlight'):
            key=shot,sky
            base=votes[key+('joint','upper')]
            for metric in ('correct','wrong','withheld','paired','near'):
                if base[metric]!=confirm[key+('visual',)][metric]:
                    raise ValueError('baseline disagreement')
            for metric in ('correct','wrong'):
                v=[int(confirm[key+(m,)][metric]) for m in ('visual','conflict','require','stable')]
                if v!=sorted(v,reverse=True):
                    raise ValueError('confirmation gained predictions')
            for eye in ('0','1'):
                for rule in ('upper','strict'):
                    for metric in ('correct','wrong'):
                        if int(veto[key+(eye,rule)][metric])>int(veto[key+(eye,'raw')][metric]):
                            raise ValueError('class veto gained predictions')
            for mode in ('original','joint'):
                fresh,aged=[motion[key+(mode,k)] for k in ('0','1')]
                for k in ('queries','solved','wrong_queries','trials','scored','wrong_trials'):
                    if fresh[k]!=aged[k]:
                        raise ValueError('age changed the association or motion support')
                for r in (fresh,aged):
                    if (not 0<=int(r['wrong_queries'])<=int(r['solved'])<=116
                            or int(r['queries'])!=131 or int(r['trials'])!=256
                            or not 0<=int(r['false_controls'])<=int(r['scored'])<=256
                            or not 0<=int(r['accurate_shifts'])<=2*int(r['scored'])):
                        raise ValueError('incorrect motion denominators')
    return sum(len(t) for t,_,_ in tables)+len(motion)


if __name__=='__main__':
    print(check(Path(__file__).resolve().parents[1]/'docs/metrics'),'rows checked')
