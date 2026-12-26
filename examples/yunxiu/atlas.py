"""Generate the printable A3 teaching atlas from the same geometry as the interactive case."""
import argparse
import json
import math
import os
import struct
import sys
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

W,H=landscape(A3)
INK="#102D3C"
DARK="#102432"
TEXT="#193D4B"
SOFT="#526C78"
MUTE="#7B909A"
RULE="#CBDBDE"
PAPER="#F3F7F6"
JADE="#087969"
MINT="#7FE7CA"
GOLD="#A45B20"
BLUE="#19679C"
SNOW="#FFFFFF"
WIRE={"ramp":"#B2761D","shaft":"#2B6FB2","drift":"#027F9D","access":"#109C7C",
      "raise":"#55922F","return":"#CC5C38","ore":"#C37925","service":"#7A64AD"}
CHAPTERS=[
    "井上下联合模型","井筒与中段的空间关系","地面道路与场地","生产与辅助工业广场",
    *[f"+{z} m 中段" for z in (920,840,760,680,600)],
    "从采场到主井","辅助系统与管线","通风网络与风量","四条风路的方向核对",
    "风井联络路纵断面","从图件到工作台","改线、加宽与风速","井巷几何双向联用","成果索引与适用范围"]
SECTIONS=["总览","开拓","地表","地表"]+["中段"]*5+["运输","辅助","通风","通风","道路","操作","通风","联用","核对"]
FILENAME="云岫铜矿导览.pdf"


def color(s):
    return HexColor(s)


def read(path):
    return json.loads(path.read_bytes())


def box(x,y,w,h,bg,stroke=None,r=0,th=.7):
    if bg:c.setFillColor(color(bg))
    if stroke:c.setStrokeColor(color(stroke));c.setLineWidth(th)
    c.roundRect(x,H-y-h,w,h,r,stroke=int(bool(stroke)),fill=int(bool(bg)))


def line(points,col=INK,th=1,dotted=False):
    c.setLineWidth(th)
    c.setStrokeColor(color(col))
    if dotted:c.setDash(4,3)
    path=c.beginPath()
    for i,(x,y) in enumerate(points):
        (path.moveTo if not i else path.lineTo)(x,H-y)
    c.drawPath(path,stroke=1,fill=0)
    if dotted:c.setDash()


def dot(x,y,r,fill=JADE,edge=None,width=.75):
    c.setFillColor(color(fill))
    if edge:
        c.setStrokeColor(color(edge));c.setLineWidth(width)
    c.circle(x,H-y,r,stroke=int(bool(edge)),fill=1)


def text(x,y,t,fs=12,col=TEXT,font="CN",pos="left",limit=None):
    t=str(t)
    if limit:
        while pdfmetrics.stringWidth(t,font,fs)>limit and fs>8:
            fs-=.2
        if pdfmetrics.stringWidth(t,font,fs)>limit+1:
            raise ValueError((t,fs,limit))
    c.setFont(font,fs);c.setFillColor(color(col))
    {"left":c.drawString,"right":c.drawRightString,"mid":c.drawCentredString}[pos](x,H-y,t)


def note(x,y,lines,fs=12,leading=21,col=SOFT):
    for i,t in enumerate(lines):
        text(x,y+leading*i,t,fs,col)


def badge(x,y,t,col=JADE,fs=10,fg=SNOW):
    w=pdfmetrics.stringWidth(str(t),"B",fs)+12
    box(x-w/2,y-fs*.91,w,fs*1.64,col,r=3)
    text(x,y+fs*.31,t,fs,fg,"B","mid")


def jump(page,x,y,w,h):
    c.linkAbsolute("第 %d 页"%page,"P%d"%page,(x,H-y-h,x+w,H-y),thickness=0)


def page(p,subtitle):
    name=CHAPTERS[p-1]
    c.bookmarkPage("P%d"%p)
    c.addOutlineEntry(f"{p:02}   {name}","P%d"%p)
    c.setLineCap(1);c.setLineJoin(1)
    box(0,0,W,H,SNOW)
    box(0,0,W,8,JADE)
    text(42,40,"云岫铜矿     /     井上下联合模型",12,JADE,"B")
    text(1147,40,"YX    /    "+SECTIONS[p-1]+"     "+f"{p:02d}",12,SOFT,"B","right")
    text(41,85,name,26,INK,"B")
    text(1147,82,subtitle,12,SOFT,"CN","right",653)
    line([(42,105),(1148,105)],RULE)
    line([(42,790),(1148,790)],RULE)
    text(42,816,"教学案例   /   本地 ENZ 坐标，长度单位 m。示意数据不用于施工、生产调度或安全决策。",10,SOFT)
    for n,x,link in [("目录",929,1),("上一页",989,max(1,p-1)),("下一页",1050,min(len(CHAPTERS),p+1))]:
        text(x,816,n,10.6,JADE,"B","mid")
        jump(link,x-29,799,58,23)
    text(1148,817,f"{p:02} / {len(CHAPTERS)}",12,INK,"B","right")


def sub(x,y,title,w=268):
    text(x,y,title,14,INK,"B")
    line([(x,y+12),(x+w,y+12)],RULE)


def draw_picture(i,x,y,w):
    pics=list((folder/"图集").glob(f"{i:02} *.png"))
    if len(pics)!=1:raise ValueError((i,pics))
    h=w*1240/1920
    c.drawImage(str(pics[0]),x,H-y-h,w,h)
    return y+h


def table(x,y,widths,head,items,rh=25,fs=11):
    for j,vals in enumerate([head,*items]):
        yy=y+j*rh
        box(x,yy,sum(widths),rh,INK if not j else PAPER if j%2 else SNOW)
        xx=x
        for i,(wd,t) in enumerate(zip(widths,vals,strict=True)):
            text(xx+7,yy+rh*.5+fs*.35,t,fs,SNOW if not j else JADE if not i else TEXT,
                 "B" if not i or not j else "CN",limit=wd-13)
            xx+=wd
    y+=(len(items)+1)*rh
    line([(x,y),(x+sum(widths),y)],RULE)
    return y


