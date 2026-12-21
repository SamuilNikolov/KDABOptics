"""Retain the matched acquisition source prior to further live service changes."""
from mount_run import hashes,out,read_json,ROOT
from zipfile import ZipFile,ZIP_DEFLATED
import hashlib,json
def archive():
    sha=hashes()
    assert sha==read_json(out/'site/plan.json')['sha256']
    sources={p.relative_to(ROOT).as_posix():p.read_bytes() for p in [
        *(ROOT/'Sim/Source').rglob('*'),*(ROOT/'Sim/Shaders').rglob('*'),
        *ROOT.glob('*.py')] if p.is_file() and p.suffix in ('.cpp','.h','.py','.cs','.usf','.ush')
        and p.name!='LayoutTransaction.cpp'}
    for key,digest in sha.items():
        if key.endswith(('.cpp','.h','.py','.usf')):
            matches=[k for k in sources if k==key or k.endswith('/'+key)]
            assert len(matches)==1 and hashlib.sha256(sources[matches[0]]).hexdigest()==digest,key
    with ZipFile(out/'AcquisitionSource.zip','x',ZIP_DEFLATED) as f:
        for name,data in sorted(sources.items()):f.writestr(name,data)
        f.writestr('sha256.json',json.dumps(sha,indent=2))
    with ZipFile(out/'AcquisitionSource.zip') as f:
        assert f.testzip() is None
        print(len(f.namelist()),'source files and manifest')
if __name__=='__main__':archive()
