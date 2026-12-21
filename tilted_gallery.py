"""Matched comparison of pose and image pipeline choices on the same offscreen frames."""
from fisheye_gallery import Plate,ink,teal,pale,gold,read_json,out,np
from tilted_run import trials,folder_for
from sitegeo import save_json

def compare():
    results=[]
    for name in ('repeat','low','balanced','reserve','phase'):
        f,p,y=trials[name]
        path=folder_for(name)
        for approach,base in [('CNN',path),('Guarded',path/'motion')]:
            stats=read_json(base/'summary.json')
            effects=read_json(base/'support.json')['totals']
            assert sum(effects.values())==450
            support=[q['counts']['confirmed'] for q in stats['clips']]
            assert sum(support)==effects.get('confirmed',0)
            results.append(dict(trial=name,field=f,pitch=p,yaw=y,method=approach,support=support,
                    supported=sum(support),any=sum(n>0 for n in support),strong=sum(n>=12 for n in support),
                    nominal=stats['alarm_nominal'],shift_only=stats['alarm_shift_only'],
                    residual=stats['measured_residual_deg'],misses=effects))
    save_json(out/'tilt.json',results)
    board=Plate(1610,1110)
    board.head('Lens elevation and image tracking','The two methods see the same frames within each run. All six lenses move together. The last run also turns the ring 15° clockwise.')
    for x,a,b in zip([36,256,460,813,965,1120,1324,1450],
        ['Field / pitch','Tracker','Two-view support','Any','Sustained','Residual','Nominal','Shift only'],
        ['turn if nonzero','image only','scored frames  /  450','clips  /  30','clips  /  30','median  /  p95','clips  /  30','clips  /  30']):
        board.word(x,147,a,20,ink,True)
        board.word(x,176,b,16)
    for j,row in enumerate(results):
        y=225+151*(j//2)+58*(j%2)
        if j%2==0:
            board.d.line((33,y-17,1575,y-17),fill='#34495c')
            board.word(36,y+1,f"{row['field']}°   /   +{row['pitch']}°",24,ink,True)
            if row['yaw']:board.word(36,y+57,'+15° turn',18,ink)
        c=teal if j%2 else '#87bafa'
        board.word(256,y+3,row['method'],21,c,True)
        board.bar(460,y+10,235,row['supported']/450,c)
        board.word(714,y+1,row['supported'],22,c,True)
        for x,k in [(813,'any'),(965,'strong')]:board.word(x,y+1,row[k],21,ink,True)
        med,high=row['residual']
        board.word(1120,y+4,f'{med:.2f}°  /  {high:.2f}°',18,ink)
        for x,k in [(1324,'nominal'),(1450,'shift_only')]:
            board.word(x,y+1,len(row[k]),21,gold if len(row[k]) else pale,True)
    for j,line in enumerate([
       'Any counts clips with at least one supported moment. Sustained requires support on at least 12 of 15 scored frames. Residuals use measured frames only.',
       'Nominal counts clips with any alert on unchanged reports. Shift only counts clips with alerts on a 40 m eastward change and no nominal alert.',
       'The guarded tracker can keep weak motion cues corroborated by another view. Results are descriptive for these 30 synthetic clips.']):
        board.word(35,973+35*j,line,17)
    board.save('Tilt')
    for r in results:print(r['trial'],r['method'],r['supported'],r['any'],r['strong'],len(r['nominal']),len(r['shift_only']))
if __name__=='__main__':compare()
