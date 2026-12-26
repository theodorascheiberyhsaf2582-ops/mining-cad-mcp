"""Fictional surface district, inspection gallery, industrial structures and road surfaces."""
import math
import random
from fabric import plus, minus, offset, unit, cross, orient, affine, rgb
from roads import Terrain, PADS, ease, half, station_point

WHITE="#ebece5"
WALL="#cfd9db"
BLUE="#41819b"
TEAL="#306c78"
ROOF="#517f95"
GRAPHITE="#3d5059"
STEEL="#647782"
DARK="#1f3b47"
GLASS="#386577"
COAL="#495760"
YELLOW="#f5bc41"
RED="#df6840"
PLUM="#996449"
CONCRETE="#afb8b9"
SLAB="#9daaa7"
BRIGHT="#f5f4da"
SLATE="#697a78"


def blend(c,d,t):
    t=max(0.,min(1.,t))
    return "#%02x%02x%02x"%tuple(round(a+(b-a)*t) for a,b in zip(rgb(c),rgb(d)))


def bench(x,y):
    return min(math.hypot(max(0,a-x,x-b),max(0,c-y,y-e)) for a,b,c,e,h in PADS)


def landscape(scene,roads):
    terrain=Terrain(roads)
    rng=random.Random(341287)
    def point(x,y):
        z=terrain.get(x,y,True)
        if bench(x,y)<.01:z-=.64
        return (x,y,z)
    def shade(x,y,z):
        a=.5+.24*math.sin(x/45+y/61)+.23*math.sin(y/89-x/54)+rng.uniform(-.10,.10)
        lo=blend("#517865","#87a472",a)
        hi=blend("#3d665b","#65906e",a)
        mid=blend(lo,hi,ease((z-970)/130))
        return blend(mid,"#a69d80",ease((z-1112)/138.)*.85)
    # Split at strip boundaries to stay within the DXF R12 polyface index limit.
    grid={}
    nx,ny=164,130
    for j in range(ny+1):
        for i in range(nx+1):
            x=-820+10*i;y=-650+10*j
            if i not in (0,nx) and j not in (0,ny):
                x+=rng.uniform(-1.55,1.55);y+=rng.uniform(-1.55,1.55)
            p=point(x,y)
            grid[i,j]=(p,shade(*p))
    for z,lo,hi in [(0,0,32),(1,32,64),(2,64,97),(3,97,130)]:
        o=scene.item(f"TIN-{z+1}","虚拟山地地形","terrain",f"TR_TIN_{z+1}",medium="surface",
                    caption="自然地形示意",note="虚构高程与台地，以 10 m 左右网格显示。",color="#729672")
        verts=[];colors=[];f=[]
        for j in range(lo,hi+1):
            for i in range(nx+1):
                p,col=grid[i,j]
                verts.append(p);colors.append(col)
                if j<hi and i<nx:
                    a=(j-lo)*(nx+1)+i;b=a+1;c=b+nx;d=c+1
                    f.extend([(a,b,d),(a,d,c)] if (i+j)%2 else [(a,b,c),(b,d,c)])
        o.mesh(verts,f,colors)
    rim=[grid[i,0][0] for i in range(nx)]+[grid[nx,j][0] for j in range(ny)]
    rim+=[grid[i,ny][0] for i in range(nx,0,-1)]+[grid[0,j][0] for j in range(ny,0,-1)]
    for k,(bot,top,color) in enumerate([(-30,-10,"#665950"),(-10,0,"#887359")]):
        o=scene.item(f"BED-{k+1}","地形分块边缘","terrain","TR_RIM",medium="surface",caption="展示边界",color=color)
        o.rings([[(x,y,z+d) for x,y,z in rim] for d in (bot,top)],color,caps=False)
    for j,(x1,x2,y1,y2,z) in enumerate(PADS):
        name=["生产与辅助工业广场","回风井场坪","回水处理场坪"][j]
        ob=scene.item(f"PAD-{j+1}",name,"pad","GR_PLAT",medium="surface",caption="场坪",
                      color="#a5ada5",area=(x2-x1)*(y2-y1),elev=z)
        ob.box([(x1+x2)/2,(y1+y2)/2,z-2.03],[x2-x1,y2-y1,4.],SLAB)
        ob.line([(x1,y1,z),(x2,y1,z),(x2,y2,z),(x1,y2,z),(x1,y1,z)])
    forest=scene.item("GR-T","山地林带","green","TR_FOREST",medium="surface",
                      caption="配景",color="#42715a",note="仅供识别地形与比例。")
    for i in range(1550):
        x=rng.uniform(-793,798);y=rng.uniform(-622,633)
        if math.sin(.014*x+.022*y)+.46*math.cos(y/41)<-.42 or bench(x,y)<24:continue
        d,_,_,_=terrain.near(x,y)
        if d<21 or (-356<x<-321 and -103<y<-22):continue
        z=terrain.get(x,y,True)
        ht=rng.uniform(8,24)
        co=rng.choice(["#2a5a47","#38715b","#356553","#447653","#436d49"])
        forest.cylinder(x,y,z-1.25,ht*.235,ht,co,n=5,top=.14)
    return terrain


