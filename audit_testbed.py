"""Run local regression checks against this installation and its saved captures.

No Unreal or browser session is started. Some checks regenerate derived
summaries from retained captures. HTTP and UDP tests use private mock sinks.
"""
from pathlib import Path
import subprocess,sys,json,re,time,argparse
root=Path(__file__).resolve().parent
unit=['session','offset','layout','approach','mast','scope','airport','stream']
scripts=['preflight','check_bridge','check_camera_isolation','check_frame_api','check_geometry','check_fisheye','check_profile_math']
archives=['check_flight','check_sections','check_coverage','check_integrity','check_sync','check_movies','check_lens_film']
def run(full):
    commands=[['-m','unittest',*['check_'+name for name in unit]]]+[[name+'.py'] for name in scripts+(archives if full else [])]
    results=[]
    path=root/'Results'/('ReviewChecks.json' if full else 'QuickChecks.json')
    for cmd in commands:
        started=time.monotonic()
        try:
            r=subprocess.run([sys.executable,*cmd],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                text=True,errors='replace',timeout=180)
            success=r.returncode==0
            summary=r.stdout
        except subprocess.TimeoutExpired:
            success=False
            summary='timeout'
        elapsed=round(time.monotonic()-started,3)
        count=re.search(r'Ran (\d+) tests? in ',summary)
        rec=dict(command='python '+' '.join(cmd),passed=success,elapsed_s=elapsed)
        if count:rec['unittest_cases']=int(count.group(1))
        if not success:print(summary[-1300:])
        results.append(rec)
        print('PASS' if success else 'FAIL',cmd[0],elapsed,flush=True)
        path.write_text(json.dumps(dict(complete=len(results)==len(commands),checks=results),indent=2),encoding='utf-8')
    return all(q['passed'] for q in results)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archives',action='store_true')
    sys.exit(0 if run(p.parse_args().archives) else 1)
