"""Read-only plan, profile and review sheet construction for the mining workbench."""
from __future__ import annotations
import base64
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4
from datetime import datetime

import cad_plot as plot
import mine_link as L
from mine_link import need
import sync_store as S
import sync_roads as R
import desk_navigation as Nav

INK='#172f40'
LINE='#476171'
GRAY='#526879'
GRID='#bcced5'
PALE='#e9f2f3'
TEAL='#006f69'
BLUE='#1d5998'
WARM='#a24f20'
RUST='#bd3e20'
VIOLET='#754794'
GOLD='#a67937'
WHITE='#ffffff'


def _finite(n):
    return type(n) in (int,float) and abs(n)<1e10 and math.isfinite(n)


def label_station(n):
    mm=int((Decimal(str(abs(n)))*1000).to_integral_value(rounding=ROUND_HALF_UP))
    km,rest=divmod(mm,1000000)
    return ('-' if n<0 else '')+f'K{km}+{rest//1000:03d}.{rest%1000:03d}'


def _nice(v,divs=(1,2,5,10)):
    step=10.**math.floor(math.log10(max(1e-8,v)))
    return next(x*step for x in divs if x*step>=v-1.e-12)


def _scale(width,height,w,h):
    s=1000*max(width/w,height/h,.001)
    return _nice(s,(1,1.25,1.5,2,2.5,3,4,5,6,7.5,8,10))


def _marks(start,end,step):
    base=math.ceil((start-1.e-8)/step)
    count=math.floor((end+1.e-8)/step)-base+1
    need(0<=count<=200,'坐标网间距超出图幅可用范围。')
    return [(base+i)*step for i in range(count)]


def _num(n):
    return f'{n:.4f}'.rstrip('0').rstrip('.') if abs(n)>1.e-7 else '0'


def _short(text,limit=36):
    s=' '.join(str(text).split()) or '-'
    return s if len(s)<=limit else s[:limit-3]+'...'


class Sheet:
    """All primitives use millimetres from the upper left of the physical sheet."""
    frame_left=10
    double_frame=True

    def __init__(self,code,title,name,stamp,category,teaching,subtitle=''):
        self.ops=[];self.blocked=[];self.obstacles=[]
        self.code=code;self.title=title;self.name=name;self.stamp=stamp;self.teaching=teaching
        self.scale=None;self.world=None
        self.data=dict(code=code,title=title,ops=self.ops)
        left=self.frame_left
        if self.double_frame:self.rect(left-2,8,412,289,'FRAME',INK,.35)
        self.rect(left,10,410,287,'FRAME',INK,.6)
        self.rect(left+.4,10.4,left+3,30.6,'TITLE',None,0,TEAL)
        self.line((left,31),(410,31),'FRAME',INK,.45)
        self.line((314,10),(314,287),'FRAME',INK,.45)
        self.line((left,263),(314,263),'FRAME',INK,.35)
        self.text(left+8,18.3,category,3.2,'TITLE',TEAL,True)
        self.text(left+8,26.4,title,6.15,'TITLE',INK,True,maxw=183-left)
        self.text(307,18.5,_short(name,31),4.35,'TITLE',INK,True,'end',103)
        self.text(307,26.2,subtitle or '工程复核图',3.2,'TITLE',GRAY,False,'end',118)
        self.text(320,18.3,'图号',3.0,'TITLE',GRAY)
        self.text(320,26.6,code,5.65,'TITLE',TEAL,True,maxw=46)
        self.text(404,19,'A3',4.8,'TITLE',INK,True,'end')
        self.text(404,26.2,'教学复核' if teaching else '设计复核',3.35,'TITLE',WARM,True,'end')

    def path(self,points,layer,color=INK,width=.25,dash=(),fill=None,closed=False):
        ps=[(float(p[0]),float(p[1])) for p in points]
        if len(ps)<2:return
        if len(ps)>2 and ps[0]==ps[-1]:ps=ps[:-1];closed=True
        self.ops.append(dict(type='path',layer=layer,xy=ps,closed=closed,color=color,width=width,dash=list(dash),fill=fill))

    def rect(self,x,y,u,v,layer,color=LINE,width=.2,fill=None):
        self.path([(x,y),(u,y),(u,v),(x,v)],layer,color,width,fill=fill,closed=True)

    def line(self,a,b,layer,color=INK,width=.25,dash=()):
        self.path((a,b),layer,color,width,dash)

    def text(self,x,y,s,size=3.4,layer='NOTES',color=INK,bold=False,align='start',maxw=None):
        s=plot.clean_text(str(s))
        if maxw:
            tw=plot.text_width(s,size,bold)
            if tw>maxw:
                size=max(2.65,size*maxw/tw)
                if plot.text_width(s,size,bold)>maxw:
                    while len(s)>1 and plot.text_width(s+'...',size,bold)>maxw:s=s[:-1]
                    s+='...'
        self.ops.append(dict(type='text',layer=layer,x=x,y=y,value=s,size=size,color=color,bold=bold,align=align))

    def dot(self,p,r,layer='CONTROL',color=INK,width=.20,fill=WHITE):
        self.ops.append(dict(type='circle',layer=layer,x=p[0],y=p[1],radius=r,width=width,color=color,fill=fill))

    def section(self,y,seq,caption):
        self.rect(314.4,y,409.6,y+11,'PANEL',None,0,PALE)
        self.text(320,y+7.25,f'{seq:02}',3.35,'PANEL_TEXT',TEAL,True)
        self.text(330,y+7.4,caption,3.65,'PANEL_TEXT',INK,True,maxw=74)

    def notes(self,y,lines,step=7.0):
        for i,s in enumerate(lines):self.text(320,y+i*step,s,3.12,'NOTES',GRAY,maxw=84)

    def legend(self,y,items,dy=8.8):
        for i,(label,ink,width,dash) in enumerate(items):
            v=y+dy*i
            self.line((320,v-1.2),(335,v-1.2),'LEGEND',ink,width,dash)
            self.text(339,v,label,3.25,'LEGEND_TEXT',INK,maxw=65)

    def metrics(self,y,pairs,dy=9.2):
        for i,(label,value) in enumerate(pairs):
            v=y+i*dy
            if i:self.line((320,v-dy+2.8),(404,v-dy+2.8),'TABLE',GRID,.13)
            self.text(320,v,label,3.15,'TABLE_TEXT',GRAY,maxw=36)
            self.text(404,v,value,3.35,'TABLE_TEXT',INK,True,'end',46)

    def finish(self,explain,unit='平面坐标 / m',ratio=None):
        ratio=ratio or (f'1 : {_num(self.scale)}' if self.scale else '见图内')
        self.line((314,236),(410,236),'FRAME',INK,.45)
        self.line((314,252),(410,252),'FRAME',INK,.35)
        self.line((314,264),(410,264),'FRAME',INK,.25)
        self.line((314,276),(410,276),'FRAME',INK,.25)
        self.line((361,252),(361,276),'FRAME',INK,.25)
        self.text(320,246.5,_short(self.name,31),4.3,'TITLE',INK,True,maxw=84)
        self.text(318,259.7,'比例',3,'TITLE',GRAY)
        self.text(357.8,259.7,ratio,3.3,'TITLE',INK,True,'end',28)
        self.text(365,259.7,unit,3.3,'TITLE',INK,True,maxw=40)
        self.text(318,271.7,'索引',3,'TITLE',GRAY)
        self.text(358,271.7,self.stamp[:11],3.2,'TITLE',INK,False,'end')
        self.text(365,271.7,'420 x 297 mm',3.2,'TITLE',INK)
        self.text(362,283.4,'虚构教学模型   仅供读图练习' if self.teaching else '方案复核图   未经审签不得用于施工',
                  3.17,'TITLE',WARM,True,'middle',88)
        left=self.frame_left
        self.text(left+6,271.7,'图纸说明',3.4,'NOTES',TEAL,True)
        self.text(left+26,271.7,explain[0],3.28,'NOTES',INK,maxw=206-left)
        self.text(left+6,281,_short(explain[1],96),3.1,'NOTES',GRAY,maxw=224-left)
        if self.scale:
            u=self.scale/1000.
            length=_nice(u*22)
            if length/u>57:length/=2
            x=243.;y=276.;w=length/u
            for i in range(4):
                self.rect(x+i*w/4,y,x+(i+1)*w/4,y+2.1,'SCALE',INK,.22,INK if i%2==0 else WHITE)
            self.text(x,y-2.4,'0',3.0,'SCALE',INK,False,'middle')
            self.text(x+w/2,y-2.4,_num(length/2),3.0,'SCALE',INK,False,'middle')
            self.text(x+w,y-2.4,_num(length)+' m',3.0,'SCALE',INK,False,'middle')
            self.text(x,y+7,'原幅打印  100%',2.8,'SCALE',GRAY)
        else:
            self.text(307,272,'图面单位  mm',3.25,'SCALE',INK,True,'end')
            self.text(307,281,'A3 原幅打印  100%',3.0,'SCALE',GRAY,False,'end')
        self.data.update(ratio=ratio,unit=unit)
        if self.world:self.data['world']=self.world
        return self.data

    def frame(self,coords,north=True,axes=('E','N'),equal=None,bounds=(34.,42.,305.,248.)):
        east,northings=zip(*((p[0],p[1]) for p in coords))
        need(east and all(_finite(v) for v in (*east,*northings)),'平面图坐标不完整。')
        xmin,xmax=min(east),max(east)
        ymin,ymax=min(northings),max(northings)
        cx=(xmin+xmax)/2.;cy=(ymin+ymax)/2.
        l,t,r,b=bounds
        self.scale=equal or _scale(xmax-xmin,ymax-ymin,r-l-17,b-t-18)
        u=self.scale/1000.
        self.world=(cx-(l+r)*u/2,cy+(t+b)*u/2,u)
        ox,oy,_=self.world
        self.xy=lambda p:((p[0]-ox)/u,(oy-p[1])/u)
        self.extent=(l,t,r,b)
        self.rect(l,t,r,b,'GRID_BORDER',LINE,.22)
        step=_nice(29*u,(1,2,2.5,5,10))
        for e in _marks(ox+l*u,ox+r*u,step):
            x=self.xy((e,cy))[0]
            if x<l+3 or x>r-8:continue
            self.line((x,t),(x,b+1.2),'GRID',GRID,.13)
            self.text(x,b+5.6,_num(e),3.0,'GRID_TEXT',GRAY,False,'middle',min(step/u-1,26))
        for n in _marks(oy-b*u,oy-t*u,step):
            y=self.xy((cx,n))[1]
            if y<t+2 or y>b-2:continue
            self.line((l-1.2,y),(r,y),'GRID',GRID,.13)
            self.text(l-2.6,y+1.,_num(n),3.,'GRID_TEXT',GRAY,False,'end',19)
        self.text(self.frame_left+4,39,axes[1]+' / m',3.1,'GRID_TEXT',GRAY)
        self.text(r,260,axes[0]+' / m',3.1,'GRID_TEXT',GRAY,False,'end')
        if north:
            # Leave the model area clear. The north arrow lives in the top grid margin.
            self.text(r-10,38.7,'N',3.8,'NORTH',INK,True,'middle')
            self.path([(r-10,42.8),(r-13,54),(r-10,51.7),(r-7,54)],'NORTH',INK,.28,fill=WHITE,closed=True)
            self.path([(r-10,42.8),(r-13,54),(r-10,51.7)],'NORTH',INK,.2,fill=INK,closed=True)
            self.blocked.append((r-15,41,r-5,56))

    def protect(self,line,space=.65):
        # Obstacles are in paper space. Leader lines may touch their segment,
        # but a label's opaque background must not break a nearby axis.
        for p,q in zip(line,line[1:]):
            x,y=p[:2];u,v=q[:2]
            self.obstacles.append((min(x,u)-space,min(y,v)-space,max(x,u)+space,max(y,v)+space,
                                   x,y,u-x,v-y,space))

    def clashes(self,x1,y1,x2,y2):
        for l,t,r,b,x,y,dx,dy,pad in self.obstacles:
            if l>x2 or t>y2 or r<x1 or b<y1:continue
            a=0.;z=1.
            for lo,hi,start,d in ((x1,x2,x,dx),(y1,y2,y,dy)):
                if abs(d)<1.e-12:
                    if not lo-pad<=start<=hi+pad:a=2.;break
                    continue
                f=(lo-pad-start)/d;g=(hi+pad-start)/d
                a=max(a,min(f,g));z=min(z,max(f,g))
                if a>z:break
            if a<=z:return True
        return False

    def annotate(self,point,label,*,color=INK,prefer=(1,-1),size=3.15,layer='LABEL',distance=7.,dot=True,bold=False):
        """Place a short leader and a nonoverlapping label, or skip a crowded label."""
        x,y=point[:2]
        l,t,r,b=self.extent
        w=plot.text_width(label,size,bold)+2.8
        h=size*1.5+1.
        a,k=prefer
        offsets=(0,5,11,17,24,32,48,64,80) if bold else (0,5,11,17)
        for inc in offsets:
            off=distance+inc
            for sx,sy in ((a,k),(a,-k),(-a,k),(-a,-k),(0,k),(0,-k)):
                u=x+sx*off
                v=y+sy*off*.74
                x1=u if sx>0 else u-w if sx<0 else u-w/2
                y1=v-h/2
                x2=x1+w;y2=y1+h
                if x1<l+1.5 or x2>r-1.5 or y1<t+1 or y2>b-1:continue
                if any(x1<xx+1.2 and x2>xx0-1.2 and y1<yy+1.0 and y2>yy0-1.0 for xx0,yy0,xx,yy in self.blocked):continue
                if self.clashes(x1,y1,x2,y2):continue
                self.blocked.append((x1,y1,x2,y2))
                if dot:self.dot((x,y),.72,'ANCHOR',color,.24,WHITE)
                self.line((x,y),(u,v),'LEADER',color,.18)
                self.rect(x1,y1,x2,y2,'LABEL_BOX',None,0,WHITE)
                self.text((x1+x2)/2,v+size*.32,label,size,layer,color,bold,'middle')
                return True
        return False