def road_geometry(scene,roads,terrain):
    for r in roads:
        code=r["code"]
        item=scene.item(code,r["name"],"road",f"RD_{code}",medium="surface",
                        width=r["width"],length=r["length"],grade=r["max_grade"],radius=r["radius"],
                        profile=r["points"],caption="道路中线及横断面",color="#f0b949")
        rows=[]
        shoulder=[];h=r["width"]*.5
        for p in r["points"]:
            left=half(r,p,-1,terrain)
            right=half(r,p,1,terrain)
            pts=list(reversed(left))+right[1:]
            strip=[]
            for i,(d,elev) in enumerate(pts):
                x,y,_=station_point(p,d)
                strip.append([x,y,elev])
            rows.append(strip)
        for j,col in enumerate(("#9e906e","#afac9c","#485661","#485661","#afac9c","#9e906e")):
            item.rings([[u[j],u[j+1]] for u in rows],col,closed=False,caps=False)
        item.line([t[1:4] for t in r["points"]])
        for lane in [-h+.23,h-.23]:
            strip=[]
            for t in r["points"]:
                a,b=[station_point(t,lane+d) for d in (-.115,.115)]
                strip.append([[p[0],p[1],p[2]-.017*abs(lane)+.065] for p in (a,b)])
            item.rings(strip,"#f1edcf",closed=False,caps=False)
        for i,(a,b) in enumerate(zip(r["points"],r["points"][1:])):
            if i%2:continue
            p=plus(a[1:4],(0,0,.065));q=plus(b[1:4],(0,0,.065))
            item.beam(p,q,.28,.03,YELLOW)
        if code not in {"R01","R02","R09","R11"}:continue
        # Outside rails only in the open stretches, well clear of the junctions.
        for i,(a,b) in enumerate(zip(r["points"],r["points"][1:])):
            if a[0]<18 or a[0]>r["length"]-22:continue
            if bench(a[1],a[2])<7:continue
            left=1 if math.sin(a[4])>=0 else -1
            v=(h+.6)*left
            x,y,z=station_point(a,v)
            item.beam((x,y,z+.8),plus(station_point(b,v),(0,0,.8)),.25,.36,"#d4d8cb")
            item.box((x,y,z+.3),(.24,.24,1.2),STEEL)


def asset(scene,code,title,typ,x,y,z,foot,note,color=TEAL):
    return scene.item(code,title,typ,"GR_"+code.replace("-","_"),medium="surface",
                 caption={"tower":"井口建筑","building":"工业建筑","utility":"公辅设施",
                          "process":"矿石与水处理","groundwork":"总图配套"}.get(typ,"地面构筑物"),
                 p=[x,y,z],foot=foot,color=color,note=note)


