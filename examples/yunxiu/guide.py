"""Create an offline, relative index for either the geometry kit or local editable lab."""
import argparse
from html import escape
from pathlib import Path
import json
import re
from urllib.parse import unquote,quote

NAME="使用说明.html"
PAGE="云岫铜矿三维.html"
STYLE="""
:root{--n:#0a2430;--ink:#102e38;--b:#126957;--rule:#d2e1df;--muted:#496575;--bg:#eff5f3}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--bg);font:15px/1.72 'Segoe UI','Microsoft YaHei UI',sans-serif}
a{color:var(--b);text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:4px}
a:focus-visible{outline:3px solid #e89021;outline-offset:2px;border-radius:3px}
a:active{opacity:.76}
header{color:white;background:#0b222e;padding:44px 0 40px}.wrap{width:min(1200px,94vw);margin:auto}
header .wrap{display:grid;grid-template-columns:1.02fr 1.4fr;align-items:center;gap:36px}
header img{display:block;max-width:100%;border:1px solid #385461;border-radius:14px}
.k{font:600 12px/1.75 'Segoe UI',sans-serif;letter-spacing:.12em;color:#8fe1c8}
h1,h2,h3,p{margin:0}h1{font-size:clamp(29px,4vw,51px);letter-spacing:.05em;line-height:1.25;margin:12px 0}
header p{line-height:1.93;color:#c1dbe5;max-width:512px}
.btns,.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
header .btns{margin-top:26px}.btns a{padding:8px 14px;display:inline-flex;border:1px solid #578394;color:white;border-radius:8px;align-items:center}
.btns a:first-child{background:#80e4c5;color:#092b30;border-color:#80e4c5;font-weight:650}
nav{background:#fff;border-bottom:1px solid var(--rule);margin:0 0 18px}.row{gap:8px 18px}nav .wrap{display:flex;gap:5px 25px;align-items:center;flex-wrap:wrap;padding:12px 0}
nav a{font-size:14px;font-weight:600}
section{border:1px solid var(--rule);background:white;border-radius:15px;padding:26px 28px;margin:18px auto 0;scroll-margin-top:15px}
h2{font-size:23px;margin-bottom:10px;letter-spacing:.02em}h2 span{margin-right:14px;font-family:Consolas,monospace;color:#278273;font-weight:500}
h3{font-size:16px;margin:7px 0 4px}p{margin:5px 0 13px}section>p{color:var(--muted)}
code{font:14px/1.6 Consolas,'Microsoft YaHei UI',monospace;background:var(--bg);padding:1px 5px;border-radius:3px;overflow-wrap:anywhere}
.blurb{border-left:3px solid #ca8943;padding:9px 15px;margin-top:18px;background:#fff8ec;color:#80542d}
.gallery,.grid,.study{display:grid;gap:15px;grid-template-columns:repeat(3,minmax(0,1fr))}
article{background:#f3f8f7;padding:16px;border-radius:9px}.grid p{font-size:14px;color:#395b69;line-height:1.85}
article img{display:block;width:100%;aspect-ratio:1920/1240;border-radius:6px}
.gallery article{padding:0;overflow:hidden;background:#f1f7f6}
.gallery article div{padding:12px 16px}.gallery h3{margin:0}
.gallery a{display:block}.gallery p{font-size:13px;color:#486472;margin:2px 0}
.gallery small{color:#72938d;float:right;font-weight:400}
.study{gap:9px}.study a{padding:10px 13px;background:#f5f9f8;border:1px solid #d3e5e1;border-radius:6px;font-size:14px;font-weight:600}
.study b{display:inline-block;font:600 12px Consolas;margin-right:10px;color:#867049}
.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;white-space:nowrap}
th,td{text-align:left;padding:9px 13px;border-bottom:1px solid var(--rule)}th{background:#13343f;color:#fff;font-weight:500}
td a{display:inline-block;padding:1px 8px;border-radius:4px;background:#e7f5f1}td:first-child{font-weight:600}
tr:nth-child(2n){background:#f6f9f9}tr:hover{background:#f1f6ef}
footer{color:var(--muted);font-size:13px;padding:24px 0 37px;display:flex;justify-content:space-between;gap:20px}
@media(max-width:860px){header .wrap{grid-template-columns:1fr;gap:21px}.gallery,.grid,.study{grid-template-columns:1fr 1fr}header{padding:25px 0}header img{width:100%}section{padding:20px}h2{font-size:20px}}
@media(max-width:550px){.gallery,.grid,.study{grid-template-columns:1fr}.btns a{padding:7px 10px;font-size:13px}nav .wrap{gap:5px 16px}section{padding:16px}h2{font-size:18px}}
@media print{.wrap{width:100%}section,article{break-inside:avoid}header,nav{display:none}body{background:white}}
"""