def _nearest_point(a,poly):
    best,dist=None,math.inf
    x,y=a
    for p,q in zip(poly,poly[1:]):
        u,v=q[0]-p[0],q[1]-p[1]
        t=max(0.,min(1.,((x-p[0])*u+(y-p[1])*v)/max(.0000001,u*u+v*v)))
        point=p[0]+t*u,p[1]+t*v
        d=math.dist(point,a)
        if d<dist:best=point;dist=d
    return best,dist


def pit_sheet(model,name,stamp):
    """One plan for the bundled synthetic open-pit teaching model."""
    import cad_pit
    features=cad_pit.extract_plan(model)
    need(features and all(l.get('points') for l in features),'采场地形要素不完整。')
    by_kind=defaultdict(list)
    for f in features:by_kind[f['kind']].append(f)
    h=Sheet('OP-01','露天采场与运输系统平面图',name,stamp,'露天开采   /   总平面',True,'采场台阶、环坑道路与工业场地')
    h.frame([p for f in features for p in f['points']])
    styles={
        'terrain':('SURFACE_LIMIT','#59756c',.30,(4,1.5,1,1.5),None),
        'contour':('CONTOUR','#997950',.20,(),None),
        'rim':('PIT_RIM','#943c29',.48,(),None),
        'crest':('BENCH_CREST','#824522',.35,(),None),
        'toe':('BENCH_TOE','#b08c61',.23,(),None),
        'axis':('ROAD_AXIS','#125a97',.43,(6,1,1,1),None),
        'road':('ROAD_EDGE','#396984',.25,(),None),
        'pad':('PLANT_YARD',TEAL,.25,(),'#e2efec'),
        'building':('BUILDING','#1d5861',.35,(),'#b8d9d6'),
        'yard':('TURNING_PAD',BLUE,.3,(),'#e0ebf8'),
        'silo':('SILO','#154961',.35,(),'#d3e9e9'),
        'conveyor':('CONVEYOR',INK,.28,(),'#dae5e4'),
        'pile':('STOCKPILE','#8a5a14',.25,(),'#f4ddaf'),
        'mineral':('MINERAL_BAND',TEAL,.34,(),'#b5e0d1')
    }
    def draw(k):
        layer,ink,width,dash,fill=styles[k]
        for f in by_kind[k]:
            h.path([h.xy(p) for p in f['points']],layer,ink,width,dash,fill=fill if f['closed'] else None,closed=f['closed'])
    for kind in ['terrain','contour','pad','mineral','yard','building','conveyor','silo','pile']:draw(kind)
    tops=sorted(by_kind['crest'],key=lambda r:r['tier'])
    bases=sorted(by_kind['toe'],key=lambda r:r['tier'])
    need(len(tops)==len(bases)==7,'当前模型与露天教学图不匹配。')
    # Short downhill ticks are graphic symbols. They do not alter either surveyed line.
    for top,base in zip(tops,bases):
        need(top['tier']==base['tier'] and top['level']>base['level'],'台阶线归属不匹配。')
        foot=[h.xy(p) for p in base['points']]
        crest=[h.xy(p) for p in top['points']]
        for j,p in enumerate(crest[2:-2]):
            q,r=_nearest_point(p,foot)
            if not .7<r<7.8:continue
            length=min(r*.8,2.15 if j%2==0 else 1.05)
            h.line(p,[p[i]+(q[i]-p[i])*length/r for i in (0,1)],'SLOPE_TICK','#ad835b',.15)
    for kind in ['toe','crest','rim','road','axis']:draw(kind)
    # Locate labels on the actual source features and keep their boxes disjoint.
    axis=by_kind['axis'][0]
    for point,label,side in [(axis['points'][0],'环坑道路起点',(1,-1)),(axis['points'][-1],'坑底回车场',(-1,-1))]:
        h.annotate(h.xy(point),label,color=BLUE,prefer=side,size=3.5,bold=True,distance=12)
    for k,txt,side in [('building','厂房与转运站',(1,-1)),('silo','双仓',(-1,-1)),('pile','露天料堆',(1,-1)),
                        ('mineral','矿化带',(-1,1)),('rim','采场境界',(-1,1))]:
        anchor=by_kind[k][0]['anchor']
        if k=='mineral':anchor=min(by_kind[k][0]['points'],key=lambda p:p[1])
        h.annotate(h.xy(anchor),txt,color=styles[k][1],prefer=side,bold=True,size=3.35,distance=6 if k=='mineral' else 10)
    for i,f in enumerate(tops):
        p=next((p for p in sorted(f['points'],key=lambda p:abs(p[0]-f['anchor'][0])+abs(p[1]-f['anchor'][1]))
                if abs(p[2]-f['level'])<.001),None)
        if p:
            a=h.xy(p)
            h.annotate(a,'+'+_num(f['level']),color='#734124',prefer=(1 if a[0]>168 else -1,-1 if a[1]<140 else 1),layer='LEVEL_LABELS',distance=4)
    for z in sorted({f['level'] for f in by_kind['contour']}):
        target=max((f for f in by_kind['contour'] if f['level']==z),key=lambda f:len(f['points']))
        if len(target['points'])<18:continue
        p=target['points'][len(target['points'])//3]
        h.annotate(h.xy(p),_num(z),color='#7e6037',prefer=(-1,-1),size=2.9,layer='CONTOUR_TEXT',distance=3.6,dot=False)
    h.section(31.3,1,'图例')
    h.legend(51,[('地表模型边界',*styles['terrain'][1:4]),('地形等高线',*styles['contour'][1:4]),
                 ('采场境界',*styles['rim'][1:4]),('台阶坡顶线',*styles['crest'][1:4]),
                 ('台阶坡脚线',*styles['toe'][1:4]),('环坑道路中线',*styles['axis'][1:4]),
                 ('道路外缘',*styles['road'][1:4]),('工业设施及矿化带',TEAL,.36,())],8.1)
    h.section(116,2,'台阶主水平段标高  /  m')
    for x,v in ((325,'级别'),(351,'坡顶'),(376,'坡脚'),(397,'高差')):
        h.text(x,135,v,3.1,'TABLE_TEXT',GRAY,True,'middle')
    for i,(a,b) in enumerate(zip(tops,bases)):
        y=144+8*i
        h.line((320,y-5.5),(404,y-5.5),'TABLE',GRID,.13)
        for x,v in ((325,f'{a["tier"]:02}'),(351,_num(a['level'])),(376,_num(b['level'])),(397,_num(a['level']-b['level']))):
            h.text(x,y,v,3.25,'TABLE_TEXT',TEAL if x==325 else INK,x==325,'middle')
    h.section(198,3,'读图提示')
    h.notes(216,['坡向短线从坡顶指向坡脚。','道路经过处保留台阶开口。','境界线标高沿线有变化。'],6.9)
    h.data['detail']=f'{len(features)} 条源线 · 7 级台阶'
    return h.finish(['使用教学模型局部东、北坐标，以米为单位。坡顶标注为各级主水平段高程。',
                     '图上矿化带为教学模型投影。地表范围不代表矿权范围，露天采场图用于识读台阶和运输路线。'])


def _ranges(items):
    return min(items),max(items)



def _convex(points):
    """Horizontal projection of a verified straight prism with a convex section."""
    xy=sorted(set(points))
    if len(xy)<3:return []
    def chain(seq):
        ret=[]
        for x,y in seq:
            while len(ret)>=2:
                a,b=ret[-2:]
                cross=(b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0])
                if cross>1e-9:break
                ret.pop()
            ret.append((x,y))
        return ret
    return chain(xy)[:-1]+chain(reversed(xy))[:-1]