def hall(scene,code,title,x,y,dx,dy,h,roof,note,z=1000,typ="building",floors=1):
    ob=asset(scene,code,title,typ,x,y,z,[dx,dy,h],note,roof)
    def box(a,b,c,w,d,t,col):
        ob.box([x+a,y+b,z+c],[w,d,t],col)
    box(0,0,.27,dx+3,dy+3,.75,"#b5c0be")
    box(0,0,h/2,dx,dy,h,WALL if floors==1 else "#e7dfcb")
    box(0,0,1.15,dx+.36,dy+.36,2.2,TEAL)
    box(0,0,h-.55,dx+.46,dy+.46,1.15,roof)
    # Long low sheds with a visible ridge, clerestories, repeated bay spacing and lift doors.
    if floors==1:
        pitch=min(.18*dy,h*.32)
        for sign in [-1,1]:
            a=(x,y,z+h+pitch);b=(x,y+sign*(dy/2+1),z+h)
            ob.beam(a,b,dx+2,.69,roof)
        for end in (-1,1):
            ex=x+end*dx/2
            ob.mesh([(ex,y-dy*.5,z+h),(ex,y+dy*.5,z+h),(ex,y,z+h+pitch)],[(0,1,2)],WALL)
        box(0,0,h+pitch+.45,dx+2,1.2,1.15,"#9fb7b9")
        bays=max(2,int(dx/10))
        for i in range(bays):
            a=(i+.5)*dx/bays-dx/2
            for side in (-1,1):
                box(a,side*(dy/2+.1),h*.71,dx/bays*.72,.25,max(1.4,h*.19),GLASS)
            box(a,-dy/2-.4,3.,min(6.,dx/bays*.63),.52,5.1,GRAPHITE if i%3 else RED)
            box(a,-dy/2-1.,5.85,min(7.,dx/bays*.73),1.5,.37,"#e7d68d")
        for i in range(bays+1):
            box(i*dx/bays-dx/2,-dy/2-.24,h*.5,.54,.75,h,STEEL)
    else:
        box(0,0,h+.15,dx+1,dy+1,.58,roof)
        box(-dx*.25,0,h+1.12,dx*.23,dy*.6,1.9,WHITE)
        for i in range(floors):
            for side in (-1,1):
                box(0,side*(dy/2+.1),(i+.55)*h/floors,dx-3,.4,h/floors*.44,GLASS)
                box(0,side*(dy/2+.36),(i+.79)*h/floors,dx-2,.75,.26,WHITE)
        for j in range(max(2,int(dx/7))):
            box(-dx/2+4.8+7*j,-dy/2-.27,h*.5,.6,.48,h-.6,WHITE)
        box(0,-dy/2-2.1,4.55,12,5,.6,YELLOW)
        box(0,-dy/2-1,2.2,9,2,4.25,DARK)
    return ob


def headframe(scene,code,x,y,h,color,title,hx):
    ob=asset(scene,code,title,"tower",x,y,1000,[31,31,h],"与地下井筒共用井口中心。斜撑、平台、天轮和提升机房按示意尺寸布置。",color)
    ob.box([x,y,1000.9],[31,30,1.8],CONCRETE)
    ob.box([x,y,1006.7],[20,18,11.8],WALL)
    ob.box([x,y-9.25,1004],[8,.65,7],DARK)
    ob.box([x,y,1012.8],[23,21,1.1],color)
    def tower(i,j,frac):
        w=12-6.9*frac
        return (x+i*w,y+j*w,1000+frac*h)
    for i in (-1,1):
        for j in (-1,1):
            ob.beam(tower(i,j,0),tower(i,j,1),1.78,1.78,color)
            if i==-1:
                ob.beam((x-41,y+j*12,1000.5),tower(-1,j,.87),2.1,2.1,color)
                for zz in (.36,.55,.72):
                    ob.beam((x-41+34*zz/.87,y+j*(12-5.8*zz/.87),1000+h*zz),
                            tower(-1,j,zz),1.25,1.25,color)
    for j in range(1,6):
        z0,z1=(j-1)/5,j/5
        for i in (-1,1):
            ob.beam(tower(-1,i,z1),tower(1,i,z1),1.25,1.25,color)
            ob.beam(tower(i,-1,z1),tower(i,1,z1),1.25,1.25,color)
            for k in (-1,1):
                ob.beam(tower(k,i,z0),tower(-k,i,z1),.75,.75,color)
                ob.beam(tower(i,k,z0),tower(i,-k,z1),.75,.75,color)
    ob.box((x,y,1000+h),[20,19,1.6],GRAPHITE)
    ob.box((x,y,1000+h+5.7),[15,15,9.8],WHITE)
    ob.box((x,y,1000+h+6),[15.4,15.4,3.5],DARK)
    ob.box((x,y,1000+h+10.7),[17.5,17.5,1.25],color)
    for j in (-1,1):
        ob.pipe((x,y+j*7,1000+h+5),(x,y+j*9,1000+h+5),4.1,YELLOW,16)
        ob.pipe((x,y+j*9,1000+h+5),(x,y+j*9.2,1000+h+5),2.85,DARK,16)
        ob.pipe((x,y+j*7.8,1000+h+8),(hx+7,y+j*6.4,1010),.38,DARK,6)
    ob.pipe([x+5,y,1000+h+10.9],[x+5,y,1000+h+17],.4,WHITE,6)
    ob.cylinder(x+5,y,1000+h+16.5,.7,1.5,RED,6)
    return ob


