"""Check saved telemetry and image trials without launching another game."""
from sitegeo import read_json,np,ROOT
import hashlib

def validate():
    timing=read_json('Results/Sync/run.json')
    poses=read_json('Results/PoseClock/run.json')
    for trial in [timing,poses]:
        assert not trial['producer']['dropped']
        for path,digest in trial['sha256'].items():
            assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path+' changed since capture'
    data=timing['summary']
    assert data['observed']==data['sender']['sent']==601
    assert data['coherent_camera_frames']>=100 and data['skips']==0
    rows=timing['rows']
    assert all(x['t']<=x['last'] and x['position_m']<.01 and x['heading_deg']<.1 for x in rows)
    assert np.all(np.diff([x['t'] for x in rows])>=0)
    assert poses['release_cleared']
    for label,base in [('nominal',100),('offset',200)]:
        info=poses['summary'][label]
        rows=read_json('Results/PoseClock/'+label+'.json')
        assert len(rows)==info['frames'] and info['missing']==0
        assert all(x['time_s']==8.25 and x['clock']=='poses' and 'aircraft' not in x for x in rows)
        assert np.all(np.diff([x['t'] for x in rows])>0)
        for row in rows:
            if row['t']<base+2.15 or label=='nominal':
                assert not row['alerts']
        if label=='offset':
            assert info['active']>=5 and info['available_s']>info['first_at_s']>0
            before=[x['tracks']['A320neo']['angle_deg'] for x in rows if x['phase']=='monitoring'
                    and x['t']<base+2.15 and x['tracks']['A320neo']['state']=='measured']
            assert before and max(before)<1.,before
    print('PASS  601 groups, timing, image history, pre-step residuals, nominal, offset and release')

if __name__=='__main__':validate()
