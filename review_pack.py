"""Build a small local results-only handoff from an explicit, verified list.

Only contains rendered media, analysis graphics, tables, and a reading guide.
No project assets, raw logs, local configuration, credentials or endpoints.
"""
from sitegeo import ROOT,read_json
from pathlib import Path
import hashlib,zipfile,csv,re
from PIL import Image
import io,json,os

root=ROOT/'Results'
files=[
    'FlightReview/KDAB.mp4','FlightReview/Chapters.srt','FlightReview/FilmSheet.png',
    'FieldFilm/FOV.mp4','FieldFilm/Decoded.png','Monitor/Control.mp4','Monitor/Passing.png',
    'Monitor/Airport/2_approach.png','Monitor/Airport/4_split.png',
    'Physical/Fields.png','Physical/Trials.csv','Physical/Samples.png','Physical/Coverage.png',
    'Physical/Stress.png','Physical/Stress.csv','Physical/NoiseCrops.png',
    'Airport/Projected.png','Airport/Projected.csv','Airport/Layouts.png','Airport/Layouts.csv',
    'Airport/Sky.png','Airport/Sky.csv','Mast/Haze.png',
    'Mast/Visibility.png','Mast/Approach.png','Mast/Runway.png','Mast/Limits.png','Mast/Limits.csv',
    'Mast/Comparison.png','Mast/Comparison.csv','Adaptive/Comparison.png','Adaptive/Comparison.csv',
    'TargetEffect/base/Influence.png','Sync/Review.png','Scenery/Timing.png']
def table():
    layouts=read_json(root/'Airport/Layouts.json')['scores']
    results=[]
    for name in ('ring','approach','sector','split','opposed'):
        a=[layouts[g].get(name) for g in ('low','high','other')]
        if not any(a):continue
        results.append('| '+name.title()+' | '+' | '.join('—' if x is None else str(x['support']) for x in a)+' |')
    return '\n'.join(results)
def noise_table():
    rows=[]
    for pair in read_json(root/'Adaptive/Results.json').values():
        a,b=pair['baseline'],pair['adaptive']
        rows.append(f"| {pair['angle']}° | {pair['noise']:,} | {a['support']} | {b['support']} | {b['over_budget']} |")
    return '\n'.join(rows)

