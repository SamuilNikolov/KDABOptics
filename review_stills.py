"""Native video posters. Decode one credited source frame without resizing."""
from night_report import OUT,export
import subprocess
from PIL import Image
times={'Rooftop':15.3,'FineGate':15.3,'RoofPair':9.75,'RunwayPair':14.4,'Daylight':34.6,'Conditions':47.,
       'Rotation':16.2,'Touchdown':9.,'DualExposure':3.7,'LensGrid':8.25,'SquareArray':7.5,
       'Cadence':6.4,'SensorPairs':6.,'CloudDome':25.2,'Cumulus':15.75,'ParkRoofs':9.0}

def build():
    folder=OUT/'Posters'
    folder.mkdir(exist_ok=True)
    table=[]
    for key,t in times.items():
        movie=OUT/(key+'.mp4')
        if not movie.is_file():continue
        target=folder/(key+'.png')
        if not target.exists() or target.stat().st_mtime_ns<movie.stat().st_mtime_ns:
            tmp=target.with_suffix('.tmp.png')
            stamp=movie.stat().st_mtime_ns
            subprocess.run(['ffmpeg','-loglevel','error','-nostdin','-y','-ss',str(t),'-threads','1','-i',str(movie),
                '-frames:v','1','-filter_threads','1','-vf','scale=in_color_matrix=bt709:in_range=tv',
                '-threads','1','-pix_fmt','rgb24',str(tmp)],check=True,
                creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
            with Image.open(tmp) as frame:
                assert frame.mode=='RGB' and frame.width>=768
                assert all(b-a>170 for a,b in frame.getextrema())
            assert movie.stat().st_mtime_ns==stamp
            tmp.replace(target)
        with Image.open(target) as im:
            table.append(dict(video=movie.name,poster=target.relative_to(OUT).as_posix(),
                seek_s=t,width=im.width,height=im.height))
    export('posters.csv',table)
    print(len(table),'full-frame previews')
if __name__=='__main__':build()
