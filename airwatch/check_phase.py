"""Verify analytical sensitivity totals and matched station partitions without recordings."""
from .check_archive import METRICS,read,rows,verify_files

ACTORS = ('C172P','DA42','DA62','A320neo','B739')
PHASES = ('rotation','liftoff','crosswind','downwind','base','final','flare','exit')
CASES = ('noisy','delay','side5','side10','side25','up10','north25','east25','radial150','drift2')
CONDITIONS = ('matched','larger_noise','short_memory','rough_bearing','time_jitter')
RATES = (1,2,5,10)
PARTITIONS = (ACTORS,PHASES,('under_1km','1_to_2km','2_to_4km','over_4km'),('nose','side','tail'),
              ('under_20mps','20_to_60mps','over_60mps'),('banked','low_bank'),('high','low'))
METHODS = ('step','adaptive','optical','scaled')


def counts(row,control):
    """Enforce subset relationships while allowing overlap between early and later alarms."""
    result = {}
    def number(key):
        n = int(row[key])
        if n<0:
            raise ValueError('negative count')
        result[key] = n
        return n
    n = number('windows')
    if not n or number('stations')!=n:
        raise ValueError('repeated stations within one arm')
    for m in METHODS:
        early,alarms = number(m+'_early'),number(m+'_alerts')
        if (early>n or alarms>n or int(control[m+'_early'])!=early
                or int(control['windows'])!=n):
            raise ValueError('changed prehistory or station count')
        if row['case']=='noisy':
            continue
        quiet = number(m+'_quiet')
        ca = int(control[m+'_alerts'])
        if not max(0,n-early-ca)<=quiet<=n-max(early,ca):
            raise ValueError('inconsistent control overlap')
        if row['case']=='drift2' and m in ('step','adaptive'):
            continue
        paired = number(m+'_paired')
        if paired>min(quiet,alarms):
            raise ValueError('response credited without a quiet control')
        if row['scope']=='all':
            if number(m+'_delay_s_n')!=paired:
                raise ValueError('delay denominator mismatch')
            if m in ('step','adaptive'):
                if (number(m+'_5m')>paired or number(m+'_supported')>paired or
                        number(m+'_error_m_n')!=paired or number(m+'_vertical_m_n')!=paired):
                    raise ValueError('displacement denominator mismatch')
    if row['case']!='noisy':
        for base,scaled in [('step','adaptive'),('optical','scaled')]:
            if row['case']=='drift2' and base=='step':
                continue
            common,gained,lost,both = [number(scaled+'_'+k) for k in ('common','gained','lost','both')]
            if (gained+lost+both>common or
                    common<result[base+'_quiet']+result[scaled+'_quiet']-n):
                raise ValueError('invalid paired outcome counts')
            for m,hits in ((base,lost+both),(scaled,gained+both)):
                q = result[m+'_quiet']
                if not hits<=result[m+'_paired']<=hits+q-common:
                    raise ValueError('inconsistent shared control panel')
    return result


def reconcile(conditions,geometry,repeats):
    index = {}
    for records,overall in ((conditions,True),(geometry,False)):
        for row in records:
            s,h,c,k = row['scope'],int(row['hz']),row['condition'],row['case']
            if (overall!=(s=='all') or h not in RATES or k not in CASES or c not in CONDITIONS
                    or not overall and (c!='matched' or not any(s in p for p in PARTITIONS))
                    or (s,h,c,k) in index):
                raise ValueError('wrong analytical arm')
            index[s,h,c,k] = row
    scopes = {s for s,_,_,_ in index if s!='all'}
    if not set(ACTORS+PHASES)<=scopes:
        raise ValueError('missing phase or aircraft')
    total = 0
    for h in RATES:
        for c in CONDITIONS:
            for k in CASES:
                full = counts(index['all',h,c,k],index['all',h,c,'noisy'])
                total += full['windows']
                if full['windows']!=len(ACTORS)*len(PHASES)*repeats:
                    raise ValueError('unbalanced station design')
                if c!='matched':
                    continue
                for panel in PARTITIONS:
                    members = [counts(index[s,h,c,k],index[s,h,c,'noisy']) for s in panel if s in scopes]
                    if (not members or any(sum(r[key] for r in members)!=full[key] for key in members[0])
                            or panel in (ACTORS,PHASES) and any(r['windows']*len(panel)!=full['windows']
                                                               for r in members)):
                        raise ValueError('phase or geometry totals disagree')
    return total


def verify(root=METRICS):
    folder = root/'phase_840'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    if (plan['experiment']!='phase840' or plan['split']!='development' or plan['repeats']!=4
            or plan['fps']!=30 or plan['begin']!=-8 or plan['end']!=9
            or any(tuple(plan[k])!=v for k,v in [('rates',RATES),('actors',ACTORS),('phases',PHASES),
                                                  ('cases',CASES),('conditions',CONDITIONS)])):
        raise ValueError('incorrect sensitivity design')
    n = reconcile(rows(folder/'conditions.csv'),rows(folder/'geometry.csv'),plan['repeats'])
    if n!=manifest['windows'] or n!=32000:
        raise ValueError('incomplete study')
    return n


if __name__=='__main__':
    print('Verified analytical windows',verify())
