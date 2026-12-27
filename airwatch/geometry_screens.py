"""Exploratory camera feature ablations. Never reads reserved confirmation rows."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import coherence as model
from . import coherence_report as report
from . import coherence_run as run
from . import geometry_control as geometry


def refit(fit,cal,fields):
    # Remove a feature family before training and at inference, with the same
    # calibration profiles and class balancing as the primary experiment.
    data = fit.copy()
    for key in fields:
        data[...,run.FIELDS.index(key)] = 0.
    classifier = model.learn(data)
    def score(obs):
        return classifier.score(dict(obs,**{k:np.zeros_like(obs[k]) for k in fields}))
    controls = cal[:,:,0]
    cut = model.cutoff(score(model.inputs(controls)),model.field(controls,'active')>0)
    return score,cut


def train(folder):
    run.verify(folder)
    fit = report.pool(report.load(folder,0,run.FIT_END),0)
    cal = report.pool(report.load(folder,run.FIT_END,run.CAL_END),0)
    trained = model.train(fit,cal)
    trained['no_lever'] = refit(fit,cal,['lever'])
    trained['no_geometry'] = refit(fit,cal,['lever','information','coverage'])
    trained['no_optical_levels'] = refit(fit,cal,['opt_before','opt_after'])
    # Switch the score, not its threshold, by comparing signed distances from
    # each fitted threshold. This is a decision rule, not a probability.
    r,rc = trained['report']
    f,fc = trained['fusion']
    active = model.field(fit,'active')>0
    lever = model.field(fit,'lever')[active]
    lo,hi = np.min(lever),np.max(lever)
    def fallback(obs):
        supported = (obs['lever']>=lo)&(obs['lever']<=hi)
        return np.where(supported,f(obs)-fc,r(obs)-rc)
    trained['support_switch'] = (fallback,0.)
    return trained


def weather(folder,end,trained):
    if not run.CAL_END<end<=run.BLIND_START or (end-run.CAL_END)%report.BLOCK:
        raise ValueError('exploratory draws only')
    blocks = []
    for i in range(run.CAL_END,end,report.BLOCK):
        data = report.load(folder,i,i+report.BLOCK)
        blocks.append(report.block(data,i,[trained]))
    return list(report.summarize(blocks,[trained]))


def write(path,table):
    with path.open('x',newline='',encoding='utf8') as f:
        w = csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(table)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--end',type=int,default=360)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800:
        p.error('timezone-aware deadline within three hours required')
    a.output.mkdir(parents=True,exist_ok=False)
    trained = train(a.folder)
    write(a.output/'weather.csv',weather(a.folder,a.end,trained))
    rows = geometry.sample_rows(a.folder,a.count,a.until.timestamp())
    write(a.output/'geometry.csv',geometry.results(rows,trained))