def belt(scene,code,title,a,b,col=YELLOW):
    span=math.dist(a,b)
    ob=asset(scene,code,title,"process",*a,[span,4.,4.3],"架空运输廊按设备接口示意，跨路部分保留挑空。",col)
    ob.line([a,b])
    ob.beam(a,b,5.5,3.2,"#748a90")
    ob.beam(plus(a,[0,0,2]),plus(b,[0,0,2]),5.9,.7,col)
    u,v=orient(a,b)
    count=math.ceil(span/7)
    step=tuple(x/count for x in minus(b,a))
    for j in range(count):
        p=offset(a,step,j)
        q=offset(a,step,j+1)
        for d in (-2.8,2.8):
            ob.beam(affine(p,u,d,v,-1.7),affine(q,u,d,v,1.7),.38,.38,col)
            ob.beam(affine(p,u,d,v,-1.6),affine(q,u,d,v,-1.6),.5,.5,col)
        if j%4==2 and min(abs(p[0]-14),abs(p[1]+234))>11:
            for t in (-2.,2.):
                x,y,z=offset(p,u,t)
                if z>1004:
                    ob.pipe((x,y,1000),(x,y,z-1),.75,STEEL,n=6)
                    ob.box([x,y,1000.75],[3,3,1.5],CONCRETE)