def build(root,local=False):
    root=root.resolve()
    def safe(path):
        p=(root/path).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            raise ValueError(path)
        return quote(path,safe="/-_.")
    def link(key,title):
        url,sign,focus=key.partition("#")
        target=safe(url)+(sign+focus if sign else "")
        return f'<a href="{escape(target,quote=True)}">{title}</a>'
    def pic(i):
        v,=sorted((root/"图集").glob("%02d *.png"%i))
        return v.relative_to(root).as_posix()
    def view(query,title):return link(PAGE+"#"+query,title)
    def table(head,rows):
        th="".join(f"<th>{h}</th>" for h in head)
        body="".join("<tr>"+"".join(f"<td>{d}</td>" for d in row)+"</tr>" for row in rows)
        return f'<div class="table"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'
    def group(keys):
        return '<div class="row">'+"".join(link(*p) for p in keys)+'</div>'
    def chapter(n,id,title):
        return f'<section id="{id}"><h2><span>{n:02}</span>{title}</h2>'
    meta=json.loads((root/"设计文件/模型摘要.json").read_bytes())
    ver="Windows 联用版" if local else "三维交换版"
    hero=link(PAGE,f'<img alt="云岫铜矿井上下联合模型" src="{safe(pic(1))}">')
    html=f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light"><title>云岫铜矿 · 图件与使用说明</title><style>{STYLE}</style></head>
<body id="start"><header><div class="wrap"><div><div class="k">YUNXIU　/　{ver}　/　2.9.3</div>
<h1>云岫铜矿</h1><p>从工业广场下到五个生产中段，沿出矿路线追到主井，再去风井看回风。全部 406 个对象共用一套坐标，按编号就能找到相应的图纸和数据。</p>
<div class="btns">{link(PAGE,"打开三维模型　↗")}{link("云岫铜矿导览.pdf","18 页图册")}{view("quiz=list","做场景练习")}</div></div>{hero}</div></header>
<nav><div class="wrap">"""
    topics=[("first","打开与操作"),("walk","沿线浏览"),("quiz","场景练习"),("links","联用与风量"),("sheets","图纸与数据"),("check","验证与限制")]
    html+="".join(f'<a href="#{k}">{t}</a>' for k,t in topics)+'</div></nav><main class="wrap">'
    html+=chapter(1,*topics[0])
    opening="""<article><h3>两种桌面入口</h3>