def report():
    lab=read_json(root/'Monitor/Airport/Lab.json')['summary']
    return f"""# KDAB Optics \u00b7 Review copy

**[Airport and aircraft](FlightReview/KDAB.mp4)** · **[Fisheye comparison](FieldFilm/FOV.mp4)** · **[Live monitor recording](Monitor/Control.mp4)**

This package contains review material only. Extract the folder to keep the links intact. The separate Unreal project, source data and runnable Python tools remain in the KDABOptics directory.

## Reading the images

The first film uses ten inspection views, including a tracking view. The second uses the same fixed position and orientation for six alternative fields in each shot. Its circles and 5× cutouts use projected simulated positions to help locate tiny aircraft. Neither the labels nor the video codec are part of the measurement path. The third film records the live monitor.

The camera reference is on the west side of the MicaPlex roof near KDAB at 29.18364° N, 81.04348° W. A lidar-based estimate places the roof at 22.38 m MSL. The original virtual mast adds 1.5 m. The elevated test adds 6 m instead. No field survey was performed.

## Optical evidence

[Thirteen angles](Physical/Fields.png) · [Crops](Physical/Samples.png) · [Overlap](Physical/Coverage.png) · [Complete routes](Airport/Projected.png)

At +25° tilt the 135° and 140° uniform rings retained 166 and 165 observations out of 450. Their ranking reverses when one of the five aircraft, the DA42, is removed. The 135° ring geometrically covers each tested sky direction with at least two views and about 2.5° of angular margin from −4° to zenith. The 190° ring has more overlap, with fewer pixels per degree.

[Layout comparison](Airport/Layouts.png) · [Height comparison](Mast/Runway.png) · [Final approach](Mast/Approach.png) · [Haze](Mast/Haze.png)

The table gives the number of observations with two matched image tracks out of 450. The second and third columns of results use a 6 m virtual height. The alternate times are disjoint for each subject. The same simulated routes, optics and background recur in both schedules. A dash denotes an untested combination.

| Six cameras | Original height | Higher | Higher at alternate times |
|---|---:|---:|---:|
{table()}

The ring uses 135° views at +25°. Approach and sector each use four wide 190° views and two dedicated 30° or 46° views. Split uses two 30° runway views, two 150° views and two opposing 230° views. Opposed uses 190° instead of 150° and 230°. The extreme angles are hypothetical lenses.

At 6 m, split and opposed both held 366 observations in the first schedule. Both had 75/75 on roll, climb and rollout, 68/75 on final and 73/75 on taxi. Neither held a single downwind observation. The 135° ring retained 22/75 downwind but none on final. Choose a layout with the flight phase in mind.

The [sky map](Airport/Sky.png) shows where at least two views can sample a direction in detail. The 30° pair provides 34.1 radial pixels per degree over 1.81% of the sky band from −4° through zenith. The 46° pair gives 22.3 over 4.15%. The [camera table](Airport/Sky.csv) gives the realized bearings, tilt and fields. Sampling alone cannot account for occlusions, blur or the quality of the source image.

## Interpretation

[Report discrepancies on final](Mast/Limits.png) · [Removal check](TargetEffect/base/Influence.png) · [Sensor response](Physical/Stress.png) · [Adaptive filter](Adaptive/Comparison.png)

The 30° approach pair retained 73 of 75 observations on final from the original mast. None of the 60 synthetic 40 m directional tests there produced supported alerts. Even a perpendicular 40 m displacement at these ranges is smaller than the fixed 1.5° gate. For 80 m and 160 m changes the counts rose to 17 and 36. These comparisons vary only the reported state.

## Motion filtering with sensor noise

The original detector withheld all six views at a noise scale of 65,000. Too many small moving regions exceeded the matching limit. The optional adaptive filter adjusts the threshold before matching. It was developed with access to the masks from this scene. Compare [proposal counts and processing cost](Adaptive/Comparison.csv) before using it.

| Field | Electrons per unit signal | Original support / 450 | Adaptive support / 450 | Adaptive frames above 83.3 ms / 690 |
|---|---:|---:|---:|---:|
{noise_table()}

A lower electron count makes this synthetic sensor noisier. The test adds 3 electrons RMS read noise. Each replay checks the same simulated times, per-sensor noise keys and one full reference frame per clip. The last column measures processing alone after warmup. Host load varied between runs. Treat timings as indicative, especially for the highest loads.

## Live controls and measurement limits

A real-time 38-second run changed camera layout six times, with 1024 px sources, an 8,000 electron noise scale and experimental adaptive processing. The lab observed {lab['observed_hz']:.2f} Hz. Median and p95 image age at analysis were {lab['latency_ms'][0]:.0f} and {lab['latency_ms'][1]:.0f} ms. Results from stepped experiments do not imply real-time performance.

Each measured layout uses 30 short windows at 12 simulated Hz, five aircraft and six flight phases. The 1024 px sensors use equidistant projection, a 12 cm mounting radius, EV14 and four rays per pixel. The default comparative trials use 1536 px cached source renders and synthetic blur, vignetting and chromatic displacement. A small image classifier and cross-camera motion tests propose tracks from the pixels. Simulated nominal reports support the initial association. Fifteen moments per clip are scored using separate geometric truth. Verified here means two associated image tracks matched the projected aircraft. It does not establish independent aircraft identification.

A report comparison requires three consecutive angular discrepancies above 1.5°. Twelve directions per shift reuse each clip. Camera observations from the same flights are correlated. Missing tracks do not verify a report. The data provide exploratory simulation results only. No operational detection or false-alarm rate is implied.

## Sources

Local Cesium 3D Tiles with USGS imagery and elevation, 2018 Volusia lidar, and synthetic site detailing. MicaPlex footprint information is based on © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Runway geometry uses public airport data. Aircraft are adapted visual proxies from the project source collection, including FlightGear-derived models. The DA62 represents the DA52 lineage. Paint and facilities are illustrative. See the complete project README and source notices for provenance and limitations.
"""
def verify_reports():
    checks=read_json(root/'ReviewChecks.json')
    assert checks['complete'] and all(c['passed'] for c in checks['checks'])
    assert len(read_json(root/'Physical/Results.json')['scores'])==26
    assert len(read_json(root/'FieldFilm/run.json')['frames'])==360
    assert sum(q['exact_eyes'] for q in read_json(root/'FieldFilm/Review.json')['shots'])==36
    assert len(read_json(root/'Monitor/Airport/Session.json')['transitions'])==6
    assert len(read_json(root/'FlightReview/FilmStats.json')['frames'])==1104

def pack():
    verify_reports()
    text=report()
    members=list(files)
    for name in ('mast_pair','mast_pair_raised','mast_raised','airport_split_raised','physical_135','airport_opposed_raised'):
        key=f'TargetEffect/{name}/Influence.png'
        if (root/key).is_file():members.append(key)
    assert set(re.findall(r'\]\((?!https:)([^)]+)\)',text)).issubset(set(members))
    assert len(set(members))==len(members)
    folder=ROOT/'KDAB_Review.zip'
    temp=folder.with_suffix('.zip.partial')
    hashes={}
    with zipfile.ZipFile(temp,'w') as z:
        for name in members+['REVIEW.md']:
            if name.endswith('.png'):
                with Image.open(root/name) as im:im.verify()
            if name.endswith('.csv'):
                with (root/name).open(newline='') as f:
                    reader=csv.reader(f)
                    n=len(next(reader))
                    assert all(len(r)==n for r in reader)
            body=text.encode() if name=='REVIEW.md' else (root/name).read_bytes()
            assert body
            if name.endswith(('.csv','.md','.srt')):
                assert b'Users\\' not in body and b'Bearer ' not in body
            hashes[name]=hashlib.sha256(body).hexdigest()
            z.writestr(name,body,compress_type=zipfile.ZIP_STORED if name.endswith(('.mp4','.png')) else zipfile.ZIP_DEFLATED)
        z.writestr('SHA256SUMS.txt',''.join(f'{v}  {k}\n' for k,v in hashes.items()))
    with zipfile.ZipFile(temp,'r') as z:
        assert len(z.namelist())==len(hashes)+1 and z.testzip() is None
        for path,value in hashes.items():assert hashlib.sha256(z.read(path)).hexdigest()==value
    temp.replace(folder)
    (root/'REVIEW.md').write_text(text,encoding='utf-8')
    print(len(hashes),'review files plus checksums',folder.stat().st_size,'bytes')
if __name__=='__main__':pack()
