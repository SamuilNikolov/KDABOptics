from contact import *
from collections import Counter
def parts(key):
    path=ROOT/'SourceAssets'/paths[key]
    # Original material groups are local and stable even if source scratch files move.
    labels=read_json('Data/exterior_groups.json')[key]
    if key=='C172P':
        path=ROOT/'SourceAssets/Fleet/C172P/C172P.obj'
    v=[];faces=[];materials=[];uv=[]
    for line in path.read_text().splitlines():
        if line.startswith('v '):v.append([float(s) for s in line.split()[1:4]])
        if line.startswith('vt '):uv.append(line)
        if line.startswith('usemtl '):mat=line[7:]
        if line.startswith('f '):
            faces.append(line);materials.append(mat)
    v=np.asarray(v)
    assert sum(k['faces'] for k in labels)==len(faces)
    n=0;groups=[]
    for k in labels:
        i,label,count=k['index'],k['label'],k['faces']
        assert k['first']==n and k['material']==materials[n]
        ids={int(a.split('/')[0])-1 for line in faces[n:n+count] for a in line.split()[1:]}
        if ids:
            p=v[list(ids)]
            assert np.allclose(p.min(0),k['lo']) and np.allclose(p.max(0),k['hi'])
            groups.append([i,label,n,count,p.min(axis=0),p.max(axis=0),materials[n]])
        n+=count
    return v,faces,groups,uv
if __name__=='__main__':
    for key in sys.argv[1:]:
        v,faces,groups,uv=parts(key)
        for i,label,n,count,lo,hi,mat in groups:
            print(i,label,count,lo.round(0).astype(int),hi.round(0).astype(int),mat)