def meter_panel(x,y,w,items):
    box(x,y,w,80,PAPER,r=6)
    d=w/len(items)
    for i,(value,title) in enumerate(items):
        bx=x+d*i
        if i:line([(bx,y+15),(bx,y+65)],RULE)
        text(bx+16,y+33,value,19,JADE,"B",limit=d-28)
        text(bx+16,y+58,title,11.3,SOFT,limit=d-25)


def overview():
    c.bookmarkPage("P1")
    c.addOutlineEntry("01   "+CHAPTERS[0],"P1")
    box(0,0,W,H,DARK)
    box(44,45,5,67,MINT)
    text(67,68,"YUNXIU     /     UNDERGROUND COPPER MINE     ·     01",13,MINT,"B")
    text(66,113,"云岫铜矿    井上下联合模型",32,SNOW,"B")
    text(1146,70,"三维导览与读图练习",17,SNOW,"B","right")
    text(1146,106,"虚构案例    /    18 页    /    A3 横版",12,MINT,"CN","right")
    draw_picture(1,44,151,776)
    text(45,677,"打开《云岫铜矿三维》可旋转、剖切和沿路径漫游。上图为展开视图，虚线连接同一井口。",12,"#C8DBE2")
    text(855,172,"选择一个主题跳转",14,MINT,"B")
    for i,n in enumerate(CHAPTERS[1:],2):
        y=176+(i-1)*30
        line([(854,y+9),(1145,y+9)],"#345261",.55)
        text(856,y,f"{i:02}",11.5,MINT,"B")
        text(895,y,n,12.6,SNOW,"CN")
        text(1142,y,SECTIONS[i-1],10,"#ADC4CA","CN","right")
        jump(i,850,y-18,304,29)
    line([(44,718),(1146,718)],"#41616B")
    for i,(n,t) in enumerate([("05", "生产中段"),("25","采场"),("238","井巷轴段"),("199","计算风路"),("34","场地设施"),("11","道路")]):
        x=48+i*185
        text(x,763,n,22,MINT,"B")
        text(x+57,762,t,13,SNOW)
    text(46,810,"局部坐标    /    合成地形与矿体    /    只供建模联用、读图和软件验证",11,"#B9CFD5")
    text(1146,810,"不作为工程设计或安全依据",11,"#B9CFD5","CN","right")
    c.showPage()


def practice():
    page(15,"打开云岫铜矿三维.html     /     右上角的金色准星可选 12 道场景练习，核对结果在本页保留")
    draw_picture(8,42,125,738)
    sub(805,148,"三项定位练习",343)
    for i,(title,action,hint) in enumerate([
        ("01   定位 +760 m 第 3 号采场",["选「井下」和 +760，切换到俯视。","用放大镜搜索 ST-760-03。"],"查看采场上口 V125 的对应关系。"),
        ("02   跟随矿石运输路线",["在下方路径菜单选「中段出矿至主井」。","拖动进度条，观察转运点与装载站。"],"经过 +548 m 破碎站与 +540 m 装载站。"),
        ("03   追踪一条反向风路",["选「通风」，搜索 V088。","练习第 09 题可核对带符号的读数。"],"实际风向为 J2 至 T21，原轴向为负。")]):
        y=204+i*143
        text(805,y,title,13,INK,"B")
        note(805,y+29,action,11.5,22)
        text(805,y+79,hint,11.5,JADE,"B",limit=339)
    sub(42,636,"操作速查",1106)
    for i,(name,action) in enumerate([("拖动 / 右键拖动","旋转 / 平移"),("滚轮 / 双击","缩放 / 定位"),("展开","在分层与原位之间切换"),
                                     ("剖切","按 E、N、Z 调整切面"),("图层","单独查看一组对象")]):
        x=42+223*i
        box(x,666,213,95,PAPER,r=4)
        text(x+12,698,name,12.5,INK,"B")
        text(x+12,731,action,11.8,SOFT)
    c.showPage()


def index():
    page(18,"先按用途选择文件     /     不同版本的附件以随包清单为准")
    sub(42,147,"三种打开方式",1106)
    cols=[("01","离线浏览",["直接打开云岫铜矿三维.html。","三维模型和风量一并内嵌。","图集与导览可在缺少 WebGL 时查看。"]),
          ("02","按专业复用",["设计文件中有 GLB、CAD 和对象表。","同一编号可查到场地、采场和轴段。","3DMine 项目保留同目录配套文件。"]),
          ("03","工作台联用",["联用版保留基准和共模两个工作区。","共模工作区包含六个教学会话。","建议另建副本，保留原始基线。"])]
    for j,(no,name,items) in enumerate(cols):
        x=42+j*375
        box(x,178,356,154,PAPER,r=5)
        text(x+17,212,no,15,JADE,"B")
        text(x+54,212,name,16,INK,"B")
        note(x+17,249,items,12,25)
    sub(42,379,"交付范围",650)
    table(42,409,[120,260,270],["内容","核对项目","边界"],[
        ["联合模型","406 对象，5 种 GLB","合成地形、矿体与设施"],
        ["井巷","201 节点、238 段，5 条示例路径","含等效通道，未作工程量与安全校核"],
        ["通风","三次实算，每次 199 条风路","只对当前工况负责，修改后需重新计算"],
        ["道路","11 条，928 站，1 856 个断面端点","合成纬地格式数据，未调用纬地原生软件"],
        ["CAD","总图、五个专题及五个中段","含部分示意图元，各格式详略不同"],
        ["对象表","井巷、采场、设施、路径与里程","表内长度与显示值均可能有末位舍入"]],37,11.5)
    sub(718,379,"继续做自己的项目",430)
    note(718,426,["替换真实资料之前，先统一坐标系、高程基准和单位。","地质边界、矿体模型、勘探实测与采矿条件需独立核实。","三维形状不包含围岩评价、装备能力与安全性结论。"],12,24)
    note(718,531,["每次更改拓扑、断面或阻力后，都应重新建立工况，","检查风路编号和边界，另存计算结果再核对。","每轮 F5 读数只对应当次输入。"],12,24)
    box(42,690,1106,75,INK,r=5)
    text(62,719,"记录号     YX   /   2026-12-27       ·       工作台 2.9.3",14,MINT,"B")
    text(62,746,"原线输入标识    "+ref["spec_sha"],10.9,SNOW)
    text(1122,732,"回到目录",13,MINT,"B","right")
    jump(1,1002,698,134,59)
    c.showPage()


