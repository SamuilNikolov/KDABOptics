"""Linear reflectance changes to the local hybrid materials, preserving the source images."""
import json,struct
from hybrid_site import base,out,read_json,save_json,folder
def factor(name):
    if name.startswith(('surface_', 'ground_', 'eastern')):
        return [.302,.325,.339,1]
    if name in {'south.glb','belt.glb','oak.glb'}:return [1,1,1,1]
    if name in {'stems.glb','branches.glb'}:return [.72,.78,.78,1]
    if name=='fixtures.glb':return [.82,.82,.82,1]
    return [.49,.51,.54,1]

def balance():
    path=base/'Hybrid.json'
    manifest=read_json(path)
    factors={}
    for layer in manifest['root']['children']:
        src=base/layer['content']['uri']
        dest=out/src.name
        raw=src.read_bytes()
        m,version,size,length,kind=struct.unpack_from('<4sIIII',raw)
        assert m==b'glTF' and size==len(raw) and version==2 and kind==0x4e4f534a
        gltf=json.loads(raw[20:20+length])
        tint=factor(src.name)
        for material in gltf['materials']:
            material['pbrMetallicRoughness']['baseColorFactor']=tint
        header=json.dumps(gltf,separators=(',',':')).encode('utf8')
        header+=b' '*(-len(header)%4)
        body=raw[20+length:]
        new=struct.pack('<4sIIII',m,version,20+len(header)+len(body),len(header),kind)+header+body
        if src!=dest or raw!=new:
            temp=dest.with_suffix('.writing')
            temp.write_bytes(new)
            temp.replace(dest)
        assert dest.read_bytes()[20+len(header):]==body
        layer['content']['uri']='Hybrid/'+dest.name
        factors[dest.name]=tint
    assert len(factors)==len(manifest['root']['children'])
    save_json(path,manifest)
    save_json(folder/'Materials.json',factors)
    print(len(factors),'local layers balanced. Binary vertex and texture payloads unchanged.')
if __name__=='__main__':balance()