def site_plant(scene):
    headframe(scene,"A01",-36,-155,65,RED,"主井井架与天轮平台",-106)
    headframe(scene,"A02",-187,-155,48,BLUE,"副井提升井架",-257)
    hall(scene,"A03","主井提升机房",-107,-155,44,33,15.8,ROOF,"主井提升机和电控设备。")
    hall(scene,"A04","副井提升机房",-258,-155,52,34,12.,BLUE,"辅助提升与人员进出。")
    hall(scene,"A05","井口等候与信号室",-187,-201,39,20,8.,TEAL,"与副井平台衔接。")
    hall(scene,"A06","井口检修间",-47,-202,55,18,8.,TEAL,"主井检修场地。")
    hall(scene,"A07","副井物资库",-272,-201,54,18,9.,TEAL,"材料车周转。")
    hall(scene,"B01","地面破碎筛分站",68,-157,49,45,23.,BLUE,"接主井架空带廊，向中间仓转载。",typ="process")
    hall(scene,"B02","磨矿与浮选联合厂房",208,-161,72,65,21.,TEAL,"矿石处理工序示意，未作能力选型。",typ="process")
    hall(scene,"B03","精矿脱水及装车",187,-348,104,42,16.5,BLUE,"南侧接精矿外运道路。",typ="process")
    hall(scene,"B04","充填制备站",80,-358,64,39,18.,TEAL,"示意充填搅拌、制备和下料。",typ="process")
    hall(scene,"B05","化验与取样",82,-270,68,24,10.,TEAL,"化验与取样演示场地。",typ="process")
    ob=asset(scene,"B06","中间矿仓与转运塔","process",133,-155,1000,[46,49,32],"破碎筛分到选矿厂之间的中间储存。")
    for y in (-170,-142):
        for x in (119,146):
            ob.cylinder(x,y,1000,11,1.5,GRAPHITE)
            for i in (-1,1):
                for j in (-1,1):
                    ob.box([x+6*i,y+6*j,1004],[1.7,1.7,7.6],STEEL)
            ob.cylinder(x,y,1003,3,6,"#aeb8b5",16,top=11)
            ob.cylinder(x,y,1009,11,17,"#c2c8c2",20)
            ob.cylinder(x,y,1022,11.25,2.3,BLUE,20)
            ob.cylinder(x,y,1026,11.3,4,TEAL,20,top=2.7)
    belt(scene,"CV01","主井至筛分站带廊",(-34,-155,1034),(68,-155,1022))
    belt(scene,"CV02","矿仓上料带廊",(69,-155,1023),(133,-155,1032))
    belt(scene,"CV03","选矿厂给料带廊",(136,-155,1032),(208,-155,1017.5))
    belt(scene,"CV04","选矿转运廊",(216,-176,1019),(226,-333,1014),BLUE)
    ob=asset(scene,"B07","浓密池组","process",166,-279,1000,[88,45,8],"浓密及回水流程示意。",BLUE)
    for x in (143,189):
        ob.cylinder(x,-277,1000,19.5,6.9,WALL,28)
        ob.cylinder(x,-277,1006.95,18.3,.4,"#4e9baf",28)
        ob.cylinder(x,-277,1007.3,3,3.4,STEEL,14)
        ob.box([x,-277,1009],[40,1.6,1.1],YELLOW)
        ob.box([x,-277,1011.5],[5,4,2.3],WHITE)
    ob=asset(scene,"B08","胶结料筒仓","process",78,-310,1000,[65,23,26],"充填站配套筒仓。",BLUE)
    for x in (54,77,100):
        ob.cylinder(x,-307,1000,8.2,26.4,WHITE,16)
        ob.cylinder(x,-307,1020,8.34,3.6,BLUE,16)
        ob.cylinder(x,-307,1026.4,8.4,3.2,GRAPHITE,16,top=1.5)
        ob.pipe((x,-307,1027),(x,-345,1017),.94,STEEL,8)
    hall(scene,"C01","生产调度楼",-278,-287,71,29,18.4,TEAL,"总调度、人员定位与应急通信的地面节点。",floors=4)
    hall(scene,"C02","机修与无轨设备库",-278,-359,72,46,12.6,BLUE,"车间外侧设周转空间。")
    hall(scene,"C03","压风机房",-192,-347,55,33,13,ROOF,"示意接入副井压风和通信干管。",typ="utility")
    hall(scene,"C04","浴室及更衣室",-61,-366,84,28,10.,ROOF,"辅助生活服务。",floors=2)
    hall(scene,"C05","矿井水处理站",-79,-297,53,32,11.5,TEAL,"接地下分级排水立管。",typ="utility")
    ob=asset(scene,"C06","高压配电场","utility",-193,-284,1000,[71,55,16],"通过副井电缆接至各中段变电硐室。",BLUE)
    ob.box([-193,-284,1000.8],[71,52,1.55],"#b9c4c6")
    for x in (-212,-193,-174):
        ob.box([x,-291,1005],[12,14,7],STEEL)
        for n in range(5):
            ob.box([x-5+n*2.5,-291,1005.1],[1.15,15.4,7.2],"#829491")
        for j in range(3):
            ob.cylinder(x+(j-1)*4.,-291,1008.5,.78,2.6,DARK,6)
            ob.pipe([x+(j-1)*4.,-291,1011],[x+(j-1)*4.,-274,1014],.2,YELLOW,6)
        for s in (-1,1):ob.box([x+7*s,-274,1008],[.6,.7,14],STEEL)
        ob.box([x,-274,1015],[16,.75,.75],GRAPHITE)
    ob=asset(scene,"C07","净水池和消防水箱","utility",-27,-289,1000,[31,69,11],"水处理站旁的回用节点。",BLUE)
    for y in (-272,-305):
        ob.cylinder(-26,y,1000,13,11,WHITE,18)
        ob.cylinder(-26,y,1011,13.4,1.,BLUE,18)
        ob.cylinder(-26,y,1012,2.4,1.4,STEEL,10)
    ob=asset(scene,"C08","检斤及门卫","building",-377,-248,1000,[22,12,6],"西侧场门与进矿道路衔接。")
    ob.box([-377,-249,1003],[19,11,6],WHITE)
    ob.box([-377,-249,1006.3],[21,13,1.1],TEAL)
    ob.box([-377,-244,1004],[15,1.3,2.1],GLASS)
    ob.box([-368,-220,1002],[22,5,4],WALL)
    ob.box([-371,-234,1000.54],[30,9,.22],"#829295")
    portal(scene)
    ventilation(scene)
    waterworks(scene)


