"""Dry validation of serial tests, weather setting combinations and local assets.
No network, UE session or writes."""
from overnight import parse_trial,flags,ROOT
from night_series import plans,stages
from pathlib import Path
import json
def verify():
    tags=set()
    manifests=set()
    data=ROOT/'Sim/Content/KDABTiles'
    for tasks in stages.values():
        for name,prefix in tasks:
            for label,options in plans()[name]:
                tag=prefix+'_'+label
                assert tag not in tags,tag
                tags.add(tag)
                a=parse_trial([tag]+options.split())
                opts=flags(a)
                if a.copse:
                    base=('Roof' if a.roof else '')+('Meadow' if a.meadow else '')
                    file=''.join(s for s,key in [('Cone','Fabric'),('Mown','Mown'),('Woodline','Woodline'),('Bough','Boughs'),('Shed','Sheds'),('Cable','Cables')] if '-Optics'+key in opts)+(base or 'Copse')+'Lab.json'
                    if '-OpticsPark' in opts:file='Park'+file
                    if '-OpticsLot' in opts:file='Lot'+file
                    if '-OpticsTerminal' in opts:file='Terminal'+file
                    if a.patina:
                        import stage_patina
                        assert stage_patina.name==file and '-OpticsPatina' in opts
                        assert stage_patina.variant()['root']['children']
                    if a.aisle:
                        from stage_aisle import name,variant
                        assert file==name
                        assert variant(a.aisle)['root']['children']
                    manifests.add(file)
    for name in sorted(manifests):
        layer=json.loads((data/name).read_text('utf8'))
        for item in layer['root']['children']:
            f=data/item['content']['uri']
            assert f.is_file(),f.name
    print('checked',len(tags),'unique trials and',len(manifests),'site manifests')
if __name__=='__main__':verify()