def build(root,fonts=None):
    global c,folder,meta,data,roads,ids,plants,ref
    folder=Path(root)
    fonts=Path(fonts or Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts")
    for k,name in [("CN","msyh.ttc"),("B","msyhbd.ttc")]:
        pdfmetrics.registerFont(TTFont(k,str(fonts/name),subfontIndex=0))
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    try:
        import bundle
    finally:
        sys.path.pop(0)
    skills=folder/"工作台/skills"
    meta=bundle.stats(folder,skills if skills.exists() else None)
    ref=meta["reference"]
    buf=(folder/"设计文件/云岫铜矿.glb").read_bytes()
    doc=json.loads(buf[20:20+struct.unpack_from("<I",buf,12)[0]])
    data=[a["extras"] for a in doc["nodes"]]
    ids={a["id"]:a for a in data}
    roads=sorted([a for a in data if a["group"]=="road"],key=lambda a:a["id"])
    plants=[a for a in data if "foot" in a]
    assert len(roads)==11 and len(ids)==406 and len(plants)==34
    assert tuple(ref["reversed_airways"])==(88,117,146,175) and len(ref["stored_flow"])==199
    path=folder/FILENAME
    c=Canvas(str(path),pagesize=(W,H),invariant=1,pageCompression=1,lang="zh-CN")
    c.setAuthor("Mining CAD MCP")
    c.setTitle("云岫铜矿 · 井上下联合模型导览")
    c.setSubject("井巷开拓、工业广场、道路与通风网络的教学示例")
    overview();profile();site();yard()
    for i,z in enumerate(meta["mine"]["levels"],1):
        level(i,z)
    ore();aux();air();reverse();road();practice();junction_study();transfer_study();index()
    assert c.getPageNumber()==len(CHAPTERS)+1==19
    c.save()
    print(path,len(CHAPTERS),"pages",path.stat().st_size)


def reverse():
    page(13,"以 V088 为例     /     保存时交换两端的风路，统一换回输入轴向后再比较")
    draw_picture(10,42,125,663)
    sub(730,150,"怎样读负风量",418)
    note(730,189,["原始轴线从 T21 指向 J2。通风软件把这条风路按","实际风向反过来保存，另存件中是 J2 指向 T21。","用原始轴向表示同一股风量时，流量带负号。"],12,22)
    for i,(a,b,label,col) in enumerate([("T21","J2","原始轴向",INK),("T21","J2","保存方向",GOLD)]):
        y=287+61*i
        text(730,y+4,label,12,col,"B")
        for x,k in [(854,a),(1103,b)]:
            dot(x,y,13,col)
            text(x,y+3,k,9.3,SNOW,"B","mid")
        start,end=(872,1084) if not i else (1084,872)
        line([(start,y),(end,y)],col,1.9)
        h=10 if i else -10
        line([(end+h,y-6),(end,y),(end+h,y+6)],col,1.9)
        text(978,y-8,("%.5f" % (flow(88)*(-1 if i else 1)))+" m³/s",11,col,"B","mid")
    sub(730,406,"只认同源、成对交换的端点",418)
    note(730,443,["先核对零初值文件、风路号与 GUID，再检查名称、","两端节点、坐标、断面和摩擦条件。定风量边界","不允许反转。仅对满足条件的无源支路恢复符号。","原始文件与另存件分开保留。"],11.8,23)
    rows=[]
    for i in ref["reversed_airways"]:
        a=ids["V%03d"%i]
        rows.append([a["id"],f'+{a["level"]}'," → ".join(a["nodes"]),f"{flow(i):.6f}",f'{a["q"]:.6f}',f'{abs(flow(i)-a["q"]):.8f}'])
    table(42,579,[92,86,125,113,113,134],["风路","中段","原始轴向","原生 m³/s","独立 m³/s","绝对差 m³/s"],rows,30,11.6)
    sub(730,595,"199 条风路整体核对",418)
    for i,(label,n) in enumerate([("最大风量差",f'{ref["max_abs_delta"]:.3e} m³/s'),
                                 ("节点最大不平衡量",f'{ref["max_balance_m3s"]:.3e} m³/s'),
                                 ("无源回路最大压差残差",f'{ref["max_loop_pa"]:.3e} Pa'),
                                 ("端点最大坐标偏差",f'{ref["max_endpoint_error_m"]*1000:.4f} mm')]):
        text(730,638+i*27,label,11.8,SOFT)
        text(1144,638+i*27,n,12,JADE,"B","right")
    text(42,764,"输入轴向由建模时的节点顺序定义。独立计算使用同一工况的稳态阻力网络，用于核对本算例的数值一致性。",11.5,SOFT)
    c.showPage()


def road():
    page(14,"R02     /     从工业广场东端至风井场坪     /     横轴为累计平距，纵轴为中心线标高")
    a=ids["R02"]
    samples=a["profile"]
    draw_picture(4,42,125,587)
    sub(655,147,"选择一个桩号",493)
    rows=[]
    for i in (0,35,70,105,140,175,210):
        s,e,n,z,_=samples[i]
        rows.append([f"K{int(s//1000)}+{s%1000:07.3f}",f"{e:.3f}",f"{n:.3f}",f"{z:.3f}"])
    table(655,174,[142,113,113,125],["桩号","E","N","Z"],rows,26.5,11.4)
    note(655,418,["在三维页选「道路」，再选 R02。拖动底部里程条或点击纵断面，","看定位点如何沿线移动。也可按播放键连续浏览。","断面来自本例的纬地格式源表，图中纵向放大约 2.09 倍。"],11.7,22)
    sub(42,541,"中心线纵断面",1106)
    def plot(p):return (98+981*p[0]/a["length"],698-(p[3]-1000)*1.66)
    for k in (1000,1020,1040,1060,1080):
        y=plot([0,0,0,k])[1]
        line([(98,y),(1080,y)],RULE)
        text(86,y+4,f"+{k}",10,SOFT,"CN","right")
    for j in [0,200,400,600,800,1000,a["length"]]:
        x=plot([j,0,0,1000])[0]
        line([(x,565),(x,702)],RULE,.6)
        text(x,719,f"{j:.0f}" if j<1100 else f"{j:.3f}",10,SOFT,"CN","mid")
    line([plot(i) for i in samples],JADE,2.8)
    for p in samples[::35]:dot(*plot(p),3.6,SNOW,JADE,1.8)
    text(43,753,f'平距 {a["length"]:.3f} m      /      高差 {samples[-1][3]-samples[0][3]:.2f} m      /      路宽 {a["width"]:.1f} m      /      模型最大纵坡 {100*a["grade"]:.3f}%      /      共 {len(samples)} 个断面',12.5,INK,"B")
    c.showPage()


def ore():
    page(10,"从 +760 m 的 3 号采场下口出发     /     路径 ore     /     溜放、破碎、装载与提升")
    draw_picture(9,42,125,708)
    sub(774,149,"沿轴线读里程",374)
    route=next(r for r in meta["routes"] if r["id"]=="ore")
    rows=[];s=0
    labels={"B33":"采场下口","T33":"穿脉出口","T32":"运输巷","O3":"卸矿硐室","O5":"深部溜井","OL":"下部转载",
            "CR":"破碎","ML":"装载","M0":"主井井口"}
    for j,k in enumerate(route["nodes"]):
        if j:s+=ids["V%03d"%route["segments"][j-1]]["length"]
        if k in labels:
            rows.append([k,labels[k],f"{s:.1f}",f'{meta["nodes"][k][2]:.1f}'])
    assert math.isclose(s,route["length"],abs_tol=.001)
    table(774,176,[81,111,101,81],["节点","位置","累计长度","标高"],rows,26.3,11.6)
    sub(774,471,"接到地面生产线",374)
    note(774,508,["主井到达 A01，接 CV01 带廊至 B01 筛分站。","从 B06 转入 B02 磨浮厂房，再至 B03 装车。","在第 4 页按编号核对地面设施。"],11.7,23)
    sub(42,623,"五条路径共用同一组井巷节点",1106)
    for i,r in enumerate(meta["routes"]):
        x=42+223*i
        box(x,651,214,118,PAPER,r=6)
        text(x+11,676,r["name"],12.1,INK,"B",limit=196)
        text(x+11,702,f'{r["nodes"][0]}  /  {r["nodes"][-1]}',11.4,SOFT)
        text(x+11,735,f'{r["length"]:,.1f} m',17,JADE,"B")
        text(x+11,756,f'{len(r["segments"])} 段     {r["id"]}',10.7,SOFT)
    c.showPage()


def aux():
    page(11,"排水、供电、通信与压风、充填     /     管径与设备仅示意")
    draw_picture(7,42,125,728)
    sub(793,150,"四组辅助系统",355)
    details=[
        ("DR-M","C05","各中段集水经泵房汇入排水立管。","下部由 WT1、WT2 两座主水仓接入。"),
        ("PW-M","C06","地面高压配电场接副井立缆，","经各层变电硐室向运输巷展开。"),
        ("CF-M","C03","压风及通信干线由副井下行，","分支经副井石门接往斜坡道侧。"),
        ("FL-M","B04","充填制备站沿主井侧下行，","五条分层干管向 25 个上口分配。")]
    for i,(k,j,ln1,ln2) in enumerate(details):
        y=194+110*i
        a=ids[k]
        box(793,y-13,4,74,a["color"])
        text(812,y,k+"   "+a["name"]+"    /    "+j,12.6,INK,"B")
        note(812,y+27,[ln1,ln2],11.8,20.5)
    sub(42,632,"把井下立管接到地面",1106)
    note(42,674,["点「管线」，在图层里仅保留充填。搜索 FL-M，沿立管看向 +760 m 中段，再选择 FL-760 和 FB-760-3。","FB-760-3 的末端位于 ST-760-03 上口。再选择 DR-760，通过 PM760 的位置核对集水路径。","地表 D06 是调节池与生产区之间的地埋回水管廊。井下四组管线共 51 个对象，D06 计入场地设施。"],12.5,30)
    c.showPage()


def flow(i):
    return ref["stored_flow"][str(i)]


def air():
    page(12,"Ventsim DESIGN 6 中文窗口     /     199 条计算风路，虚拟边界不计入井巷工程")
    draw_picture(5,42,125,721)
    sub(784,147,"对照边界风量",364)
    table(784,174,[70,119,82,93],["编号","位置","方向","风量 m³/s"],
          [[f"V{i}",a,b,f"{flow(i):.4f}"] for i,a,b in [(240,"副井","入井"),(241,"斜坡道","入井"),(239,"回风井","出井")]],30,11.1)
    note(784,322,["V239 给定 94 m³/s。另两条入风通道由网络","分配。三条边界接到同一外界节点 ATM。","风量来自本例的定风量试验，未输入风机曲线。"],11.8,23)
    sub(784,419,"从 238 段井巷生成风网",364)
    note(784,455,["保留 196 段有通风意义的共用轴线，排除","主井提升、矿石转运、硐室和末端联络等","42 段，再加入 3 条等效地表风路。","三维页只显示 196 段有实体位置的通风轴线。"],11.8,23)
    sub(42,625,"复算与重开记录",1106)
    meter_panel(42,654,1106,[("11 次","初次打开后的自动迭代"),("4 次","按 F5 后的迭代"),("4 次","切换文件再重开的迭代"),("199 / 199","回件逐条对照通过")])
    text(42,765,"工况关闭可压缩与自然风压。软件显示风量模拟成功。文件核对、独立复算与界面观察分别记录，不能据此核定实际矿井的需风量。",11.7,SOFT)
    c.showPage()


def level(index,z):
    page(4+index,f"中段平面投影   /   运输层 +{z} m     回风层 +{z+50} m     /     设施按轴心定位")
    xy=frame((-630,-335,540,455),42,125,779,538,100,100)
    parts=axes(z)
    rooms=[a for a in data if a["group"]=="chamber" and a["level"]==z]
    stopes=[a for a in data if a["group"]=="stope" and a["level"]==z]
    for a in parts:
        line([xy(a["a"]),xy(a["b"])],WIRE[a["group"]],2.6,a["group"]=="return")
    for i,a in enumerate(stopes,1):
        footprint(xy,a,meta["stope_states"][a["state"]],None,True)
        x,y=xy(a["a"])
        text(x,y+1,f"{i:02}",10,INK,"B","mid")
        e=a["a"][0]
        text(*xy((e+10,80)),f'V{a["airway"]-1:03}',8.5,JADE,"B")
    for a in rooms:
        x,y=xy(a["p"])
        footprint(xy,a,"#D4CBE7","#7865A7",True)
        code=a["id"].removesuffix(str(z))
        if code.startswith("WT"):
            text(x-30,y+3,code,8.6,INK,"B","right");continue
        text(x,y+3,code,8.1,INK,"B","mid")
    for k,t in [(f"M{index}","主井"),(f"A{index}","副井"),(f"F{index}","回风井"),(f"R{index*10}","坡道口")]:
        x,y=xy(meta["nodes"][k])
        dot(x,y,5,INK,SNOW,1)
        badge(x,y+18,t,INK,9)
    text(*xy((-450,65)),"斜坡道",11,GOLD,"B","mid")
    text(*xy((-450,15)),f"R{index*10}",9.5,GOLD,"CN","mid")
    text(*xy((113,382)),f"上盘回风   +{z+50} m",11.4,WIRE["return"],"B","mid")
    text(*xy((144,4)),f"运输巷   +{z} m",11.4,WIRE["drift"],"B","mid")
    text(*xy((86,-138)),"车场及井筒联络",10.5,WIRE["service"],"B","mid")
    sub(843,150,"采场与等效通道",305)
    rows=[]
    for a in stopes:
        n=a["airway"]
        rows.append([a["id"],a["state"],f"V{n:03}",f'{flow(n):.3f}'])
    table(843,175,[98,59,65,83],["采场编号","状态","风路","风量 m³/s"],rows,26,10.7)
    for index,a in enumerate(stopes):
        dot(986,214+index*26,4.5,meta["stope_states"][a["state"]])
    note(843,357,["按原始轴向列出 Ventsim 回件数值。","状态色用于区分示意工序，不随风量改变。"],11.4,20)
    sub(843,416,"硐室与车场",305)
    table(843,441,[71,90,81,63],["图内码","用途","编号","标高"],[
        [a["id"].removesuffix(str(z)),a["name"].split()[-1] if not a["id"].startswith("WT") else "主水仓",a["id"],a["p"][2]]
        for a in rooms],23,10.5)
    for i,(k,t) in enumerate([("ramp","斜坡道"),("drift","进风运输巷"),("access","穿脉"),("return","回风层投影"),("ore","卸矿联络"),("service","硐室联络")]):
        x=45+i*130
        line([(x,689),(x+23,689)],WIRE[k],3,k=="return")
        text(x+30,693,t,10.7,SOFT)
    box(42,714,1106,57,PAPER,r=4)
    text(57,737,f"定位练习     /     在工作台点「井下」再选 +{z}，搜索 ST-{z}-03。沿穿脉追踪至运输巷，再核对其上口通道 V{stopes[2]['airway']:03}。",11.7,INK,"B")
    text(57,758,"本页列入与该层关联的坡道、井筒和上部回风层。图面交叉不能替代节点连接检查。",10.6,SOFT)
    c.showPage()


def road_segments(xy,focus=False):
    for r in roads:
        pts=[xy(p[1:3]) for p in r["profile"] if not focus or -415<=p[1]<=344 and -463<=p[2]<=-38]
        if len(pts)<2:continue
        rgb="#507687" if r["id"] not in ("R01","R02","R09") else "#B06A23"
        line(pts,rgb,max(2.9,r["width"]*xy.scale))
        line(pts,SNOW,.62,True)


def site():
    page(3,"北向上     /     横坐标 E，纵坐标 N     /     道路以中心线平距计")
    xy=frame((-900,-660,900,550),42,125,726,519,200,200)
    for k,target in enumerate(["主广场","风井","回水区"],1):
        a=ids[f"PAD-{k}"]
        footprint(xy,a,"#D6E9E3","#78A793",True)
    for a in plants:
        if a["id"].startswith("CV") or a["id"]=="D06":continue
        footprint(xy,a,"#A5BCB7")
    road_segments(xy)
    for r in meta["roads"]["links"]:dot(*xy(r["at"]),3.1,SNOW,JADE,1.5)
    shifts=[(0,0),(-5,0),(-9,0),(-13,0),(-12,0),(-11,0),(15,-17),(0,0),(0,-10),(5,11),(0,-5)]
    for r,(dx,dy) in zip(roads,shifts,strict=True):
        pts=r["profile"]
        x,y=xy(pts[round((len(pts)-1)*.5)][1:3])
        badge(x+dx,y+dy,r["id"],GOLD if r["id"] in ("R01","R02","R09") else INK,9)
    for x,y,s in [(-330,60,"主工业广场"),(475,473,"风井场坪"),(130,218,"回水处理场坪")]:
        text(*xy((x,y)),s,10.7,JADE,"B","mid")
    for x,y,s in [(-810,-495,"西侧进矿"),(780,-435,"精矿外运")]:
        text(*xy((x,y)),s,10.4,GOLD,"B","mid")
    sub(788,151,"11 条地面道路",360)
    rows=[[a["id"],a["name"],f'{a["length"]:.2f}',f'{a["width"]:.1f}',len(a["profile"])] for a in roads]
    table(788,176,[48,122,75,53,62],["编号","路线","平距","宽度","断面"],rows,26,10.6)
    sub(788,523,"按道路编号查找",360)
    note(788,561,["R01 接西门，R03 横贯广场。R06 向北接斜坡道。","R02 经东山坡接风井场坪，R10 伸至风机房。","R09 从南环场道路出场，R11 连接回水区。"],11.5,24)
    note(43,669,["白点标出模型中的连接点。三块场坪的标高分别为 +1000、+1070 和 +1013 m。"],11.6)
    meter_panel(42,691,1106,[("5 908.37 m","道路总平距"),("24","圆曲线"),("11","三维连接点"),("928","断面采样站")])
    c.showPage()


def yard():
    page(4,"生产区局部放大     /     设备及建筑按示意占地绘制，架空带廊以虚线表示")
    xy=frame((-429,-472,350,-25),42,125,671,412,100,100)
    footprint(xy,ids["PAD-1"],"#E6F0EB","#8EB2A7",True)
    road_segments(xy,True)
    colors={"A":"#316C94","B":"#08816D","C":"#796598","D":"#896538"}
    for a in plants:
        k=a["id"]
        if not k.startswith("CV"):continue
        b1,b2=a["bounds"]
        line([xy(b1),xy(b2)],GOLD,2.3,True)
    for a in plants:
        k=a["id"]
        if k.startswith(("D","CV")):continue
        col=colors[k[0]]
        footprint(xy,a,col)
        x,y=xy(a["p"])
        if k in ("C08","A08"):badge(x,y,k,col,8.1)
        else:text(x,y+2.5,k,8.3,SNOW,"B","mid",max(15,a["foot"][0]*xy.scale-2))
    for k,(x,y) in zip(["R03","R04","R05","R06","R07","R08"],[(-65,-234),(155,-401),(-94,-109),(-340,-164),(14,-328),(-135,-277)],strict=True):
        badge(*xy((x,y)),k,INK,8)
    for k,(x,y) in [("R01",(-396,-214)),("R02",(321,-214)),("R09",(206,-440)),("R11",(53,-63))]:
        text(*xy((x,y)),k,9,GOLD,"B","mid")
    sub(43,574,"从提升到外运",670)
    for i,(k,name) in enumerate([("A01","主井提升"),("B01","破碎筛分"),("B06","中间矿仓"),("B02","磨浮厂房"),("B03","脱水装车"),("R09","精矿外运")]):
        x=43+i*113
        box(x,606,98,65,PAPER,r=4)
        text(x+49,632,k,13,JADE,"B","mid")
        text(x+49,655,name,11.5,INK,"CN","mid")
        if i!=5:line([(x+99,638),(x+112,638)],GOLD,1.6)
    note(43,704,["A08 是 R06 与斜坡道的交接点。回风井与回水处理场地位于上页两块独立场坪。","右侧名录共 34 项，包括架空带廊与地埋管廊。可在三维模型中按编号搜索并定位。","建筑体量、工艺顺序与管线走向用于演示空间关系，未完成设备选型和工艺计算。"],11.6,24)
    for col,seq in enumerate((["A","B"],["C","D","CV"])):
        x=735+col*213;y=128
        for prefix in seq:
            subset=[i for i in plants if i["id"].rstrip("0123456789")==prefix]
            box(x,y,199,26,INK,r=1)
            text(x+8,y+18,{"A":"井口及提升","B":"矿石处理与充填","C":"辅助与生活","D":"风井、回水及管廊","CV":"架空转运带廊"}[prefix],11.5,SNOW,"B")
            y+=27
            for j,a in enumerate(sorted(subset,key=lambda r:r["id"])):
                if j%2==0:box(x,y,199,28,PAPER)
                text(x+6,y+18.5,a["id"],10.65,JADE,"B")
                text(x+47,y+18.5,a["name"],10.7,TEXT,limit=148)
                y+=28
            y+=15
        assert y<793,y
    c.showPage()


def frame(bounds,x,y,w,h,sx=100,sy=100,section=False):
    l,b,r,t=bounds
    scale=min((w-48)/(r-l),(h-46)/(t-b))
    left=x+(w-(r-l)*scale)*.5+8
    top=y+(h-(t-b)*scale)*.5-3
    def xy(v):
        return (left+(v[0]-l)*scale,top+(t-v[1])*scale)
    xy.scale=scale
    box(x,y,w,h,"#FAFCFC",RULE,4)
    for i in range(math.ceil(l/sx)*sx,r+1,sx):
        x1,y1=xy((i,b));x2,y2=xy((i,t))
        line([(x1,y1),(x2,y2)],"#DAE5E7",.55)
        text(x1,y1+15,i,9.1,SOFT,"CN","mid")
    for j in range(math.ceil(b/sy)*sy,t+1,sy):
        x1,y1=xy((l,j));x2,y2=xy((r,j))
        line([(x1,y1),(x2,y2)],"#DAE5E7",.55)
        text(x1-6,y1+3,j,9.1,SOFT,"CN","right")
    if not section:
        nx=x+w-34;ny=y+37
        text(nx,ny-14,"N",11,INK,"B","mid")
        line([(nx,ny-7),(nx,ny+26)],INK,1.25)
        line([(nx-5,ny+5),(nx,ny-7),(nx+5,ny+5)],INK,1.9)
    xx=x+w-136; yy=y+h-67
    if l==-900:
        xx=x+71;yy=y+70
    if l==-429:
        xx=x+w-190;yy=y+36
    dd=100 if scale<1 else 50
    box(xx-7,yy-18,dd*scale+14,27,SNOW,r=3)
    line([(xx,yy-4),(xx,yy),(xx+dd*scale,yy),(xx+dd*scale,yy-4)],INK,1.15)
    text(xx+dd*scale/2,yy-6,f"{dd} m",9.6,INK,"B","mid")
    return xy


def footprint(xy,a,fill,edge=None,bounds=False):
    if bounds:
        (l,b,_),(r,t,_)=a["bounds"]
    else:
        e,n=a["p"][:2]
        w,h=a["foot"][:2]
        l,b,r,t=e-w/2,n-h/2,e+w/2,n+h/2
    x,y=xy((l,t))
    box(x,y,(r-l)*xy.scale,(t-b)*xy.scale,fill,edge,r=1.5)


def axes(z=None):
    return [i for i in data if "axis" in i and (z is None or i["level"]==z)]


def profile():
    page(2,"沿 N 轴投影至 E–Z 平面     /     横纵等比例     /     线条加粗以便识读")
    xy=frame((-630,450,535,1140),42,125,822,544,100,80,True)
    for a in data:
        if a["group"]!="stope":continue
        (l,_,b),(r,_,t)=a["bounds"]
        x,y=xy((l,t))
        box(x,y,(r-l)*xy.scale,(t-b)*xy.scale,meta["stope_states"][a["state"]],r=2.5)
    for a in axes():
        p,q=map(lambda v:xy((v[0],v[2])),(a["a"],a["b"]))
        line([p,q],WIRE[a["group"]],2.9 if a["group"] in ("shaft","ramp") else 1.65)
    for key,label in [("M0","主井"),("A0","副井"),("F0","回风井"),("PORT","斜坡道口")]:
        e,n,z=meta["nodes"][key]
        x,y=xy((e,z))
        dot(x,y,3.6,INK,SNOW)
        badge(x,y-17,label,INK)
    for z in meta["mine"]["levels"]:
        xx,yy=xy((445,z))
        text(xx+3,yy+4,f"+{z}",10,JADE,"B")
    for e,z,t in [(-459,1020,"5 圈折线"),(-98,497,"破碎与装载")]:
        x,y=xy((e,z));badge(x,y,t,GOLD,9.8)
    sub(889,151,"从地表读到井底",259)
    note(889,190,["沿副井向下，依次到达五个生产","中段。相邻中段相差 80 m。","每层采场上口高出中段 50 m，","经回风联络进入东侧回风井。"])
    sub(889,305,"井口坐标",259)
    rows=[]
    for label,key in [("主井","M0"),("副井","A0"),("回风井","F0"),("斜坡道","PORT")]:
        rows.append([label,*meta["nodes"][key]])
    table(889,329,[66,54,59,80],["位置","E","N","Z"],rows,26,11)
    note(889,485,["斜坡道口的轴心标高为 1002.55 m。","扣除 2.55 m 半高，洞口底板与","工业广场基准 +1000 m 衔接。"],11.65,20)
    sub(889,572,"读图提示",259)
    note(889,608,["投影线重叠不等于空间相交。","检查连通关系时，请在三维视图中","选择轴段并核对起终点编号。"],11.5,20)
    meter_panel(42,691,1106,[("201","井巷节点"),("238","井巷轴段"),("3 542.28 m","斜坡道轴线长度"),("24 216.91 m","合计含等效通道，不作工程量")])
    c.showPage()


def junction_study():
    page(16,"+840 m 西翼运输巷     /     先移动 T21，再调整 V088 宽度。图表沿建模轴向保留风量符号")
    e=meta["experiments"]
    moved=e["shift"]["geometry"]
    wide=e["wide"]["geometry"]
    old=ids["V088"]
    a,b,d=old,moved["88"],wide["88"]
    assert a["a"]==[-235,40,840] and b["a"]==d["a"]==[-231,40,840]
    assert a["b"]==b["b"]==d["b"]==[-187,40,840]
    assert b["width"]==5.4 and d["width"]==5.6 and b["height"]==d["height"]==4.7
    sub(42,145,"T21 的三条关联轴线   /   平面",425)
    box(42,172,425,386,PAPER,r=6)
    scale=1.78
    def xy(p):
        return (108+(p[0]+340)*scale,477-(p[1]-40)*scale)
    for j in range(5):
        y=477-j*40*scale
        line([(74,y),(435,y)],RULE,.42)
        text(68,y+3,str(40+40*j),8.2,MUTE,"CN","right")
    for j in range(5):
        x=108+j*40*scale
        line([(x,185),(x,488)],RULE,.42)
    for n in (84,85,88):
        r=ids[f"V{n:03}"]
        u=moved[str(n)]
        line([xy(u["a"]),xy(u["b"])],JADE,4.4)
        line([xy(r["a"]),xy(r["b"])],GOLD,1.6,True)
    for label,point,dx,dy in (("R20",ids["V084"]["a"],0,24),("B21",ids["V085"]["b"],29,5),
                              ("J2",a["b"],0,24),("T21",b["a"],14,24)):
        x,y=xy(point)
        dot(x,y,5,JADE,SNOW)
        text(x+dx,y+dy,label,11,INK,"B","mid")
    dot(*xy(a["a"]),3.8,GOLD,SNOW)
    badge(196,452,"V084",JADE)
    badge(347,452,"V088",JADE)
    badge(334,316,"V085",JADE)
    line([(294,477),(254,397),(160,397)],GOLD,1,True)
    text(158,386,"原 T21   E −235",11.3,GOLD,"B")
    line([(302,466),(346,386),(418,386)],JADE,1)
    text(418,376,"E −231",11.3,JADE,"B","right")
    line([(108,256),(108,208)],INK,1.35)
    line([(102,217),(108,208),(114,217)],INK,1.35)
    text(108,201,"N",10,INK,"B","mid")
    line([(108,268),(108+scale*40,268)],INK,2)
    text(143,285,"40 m",10,SOFT,"CN","mid")
    for x,t,col in [(77,"原线",GOLD),(249,"改线与加宽",JADE)]:
        line([(x,532),(x+37,532)],col,2.7,x==77)
        text(x+45,536,t,11,INK)
    sub(42,593,"改线后轴长如何变化",425)
    changes=[]
    for n in (84,85,88):
        r=ids[f"V{n:03}"]
        u=moved[str(n)]
        length=lambda j:math.dist(j["a"],j["b"])
        changes.append([f"V{n:03}",f"{length(r):.5f}",f"{length(u):.5f}",f"{length(u)-length(r):+.5f}"])
    table(42,618,[78,113,113,121],["关联段","原长 / m","改线 / m","差值 / m"],changes,35,11.5)
    sub(502,145,"V088   /   三次存档，统一为 T21 至 J2 的原轴向",646)
    values=[flow(88),e["shift"]["flow"]["88"][0],e["wide"]["flow"]["88"][0]]
    dims=[(b["width"],b["height"]),(b["width"],b["height"]),(d["width"],d["height"])]
    results=[]
    for title,item,q,(w,h) in zip(("原线","改线","加宽"),(a,b,d),values,dims):
        results.append([title,f"{math.dist(item['a'],item['b']):.0f}",f"{w:.1f} × {h:.1f}",f"{w*h:.2f}",f"{q:.6f}",f"{abs(q)/(w*h):.6f}"])
    table(502,172,[64,78,111,109,142,142],["工况","长 / m","宽 × 高 / m","面积 / m²","存档 / m³/s","平均风速 / m/s"],results,39,11.6)
    sub(502,368,"加宽 0.20 m 后，为什么平均风速反而降低？",646)
    cx,cy,s=655,501,38
    for w,h,co,fill in [(5.6,4.7,JADE,"#E3F3ED"),(5.4,4.7,GOLD,None)]:
        box(cx-w*s/2,cy-h*s/2,w*s,h*s,fill,co,th=1.6)
    text(cx,490,"5.6 × 4.7 m",15,JADE,"B","mid")
    text(cx,517,"26.32 m²",13,INK,"CN","mid")
    line([(552,609),(590,609)],GOLD,2)
    text(598,613,"改线",11,SOFT)
    line([(666,609),(704,609)],JADE,2)
    text(712,613,"加宽",11,SOFT)
    text(809,430,"平均风速 = 风量绝对值 ÷ 面积",14,INK,"B")
    note(809,466,["从改线到加宽，断面增加了 0.94 m²。","风量绝对值增加约 0.001790 m³/s。","后者的相对增幅小于面积的相对增幅。"],12.3,23)
    text(809,572,"−0.002666 m/s",23,JADE,"B")
    text(809,600,"加宽后的平均风速减去改线时的平均风速",11.6,SOFT)
    box(502,643,646,115,INK,r=6)
    text(521,675,"自己核对一遍",14,MINT,"B")
    note(521,706,["打开「三工况/index.html」，选「改线 → 加宽」并筛选几何变化。","点 V088，查看三维，再按未舍入的 CSV 原值复算。负风量表示风从 J2 吹向 T21。"],12,23,SNOW)
    c.showPage()


def transfer_study():
    page(17,"双向联用练习     /     实体与风网各自保留，向新方案传递坐标和矩形断面")
    sub(42,145,"把一处改线送到另一份模型",1106)
    for i,(no,title,side,items) in enumerate([
        ("01","先改通风模型","云岫-通风教学   ·   第 4 版",
         ["T21 东移 4 m，V088 的轴长缩短为 44 m。","选择「共用几何」，接收方选实体井巷。","核对 V084、V085、V088 后另建方案。"]),
        ("02","在实体一侧加宽","云岫-改线实体   →   云岫-加宽实体",
         ["保持高度 4.7 m，将 V088 加宽至 5.6 m。","教学预置实体的摩擦系数设为 0.016。","这次由实体提供几何，改线风网接收。"]),
        ("03","回到通风模型重算","云岫-加宽通风   ·   第 1 至 2 版",
         ["接收方保留原摩擦系数 0.014 和固定风量。","第 1 版为零初值档，另列独立试算。","第 2 版接收重新计算并另存的风量。"])]):
        x=42+378*i
        box(x,177,350,194,PAPER,r=6)
        badge(x+32,209,no,JADE,11)
        text(x+60,215,title,16,INK,"B")
        text(x+18,250,side,12,JADE,"B")
        note(x+18,285,items,12,24)
        if i<2:
            line([(x+356,273),(x+372,273)],JADE,1.7)
            line([(x+366,267),(x+372,273),(x+366,279)],JADE,1.7)
    sub(42,412,"练一次坐标冲突   /   提供方为通风教学，接收方为异位方案",666)
    table(42,444,[119,104,104,104,235],["内容","共同基准","提供方","接收方","本轮练习的决定"],[
        ["T21 东坐标","−235 m","−231 m","−229 m","双方都改过，选提供方完整坐标"],
        ["T21 北坐标","40 m","40 m","40 m","与东坐标、高程一起传入"],
        ["T21 高程","840 m","840 m","840 m","标高不变"],
        ["V088 宽度","5.4 m","5.4 m","5.7 m","只在接收方修改，保留 5.7 m"]],37,11.4)
    note(42,663,["改完选择须点「重新核对」，再点「查看受影响井巷和试算」。","可取消演练，也可以用一个新名称另建。检查新井巷长 44 m，宽 5.7 m。","这个冲突练习与左上到右上的 5.6 m 加宽工况分开保存。"],12.5,25)
    sub(744,412,"检查联用结果",404)
    for i,(key,detail) in enumerate([
        ("196 条共用轴线，169 个共用节点","另有 42 条实体专属段和 3 条虚拟边界。"),
        ("3DMine 与 SolidCraft","核对工程轴线、实体数与断面，留意米和毫米。"),
        ("Ventsim","核对本次初值和回件。几何改变后不继承旧风量。"),
        ("历史和原图","用「全矿对照」查看本版井巷，比较原轴和新轴。")]):
        y=461+i*79
        dot(753,y-4,4.7,JADE)
        text(769,y,key,12.8,INK,"B")
        text(769,y+25,detail,11.7,SOFT)
    c.showPage()


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("folder",type=Path)
    cli.add_argument("--fonts",type=Path)
    args=cli.parse_args()
    build(args.folder,args.fonts)