def portal(scene):
    ob=asset(scene,"A08","无轨斜坡道硐口","tower",-340,-80,1000,[17,24,10],
             "场内 R06 末端接洞口底板。井下轴线标高 1002.55 m。",YELLOW)
    for dx in (-6.3,6.3):
        ob.box([-340+dx,-71,1004.3],[3.6,21,9],CONCRETE)
        ob.beam((-340+dx,-81,1003),(-340+dx*1.72,-93,1001.7),2.15,5,CONCRETE)
    ob.box([-340,-71,1008.6],[16.3,21.5,2],WHITE)
    ob.box([-340,-80.8,1003.9],[9.1,.29,7.9],"#1f3038")
    ob.box([-340,-82.1,1008.4],[16.7,1.4,1.55],YELLOW)
    for i in range(6):
        ob.box([-347+i*2.8,-82.85,1008.4],[1.2,.25,1.45],DARK)
    for i in (-1,1):ob.box([-340+5.5*i,-81.7,1006.6],[1.2,.8,1.15],YELLOW)


def ventilation(scene):
    hall(scene,"D01","主通风机房",489,365,50,35,14,RED,
         "回风井地面主扇站。房内风机为可视化示意，未指定性能曲线。",1070,typ="utility")
    ob=asset(scene,"D02","回风井及扩散器","tower",444,350,1070,[32,37,19],"接回风井 F0。",RED)
    ob.cylinder(444,350,1070,11,4,CONCRETE,20)
    ob.cylinder(444,350,1074,9,8,STEEL,20)
    ob.cylinder(444,350,1082,10,1.9,RED,20)
    ob.cylinder(444,350,1083.9,8.7,.3,DARK,20)
    for y in (357,372):
        ob.pipe((444,350,1078),(476,y,1078),4.6,STEEL,12)
        ob.pipe((492,y,1080),(492,y,1093),4.5,BLUE,12)
        ob.pipe((492,y,1093),(492,y,1101),4.7,WALL,12,top=6.2)
        ob.cylinder(492,y,1101,5.9,.35,DARK,14)
        ob.cylinder(492,y,1098,6.15,.7,RED,14)
    hall(scene,"D03","风井配电及值班室",475,333,37,16,7,TEAL,
         "回风井辅助设施，接 R10。",1070,typ="utility")


