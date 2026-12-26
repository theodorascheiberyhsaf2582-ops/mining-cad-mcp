"""Default P27/P28/V42 teaching domain only. Source CSV + independent analytic planes."""
import argparse
import csv
from decimal import Decimal as D
from pathlib import Path
from bundle_dxf import Entity, _write
from h_grid import require
import lab_geo


def make(geo, out):
    source=geo/'41_全模型.csv'
    require(source.stat().st_size <= 2048000,'仅接受默认教学表')
    with source.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    require(len(rows)==1440,'基本格总数不符')
    mat={v:i+1 for i,v in enumerate('ORE FOOT HANG Q AIR DEEP'.split())}
    seen=set()
    groups={'full':[],'picked':[],'ore':[]}
    for slot,r in enumerate(rows,1):
        x,y,z=map(D,(r['E'],r['N'],r['Z']))
        require((x,y,z) not in seen and 5<=x<=55 and (x-5)%10==0 and
                D('2.5')<=y<=D('37.5') and (y-D('2.5'))%5==0 and 73<=z<=131 and (z-73)%2==0,'格心错误')
        seen.add((x,y,z))
        up=D(r['地表Z'])
        down=D(r['终了面Z'])
        require(up==120+D('.04')*x+D('.05')*y and down==76+D('.05')*x,'非默认教学面')
        inside=down<z<=up
        unit=mat[r['材料']]
        require(str(int(inside))==r['入选'] and inside==(unit<=4) and D(r['体积m3'])==100,'入选或体积不符')
        material=1 if unit==1 else 2 if inside else 0
        density=r['密度t每m3'] or '-1'
        require(D(density)==[D(-1),D('2.7'),D('2.3')][material],'本练习密度不符')
        a=[x,y,z,10,5,2,slot,unit,material,density,-1,r['块号'],slot+1]
        groups['full'].append(a)
        if inside:groups['picked'].append(a)
        if material==1:groups['ore'].append(a)
    require([len(a) for a in groups.values()]==[1440,1077,198],'非默认练习材料')
    out.mkdir(parents=True,exist_ok=False)
    for g,a in groups.items():
        with (out/(g+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow('x y z dx dy dz SLOT UNIT MAT DENS TFE id source_line'.split())
            w.writerows(a)
        with (out/(g+'.txt')).open('x',encoding='gb18030',newline='') as f:
            w=csv.writer(f)
            w.writerow(['3DMine块体模型','旋转角度0.0000'])
            w.writerow(' X,Y,Z,X长度,Y长度,Z长度,SLOT,UNIT,MAT,DENS,TFE,'.split(','))
            w.writerows([*b[:11],''] for b in a)
    for name,plane in [('TOP',lab_geo.terrain),('BOTTOM',lab_geo.pit)]:
        for margin in [False,True]:
            xs=[5+10*j for j in range(6)]
            ys=[2.5+5*j for j in range(8)]
            if margin:xs,ys=[0,*xs,60],[0,*ys,40]
            def node(x,y):return (x,y,round(plane(x,y),6))
            faces=[]
            for a,b in zip(xs,xs[1:]):
                for c,d in zip(ys,ys[1:]):
                    p,q,r,t=node(a,c),node(b,c),node(b,d),node(a,d)
                    faces.extend([Entity('faces',(p,q,r)),Entity('faces',(p,r,t))])
            code=name+('_EDGE' if margin else '')
            _write(out/(code+'.dxf'),{code:faces},{code:[list(range(len(faces)))]})
    print('P28 参考表 1440/1077/198。TOP 与 BOTTOM 各 48 点 70 片，EDGE 各 80 点 126 片。')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('geo',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    make(a.geo,a.out)
