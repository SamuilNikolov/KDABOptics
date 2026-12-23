"""Reconcile published discrepancy counts with individual trials using Python alone."""
from collections import defaultdict
import math
from statistics import median

from .check_archive import METRICS,rows,verify_files


FOLDERS = ('integrity_830','evidence_831','close_pairs_831','evidence_832','displacement_833',
           'displacement_834','geometry_834','displacement_835','geometry_835','stations_835')


def verify(root=METRICS):
    hashes = sum(verify_files(root/name) for name in FOLDERS)
    folder = root/'displacement_835'
    cases = rows(folder/'windows.csv')
    grouped = defaultdict(list)
    seen = set()
    for r in cases:
        group = (r['profile'],r['axis'],r['magnitude'])
        key = (*group,r['sign'],r['actor'],r['phase'],r['group'])
        if key in seen:
            raise ValueError('duplicate displacement test')
        seen.add(key)
        grouped[group].append(r)
        if r['fit_error_m']:
            error = math.dist([float(r['fit_'+k+'_m']) for k in ('east','north','up')],
                              [float(r['expected_'+k+'_m']) for k in ('east','north','up')])
            if not math.isclose(error,float(r['fit_error_m']),abs_tol=1.e-7):
                raise ValueError('3D discrepancy error differs')
    for r in rows(folder/'summary.csv'):
        group = grouped.pop((r['profile'],r['axis'],r['magnitude']))
        if len(group)!=int(r['windows']):
            raise ValueError('missing tests')
        for name in ('angular','normalized','accumulated','correlation_adjusted','time_guarded'):
            delays = [float(item[name]) for item in group if item[name]]
            if (len(delays)!=int(r[name]) or
                    (delays and abs(median(delays)-float(r[name+'_median_s']))>1.e-6)):
                raise ValueError('event count or latency differs')
    geometry = rows(root/'geometry_835/geometry.csv')
    n = sum(int(r['cases']) for r in geometry if r['start_horizontal_m']=='0' and r['approach_deg']=='-1')
    stations = rows(root/'stations_835/stations.csv')
    count = sum(int(r['opportunities']) for r in stations if r['scope']=='all')
    if grouped or (len(cases),n,count)!=(3840,1296,28800):
        raise ValueError('unexpected design totals')
    return hashes,len(cases),n,count


if __name__=='__main__':
    hashes,clips,geometry,stations = verify()
    print('Tables',hashes,'recorded windows',clips,'ray windows',geometry,'station samples',stations)