def waterworks(scene):
    hall(scene,"D04","回水泵站",110,131,33,17,7,ROOF,
         "回水池检修道路终点设施。",1013,typ="utility")
    pond=asset(scene,"D05","回用水调节池","utility",175,98,1013,[92,72,4],
               "两个池格与泵站连接。池容及处理能力未作工程设计。",BLUE)
    for x in (153,199):
        pond.box([x,98,1014.2],[44,75,2.6],WALL)
        pond.box([x,98,1015.6],[40,71,.3],"#33869a")
        for y in (76,98,120):
            pond.box([x,y,1016.12],[42,1.2,.78],YELLOW)
        pond.pipe([109,131,1014.8],[x,131,1014.8],.87,STEEL,8)
    ob=asset(scene,"D06","净水回用管廊","utility",153,62,1012,[1,1,1],"示意地埋管线，由调节池向生产区联络。",BLUE)
    path=[(153,65,1014),(153,65,1007),(153,28,996),(153,-101,995),(153,-193,995),
          (153,-278,994),(28,-292,994),(-26,-299,994),(-26,-299,1003)]
    ob.line(path)
    ob.meta.update(medium="ug",path=path,caption="地埋回水管线")
    for a,b in zip(path,path[1:]):ob.pipe(a,b,1.,BLUE,8)


def furniture(scene):
    ob=scene.item("GR-P","道路照明和场地绿化","green","GR_PLANTING",medium="surface",color="#508064",
                  caption="场地配景")
    rng=random.Random(8829)
    for x0,x1,y in [(-308,-159,-254),(-312,-249,-320),(-110,-8,-388),
                    (36,234,-388),(39,232,-209),(-306,-211,-126)]:
        ob.box([(x0+x1)/2,y,1000.18],[x1-x0+4,6,.5],"#6e9468")
        for i in range(round((x1-x0)/11)+1):
            x=x0+i*11
            h=rng.uniform(5,9)
            ob.cylinder(x,y,1000,.57,3.4,"#816144",5)
            ob.cylinder(x,y,1002.7,2.55,h-2.7,"#397956",7,top=1.15)
    for y in (-245,-222):
        for x in range(-305,265,49):
            if abs(x-14)<13 or abs(x+135)<10:continue
            ob.cylinder(x,y,1000,.22,8.6,GRAPHITE,6)
            ob.box([x,y+(1.45 if y<-234 else -1.45),1008.5],[.9,3.6,.52],WHITE)
    ob=scene.item("GR-V","运输车辆与装车位","groundwork","GR_TRUCKS",medium="surface",color=YELLOW,caption="场地配景")
    for x,y,sign in [(-298,-232,1),(-210,-237,-1),(-87,-231,1),(60,-237,-1),
                     (139,-377,1),(167,-377,1),(195,-377,1),(-304,-314,-1),(-274,-314,1),(37,-255,1)]:
        # Axles and traceable vehicle scale make the yards easier to read.
        z=1000.47 if abs(y+234)<6 else 1000.08
        ob.box([x,y,z+1.7],[10,3.6,.8],DARK)
        ob.box([x+sign*3.2,y,z+3],[3.6,3.74,2.85],YELLOW)
        ob.box([x+sign*3.88,y,z+3.44],[2.5,3.84,1.33],GLASS)
        ob.box([x-1.45*sign,y,z+2.92],[6.65,4.1,2.1],YELLOW)
        ob.box([x-1.45*sign,y,z+4.04],[5.8,3.4,.22],"#805941")
        for u in (-3.5,-.6,3.5):
            ob.pipe((x+u*sign,y-2.16,z+1),(x+u*sign,y+2.16,z+1),1.03,GRAPHITE,8)
    for i in range(6):
        ob.box([125+i*15,-377,1000.11],[.26,17,.17],BRIGHT)
    lights=scene.item("GR-X","场区交通标识","groundwork","GR_MARKS",medium="surface",color=BRIGHT,caption="场地配景")
    for x in (-312,-159,37,241):
        for i in range(7):
            lights.box([x,-239.4+i*1.8,1000.51],[4.1,.89,.07],BRIGHT)
    for x in (-299,-287,-275,-263,-251):
        lights.box([x,-315,1000.12],[.24,19,.15],WHITE)
    for x in (-311,-302,-293,-284,-275,-266,-257):
        lights.box([x,-331,1000.15],[5,10,.1],STEEL)


def add_surface(scene,roads):
    terrain=landscape(scene,roads)
    road_geometry(scene,roads,terrain)
    site_plant(scene)
    furniture(scene)
    return terrain
