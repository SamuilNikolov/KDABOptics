"""Test matte rotor blades on the two independently animated A320neo fans only.
No body, inlet lip, nacelle, spinner or gear material overrides. No reimport.
"""
import stage_aisle,stage_fringe
from session_guard import claim
from pathlib import Path
import json,tempfile,shutil
folder=stage_fringe.src.parent

def edit(target):
    anchor='        Part->SetStaticMesh(Models[SectionName]);'
    change=anchor+'''
        if(Id==TEXT("A320neo") && SectionName.StartsWith(TEXT("Rotor")) &&
           FParse::Param(FCommandLine::Get(),TEXT("OpticsFanFinish"))) {
            auto* Surface=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/OpticalFinishes/DA42/Prop.Prop"));
            if(!Surface || Part->GetNumMaterials()!=1) return false;
            Part->SetMaterial(0,Surface);
            if(Part->GetMaterial(0)!=Surface) return false;
            ++DarkFanSections;
        }'''
    edits=[('OpticsFeed.h','    bool SolarAirframe=false;','    bool SolarAirframe=false;\n    int32 DarkFanSections=0;'),
           ('Articulation.cpp','#include "Engine/StaticMesh.h"','#include "Engine/StaticMesh.h"\n#include "Materials/MaterialInterface.h"'),
           ('Articulation.cpp',anchor,change),
           ('CircuitReplay.cpp','    Record->SetNumberField(TEXT("sample_sync"),SampleSync);',
            '    Record->SetNumberField(TEXT("dark_fan_sections"),DarkFanSections);\n    Record->SetNumberField(TEXT("sample_sync"),SampleSync);')]
    for file,old,new in edits:
        path=target/file
        data=path.read_text()
        if new in data:continue
        assert data.count(old)==1
        path.write_text(data.replace(old,new))

def stage(test=False):
    top=Path(__file__).resolve().parent
    mat=top/'Sim/Content/OpticalFinishes/DA42/Prop.uasset'
    assert mat.is_file()
    m=json.loads((top/'Data/articulation.json').read_text())['A320neo']['parts']
    for part in ['RotorL','RotorR']:
        assert m[part]['materials']==['Texture_b17d1ffc60']
    with tempfile.TemporaryDirectory() as work:
        p=Path(work)
        for f in ['OpticsFeed.h','Articulation.cpp','CircuitReplay.cpp','OpticsDisplay.cpp']:
            shutil.copyfile(folder/f,p/f)
        stage_aisle.stage_integrate.sources(p)
        edit(p)
        edit(p)
    if not test:
        stage_aisle.stage()
        edit(folder)
if __name__=='__main__':
    import sys
    if '--test' in sys.argv:stage(True)
    else:
        with claim():stage()
