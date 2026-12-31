"""A3 road centreline profile. Paper coordinates only, with independent axes."""
from __future__ import annotations

from bisect import bisect_left
import cad_sheet as cad


def _ground(row):
    """Both HDM half-sections start at the same absolute DMX elevation."""
    samples=[]
    for line in row[6:8]:
        if not isinstance(line,(list,tuple)) or not line:return None
        point=line[0]
        if not isinstance(point,(list,tuple)) or len(point)!=2:return None
        x,z=point
        if not cad._finite(x) or x!=0 or not cad._finite(z):return None
        samples.append(z)
    return samples[0] if samples[0]==samples[1] else None


def _samples(data,summary,index):
    if not isinstance(data,dict) or not isinstance(summary,dict):return None
    rows,origin,pts=(data.get(k) for k in ('sections','origin','points'))
    if not (isinstance(rows,(list,tuple)) and len(rows)>=2 and type(index) is int and
            0<=index<len(rows) and isinstance(origin,(list,tuple)) and len(origin)==3 and
            all(map(cad._finite,origin)) and isinstance(pts,(list,tuple)) and len(pts)%3==0):
        return None
    check=data.get('check') or {}
    if not isinstance(check,dict):return None
    if any(n!=len(rows) for n in (summary.get('stations',len(rows)),check.get('station_count',len(rows)))):
        return None
    verified=summary.get('ground') is True and check.get('ground_checked',True) is True
    stations=[];design=[];ground=[]
    for row in rows:
        if not isinstance(row,(list,tuple)) or len(row)!=10:return None
        s,c=row[:2]
        if not (cad._finite(s) and (not stations or s>stations[-1]) and
                type(c) is int and 0<=c<len(pts)//3 and all(map(cad._finite,pts[3*c:3*c+3]))):
            return None
        z=pts[3*c+2]+origin[2]
        if not cad._finite(z):return None
        stations.append(s);design.append(z)
        # Never substitute a left/right endpoint gap for a missing centre reading.
        ground.append(_ground(row) if verified else None)
    return stations,design,ground


def _difference(design,ground):
    return None if ground is None else ground-design


def _reading(v,signed=False):
    if v is None:return '缺测'
    if abs(v)<.0005:return '0.000'
    return f'{v:+.3f}' if signed else f'{v:.3f}'


def _lookup(stations,index):
    # Six approximately equal intervals, using only actual sampled sections.
    if len(stations)<=8:return list(range(len(stations)))
    keys={0,index,len(stations)-1}
    for j in range(1,6):
        target=stations[0]+(stations[-1]-stations[0])*j/6
        k=min(len(stations)-1,bisect_left(stations,target))
        if k and target-stations[k-1]<stations[k]-target:k-=1
        keys.add(k)
    return sorted(keys)


def _table(h,stations,design,ground,index):
    keys=_lookup(stations,index)
    pad=h.frame_left+7
    h.line((h.frame_left,188),(314,188),'FRAME',cad.LINE,.28)
    h.text(pad,197,'中桩核对表   /   m',4.1,'INSET_TITLE',cad.INK,True)
    h.text(307,197,'选列原始断面   ·   高差按未舍入的读数计算',3.15,'INSET_TITLE',cad.GRAY,False,'end')
    start=pad+30.;step=(307-start)/len(keys)
    h.rect(pad,201,307,211,'PANEL',None,0,cad.PALE)
    for i,title in enumerate(('断面序号','桩号','设计高程','原地面高程','地面减设计')):
        h.text(pad+3,207.6+11*i,title,3.3,'STATION_TABLE',cad.TEAL if not i else cad.GRAY,not i)
    for i,k in enumerate(keys):
        x=start+i*step
        focus=k==index
        if focus:h.rect(x,201,x+step,255,'PANEL',None,0,'#ffefe2')
        h.line((x,201),(x,255),'STATION_RULE',cad.GRID,.13)
        values=[str(k+1),cad.label_station(stations[k]),_reading(design[k]),_reading(ground[k]),
                _reading(_difference(design[k],ground[k]),True)]
        for j,value in enumerate(values):
            col=cad.RUST if focus else cad.TEAL if not j else cad.INK
            h.text(x+step/2,207.6+11*j,value,3.28,'STATION_TABLE',col,focus or not j,'middle',step-2)
    for i in range(5):
        h.line((pad,211+11*i),(307,211+11*i),'STATION_RULE',cad.GRID,.15)
    # The selected column must remain visible when printed in grayscale.
    x=start+keys.index(index)*step
    h.rect(x,201,x+step,255,'STATION_RULE',cad.RUST,.32)


def _chart(h,stations,design,ground,index):
    start,end=stations[0],stations[-1]
    heights=design+[z for z in ground if z is not None]
    low,high=min(heights),max(heights)
    # Fit the actual span to an A3 window. Leave a metre of elevation range
    # even for a flat alignment so small source rounding is not exaggerated.
    # The offline reader independently checks station offsets from x=170.
    # Fit both ends around that datum and reserve room for elevation labels.
    pad=h.frame_left+7
    sx=cad._scale(end-start,0,2*(170-pad-23),1)
    sy=cad._scale(0,max(1.,high-low),1,106)
    left=170.-500*(end-start)/sx
    def X(s):return left+(s-start)*1000/sx
    def Y(z):return 112.-(z-(low+high)/2)*1000/sy
    right=X(end);top=54.;bottom=170.
    h.text(pad,40,'中桩高程   /   m',4.1,'INSET_TITLE',cad.INK,True)
    h.text(99,40,'横向  1 : '+cad._num(sx),3.4,'PROFILE_SCALE',cad.TEAL,True)
    h.text(165,40,'纵向  1 : '+cad._num(sy),3.4,'PROFILE_SCALE',cad.TEAL,True)
    h.text(307,40,'纵横非等比' if sx!=sy else '纵横等比',3.4,'INSET_TITLE',cad.WARM,True,'end')
    h.text(pad,50,'高程 / m',3.15,'PROFILE_TEXT',cad.GRAY,True)
    step=cad._nice(14*sy/1000,(1,2,2.5,5,10))
    for z in cad._marks((low+high)/2-57*sy/1000,(low+high)/2+57*sy/1000,step):
        y=Y(z)
        h.line((left,y),(right,y),'PROFILE_GRID',cad.GRID,.15)
        h.text(left-3,y+1.1,cad._num(z),3.05,'PROFILE_TEXT',cad.GRAY,False,'end',left-pad)
    # Tick labels below the panel denote distance along the source alignment.
    step=cad._nice(25*sx/1000,(1,2,2.5,5,10))
    labels=[start]+[s for s in cad._marks(start,end,step)
                    if left+27<X(s)<right-27]+[end]
    for s in labels:
        x=X(s)
        h.line((x,top),(x,bottom),'PROFILE_GRID',cad.GRID,.15)
        anchor='start' if s==start else 'end' if s==end else 'middle'
        if right-left<46:anchor='end' if s==start else 'start'
        h.text(x,176.4,cad._num(s),3.05,'PROFILE_TEXT',cad.GRAY,False,anchor,22)
    h.rect(left,top,right,bottom,'PROFILE_GRID',cad.LINE,.23)
    h.text(170,184,'路线桩号   /   m',3.15,'PROFILE_TEXT',cad.GRAY,True,'middle')
    # Each run is a separate entity. A lone known reading remains visible.
    run=[]
    for i,z in enumerate(ground):
        if z is not None:run.append((X(stations[i]),Y(z)))
        if z is None or i==len(ground)-1:
            if len(run)==1:h.dot(run[0],.7,'PROFILE_GROUND',cad.WARM,cad.ROAD_FINE,cad.WARM)
            elif run:h.path(run,'PROFILE_GROUND',cad.WARM,cad.ROAD_FINE)
            run=[]
    h.path([(X(s),Y(z)) for s,z in zip(stations,design)],'PROFILE_TRACE',cad.TEAL,cad.ROAD_HEAVY)
    x=X(stations[index])
    h.line((x,top-1),(x,bottom),'PROFILE_SELECTED',cad.RUST,cad.ROAD_FINE,cad.ROAD_AXIS)
    align='start' if x<78 else 'end' if x>282 else 'middle'
    h.text(x,50,cad.label_station(stations[index]),3.5,'PROFILE_SELECTED',cad.RUST,True,align)
    if ground[index] is not None:
        h.dot((x,Y(ground[index])),1.5,'PROFILE_SELECTED',cad.WARM,.42,cad.WHITE)
    h.dot((x,Y(design[index])),1.05,'PROFILE_SELECTED',cad.TEAL,.32,cad.TEAL)
    return sx,sy


def longitudinal_sheet(data,summary,name,pin,index):
    """Build an optional uncalibrated paper profile from a verified road view."""
    samples=_samples(data,summary,index)
    if samples is None:return None
    stations,design,ground=samples
    count=len(stations);known=sum(v is not None for v in ground)
    start,end=stations[0],stations[-1]
    pos=stations[index];z=design[index];g=ground[index];delta=_difference(z,g)
    h=cad.RoadSheet('RD-03','运输道路纵断面图',name,pin,'运输道路   /   中桩纵断面',False,
                cad.label_station(start)+'  -  '+cad.label_station(end))
    sx,sy=_chart(h,stations,design,ground,index)
    _table(h,stations,design,ground,index)
    h.section(31.3,1,'当前中桩')
    current=[('桩号',cad.label_station(pos)),('路线断面序号',str(index+1)),
             ('设计高程 / m',_reading(z)),('原地面高程 / m',_reading(g)),
             ('地面减设计 / m',_reading(delta,True))]
    for i,(key,value) in enumerate(current):
        y=51+9.2*i
        if i:h.line((320,y-6.4),(404,y-6.4),'TABLE',cad.GRID,.13)
        h.text(320,y,key,3.15,'TABLE_TEXT',cad.GRAY)
        h.text(404,y,value,3.35,'PROFILE_VALUE',cad.RUST if not i else cad.INK,True,'end')
    h.section(96,2,'全线数据')
    h.metrics(116,[('桩号差 / m',f'{end-start:.3f}'),('原始中桩数',f'{count:,}'),
                   ('有地面读数',f'{known:,}'),('最低设计高程 / m',_reading(min(design))),
                   ('最高设计高程 / m',_reading(max(design)))])
    h.section(161,3,'图例与读图')
    h.legend(180,[('中桩设计高程',cad.TEAL,cad.ROAD_HEAVY,()),
                  ('中桩原地面高程' if known else '原地面缺测，未绘线',cad.WARM,cad.ROAD_FINE,()),
                  ('当前桩号',cad.RUST,cad.ROAD_FINE,cad.ROAD_AXIS)])
    scale_note=('纵向放大 '+cad._num(sx/sy)+' 倍' if sx>sy else
                '纵向压缩至横向的 1 / '+cad._num(sy/sx) if sx<sy else '纵横比例相同')
    h.notes(208,[scale_note+'（相对横向）' if sx>sy else scale_note,
                 '图示斜率不表示真实坡角。' if sx!=sy else '按图示比例核对高程与桩号。',
                 '原地面缺测 '+str(count-known)+' 处，缺测处断线。' if known<count else '全部中桩均有原地面读数。',
                 '中桩高差与横断面端点高差分别读取。'])
    h.data.update(station=pos,detail='当前桩 '+cad.label_station(pos)+' · '+str(count)+' 个中桩',
                  longitudinal=dict(index=index,station=pos,design=z,ground=g,difference=delta,
                                    start=start,end=end,stations=count,ground_count=known,horizontal=sx,vertical=sy))
    return h.finish(['原始桩号沿横轴定位。按相邻断面的中桩读数连线，缺测地面不补值。',
                     '图面以毫米绘制，桩号和高程读数以米计。请按标注分别读取横纵比例，不用图面斜长代替路线长度。'],
                    unit='桩号、高程 / m',ratio='横纵见图内')