def _project_body(row):
    section=row.get('section_xy_mm')
    u,v=row.get('u_axis'),row.get('v_axis')
    if not section or not u or not v or len(section)>1024:return []
    if len(u)!=3 or len(v)!=3 or not all(_finite(x) for x in [*u,*v]):return []
    # Reject concave contours rather than filling across internal recesses.
    samples=section[:-1] if section[0]==section[-1] else section
    cross=set()
    for i,b in enumerate(samples):
        a,c=samples[i-1],samples[(i+1)%len(samples)]
        s=(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
        if abs(s)>1.e-8:cross.add(s>0)
    if len(cross)!=1:return []
    if any(abs(sum(p[i]*(row['end_m'][i]-row['start_m'][i]) for i in range(3)))>1.e-5 for p in (u,v)):return []
    return _convex([(p[0]+(a*u[0]+b*v[0])/1000,p[1]+(a*u[1]+b*v[1])/1000)
                    for p in (row['start_m'],row['end_m']) for a,b in samples])


def _profile_mm(row):
    """Return a model section in its native U/V plane, without inventing corners."""
    pts=row.get('section_xy_mm')
    if not pts:return []
    need(isinstance(pts,(list,tuple)) and 3<=len(pts)<=1024 and
         all(isinstance(p,(list,tuple)) and len(p)==2 and all(map(_finite,p)) for p in pts),
         '断面轮廓坐标缺失或数量不符，请先核对模型。')
    seq=[tuple(p) for p in pts]
    if seq[0]==seq[-1]:seq.pop()
    need(len(seq)>=3 and len(set(seq))==len(seq),'断面轮廓有重合顶点，请核对断面资料。')
    return seq


def _dimension_line(h,a,b):
    """A paper-space dimension with inward tips and a perpendicular witness."""
    h.line(a,b,'DIMENSION',INK,.2)
    for p,q in ((a,b),(b,a)):
        dist=math.dist(p,q)
        if dist<5:continue
        ux,uy=(q[0]-p[0])/dist,(q[1]-p[1])/dist
        head=[p]+[(p[0]+2.45*ux+j*uy,p[1]+2.45*uy-j*ux) for j in (-.53,.53)]
        h.path(head,'DIM_ARROW',INK,.14,fill=INK,closed=True)


def normal_sheet(status,focus_id):
    """Main-view model space equals the local transverse profile in metres."""
    m=status['model']
    row=next((r for r in m['segments'] if r['airway_id']==focus_id),None)
    need(row,'所选巷段已变化，请重新核对。')
    raw=_profile_mm(row)
    if not raw:return None
    uv=[(x/1000.,y/1000.) for x,y in raw]
    us,vs=zip(*uv)
    u0,u1=min(us),max(us)
    v0,v1=min(vs),max(vs)
    w,ht=u1-u0,v1-v0
    need(w>0 and ht>0,'断面边界无效，无法出图。')
    edges=list(zip(uv,uv[1:]+uv[:1]))
    perimeter=math.fsum(math.dist(a,b) for a,b in edges)
    area=abs(math.fsum((a[0]-u0)*(b[1]-v0)-(a[1]-v0)*(b[0]-u0) for a,b in edges))/2.
    need(area>0,'断面轮廓无有效面积，请核对断面资料。')
    h=Sheet('UG-03','巷道法向断面图',status['session'],status['revision'],
            '地下开采   /   断面复核',bool(status.get('teaching') or m.get('teaching')),
            f'方案第 {status["no"]} 版   /   '+_air(row)+'   '+_route_name(row))
    h.frame(uv,north=False,axes=('U','V'),equal=_scale(w,ht,188.,149.))
    xy=[h.xy(p) for p in uv]
    a,b=h.xy((u0,v0));c,d=h.xy((u1,v1))
    h.path(xy,'SECTION_PROFILE',TEAL,.54,fill='#e4f3f1',closed=True)
    ox,oy=h.xy((0.,0.))
    if a<=ox<=c:
        h.line((ox,d-5),(ox,b+5),'SECTION_CENTER',BLUE,.19,(6,1.5,1,1.5))
    if d<=oy<=b:
        h.line((a-5,oy),(c+5,oy),'SECTION_CENTER',BLUE,.19,(6,1.5,1,1.5))
    if a<=ox<=c and d<=oy<=b:
        h.dot((ox,oy),1.05,'SECTION_ORIGIN',BLUE,.3,WHITE)
        h.text(ox+2.6,oy-2.4,'O',3.2,'SECTION_LABEL',BLUE,True)
    for x in (a,c):
        h.line((x,b+1.8),(x,b+16),'DIMENSION',GRAY,.15)
    for y in (b,d):
        h.line((c+1.8,y),(c+16,y),'DIMENSION',GRAY,.15)
    _dimension_line(h,(a,b+13),(c,b+13))
    _dimension_line(h,(c+13,d),(c+13,b))
    cx,cy=(a+c)/2,(b+d)/2
    h.rect(cx-17,b+15,cx+17,b+22,'LABEL_BOX',None,0,WHITE)
    h.rect(c+15,cy-3.8,min(c+45,304),cy+3.8,'LABEL_BOX',None,0,WHITE)
    h.blocked.extend([(cx-17,b+15,cx+17,b+22),(c+15,cy-3.8,min(c+45,304),cy+3.8)])
    h.protect([(a,b+13),(c,b+13)],.75)
    h.protect([(c+13,d),(c+13,b)],.75)
    h.text(cx,b+20,_num(1000*w)+' mm',4.15,'DIM_LABEL',INK,True,'middle',65)
    h.text(c+16,(b+d)/2+1.4,_num(1000*ht)+' mm',3.75,'DIM_LABEL',INK,True,'start',304-c-16)
    # Reference numbers always index the source contour, even on a long arch.
    picks=list(range(len(uv))) if len(uv)<=6 else sorted({
        0,us.index(u0),us.index(u1),vs.index(v0),vs.index(v1),len(uv)//2})
    h.protect(xy+xy[:1],.75)
    for i in picks:
        x,y=xy[i]
        h.dot((x,y),.92,'SECTION_POINT',RUST,.25,RUST)
        h.annotate((x,y),'P'+str(i+1).zfill(2),color=RUST,bold=True,size=3.2,
                   distance=7,prefer=(-1 if x<(a+c)/2 else 1,-1 if y<(b+d)/2 else 1),dot=False)
    h.section(31.3,1,_air(row)+'   断面轮廓')
    h.metrics(51,[('水平全宽',f'{w:.3f} m'),('竖向全高',f'{ht:.3f} m'),
                  ('轮廓面积',f'{area:.3f} m²'),('轮廓周长',f'{perimeter:.3f} m'),
                  ('轮廓顶点',str(len(uv))+' 个')],9.35)
    h.section(97,2,('轮廓坐标' if len(uv)<=6 else '选列坐标')+'    /    m')
    for x,s in ((320,'点号'),(375,'U'),(404,'V')):
        h.text(x,116,s,3.28,'TABLE_TEXT',TEAL,True,'start' if x==320 else 'end')
    for k,i in enumerate(picks):
        y=125.+8.75*k
        h.line((320,y-5.6),(404,y-5.6),'TABLE_LINE',GRID,.16)
        h.text(320,y,'P'+str(i+1).zfill(2),3.25,'TABLE_TEXT',RUST,True)
        for x,value in zip((375,404),uv[i]):
            h.text(x,y,f'{value:.4f}',3.23,'TABLE_TEXT',INK,False,'end',27)
    h.section(178,3,'局部坐标基准')
    h.text(320,197.8,'方向向量    /    东、北、高程',3.2,'NOTES',GRAY)
    for key,y in (('u',207.),('v',216.)):
        values=row.get(key+'_axis')
        available=isinstance(values,(tuple,list)) and len(values)==3 and all(map(_finite,values))
        value='   '.join(f'{x:+.4f}' for x in values) if available else '未提供'
        h.text(320,y,key.upper(),3.35,'NOTES',TEAL,True)
        h.text(330,y,value,3.3,'NOTES',INK,maxw=74)
    note='等效断面，仅示模型轮廓' if row.get('equivalent') else '模型空间量距单位为米'
    h.text(320,230,note,3.24,'NOTES',WARM if row.get('equivalent') else TEAL,True)
    h.data.update(selected=focus_id,detail=_air(row)+f' · 全宽 {w:.3f} m · 全高 {ht:.3f} m',
                  normal_section=dict(axes=['U','V'],unit='m',vertices=len(uv),width_m=w,equivalent=bool(row.get('equivalent')),
                                      height_m=ht,area_m2=area,perimeter_m=perimeter))
    return h.finish(['本图沿用断面的局部 U、V 轴。尺寸标注为毫米，CAD 模型空间保留轮廓原坐标，单位为米。',
                     '面积与周长按模型闭合折线计算。点号按源轮廓顺序排列，轮廓面积不能直接代替有效通风面积。'],
                    unit='局部坐标 / m')


def _normal_section(h,row):
    mm=_profile_mm(row)
    if not mm:
        h.section(31.3,1,'断面资料')
        h.notes(54,['当前方案未提供可核对的','断面轮廓，图中仅标注轴线。'])
        return
    x0,x1=_ranges([p[0] for p in mm])
    y0,y1=_ranges([p[1] for p in mm])
    w,ht=x1-x0,y1-y0
    need(w>0 and ht>0,'断面边界无效，无法出图。')
    scale=_scale(w/1000,ht/1000,58,43)
    h.section(31.3,1,'法向断面    1 : '+_num(scale))
    cx,cy=359.,68.
    def pos(p):return cx+(p[0]-(x0+x1)/2)/scale,cy-(p[1]-(y0+y1)/2)/scale
    a,b=pos((x0,y0));c,d=pos((x1,y1))
    h.path([pos(p) for p in mm],'SECTION_EDGE',TEAL,.42,fill='#e5f0ef',closed=True)
    h.line((a-2,cy),(c+2,cy),'SECTION_REF',GRAY,.15,(5,1.5,1,1.5))
    h.line((cx,d-2),(cx,b+2),'SECTION_REF',GRAY,.15,(5,1.5,1,1.5))
    for x in (a,c):h.line((x,b+.5),(x,b+5),'DIM',GRAY,.15)
    for y in (b,d):h.line((c+.5,y),(c+5,y),'DIM',GRAY,.15)
    for start,end in [((a,b+4),(c,b+4)),((c+4,d),(c+4,b))]:
        h.line(start,end,'DIM',INK,.18)
        for x,y in (start,end):h.line((x-1,y+1),(x+1,y-1),'DIM',INK,.28)
    h.text(cx,b+8.4,_num(w)+' mm',3.15,'DIM_TEXT',INK,False,'middle')
    h.text(c+6,cy+1.2,_num(ht)+' mm',3.1,'DIM_TEXT',INK,False,'start',402-c-6)
    h.text(362,102,'断面插图另用比例，量距见 UG-03',2.94,'NOTES',WARM,False,'middle',84)
    h.data['section_scale']=scale


def _node_key(r,side):
    node=r.get(side+'_node')
    if node is not None and str(node).strip():
        return str(node),tuple(round(v,5) for v in r[side+'_m'])


def _drift_context(rows,focus,steps=2):
    """Select neighbours using node IDs and actual endpoints, never projected crossings."""
    def keys(r):
        return filter(None,(_node_key(r,side) for side in ('start','end')))
    selected=[focus]
    active=set(keys(focus));seen={focus['airway_id']}
    for _ in range(steps):
        add=[r for r in rows if r['airway_id'] not in seen and any(n in active for n in keys(r))]
        if len(add)+len(selected)>150:break
        selected+=add
        seen.update(r['airway_id'] for r in add)
        active={k for r in add for k in keys(r)}
    return selected


def _route_name(r):
    name=r.get('display_route') or r.get('airway_name') or r.get('route') or ''
    title=re.sub(r'^(?:YX|V)0*'+str(r['airway_id'])+r'\s*','',str(name))
    return _short(title or '井巷段',24)


def _air(r):
    return 'V'+str(r['airway_id']).zfill(3)


def mine_sheet(status,focus_id,local):
    m=status['model'];rows=m['segments'];stamp=status['revision']
    need(type(focus_id) is int and 0<len(rows)<=6000,'请指定可用的井巷方案和巷段。')
    need(all(type(r.get('airway_id')) is int and r['airway_id']>0 and
             all(len(r.get(k,()))==3 and all(map(_finite,r[k])) for k in ('start_m','end_m')) for r in rows) and
         len({r['airway_id'] for r in rows})==len(rows),'轴线坐标或风路编号不完整，请核对井巷方案。')
    focus=next((r for r in rows if r['airway_id']==focus_id),None)
    need(focus,'选定的巷段不在当前版本，请重新选择。')
    name=status['session']
    chosen=_drift_context(rows,focus) if local else list(rows)
    # Draw the selected line last on every sheet.
    chosen=[r for r in chosen if r is not focus]+[focus]
    desc=_air(focus)+'   '+_route_name(focus)
    h=Sheet('UG-02' if local else 'UG-01','井巷局部平面及断面图' if local else '井巷系统总平面图',
            name,stamp,'地下开采   /   井巷工程',bool(status.get('teaching') or m.get('teaching')),
            f'方案第 {status["no"]} 版   /   '+desc)
    outlines={r['airway_id']:_project_body(r) for r in chosen}
    coords=[p for r in chosen for p in (r['start_m'],r['end_m'],*outlines[r['airway_id']])]
    h.frame(coords)
    points=defaultdict(dict);vertical=0
    groups=defaultdict(list)
    for r in chosen:
        a,b=h.xy(r['start_m']),h.xy(r['end_m'])
        groups[tuple(sorted((a,b)))].append(r)
        for side,p in [('start',a),('end',b)]:
            key=_node_key(r,side)
            if key is not None:points[key][r['airway_id']]=(p,r)
    def ink(r):
        if r is focus:return RUST
        dz=abs(r['start_m'][2]-r['end_m'][2])
        return BLUE if dz>.01 else TEAL
    for r in chosen:
        body=outlines[r['airway_id']]
        if not body:continue
        key='FOCUS_BOUNDARY' if r is focus else 'DRIFT_BOUNDARY'
        h.path([h.xy(p) for p in body],key,ink(r) if local or r is focus else '#719194',
               .36 if r is focus else .19,fill=('#f6e0d1' if r is focus else '#e3f1ee') if local else None,closed=True)
    for r in chosen:
        a,b=h.xy(r['start_m']),h.xy(r['end_m'])
        if math.dist(r['start_m'][:2],r['end_m'][:2])<1.e-7:
            vertical+=1
            h.dot(a,1.25,'VERTICAL',VIOLET,.4,WHITE)
            h.line((a[0]-1,a[1]),(a[0]+1,a[1]),'VERTICAL',VIOLET,.18)
            h.line((a[0],a[1]-1),(a[0],a[1]+1),'VERTICAL',VIOLET,.18)
        else:
            tag='FOCUS_AXIS' if r is focus else 'RAMP_AXIS' if ink(r)==BLUE else 'LEVEL_AXIS'
            h.line(a,b,tag,ink(r),.68 if r is focus else .32 if local else .27,(5,1.5,1,1.5) if local and r is not focus else ())
    for r in chosen:
        h.protect([h.xy(r['start_m']),h.xy(r['end_m'])],.93)
        outline=[h.xy(p) for p in outlines[r['airway_id']]]
        if outline:h.protect(outline+outline[:1],.45)
    marked=set()
    for items in points.values():
        if len(items)<2 or any(math.dist(r['start_m'][:2],r['end_m'][:2])<1.e-7 for _,r in items.values()):continue
        pt=next(iter(items.values()))[0]
        if pt not in marked:
            marked.add(pt)
            h.dot(pt,.72 if local else .49,'JUNCTION',LINE,.2,WHITE)
    start,end=focus['start_m'],focus['end_m']
    x1,y1=h.xy(start);x2,y2=h.xy(end)
    for x,y in ((x1,y1),(x2,y2)):h.dot((x,y),1.12,'FOCUS_NODE',RUST,.4,WHITE)
    cp=((x1+x2)*.5,(y1+y2)*.5)
    if not h.annotate(cp,desc,color=RUST,bold=True,size=3.65,distance=12,prefer=(1,-1)):
        h.annotate(cp,_air(focus),color=RUST,bold=True,size=3.25,distance=7,prefer=(1,-1))
    if local:
        for pos,key,st in [(start,'start',(-1,1)),(end,'end',(1,1))]:
            h.annotate(h.xy(pos),_short(focus.get(key+'_node','-'),10)+f'   {pos[2]:.3f} m',
                       color=RUST,bold=True,prefer=st,distance=8,dot=False)
    # Suppress duplicate callouts at coincident plan locations, always keep the selected one.
    labels=0
    for (a,b),rs in sorted(groups.items(),key=lambda entry:-math.dist(*entry[0])):
        if focus in rs or labels>=(36 if local else 22):continue
        r=rs[0]
        mid=((a[0]+b[0])*.5,(a[1]+b[1])*.5)
        if not local and math.dist(a,b)<6:continue
        caption=_air(r)
        if len(rs)>1:caption+=' 等 '+str(len(rs))+' 段'
        elif local and math.dist(a,b)>27:caption+='  '+_short(_route_name(r),13)
        ok=h.annotate(mid,caption,color=ink(r),size=3.12 if local else 2.98,
                      distance=6 if local else 5,prefer=(1 if mid[0]>166 else -1,-1 if mid[1]<141 else 1))
        if not ok and len(rs)==1 and local:ok=h.annotate(mid,_air(r),color=ink(r),size=3.,distance=7)
        labels+=int(ok)
    h.section(104,2,desc)
    horizontal=math.dist(start[:2],end[:2])
    dz=end[2]-start[2]
    grade=f'{100*dz/horizontal:+.3f} %' if horizontal>1.e-7 else '垂直轴线'
    metrics=[('起点标高',f'{start[2]:.3f} m'),('终点标高',f'{end[2]:.3f} m'),
             ('水平投影长',f'{horizontal:.3f} m'),('轴线实长',f'{math.dist(start,end):.3f} m'),
             ('终点减起点',f'{dz:+.3f} m'),('起点至终点坡度',grade)]
    h.metrics(123.5,metrics,9.4)
    _normal_section(h,focus)
    h.section(178,3,'图例')
    dash=(5,1.5,1,1.5) if local else ()
    h.legend(197.5,[('选中巷段',RUST,.65,()),('近水平轴线  |ΔZ| ≤ 0.01 m',TEAL,.32,dash),
                  ('有高差轴线  |ΔZ| > 0.01 m',BLUE,.32,dash),('可核对的断面投影轮廓',LINE,.2,())],8.7)
    h.text(320,232,f'图内 {len(chosen)} 段    /    全方案 {len(rows)} 段',3.2,'NOTES',TEAL,True)
    h.data['detail']=str(len(chosen))+' 条轴线 · '+_air(focus)
    h.data['selected']=focus_id
    h.data['shown']=[r['airway_id'] for r in chosen]
    desc=('本图取选中巷段及相邻节点的两级联系。' if local else '本图叠加各标高井巷，编号择要标注。')
    desc+='平面投影重合不表示实际贯通，轴线方向不表示通风方向。'
    return h.finish([desc,'平面基准   '+_short(m.get('crs') or '以项目文件为准',32)+'    高程基准   '+
                     _short(m.get('z_datum') or '以项目文件为准',35)])



ROAD_FINE,ROAD_MEDIUM,ROAD_HEAVY=.18,.35,.70
ROAD_AXIS=(6,1.5,1,1.5)


class RoadSheet(Sheet):
    """Use one set of paper pens for road sheets, before any user overrides."""
    frame_left=30
    double_frame=False

    def finish(self,*args,**kwargs):
        result=super().finish(*args,**kwargs)
        # Shared furniture (frame, grid, scale, leaders and table) is authored
        # with several stroke weights. Keep fill-only primitives unoutlined.
        for op in self.ops:
            if op.get('color') and op.get('width'):
                width=op['width']
                op['width']=min((ROAD_FINE,ROAD_MEDIUM,ROAD_HEAVY),key=lambda pen:abs(pen-width))
        return result


def _road_model(work,name,pin):
    rr=R.Road()
    card=rr.open(work,name,pin)['info']
    with gzip.GzipFile(fileobj=io.BytesIO(rr.data)) as f:raw=f.read(64*1024**2+1)
    need(len(raw)<=64*1024**2,'道路视图过大，请选取较短的路线。')
    model=json.loads(raw)
    summary=Nav._plan_summary(model,card)
    pts=model['points']
    need(all(_finite(p) for p in pts),'道路坐标不完整。')
    for r in model['sections']:
        need(len(r)==10 and all(type(i) is int and i>=0 for i in r[1:4]) and
             3*(sum(r[1:4])+1)<=len(pts) and all(map(_finite,r[4:6])) and
             abs(math.hypot(*r[4:6])-1)<.00001 and all(v is None or _finite(v) for v in r[8:10]),
             '道路断面的索引或方向无法核对。')
    need(card['sha256']==pin and card['station_count']==summary['stations'],'道路成果有变化。')
    return model,summary


def _road_profile(data,i):
    road=data['sections']
    need(type(i) is int and 0<=i<len(road),'横断面索引超出本次道路范围。')
    ch,c,l,r,nx,ny,gl,gr,dl,dr=road[i]
    o,p=data['origin'],data['points']
    pos=p[c*3:c*3+3]
    centre=[v+o[n] for n,v in enumerate(pos)]
    design=[]
    for j in [*range(c+l,c,-1),c,*range(c+l+1,c+l+r+1)]:
        x,y,z=p[j*3:j*3+3]
        design.append(((x-pos[0])*nx+(y-pos[1])*ny,z+o[2]))
    need(len(design)>=2 and all(b[0]+.000001>=a[0] for a,b in zip(design,design[1:])),
         '设计横断存在回折，请在三维模型中核对。')
    gl=gl or [];gr=gr or []
    require='原地面折线与横断面不一致。'
    need(all(type(row) is list and len(row)==2 and all(map(_finite,row)) for row in gl+gr),require)
    if gl and gr:need(math.dist(gl[0],gr[0])<.0001,require)
    ground=list(reversed(gl))+gr[1 if gl and gr else 0:]
    need(all(b[0]+1e-6>=a[0] for a,b in zip(ground,ground[1:])),require)
    return ch,centre,design,ground,(dl,dr)


def _centre_note(h,x,design_y,ground_y,text):
    """Centre an elevation difference on its datum without hiding a survey or design edge."""
    if abs(design_y-ground_y)<26:
        return False
    l,t,r,b=h.extent
    for label in (text,text.removeprefix('中桩 ')):
        half=plot.text_width(label,3.15,True)*.5+1.6
        for ratio in (.5,.43,.57,.36,.64,.3,.7):
            y=design_y+(ground_y-design_y)*ratio
            for move in (0.,2.,-2.,4.,-4.):
                a,c=x+move-half,x+move+half
                top,bottom=y-3.1,y+3.1
                if a<l+2 or c>r-2 or top<t+2 or bottom>b-2:continue
                if h.clashes(a-1,top-.8,c+1,bottom+.8):continue
                if any(a<right+1.2 and c>left-1.2 and top<bot+1.0 and bottom>high-1.0
                       for left,high,right,bot in h.blocked):continue
                h.blocked.append((a,top,c,bottom))
                h.rect(a,top,c,bottom,'LABEL_BOX',None,0,WHITE)
                h.text(x+move,y+1.,label,3.15,'CENTER_READING',BLUE,True,'middle')
                return True
    return False


def cross_sheet(data,name,pin,i,teaching=False,*,series=False,ground_verified=None):
    from cad_longitudinal import _ground, _difference, _reading
    ch,centre,design,ground,gaps=_road_profile(data,i)
    check=data.get('check') or {}
    verified=(type(check) is dict and check.get('station_count',len(data['sections']))==len(data['sections'])
              and check.get('ground_checked',ground_verified) is True and ground_verified is not False)
    elevation=_ground(data['sections'][i]) if verified else None
    change=_difference(centre[2],elevation)
    st=label_station(ch)
    code='RD-02-'+f'{i+1:04d}' if series else 'RD-02'
    h=RoadSheet(code,st+' 道路横断面图',name,pin,'运输道路   /   横断面',teaching,
            '第 '+str(i+1)+' 断面   /   共 '+f'{len(data["sections"]):,}'+' 个断面')
    h.frame(design+ground,north=False,axes=('偏距','高程'),bounds=(h.frame_left+24,42,305,248))
    reading='中桩 ΔZ '+_reading(change,True)+(' m' if change is not None else '')
    h.data.update(station=ch,detail=st+' · '+str(len(design))+' 个设计点 · '+reading)
    screen=[h.xy(p) for p in design];terrain=[h.xy(p) for p in ground]
    l,t,r,b=h.extent
    cx,cz=h.xy((0,centre[2]))
    h.line((cx,t),(cx,b),'CENTER_LINE',GRAY,ROAD_FINE,ROAD_AXIS)
    if len(ground)>1:
        h.path(terrain,'EXISTING_GROUND',WARM,ROAD_FINE)
        h.protect(terrain)
    h.path(screen,'DESIGN_LINE',TEAL,ROAD_HEAVY)
    h.protect(screen,1.)
    for pt in screen:h.dot(pt,.64,'DESIGN_VERTEX',TEAL,.2,WHITE)
    highest=min(q[1] for q in screen+terrain);lowest=max(q[1] for q in screen+terrain)
    dim_y=lowest+6.5 if b-lowest>=13 else highest-6.5 if highest-t>=13 else None
    if dim_y is not None:
        h.blocked.append((screen[0][0]-2,dim_y-6,screen[-1][0]+2,dim_y+1.5))
        for x,y in (screen[0],screen[-1]):h.protect([(x,y),(x,dim_y)],.5)
    # The two samples share the same measured offset. On a crowded sheet,
    # preserve both numeric values in the table even if a leader cannot fit.
    station_y=h.xy((0,elevation))[1] if elevation is not None else None
    readable=station_y is not None and abs(station_y-cz)>=4
    if readable:
        if abs(station_y-cz)>=10:
            h.line((cx,cz),(cx,station_y),'CENTER_DIFFERENCE',BLUE,.33,(2.3,1.25))
            _centre_note(h,cx,cz,station_y,reading)
        h.protect([(cx,cz),(cx,station_y)],1.)
        h.dot((cx,station_y),1.16,'CENTER_GROUND',WARM,.35,WHITE)
    h.dot((cx,cz),1.16,'CENTER',BLUE,.35,WHITE)
    h.annotate((cx,cz),'中桩设计  '+_reading(centre[2])+' m',color=BLUE,bold=True,distance=11,prefer=(1,-1),dot=False)
    flags={row[1] for row in data['gaps'] if row[0]==ch}
    sides=[]
    for k,(j,key,label,direction) in enumerate([(0,'left','左侧',-1),(-1,'right','右侧',1)]):
        point=design[j];gap=gaps[k];x,y=screen[j]
        need(_finite(gap) or gap is None,'端点高差数据有误。')
        unknown=gap is None
        z=point[1]+gap if not unknown else None
        status='缺地面' if unknown else '待核' if key in flags else '已对照'
        color=RUST if key in flags else INK
        h.dot((x,y),1.0,'ENDPOINT',color,.38,WHITE)
        if status=='待核':
            _,gy=h.xy((point[0],z))
            if t<=gy<=b:
                h.line((x,y),(x,gy),'GAP_LINE',RUST,.48,(2,1))
                h.dot((x,gy),1.03,'GAP_POINT',RUST,.32,WHITE)
                h.annotate((x,(y+gy)*.5),f'{label} ΔZ {gap:+.3f} m',color=RUST,bold=True,
                           distance=8,prefer=(direction,-1),dot=False)
        else:
            h.annotate((x,y),label+'端点  '+f'{point[1]:.3f} m',color=color,bold=True,distance=10,
                       prefer=(direction,-1),dot=False)
        sides.append((point,z,gap,status))
    if readable:
        h.annotate((cx,station_y),'中桩地面  '+_reading(elevation)+' m',color=WARM,bold=True,
                   distance=11,prefer=(-1,-1),dot=False)
    h.data['cross']=dict(index=i,center=centre,gaps=list(gaps),status=[side[-1] for side in sides])
    # Dimension the two true projected offsets. Keep the datum and dimension labels separate.
    y=dim_y
    if y is not None:
        for j in (0,-1):
            q=screen[j]
            if abs(cx-q[0])<19:continue
            mm=abs(design[j][0])
            h.line((q[0],q[1]),(q[0],y+1.4),'DIM',GRAY,.14)
            h.line((q[0],y),(cx,y),'DIM',INK,.2)
            for u in (q[0],cx):h.line((u-1,y+1),(u+1,y-1),'DIM',INK,.25)
            h.text((q[0]+cx)/2,y-1.7,f'{mm:.3f}',3.2,'DIM_TEXT',INK,False,'middle')
    h.section(31.3,1,'中桩信息')
    h.metrics(48.8,[('桩号',st),('东坐标 / m',f'{centre[0]:.3f}'),('北坐标 / m',f'{centre[1]:.3f}'),
                    ('中桩设计 / m',_reading(centre[2])),('中桩原地面 / m',_reading(elevation)),
                    ('中桩高差 / m',_reading(change,True)),
                    ('左、右点数',str(data['sections'][i][2])+'  /  '+str(data['sections'][i][3]))],6.85)
    h.section(94,2,'端点对照  /  m')
    for x,title in ((320,'读数'),(373,'左侧'),(404,'右侧')):
        h.text(x,113,title,3.2,'TABLE_TEXT',GRAY,True,'start' if x==320 else 'end')
    table=[('横向偏距',lambda p,z,g,s:f'{p[0]:.3f}'),('设计高程',lambda p,z,g,s:f'{p[1]:.3f}'),
           ('原地面高程',lambda p,z,g,s:'-' if z is None else f'{z:.3f}'),
           ('高差 ΔZ',lambda p,z,g,s:'-' if g is None else '0.000' if abs(g)<.0005 else f'{g:+.3f}'),
           ('状态',lambda p,z,g,s:s)]
    for n,(label,get) in enumerate(table):
        y=122+n*9.
        h.line((320,y-5.8),(404,y-5.8),'TABLE',GRID,.13)
        h.text(320,y,label,3.1,'TABLE_TEXT',GRAY)
        for j,side in enumerate(sides):
            ink=RUST if n>2 and side[-1]!='已对照' else INK
            h.text(373+j*31,y,get(*side),3.25,'TABLE_TEXT',ink,n>2,'end',28)
    h.text(320,168,'ΔZ = 原地面高程 - 设计高程',3.12,'NOTES',WARM,True)
    h.section(176,3,'图例')
    h.legend(196,[('设计横断线',TEAL,ROAD_HEAVY,()),('原地面线',WARM,ROAD_FINE,()),
                  ('中桩参考线',GRAY,ROAD_FINE,ROAD_AXIS),('待核端点高差',RUST,ROAD_MEDIUM,(2,1))],9.)
    h.text(320,232,'原地面共 '+str(len(ground))+' 个断面点' if ground else '当前断面缺少原地面资料',3.12,'NOTES',GRAY)
    return h.finish(['左右沿用源横断面定义，左侧偏距为负，右侧为正。横纵坐标等比显示。',
                     '保留原始设计断点及原地面折点。端点高差仅供复核，未自动延伸边坡或补齐地形。'],
                    unit='偏距、高程 / m')



def _clip_polyline(poly,extent):
    """Clip each segment to the drawing window. Never join separated contour fragments."""
    x0,y0,x1,y1=extent
    piece=[]
    for (x,y),(u,v) in zip(poly,poly[1:]):
        dx,dy=u-x,v-y
        low,high=0.,1.
        for p,q in [(-dx,x-x0),(dx,x1-x),(-dy,y-y0),(dy,y1-y)]:
            if abs(p)<1.e-12:
                if q<0:low=2;break
                continue
            if p<0:low=max(low,q/p)
            else:high=min(high,q/p)
            if low>=high:break
        if low>=high:
            if len(piece)>1:yield piece
            piece=[];continue
        a,b=(x+low*dx,y+low*dy),(x+high*dx,y+high*dy)
        if piece and math.dist(piece[-1],a)>1.e-6:
            if len(piece)>1:yield piece
            piece=[]
        if not piece:piece=[a]
        piece.append(b)
    if len(piece)>1:yield piece


def _contours(h,data):
    contours=data.get('contours',[])
    if not contours:return 0
    need(type(contours) is list and len(contours)<50000 and
         sum(len(line) for line in contours)<2400000,'地形等高线较多，请缩小范围。')
    o=data['origin']
    used=0
    # Retain complete vertices of selected contours, aligned to a 20 m interval.
    for line in contours:
        need(type(line) is list and len(line)%3==0 and len(line)>=6 and all(_finite(x) for x in line),
             '地形线含异常坐标。')
        level=line[2]+o[2]
        if abs(level-round(level/20)*20)>.0001:continue
        path=[h.xy((line[i]+o[0],line[i+1]+o[1])) for i in range(0,len(line),3)]
        for points in _clip_polyline(path,h.extent):
            h.path(points,'TERRAIN_20M','#a29a88',.13)
            used+=1
    return used


def _line_routing(data):
    # Surface outlines are reconstructed from the actual surface triangle boundaries.
    model=data['points'];o=data['origin']
    group=next((g for g in data.get('groups',[]) if g.get('key')=='surface'),None)
    if not group:return []
    faces=group['faces']
    need(0<len(faces)<=1500000 and len(faces)%3==0 and
         all(type(v) is int and 0<=v<len(model)//3 for v in faces),'行车道面数据不匹配。')
    edges=Counter()
    for i in range(0,len(faces),3):
        a,b,c=faces[i:i+3]
        for x,y in ((a,b),(b,c),(c,a)):
            edges[(min(x,y),max(x,y))]+=1
    graph=defaultdict(set)
    unused=set()
    for (a,b),count in edges.items():
        if count==1 and a!=b:
            graph[a].add(b);graph[b].add(a);unused.add((a,b))
    def get(k):return model[3*k]+o[0],model[3*k+1]+o[1]
    lines=[]
    for seed in sorted(graph,key=lambda k:(len(graph[k])==2,k)):
        for first in sorted(graph[seed]):
            pair=min(seed,first),max(seed,first)
            if pair not in unused:continue
            unused.remove(pair)
            line=[get(seed),get(first)]
            before,pt=seed,first
            while len(graph[pt])==2 and pt!=seed:
                after=next(iter(graph[pt]-{before}))
                edge=min(pt,after),max(pt,after)
                if edge not in unused:break
                unused.remove(edge);line.append(get(after))
                before,pt=pt,after
            lines.append(line)
    return lines


def road_sheet(data,summary,name,pin,index,teaching=False):
    from bisect import bisect_left
    poly=data['points'];origin=data['origin'];rows=data['sections']
    need(type(index) is int and 0<=index<len(rows) and len(rows)>1,'请重新选择道路断面。')
    centres=[[poly[3*row[1]+j]+origin[j] for j in range(3)] for row in rows]
    chain=[row[0] for row in rows];lo,hi=chain[0],chain[-1]
    edge=_line_routing(data)
    h=RoadSheet('RD-01','运输道路平面与中桩高程图',name,pin,'运输道路   /   路线总览',teaching,
            f'{label_station(lo)}  -  {label_station(hi)}')
    h.frame(centres+[p for line in edge for p in line],north=False,bounds=(h.frame_left+24,42,169,248))
    # Keep the arrow entirely above the smaller plan, even for a NE endpoint.
    h.text(159,38.7,'N',3.8,'NORTH',INK,True,'end')
    arrow=[(164,32.5),(161.5,40.5),(164,38.7),(166.5,40.5)]
    h.path(arrow,'NORTH',INK,ROAD_MEDIUM,fill=WHITE,closed=True)
    h.path(arrow[:3],'NORTH',INK,ROAD_FINE,fill=INK,closed=True)
    h.data.update(station=chain[index],detail=f'{len(centres):,} 个真实中桩 · '+label_station(chain[index]))
    used=_contours(h,data)
    for line in edge:
        outline=[h.xy(p) for p in line]
        h.path(outline,'PAVEMENT_EDGE','#31566c',ROAD_FINE)
        h.protect(outline,.45)
    path=[h.xy(p) for p in centres]
    h.path(path,'ALIGNMENT',TEAL,ROAD_FINE,ROAD_AXIS)
    h.protect(path,.45)
    checks={q[0] for q in data['gaps']}
    for j,c in enumerate(chain):
        if c in checks:h.dot(path[j],.46,'OPEN_END',RUST,.18,RUST)
    h.dot(path[index],1.5,'SELECTED',RUST,.46,WHITE)
    h.dot(path[index],.54,'SELECTED',RUST,.18,RUST)
    # Choose actual stations near uniform chainages for the quick-lookup table.
    def nearest(value):
        k=bisect_left(chain,value)
        if not k or k==len(chain):return min(k,len(chain)-1)
        return k-1 if value-chain[k-1]<chain[k]-value else k
    keys={0,index,len(rows)-1}
    for j in range(1,9):keys.add(nearest(lo+j*(hi-lo)/9.))
    lookup=sorted(keys)
    for j in [index,0,len(rows)-1,*lookup]:
        if j not in keys:continue
        keys.remove(j)
        pt=path[j];end=j in (0,len(rows)-1)
        special=j==index
        if not special:h.dot(pt,.82 if end else .53,'STA_MARK',TEAL,.25,WHITE)
        caption=(('起点 ' if j==0 else '终点 ') if end else '')+label_station(chain[j])
        h.annotate(pt,caption,color=RUST if special else TEAL if end else INK,
                   size=3.2 if special or end else 2.94,bold=end or special,
                   distance=7.5 if end or special else 5.,
                   prefer=(1 if pt[0]>(h.extent[0]+h.extent[2])/2 else -1,1 if pt[1]>145 else -1),dot=False)
    h.line((176,31),(176,263),'FRAME',LINE,.27)
    h.text(182,40,'中桩高程变化',4.15,'INSET_TITLE',INK,True)
    h.text(307,40,'纵横非等比  /  m',3.1,'INSET_TITLE',GRAY,False,'end')
    l,t,r,b=198.,52.,305.,120.
    low,high=_ranges([v[2] for v in centres])
    # A full-height millimetre of grade noise can look like a major ramp.
    # Keep at least one metre on the ordinate and show unique tick labels.
    pad=max(0.,(1.-(high-low))/2.)
    z0,z1=low-pad,high+pad
    xp=lambda j:l+(r-l)*(chain[j]-lo)/(hi-lo)
    yp=lambda z:b-(z-z0)*(b-t)/(z1-z0)
    for i in range(5):
        z=z0+i*(z1-z0)/4
        y=yp(z)
        h.line((l,y),(r,y),'PROFILE_GRID',GRID,.15)
        h.text(l-2,y+1,_num(round(z,2)),2.9,'PROFILE_TEXT',GRAY,False,'end',15)
        x=l+(r-l)*i/4
        h.line((x,t),(x,b),'PROFILE_GRID',GRID,.13)
        h.text(x,b+5,_num(round(lo+(hi-lo)*i/4,2)),2.9,'PROFILE_TEXT',GRAY,False,
               'start' if i==0 else 'end' if i==4 else 'middle',21)
    h.path([(xp(i),yp(p[2])) for i,p in enumerate(centres)],'PROFILE_TRACE',TEAL,ROAD_HEAVY)
    h.line((xp(index),t),(xp(index),b),'PROFILE_SELECTED',RUST,.23,(3,1))
    h.dot((xp(index),yp(centres[index][2])),1.25,'PROFILE_SELECTED',RUST,.42,WHITE)
    h.text(182,133,'所选中桩',3.1,'INSET_TITLE',GRAY)
    h.text(201,133,label_station(chain[index]),3.45,'INSET_TITLE',RUST,True)
    h.text(307,133,f'{centres[index][2]:.3f} m',3.45,'INSET_TITLE',RUST,True,'end')
    h.line((176,140),(314,140),'FRAME',LINE,.25)
    h.text(182,149,'选列断面',4.15,'INSET_TITLE',INK,True)
    h.text(307,149,'按实际桩号列示',3.1,'INSET_TITLE',GRAY,False,'end')
    h.rect(182,153,308,161,'PANEL',None,0,PALE)
    for j,(label,x) in enumerate([('序号',185),('桩号',204),('中桩高程 / m',277),('待核端',305)]):
        h.text(x,158.6,label,3.1,'INSET_TITLE',TEAL,True,'start' if j<2 else 'end')
    flags=Counter(gap[0] for gap in data['gaps'])
    for i,j in enumerate(lookup):
        focus=j==index
        y=167+8.3*i
        if focus:h.rect(182,y-5.7,308,y+2.3,'PANEL',None,0,'#fff0e5')
        color=RUST if focus else INK
        vals=[(f'{j+1:,}',185),(label_station(chain[j]),204),(f'{centres[j][2]:.3f}',277),
              (str(flags[chain[j]]) if summary['ground'] else '-',305)]
        for k,(txt,x) in enumerate(vals):
            h.text(x,y,txt,3.2,'STATION_TABLE',color,focus,'start' if k<2 else 'end',17 if k==0 else 40)
        h.line((182,y+2.5),(308,y+2.5),'STATION_RULE',GRID,.13)
    total=sum(summary['sides'])
    h.section(31.3,1,'道路数据')
    h.metrics(51,[('桩号差',f'{hi-lo:,.3f} m'),('已建横断面',f'{len(rows):,}'),
                  ('最低中桩高程',f'{low:.3f} m'),('最高中桩高程',f'{high:.3f} m'),
                  ('待核断面',str(summary['flagged']) if summary['ground'] else '无原地面对照'),
                  ('左侧 / 右侧待核端',' / '.join(map(str,summary['sides'])) if summary['ground'] else '-')])
    h.section(104,2,'所选断面')
    pos=centres[index]
    h.metrics(123,[('桩号',label_station(chain[index])),('东坐标 / m',f'{pos[0]:.3f}'),
                   ('北坐标 / m',f'{pos[1]:.3f}'),('中桩高程 / m',f'{pos[2]:.3f}')])
    if summary['worst']:
        j,k,delta=summary['worst']
        h.text(320,161,'最大绝对端点高差   '+('左侧' if k=='left' else '右侧'),3.15,'NOTES',WARM)
        h.text(320,169,label_station(chain[j])+f'    {delta:+.3f} m',3.75,'NOTES',RUST,True)
    else:h.text(320,165,'无可比较的待核高差',3.24,'NOTES',GRAY)
    h.section(178,3,'图例')
    legend=[('路线中线',TEAL,ROAD_FINE,ROAD_AXIS)]
    if edge:legend.append(('行车道面边界','#31566c',ROAD_FINE,()))
    if used:legend.append(('地形等高线  /  20 m','#a29a88',ROAD_FINE,()))
    h.legend(197,legend,8.8)
    h.dot((327,222),.75,'LEGEND',RUST,.2,RUST);h.text(339,223,'待核断面',3.2,'LEGEND_TEXT')
    h.dot((327,230),1.32,'LEGEND',RUST,.4,WHITE);h.text(339,231,'所选中桩',3.2,'LEGEND_TEXT')
    return h.finish(['左侧平面图保留源文件东、北坐标。中桩高程变化按实际桩号绘制，横纵方向分开缩放。',
                     '平面图按图签比例打印。中间为辅助读数图表。待核端点高差取原地面高程减设计高程。'])



BATCH_SIZE=50


def _road_position(data, ids, index):
    """Reference the original route. A side filter must never renumber the review book."""
    from bisect import bisect_left
    rows=data['sections']
    def ref(i):
        m=rows[i][0]
        return dict(index=i,station=m,label=label_station(m))
    def marker(k):
        if not 0<=k<len(ids):
            return None
        batch,page=divmod(k,BATCH_SIZE)
        return dict(**ref(ids[k]),batch=batch,page=page)
    p=bisect_left(ids,index)
    included=p<len(ids) and ids[p]==index
    return dict(**ref(index),current=marker(p) if included else None,
                before=marker(p-1),after=marker(p+1 if included else p))


def _road_drawings(data,summary,ref,pin):
    """Use one page per station, even when the two sides both need review."""
    name=ref['name']
    pending={gap[0] for gap in data['gaps']}
    ids=[i for i,r in enumerate(data['sections']) if r[0] in pending]
    total=len(ids)
    need(total==summary['flagged'],'待核断面数量与路线资料不符。')
    volumes=(total+BATCH_SIZE-1)//BATCH_SIZE
    meta=dict(total=total,size=BATCH_SIZE,volumes=volumes)
    if 'batch' not in ref:
        idx=ref['index']
        result=[road_sheet(data,summary,name,pin,idx),
                cross_sheet(data,name,pin,idx,ground_verified=summary.get('ground') is True)]
        # Keep the plan and selected cross section in their original positions.
        # Unavailable profiles must not be replaced by geometry from another station.
        from cad_longitudinal import longitudinal_sheet
        profile=longitudinal_sheet(data,summary,name,pin,idx)
        if profile is not None:
            result.append(profile)
        meta['longitudinal']=profile is not None
        meta['position']=_road_position(data,ids,idx)
    else:
        begin=ref['batch']*BATCH_SIZE
        need(0<=begin<total,'当前没有这一册待核断面，请重新读取道路。')
        take=ids[begin:begin+BATCH_SIZE]
        result=[cross_sheet(data,name,pin,i,series=True,ground_verified=summary.get('ground') is True)
                for i in take]
        meta.update(batch=ref['batch'],first=label_station(data['sections'][take[0]][0]),
                    last=label_station(data['sections'][take[-1]][0]))
    result[0]['pending_book']=meta
    return result


def _station_csv(sheets,rows):
    """Fixed fields only. An unavailable ground reading is always blank, never zero."""
    import csv
    target=io.StringIO(newline='')
    out=csv.writer(target)
    out.writerow(['图册页码','图号','路线断面序号','桩号','里程_m','中桩东坐标_m','中桩北坐标_m','中桩设计高程_m',
                  '左侧状态','左侧高差_m','右侧状态','右侧高差_m','DXF文件'])
    for i,(sheet,row) in enumerate(zip(sheets,rows,strict=True),1):
        q=sheet['cross']
        values=[]
        for status,gap in zip(q['status'],q['gaps'],strict=True):
            values.extend([status,'' if gap is None else str(gap)])
        ch=sheet['station'];label=label_station(ch)
        out.writerow([i,sheet['code'],q['index']+1,"'"+label if label.startswith('-') else label,
                      ch,*q['center'],*values,row['drawing']])
    return target.getvalue().encode('utf-8-sig')


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _doc(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf8')


def _request_check(work,args):
    common={'kind','task','workspace_id','project','source','page','mono'}
    export=args.get('task')=='publish'
    if 'styles' in args:
        import cad_appearance
        cad_appearance.normalize(args['styles'])
        common.add('styles')
    if not export and args.get('vectors') is True:common.add('vectors')
    if not export and 'styles' in common and args.get('review') is True:common.add('review')
    if export and args.get('zip') is True:common.add('zip')
    need(args.get('task') in ('preview','publish') and args.get('kind')=='cad_sheet' and
         set(args)==(common|{'ticket','book','dwg'} if export else common) and
         args['workspace_id']==Nav.workspace_id(work) and type(args['mono']) is bool and
         type(args['page']) is int and 0<=args['page']<512 and type(args['project']) is str and
         0<len(args['project'])<=255 and type(args['source']) is dict,'请从项目中重新打开 CAD 出图。')
    if export:
        need(type(args['ticket']) is str and re.fullmatch('[0-9a-f]{64}',args['ticket']) and
             type(args['book']) is bool and type(args['dwg']) is bool and not (args['book'] and args['dwg']),
             'DWG 按当前图幅单张核验。')
    ref=args['source'];kind=ref.get('type')
    need(kind in ('pit','mine','road','report'),'无法识别出图来源。')
    fields={'type','name','pin'}
    if kind=='mine':
        fields.add('airway')
        if ref.get('vent') is True:fields.add('vent')
    if kind=='road':fields.add('batch' if 'batch' in ref else 'index')
    need(set(ref)==fields and type(ref['name']) is str and 0<len(ref['name'])<=255 and
         type(ref['pin']) is str and re.fullmatch('[0-9a-f]{64}',ref['pin']),'模型名称或版本无效。')
    need(all(not re.search(r'[\x00-\x1f\\/:*?"<>|]',s) and s not in ('.','..') and
             s.strip()==s and not s.endswith('.') for s in (args['project'],ref['name'])),
         '请使用工作区中明确的项目名。')
    if kind=='mine':
        need(ref['airway'] is None or type(ref['airway']) is int and ref['airway']>0,
             '请重新选择巷段。')
    if kind=='road':
        if 'batch' in ref:
            need(type(ref['batch']) is int and 0<=ref['batch']<5000,'请重新选择待核断面分册。')
        else:need(type(ref['index']) is int and ref['index']>=0,'请重新选择中桩。')
    return kind


def _checked_drawing(path, limit, digest, size=None):
    """Hash exactly the bytes used. The source can change after verification."""
    with L.api().regular(path, limit).open('rb') as stream:
        raw = stream.read(limit+1)
    need(0 < len(raw) <= limit and (size is None or len(raw)==size) and
         _digest(raw)==digest, '图册来源文件与移交记录不符。')
    return raw


def _drawing_code(asset):
    """Map the public design_geometry renderer's relative SVG names to A3 sheet IDs."""
    name=asset.stem
    if len(asset.parts)==1 and name in ('plan','section'):
        return 'P01' if name=='plan' else 'A–A′'
    if len(asset.parts)==2:
        if asset.parent.name=='planes' and re.fullmatch(r'[BL][0-9]{2,3}',name):
            return name
        if asset.parent.name=='detail':
            if name=='00-block-section':
                return 'M00'
            m=re.fullmatch(r'([0-9]{2,3})-block-plane',name)
            if m and int(m[1]):
                return 'M'+m[1]
    raise L.LinkError('仅支持工作台生成的标准 A3 图件。')


def _review_drawings(work, name, pin):
    """Forward just the selected, digest-matched drawings. No project paths go to the renderer."""
    need(type(pin) is str and re.fullmatch(L.HASH,pin),'请指定报告版本。')
    pin=pin.lower()
    root,check=L._source(work,name,pin)
    need(check.get('ok') and check.get('baseline_sha256')==pin and check.get('status')=='study',
         '请先核对报告与方案。')
    api=L.api()
    baseline=root/L.project_check.BASELINE
    raw=_checked_drawing(baseline,8*1024**2,pin)
    # The existing project checker has verified this snapshot against the supplied pin.
    records=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=api.unique,
                       parse_constant=api.invalid_constant).get('files')
    need(type(records) is dict,'无法核对报告中的图页。')
    prefix=L.GEO.rpartition('/')[0]+'/'
    for key,info in records.items():
        if not key.startswith(prefix) or not key.lower().endswith('.svg'):
            continue
        asset=api.relative(key[len(prefix):])
        need(key==prefix+asset.as_posix() and asset.suffix=='.svg' and type(info) is dict and
             type(info.get('bytes')) is int and 0<info['bytes']<=24*1024**2 and
             type(info.get('sha256')) is str and re.fullmatch(L.HASH,info['sha256']),
             '图件名称、大小或摘要无效。')
        code=_drawing_code(asset)
        yield code,_checked_drawing(root/prefix/asset,24*1024**2,info['sha256'],info['bytes'])
    _checked_drawing(baseline,8*1024**2,pin)


def _load(engine,args,*,catalog=None,vector_options=None,check_options=None,originals=None):
    work=engine.work
    kind=_request_check(work,args)
    ref=args['source'];name,pin=ref['name'],ref['pin']
    changed='工作区、项目归属或版本已变化，请重新打开 CAD 出图。'
    if kind=='report':
        need(args['project']==name,changed)
        import cad_report
        sheets=cad_report.read_sheets(_review_drawings(work,name,pin))
        for s in sheets:
            s.update(ratio='按原图签',unit='图面毫米',detail='封存报告图幅 · 图面坐标')
    else:
        h=engine.home()
        need(h.get('workspace_id')==args['workspace_id'] and work==engine.work,changed)
        g=next((g for g in h['projects'] if g['name']==args['project']),None)
        need(g,changed)
        if kind=='pit':
            need(g.get('lesson')=='pit' and g.get('view')=='bundle' and
                 name==g['name'] and g.get('modelStamp')==pin,changed)
            model=engine.request('project_model',dict(project=name,session=None))
            pin=_digest(_doc(model))
            sheets=[pit_sheet(model,name,pin)]
            from cad_pit_section import pit_section_sheet
            cut=pit_section_sheet(model,name,pin)
            if cut is not None:
                sheets.append(cut)
        elif kind=='mine':
            need(name in g['sessions'] and any(r['session']==name and r['revision']==pin for r in h['sessions']),changed)
            state=S.status(work,name,verify=True)
            need(state['revision']==pin and state['session']==name and state.get('model',{}).get('segments'),changed)
            need(state.get('state')=='clean' and not state.get('pending') and not state.get('settling'),
                 '工作副本有待核对内容，请完成处理后再出图。')
            from desk_api import viewport_frames
            viewport_frames(work,state)
            focus=ref['airway'] or state['model']['segments'][0]['airway_id']
            if ref.get('vent'):
                from cad_vent import vent_sheet
                ventilation=vent_sheet(state,focus)
                need(ventilation,'当前风路没有可核对的通风资料。请选有风量或设施的实体风路。')
                sheets=[ventilation]
            else:
                sheets=[mine_sheet(state,focus,True),mine_sheet(state,focus,False)]
                normal=normal_sheet(state,focus)
                if normal:sheets.append(normal)
        else:
            from project_shelf import road_owner
            need(road_owner(h,name,pin)==args['project'],changed)
            data,summary=_road_model(work,name,pin)
            sheets=_road_drawings(data,summary,ref,pin)
    if kind=='road' and 'batch' not in ref and args['page']==2 and len(sheets)==2:
        need(False,'未取得可用的纵断面。请先核对中桩顺序和高程，也可改看路线平面。')
    need(work==engine.work and len(sheets)>args['page'],changed)
    if originals is not None:originals.extend(sheets)
    styles={}
    if 'styles' in args:
        import cad_appearance as ink
        import cad_keys
        styles=ink.normalize(args['styles'])
        if catalog is not None:
            original=sheets[args['page']]
            catalog.update(ink.describe(original))
            cfg=styles.get(catalog['family'],{})
            if vector_options is not None and args.get('vectors') is True:
                vector_options['pick']=ink.pick_resolver(original,cfg,catalog)
            if check_options is not None and args.get('review') is True:
                check_options.update(original=original,config=cfg)
        if styles:
            sheets=[ink.apply(s,styles.get(cad_keys.family(s['code']))) for s in sheets]
    return sheets,pin,_ticket(args,sheets,pin,styles)


def _ticket(args,sheets,pin,styles):
    # Bind colour mode and page, not an output path. Publication recomputes all geometry.
    seal={k:args[k] for k in ('project','workspace_id','source','mono','page')}
    if styles:seal['styles']=styles
    seal['digest']=pin
    seal['order']=[s['code'] for s in sheets]
    seal['format']='workbench-cad/1'
    seal['drawings']=[_digest(_doc(s)) for s in sheets]
    return _digest(json.dumps(seal,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())


_ZIP_LIMIT=64*1024**2


def _review_archive(folder,names,dest):
    """Include only the in-memory allowlist for this publication, with no source files."""
    import zipfile
    with dest.open('xb') as raw,zipfile.ZipFile(raw,'w',compression=zipfile.ZIP_DEFLATED,allowZip64=False) as z:
        for name,digest in sorted(names.items()):
            need(Path(name).name==name and name not in ('.','..') and '/' not in name and
                 '\\' not in name and ':' not in name,'出图包文件名无效。')
            body=S.file(folder/name,64*1024**2).read_bytes()
            need(_digest(body)==digest,'图纸打包前已变化，请重新出图。')
            z.writestr(name,body)
    if dest.stat().st_size>_ZIP_LIMIT:return None
    # Check the flat ZIP exactly as a recipient will read it, before promoting either output.
    with zipfile.ZipFile(dest) as z:
        need(z.namelist()==sorted(names) and all(_digest(z.read(k))==v for k,v in names.items()),
             '出图包回读不一致，请重新出图。')
    return L.sha(S.file(dest,_ZIP_LIMIT))


def _save(engine,args,sheets,pin,ticket):
    import tempfile
    work=engine.work
    need(args['ticket']==ticket and Nav.workspace_id(work)==args['workspace_id'],
         '预览与当前文件不一致，请重新预览。')
    current=sheets[args['page']]
    book=args['book'];mono=args['mono']
    need(not book or len(sheets)>1,'当前来源只有一张图，请单张出图。')
    output=sheets if book else [current]
    root=S.local(L.folder(work)/'工作台导出')
    root.mkdir(exist_ok=True,parents=True)
    series=args['source']['type']=='road' and 'batch' in args['source']
    label={'road':'运输道路','mine':'井巷','pit':'采场','report':'报告'}[args['source']['type']]
    if series:label='待核断面-'+str(args['source']['batch']+1)
    stamp=datetime.now().astimezone()
    serial=stamp.strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]
    dest=S.local(root/('CAD-'+label+'-'+serial))
    names={};pages=[]
    archive=None;zip_sha=None;zip_warning=None
    pdf='A3-'+label+('图册' if book else '复核图')+'.pdf'
    dwg_ok=False;issue=None;size=0;wide=False
    with tempfile.TemporaryDirectory(prefix='.cad-',dir=root) as tmp:
        folder=S.local(Path(tmp)/'ready')
        folder.mkdir()
        def put(name,body):
            nonlocal size
            size+=len(body)
            need(name not in names and Path(name).name==name and 0<len(body)<=64*1024**2 and size<=256*1024**2,
                 '出图文件超出范围，请选择单张图纸。')
            with (folder/name).open('xb') as f:f.write(body)
            names[name]=_digest(body)
        for i,sheet in enumerate(output):
            code=re.sub('[^A-Za-z0-9_-]','',sheet['code'])[:20] or 'Sheet'
            title=f'{i+1:02}-{code}-'+(label_station(sheet['station']) if series else label)
            raw=plot.dxf(sheet,mono)
            audit=plot.compare(raw)
            # inspector/core.cjs handles fewer than 160,000 lines per drawing.
            # Dense longitudinal profiles can reach that bound before the byte limit.
            wide=wide or len(raw)>8*1024**2 or raw.rstrip().count(b'\n')+1>=160000
            put(title+'.dxf',raw)
            page=dict(code=sheet['code'],title=sheet['title'],drawing=title+'.dxf',ratio=sheet['ratio'],
                      coordinate_basis=sheet['unit'],dxf=audit)
            if 'station' in sheet:page['station']=sheet['station']
            if 'cross' in sheet:page['cross']=sheet['cross']
            if 'selected' in sheet:page['airway']=sheet['selected']
            if 'section_scale' in sheet:
                page.update(inset_scale_denominator=sheet['section_scale'],measure_section_on='UG-03')
            for detail in ('normal_section','pit_section','longitudinal','vent'):
                if detail in sheet:page[detail]=sheet[detail]
            if args['dwg']:
                try:
                    binary,check=plot.dwg(dict(sheet,mono=mono),raw)
                except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired,UnicodeError,ImportError,KeyError):
                    issue='DWG 未通过另存或重开复核。请检查 AutoCAD 2026 控制台、授权和字体。已保留 DXF 与 PDF。'
                else:
                    put(title+'.dwg',binary)
                    page.update(dwg=title+'.dwg',dwg_readback=check)
                    dwg_ok=True
            pages.append(page)
        put(pdf,plot.pdf(output,mono))
        csv_name='断面索引.csv' if series else None
        if series:put(csv_name,_station_csv(output,pages))
        book_index='图纸清单.json'
        m=dict(schema='workbench-cad/1',project=args['project'],source=args['source'],source_sha256=pin,
               generated=stamp.isoformat(timespec='seconds'),files=names.copy(),pdf=pdf,sheets=pages,
               index_csv=csv_name,pending_book=sheets[0].get('pending_book') if series else None,
               monochrome=mono,dwg_requested=args['dwg'],dwg_verified=dwg_ok,warning=issue,
               scope='A3 复核图。封存报告图签沿用原报告，坐标单位详见每页。',production_approval=False)
        if args.get('styles'):
            import cad_keys
            import cad_appearance
            profiles=cad_appearance.normalize(args['styles'])
            used={cad_keys.family(s['code']) for s in output}
            subset={k:v for k,v in profiles.items() if k in used}
            if subset:
                m['appearance_sha256']=_digest(json.dumps(subset,ensure_ascii=False,sort_keys=True,
                                                        separators=(',',':'),allow_nan=False).encode('utf8'))
                m['styled_families']=sorted(subset)
        manifest_data=json.dumps(m,indent=2,ensure_ascii=False,allow_nan=False).encode('utf8')
        put(book_index,manifest_data)
        wide=(wide or len(manifest_data)>3*1024**2 or len(names)>516 or size>128*1024**2 or
              sum(page['dxf']['entities'] for page in pages)>65000)
        need(S.tree(folder)==names,'出图写入校验未通过。')
        # Keep the sealed directory usable on its own. Never put a ZIP inside its own file set.
        publish=folder
        if args.get('zip'):
            archive_name=label+'-'+serial+'.zip'
            packed=Path(tmp)/'review.zip'
            if not wide:zip_sha=_review_archive(folder,names,packed)
            if zip_sha:
                publish=S.local(Path(tmp)/'package')
                publish.mkdir()
                folder.rename(publish/'图纸')
                packed.rename(publish/archive_name)
                expected={'图纸/'+k:v for k,v in names.items()}
                expected[archive_name]=zip_sha
                need(S.tree(publish)==expected,'出图包写入校验未通过。')
                archive=str(dest/archive_name)
            else:
                zip_warning='本册超过离线复核容量，未生成 ZIP。图纸和清单已保留，可缩小范围后再打包。'
        # Account for long native conversion and project switches. Never promote stale outputs.
        _,again,confirmed=_load(engine,args)
        need(work==engine.work and again==pin and confirmed==ticket,'出图期间项目已变化，未发布，请重新预览。')
        need(S.local(root)==root and not dest.exists(),'请重新选择安全的工作区目录。')
        publish.rename(dest)
        if archive:dest=dest/'图纸'
    return dict(ok=True,zip=archive,zip_sha256=zip_sha,zip_warning=zip_warning,folder=str(dest),manifest=str(dest/book_index),manifest_sha256=names[book_index],
                pdf=str(dest/pdf),csv=str(dest/csv_name) if csv_name else None,pages=len(pages),file=str(dest/pages[0]['drawing']) if not book else None,
                dwg=str(dest/pages[0]['dwg']) if dwg_ok else None,warning=issue,
                ticket=ticket,dwg_verified=dwg_ok,bytes=size,source_sha256=pin,review_oversize=wide)


def _check_page(args,sheets,catalog,options):
    import cad_keys,cad_standards
    page=args['page']
    report=cad_standards.review(sheets[page],mono=args['mono'],appearance=catalog,**options)
    count=sum(cad_keys.family(s['code'])==catalog['family'] for s in sheets)
    report['page']=dict(number=page+1,total=len(sheets),family_count=count,scope='family')
    return report


def request(engine,args):
    trial='trial' in args
    if trial:
        import cad_trial
        token,text,display=cad_trial.validate(args)
        args={k:v for k,v in args.items() if k!='trial'}
    catalog={} if 'styles' in args and args['task']=='preview' else None
    vector_options={};check_options={}
    originals=[] if trial else None
    sheets,pin,ticket=_load(engine,args,catalog=catalog,vector_options=vector_options,
                            check_options=check_options,originals=originals)
    if trial:
        need(ticket==token,'当前图纸或样式已变动，请更新预览后重新试用。')
        review=_check_page(args,sheets,catalog,check_options)
        return cad_trial.preview(args,text,review,originals,sheets,pin,ticket,_ticket,display)
    sheet=sheets[args['page']]
    if args['task']=='preview':
        result=dict(ok=True,pages=[dict(code=s['code'],title=s['title']) for s in sheets],
                    preview=plot.thumbnail(sheet,args['mono']),ticket=ticket,source_sha256=pin,
                    mode=args['source']['type'],page=args['page'],mono=args['mono'],
                    ratio=sheet['ratio'],unit=sheet['unit'],detail=sheet['detail'],
                    pending_book=sheets[0].get('pending_book'))
        if args['source']['type']=='road':
            if 'batch' in args['source']:
                result['road_position']=dict(index=sheet['cross']['index'],station=sheet['station'],
                                              label=label_station(sheet['station']))
            else:
                result['road_position']=sheets[0]['pending_book']['position']
                result['pending_book']={k:v for k,v in result['pending_book'].items() if k!='position'}
        if catalog is not None:result['appearance']=catalog
        if check_options:
            try:
                result['review']=_check_page(args,sheets,catalog,check_options)
            except (OSError,ValueError,KeyError,TypeError,ImportError,IndexError,OverflowError):
                result['review']=None
        # Optional display data never enter the ticket or a saved CAD document.
        if args.get('vectors') is True:
            try:
                result['vectors']=plot.preview_vectors(sheet,args['mono'],**vector_options)
            except (ValueError,OverflowError,OSError,UnicodeError):
                result['vectors']=None
        return result
    return _save(engine,args,sheets,pin,ticket)