<p>在解压目录双击 <code>打开工作台.cmd</code> 进入三维案例。双击 <code>编辑联用模型.cmd</code> 进入会话列表，在井巷联动中选实体井巷或通风教学。</p></article>""" if local else """<article><h3>交换文件</h3><p>本包可独立查看几何和数值记录。它不带原生 VSM、DWG、桌面运行库或工作副本。要安装工作台，请另取 2.9.3 的 Windows 便携包。</p></article>"""
    html+=f"""<div class="grid"><article><h3>先解压，再打开</h3><p>直接打开 <code>{PAGE}</code>。模型、读数与 12 题练习已内嵌。若图形环境不支持 WebGL 2，打开 PDF 或图集。离线使用时请保留目录结构。</p></article>
{opening}<article><h3>旋转与定位</h3><p>拖动旋转，右键拖动平移，滚轮缩放。按 / 搜索编号，双击聚焦，按 F 复位或重定位。点「展开」恢复原比例，再选剖切轴查看井口。</p></article></div>
<div class="blurb">云岫铜矿采用虚构矿体、地形和参数。示例不对应真实矿区，不能用于施工放样、生产调度、通风安全判断或避险决策。</div></section>"""
    html+=chapter(2,*topics[1])
    html+='<p>点下图打开对应视图。井上下展开时沿竖向拉开两层，虚线表示同一井口。检查空间位置请恢复原比。</p><div class="gallery">'
    for n,q,title,desc in [
        (2,"mode=ug","井下开拓","主井、副井、回风井与五圈斜坡道"),
        (3,"mode=pad","工业广场","沿主井、转运带廊和磨浮厂房看生产区"),
        (4,"mode=road&id=R02","风井联络路","选择 R02，点击纵断面定位任一桩号"),
        (5,"mode=air","通风网络","比较实算回件与独立计算的风量"),
        (6,"mode=geo","矿体与采场","查看五种采场状态与矿体包络"),
        (7,"mode=aux","四组辅助管线","查排水、供电、通信与压风、充填"),
        (8,"mode=ug&level=760","单中段定位","查看 +760 m 层，点俯视切到平面"),
        (9,"route=ore","从采场到主井","路径长 1 192.61 m，点播放后跟踪出矿"),
        (10,"mode=air&id=V088","逆轴风量","以 V088 为例，比较方向和有符号读数")]:
        html+='<article>'+view(q,f'<img src="{safe(pic(n))}" loading="lazy" alt="{title}"><div><h3><small>打开三维 ↗</small>{title}</h3><p>{desc}</p></div>')+'</article>'
    html+='</div><h3>按生产中段打开</h3><div class="row">'
    for z in meta["mine"]["levels"]:
        html+=view(f"mode=ug&level={z}",f"+{z} m")
    html+='</div><h3>直接选择路线</h3><div class="row">'
    for r in meta["routes"]:html+=view("route="+r["id"],r["name"])
    html+='</div></section>'+chapter(3,*topics[2])
    html+='<p>进入场景练习后，用放大镜查找目标或点选模型，按题意读数并点「核对」。窄屏点右上角的属性按钮收起题面。12 题单独计分，仅在当前页面保留。建议打开选题页后在同一页面连续答题。</p>'
    html+='<div class="study">'
    for i,title in enumerate(["找到提升系统","精矿外运起点","接入地下","找到生产中段","矿石转运","分层排水","接入采场","地面配电","核对反向风路","核对回风出口","跨越地形","回水去向"],1):
        html+=view(f"quiz={i:02}",f"<b>{i:02}</b>{title}")
    html+='</div><p>要连续练习，请从 '+view("quiz=list","场景练习选题页")+' 开始，按「下一题」继续。教程 128 题的作业与核验记录另行保存。</p></section>'
    html+=chapter(4,*topics[3])
    html+='<p>实体井巷有 238 段。通风教学抽取其中 196 段，另接 3 条地表等效边界。地表边界只进风网，不计实体井巷和工程量。主广场标高 +1000 m，回风井场坪 +1070 m。</p>'
    if local:
        html+='<p><b>先留一份完整副本。</b> 进入工作台后选择会话，用工作台提供的打开入口操作。表内 SC、3DS、3DP、VSM 指向工作副本，STEP 是交付时导出的只读快照。版本目录中的文件请勿原地修改。</p>'
        rows=[]
        for name,label in [(meta["physical"],"实体井巷 · 238 段"),(meta["aircase"],"通风教学 · 199 条")]:
            key="工作区/实时联用/"+name+"/"
            version=sorted((root/key/"版本").glob("v*"))[-1]
            path=version.relative_to(root).as_posix()+"/shared/assembly/mine.step"
            rows.append([label,*[link(key+"工作副本/"+f,t) for f,t in [("geometry.3dp","3DP"),("geometry.3ds","3DS"),("mine.sc","SC"),("network.vsm","VSM")]],link(path,"STEP")])
        html+=table(["工作区","3DMine","轴线","SolidCraft","Ventsim","装配快照"],rows)
        html+="""<h3>联动练习</h3><p>先在副本中打开「云岫-通风教学」第 2 版，定位 V088，查看原始节点 T21 和 J2。把 T21 的东坐标从 −235 改为 −231 m，其余坐标不变。预览应显示三段几何变化，V088 从 48 m 变为 44 m。存档风量随几何更改失效，独立试算与 Ventsim 另存结果分开显示。要保留原方案，可先分支再编辑。</p>"""
        html+=group([("工况/air/T21节点试验/index.html","查看本次试验前后对比"),("工况/physical/工作台预览.html","实体轴线预览"),("工况/air/工作台预览.html","第 1 版独立计算"),("工况/air/原生实算/实算工作台预览.html","第 2 版实算回件"),("工作台/工作台使用说明.html","工作台操作说明")])
    html+="""<h3>从 0 到 94 m³/s</h3><p>本例在 V239 给定 94 m³/s，忽略可压缩与自然风压。中文 Ventsim DESIGN 6 打开零初值副本，自动计算 11 次迭代。按 F5 重算 4 次迭代，F12 另存，切换至原文件再重开回件，显示 4 次迭代。199 条风路按原始轴向核对。此处给定的是教学边界，未作风机选型。</p>"""
    values=json.loads((root/"工况/air/实算参考.json").read_bytes())
    rows=[]
    for no in [52,1,53,88,117,146,175]:
        k=f"V{no:03d}"
        rows.append([view("mode=air&id="+k,k),{52:"副井进风",1:"斜坡道进风",53:"回风井出口"}.get(no,"西翼运输巷"),
                     f'{values["stored_flow"][str(no)]:.6f}',"原轴向为负" if no in values["reversed_airways"] else "顺轴"])
    html+=table(["定位","位置","沿轴风量 m³/s","方向"],rows)
    if (root/'三工况/index.html').is_file():
        html+='<h3>从 T21 改线到 V088 加宽</h3><p>从原线出发，先把 T21 向东平移 4 m，再把 V088 宽度从 5.4 m 调到 5.6 m。三轮 VSM 都沿原轴核对方向。V088 的存档值依次为 −1.936760、−1.943167 和 −1.944957 m³/s。</p>'
        html+=group([("三工况/index.html","逐条核对与四道练习"),("三工况/逐段核对.csv","三工况 CSV"),
                     (PAGE+"#mode=air&study=wide&id=V088&heat=1","定位加宽段并查看变化")])
        if local and (root/'加宽实算').is_dir():
            html+='<p>双击「打开共模联用.cmd」查看六个会话。「云岫-通风教学」第 2 和 4 版是原线与改线实算。「云岫-加宽通风」第 2 版是加宽实算。V088 属性里的“共用几何”可双向传递改线或断面，接收方保留通风条件。原会话不变，新方案需要重新解算。</p>'
            html+=group([("改线实算/工作台对比/index.html","原线与改线方案"),("加宽实算/工作台对比/index.html","改线与加宽方案"),
                         ("加宽实算/加宽预览.html","查看加宽风网"),("工作台/工作台使用说明.html#s3","共模练习步骤")])
    html+='<p>另存时 V088、V117、V146、V175 同时调换了首尾坐标与节点名。按 GUID、风路号和端点复核后恢复原始符号。全网回件与独立计算的最大绝对风量差约为 0.00000633 m³/s。</p>'
    if local:
        html+='<p>若要在 Ventsim 里重做，请复制下列初值文件，按 F5 后用 F12 保存到一个新文件。切换到其他文件再重开回件。请保管好教学原件，不直接覆盖工作副本。解算与另存需要相应授权。</p>'
        html+=group([("工况/air/原生实算/"+p,title)for p,title in [("Yunxiu199.vsm","零初值 VSM"),("YX_F5.vsm","实算 VSM"),("逐条对照.csv","逐条对照 CSV"),("重开观察.json","界面观察记录"),("核对结果.json","文件复核")]])
    if local and (root/'加宽实算').is_dir():
        html+=group([('改线实算/T21ZERO.vsm','改线初值'),('改线实算/T21F5.vsm','改线实算'),('加宽实算/W56ZERO.vsm','加宽初值'),('加宽实算/W56F5.vsm','加宽实算'),('加宽实算/重开观察.json','加宽重开记录')])
    html+=group([("工况/air/"+k,t)for k,t in [("network.json","工况输入"),("independent.json","独立解算"),("实算参考.json","199 条参考读数")]])
    html+='</section>'+chapter(5,*topics[4])
    html+='<h3>三维交换文件</h3>'
    html+=group([("设计文件/"+k+".glb",k+" GLB")for k in ["云岫铜矿","井下","地表","地质采场","道路"]])
    html+='<p>CAD 使用绝对 ENZ 坐标，1 单位为 1 m。五份主 GLB 均使用 X = E、Y = Z − 800、Z = −N，原点见 extras.origin_ENZ_m。单条道路 GLB 用各自的局部原点，不能直接与联合模型叠放。SolidCraft 装配体按各自 assembly.json 中的 origin_m 换算毫米与米。</p>'
    html+='<h3>平面、分层及专题</h3><p>3DMine 几何包内的 3DP、3DS、3DM 请放在同一个目录。CAD 文件提供模型空间几何，图框、图签和出图布局另行编排。未安装相应软件时可看 PDF 或 GLB。</p>'
    rows=[]
    for title in ["总图","井下","地表","工业广场","地质采场","道路",*["中段"+str(z) for z in meta["mine"]["levels"]]]:
        prefix="设计文件/"+title+"/"
        n=json.loads((root/prefix/"3DMine/manifest.json").read_bytes())
        cells=[title,link(prefix+"3DMine/geometry.3dp","3DP"),link(prefix+"CAD/mine.dxf","DXF")]
        if local:cells.append(link(prefix+"CAD/mine.dwg","DWG"))
        rows.append([*cells,n["layers"],f'{n["faces"]:,}',link(prefix+"验证.json","记录")])
    html+=table(["专题","3DMine","CAD 交换",*(["AutoCAD"] if local else []),"图层","三角面","核对"],rows)
    html+='<h3>对象表</h3>'+group([(p.relative_to(root).as_posix(),p.stem) for p in sorted((root/"设计文件").glob("*.csv"))])
    if local:
        html+='<h3>逐条道路的数据</h3><p>11 组纬地格式文件由本例生成。源表与 928 个断面、1 856 个端点一起核对。以下链接可打开每条道路的平面、纵断面、逐桩数据、三维几何及核对结果。</p>'
        html+=group([("道路源表/风井联络路预览.html","R02 断面预览"),("道路源表/逐桩设计与地面.csv","逐桩设计与地面"),("道路源表/道路核查.json","道路检查记录")])
        rows=[]
        for entry in meta["roadList"]:
            code=entry["code"];prefix="道路源表/"+code+"/"+code+"."
            prefix2="工作区/道路三维/"+entry["name"]+"/road."
            rows.append([view("mode=road&id="+code,entry["name"]),*[link(prefix+x,x.upper()) for x in ["pm","zdm","3dr","hdm","dmx","sta"]],link(prefix2+"glb","GLB"),link(prefix2+"json","检查")])
        html+=table(["定位","平面","纵断面","三维点","横断面","地面线","桩号","模型","结果"],rows)
    html+='</section>'+chapter(6,*topics[5])
    html+="""<p>三维模型含 79 576 个顶点、123 320 个三角面。井巷轴线连接 201 个节点，设 5 个生产中段、25 个采场、29 处硐室与车场。井上下通过三座井筒与一处斜坡道口对应。24 216.91 m 轴线总长含等效通道，不能用作工程量。</p>
    <p>专题图采用 3DMine 文件回读和 AutoCAD 2026 核心控制台 DWG 回读。其中十项非道路专题另在 H 版完成另存和重开，按点、线、图层和三角网复核。四组管线做了几何连接检查，未进行设备选型、全场碰撞分析与施工净空核定。道路为合成源表，未在纬地原生程序中导入。</p>"""
    if local:
        if (root/'3DMine实机回件/工程目录.html').is_file():
            html+=group([('3DMine实机回件/工程目录.html','H 版逐图核对'),('3DMine实机回件/逐图核验.csv','十项回件 CSV')])
        html+='<p>内置 Windows x64 Python、工作台程序及其依赖。需要 .NET Framework 4.8、WebView2 和支持 WebGL 2 的图形环境。专业软件、许可和操作系统组件需在目标机具备。双击「重建案例.cmd」可在新目录生成本例的五份 GLB、11 套 DXF 与 3DMine 文件。此入口用独立计算，不运行原生 F5。双击「检查案例.cmd」可复核初始文件。编辑后出现差异请先核对个人修改，程序不会自动覆盖。</p>'
        html+='<p>移动整个文件夹可以保留相对路径。三维案例和网页是固定的展示版本，工作台会话另存历史。联动只读取支持的已保存变更，查看到的原生 F5 结果不会自动套用到新方案。</p>'
    else:
        html+='<p>当前交换包附带几何、风量参考、导览和图件，不含商业软件及原生通风存档。文件记录中提及的 DWG 回读与另存实测，来自生成本案例时的独立工作区。</p>'
    html+='<p>'+link("案例核查.json","查看模型交叉核对记录")+'　'+link("THREE-LICENSE.txt","Three.js 许可")+'</p>'
    html+='</section></main><footer class="wrap"><span>云岫铜矿　/　合成教学数据　/　离线资料</span><a href="#start">回到顶部 ↑</a></footer></body></html>'
    for key in re.findall(r'(?:src|href)="([^"]+)"',html):
        path=unquote(key.partition("#")[0])
        if path:safe(path)
        elif f'id="{key[1:]}"' not in html:raise ValueError(key)
    (root/NAME).write_bytes(html.encode("utf8"))
    print(NAME,len(re.findall(r'href=',html)),"links")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--local",action="store_true")
    args=ap.parse_args()
    build(args.folder,args.local)
