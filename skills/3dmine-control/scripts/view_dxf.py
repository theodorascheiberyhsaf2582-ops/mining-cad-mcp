"""Build a standalone, read-only teaching preview of the model space in a text DXF."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import re


def _records(source):
    """Yield only group-0 model entities. Ignore tables, blocks and object dictionaries."""
    with source.open("rb") as stream:
        raw = stream.read(16 * 1024**2 + 1)
    if len(raw) > 16 * 1024**2 or b"\0" in raw:
        raise ValueError("只支持不超过 16 MiB 的文本 DXF")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gb18030")
    lines = StringIO(text, newline=None)
    section = None
    record = []
    kind = None
    for code in lines:
        value = lines.readline()
        if not value:
            raise ValueError("DXF 组码缺值")
        group = int(code)
        value = value.rstrip("\n")
        if group == 999:
            continue
        if group == 0:
            if kind and section == "ENTITIES":
                yield kind, record
            kind, record = value.strip().upper(), []
            if kind == "EOF":
                if section is not None:
                    raise ValueError("DXF 缺少 ENDSEC")
                return
            if kind == "ENDSEC":
                section = kind = None
        elif group == 2 and kind == "SECTION":
            section, kind = value.strip().upper(), None
        elif kind and section == "ENTITIES":
            record.append((group, value))
    raise ValueError("DXF 缺少 EOF")


class _Skip(Exception):
    """An entity outside the small supported DXF subset."""


def _number(value):
    number = float(value)
    if not math.isfinite(number) or abs(number) > 1e15:
        raise ValueError("坐标或数值超出预览范围")
    return number


def _xyz(fields, i=0):
    return (_number(fields[10+i]), _number(fields[20+i]), _number(fields.get(30+i, 0)))


def _text(value):
    def expand(match):
        return chr(int(match[1], 16))
    return re.sub(r"\\U\+([a-fA-F0-9]{4})", expand, value)


def _polygon(points):
    if len(points) == 4 and points[-1] in (points[0], points[2]):
        points = points[:3]
    if len(points) not in (3, 4):
        raise ValueError("面顶点数量错误")
    for i in range(2, len(points)):
        yield [points[0], points[i-1], points[i]]


def _polyface(records):
    nodes = []
    faces = []
    for item in records:
        if 71 in item:
            indices = [abs(int(item.get(i, 0))) for i in range(71, 75)]
            if not indices[-1]:
                indices.pop()
            faces.append(indices)
        elif int(item.get(70, 0)) & 64:
            nodes.append(_xyz(item))
        else:
            raise ValueError("POLYFACE 顶点类型无效")
    if not faces:
        raise ValueError("POLYFACE 缺少面")
    for face in faces:
        if min(face) < 1 or max(face) > len(nodes):
            raise ValueError("POLYFACE 索引越界")
        yield from _polygon([nodes[i-1] for i in face])


def _entity(kind, record, vertices):
    fields = dict(record)
    layer = _text(fields.get(8, "0").strip() or "0")
    if int(fields.get(67, 0)):
        raise _Skip("图纸空间")
    if tuple(_number(fields.get(i, int(i == 230))) for i in (210, 220, 230)) != (0, 0, 1):
        raise _Skip("非默认法向")
    if kind == "POINT":
        return layer, "points", [_xyz(fields)]
    if kind == "LINE":
        return layer, "lines", [[_xyz(fields), _xyz(fields, 1)]]
    if kind == "3DFACE":
        count = 4 if 13 in fields else 3
        return layer, "faces", list(_polygon([_xyz(fields, i) for i in range(count)]))
    if kind == "TEXT":
        return layer, "texts", [[_xyz(fields), _text(fields[1])]]
    if kind not in ("POLYLINE", "LWPOLYLINE"):
        raise _Skip(kind[:48])
    flags = int(fields.get(70, 0))
    if kind == "LWPOLYLINE":
        if any(_number(v) for k, v in record if k == 42):
            raise _Skip("含圆弧的多段线")
        z = _number(fields.get(38, 0))
        coords = [(k, _number(v)) for k, v in record if k in (10, 20)]
        if len(coords) % 2 or any(k != (10 if i % 2 == 0 else 20)
                                  for i, (k, v) in enumerate(coords)):
            raise ValueError("LWPOLYLINE 坐标不成对")
        pts = [(x, y, z) for (_, x), (_, y) in zip(coords[::2], coords[1::2])]
        if int(fields.get(90, len(pts))) != len(pts):
            raise ValueError("LWPOLYLINE 数量不符")
    elif flags & 64:
        return layer, "faces", list(_polyface(vertices))
    elif flags & (2 | 4 | 16) or any(_number(v.get(42, 0)) for v in vertices):
        raise _Skip("曲线或多边形网格")
    elif flags & 8:
        pts = [_xyz(item) for item in vertices]
    else:
        z = _number(fields.get(30, 0))
        pts = [(_number(item[10]), _number(item[20]), z) for item in vertices]
    if len(pts) < 2:
        raise ValueError("折线不足两点")
    if flags & 1 and pts[0] != pts[-1]:
        pts.append(pts[0])
    return layer, "lines", [pts]


def _parse(source):
    layers, skipped = {}, Counter()
    records = iter(_records(source))
    total = 0
    for kind, record in records:
        vertices = []
        if kind == "POLYLINE":
            for subkind, sub in records:
                if subkind == "SEQEND":
                    break
                if subkind != "VERTEX":
                    raise ValueError("POLYLINE 缺少 SEQEND")
                vertices.append(dict(sub))
            else:
                raise ValueError("POLYLINE 未结束")
        try:
            name, key, values = _entity(kind, record, vertices)
        except _Skip as why:
            skipped[str(why)] += 1
            continue
        except (KeyError, ValueError, OverflowError) as exc:
            raise ValueError(f"{kind} 参数无效，{exc}") from exc
        group = layers.setdefault(name, dict(name=name, points=[], lines=[], faces=[], texts=[]))
        if key == "faces":
            valid = []
            for a, b, c in values:
                x, y, z = (u-v for u, v in zip(b, a))
                i, j, k = (u-v for u, v in zip(c, a))
                if x*j == y*i and x*k == z*i and y*k == z*j:
                    skipped["退化三角面"] += 1
                else:
                    valid.append([a, b, c])
            values = valid
        group[key].extend(values)
        total += sum(map(len, values)) if key in ("faces", "lines") else len(values)
        if total > 300000 or len(layers) > 1000:
            raise ValueError("超过教学预览容量，请分图层导出")
    groups = [g for g in layers.values() if g["lines"] or g["faces"] or g["points"] or g["texts"]]
    if not groups:
        raise ValueError(f"没有可预览的模型空间图元，跳过 {dict(skipped)}")
    return dict(name=source.name, layers=groups, skipped=dict(skipped))


def build(source: Path, target: Path) -> dict:
    """Create one new HTML file. Refuse to overwrite even if target is a symlink."""
    source, target = Path(source), Path(target)
    if target.suffix.lower() not in (".html", ".htm") or ":" in target.name:
        raise ValueError("输出必须为新建的 .html 或 .htm 文件")
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    data = _parse(source)
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003C").replace(">", r"\u003E").replace("&", r"\u0026")
    digest = base64.b64encode(sha256(_JS.encode("utf-8")).digest()).decode("ascii")
    page = _HTML.replace("@HASH@", digest).replace("@CODE@", _JS).replace("@MODEL@", payload)
    with target.open("x", encoding="utf-8", newline="\n") as output:
        output.write(page)
    counts = {key: sum(len(g[key]) for g in data["layers"])
              for key in ("points", "lines", "faces", "texts")}
    return dict(counts, layers=len(data["layers"]), skipped=data["skipped"])


_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-@HASH@'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DXF 三维预览</title>
<style>
:root{color-scheme:dark;--fg:#e9f2fb;--dim:#a1b5c8;--rule:#2b4154;--teal:#64e4d0;--panel:#132332}
*{box-sizing:border-box}
body{margin:0;height:100vh;height:100dvh;display:grid;grid-template-rows:auto 1fr auto;background:#101c29;color:var(--fg);font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif}
header,nav,footer,.row,.buttons,label{display:flex;align-items:center;gap:8px}
header{min-width:0;gap:14px;padding:12px 18px;border-bottom:1px solid var(--rule);background:var(--panel);flex-wrap:wrap}
h1{min-width:0;font-size:16px;margin:0 auto 0 0}
#file,.name{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#file{display:block;max-width:min(50vw,480px)}
.badge{border:1px solid #38726e;border-radius:5px;font:bold 13px monospace;color:var(--teal);padding:5px 7px;letter-spacing:1px}
nav{flex-wrap:wrap}
button,select{font:inherit;color:inherit;background:#1e3345;border:1px solid #324b61;border-radius:6px;padding:5px 11px;cursor:pointer}
button:hover,select:hover{border-color:var(--teal)}
button[aria-pressed=true]{background:var(--teal);border-color:transparent;color:#0b2930;font-weight:600}
.buttons{gap:0}
.buttons button{border-radius:0}
.buttons button:first-child{border-radius:6px 0 0 6px}
.buttons button:last-child{border-radius:0 6px 6px 0}
main{display:grid;grid-template-columns:minmax(0,1fr) 280px;min-height:0}
#stage{position:relative;overflow:hidden;background:radial-gradient(ellipse,#1a3246,#0b1724)}
#stage:before{content:"";position:absolute;inset:0;background-image:radial-gradient(#b9d3f315 .9px,transparent 1px);background-size:22px 22px}
canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:none;cursor:grab}
canvas:active{cursor:grabbing}
#tip,#empty{pointer-events:none;position:absolute;background:#0e1c29ee;padding:5px 10px;border-radius:6px;color:#c9faf1;max-width:92%;overflow-wrap:anywhere;font-size:12px}
#tip{top:12px;left:12px}
#empty{top:50%;left:50%;transform:translate(-50%,-50%)}
aside{display:flex;flex-direction:column;min-height:0;overflow:auto;background:var(--panel);border-left:1px solid var(--rule)}
section{padding:14px 16px;border-bottom:1px solid var(--rule)}
h2{margin:0;font-size:14px}
.row{justify-content:space-between}
small,footer,#visible{font-size:12px;color:var(--dim)}
strong{display:block;font-size:19px;font-weight:600;font-variant-numeric:tabular-nums}
#stats{margin-top:7px;display:grid;grid-template-columns:repeat(4,1fr);text-align:center}
#range{margin-top:8px;display:grid;grid-template-columns:auto auto 1fr;gap:4px 9px;font:13px/1.55 Consolas,monospace;overflow-wrap:anywhere}
#range b{color:var(--teal)}
#range span{text-align:right;min-width:0}
#warning{color:#ffd480;font-size:12px;margin-top:8px;overflow-wrap:anywhere}
#warning:empty{display:none}
#layers{min-height:95px;overflow:auto;padding:4px 10px}
.layer{display:flex;align-items:center;gap:6px;border-radius:5px;padding:4px}
.layer:hover{background:#1d3346}
label{flex:1;cursor:pointer;min-width:0}
input{accent-color:var(--teal);margin:0}
i{display:inline-block;width:10px;height:10px;border-radius:3px;flex:none}
.minor{padding:2px 6px;font-size:12px}
#controls{padding:12px 16px 5px}
footer{padding:8px 16px;justify-content:space-between;flex-wrap:wrap;border-top:1px solid var(--rule)}
@media(max-width:820px){header{padding:8px 12px;gap:7px}nav{gap:5px;font-size:13px}button,select{padding:5px 8px}main{grid-template-columns:minmax(0,1fr) 235px}section{padding:9px}#controls{padding:8px}#layers{padding:3px}footer{padding:5px 9px}}
@media(max-width:640px){nav{width:100%}main{grid-template-columns:1fr;grid-template-rows:1fr min(31dvh,240px)}aside{border-left:0;border-top:1px solid var(--rule);display:block}#layers{overflow:visible}#file{max-width:72vw}footer span:last-child{display:none}}
</style></head>
<body>
<header><span class="badge">DXF</span><h1><span id="file"></span></h1>
<nav aria-label="模型视图">
<div class="buttons"><button id="iso">轴测</button><button id="top">俯视</button><button id="front">正视</button><button id="right">右视</button></div>
<button id="fit" title="居中并显示可见图层（F）">适配</button>
<div class="buttons"><button id="solid">实体</button><button id="wire">线框</button></div>
<label style="flex:none">Z<select id="height" aria-label="高程显示倍率"><option value="1">×1</option><option value="2">×2</option><option value="5">×5</option><option value="10">×10</option></select></label>
</nav></header>
<main><div id="stage"><canvas id="scene" aria-label="三维正交预览，拖动旋转"></canvas>
<div id="tip" hidden></div><div id="empty" hidden>图层已隐藏，点击“全显”恢复</div>
<noscript>请允许本地页面运行 JavaScript 以显示模型。</noscript></div>
<aside>
<section><div class="row"><h2>可见图元</h2><small>线和点置顶</small></div><div id="stats"></div><div id="warning"></div></section>
<section><div class="row"><h2>坐标范围</h2><small>原始单位</small></div><div id="range"></div></section>
<div class="row" id="controls"><h2>图层 <span id="visible"></span></h2><button class="minor" id="all">全显</button><button class="minor" id="none">全隐</button></div>
<div id="layers"></div>
</aside></main>
<footer><span>拖动旋转　滚轮缩放　右键或 Shift 拖动平移　双击适配</span><span>悬停查看顶点　·　正交预览，实体模式为面片着色</span></footer>
<script id="model" type="application/json">@MODEL@</script>
<script>@CODE@</script>
</body></html>
"""

_JS = r"""'use strict';
const $=id=>document.getElementById(id);
const data=JSON.parse($('model').textContent), layers=data.layers;
const canvas=$('scene'), ctx=canvas.getContext('2d'), tip=$('tip');
const palette=['#55d9cf','#ffb76e','#72acff','#e991ca','#c3e57c','#b49aff','#78d9ff','#fa847b','#f3d77c','#73dfa2'];
const names={points:'点',lines:'线',faces:'三角面',texts:'文字'};
const angles={iso:[36,31],front:[0,0],top:[0,90],right:[90,0]};
const rad=Math.PI/180;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const num=v=>String(+v.toPrecision(12));
const el=(kind,parent,text)=>{
  const node=document.createElement(kind);
  if(text!==undefined) node.textContent=text;
  parent.appendChild(node);
  return node;
};
let W,H,dpr,zoom=1,tx=0,ty=0,az=0,alt=0,zFactor=1,wire=false,pending=false;
let depth,image,origin,points=[],shown=[];
document.title=data.name+' · 三维预览';
$('file').textContent=data.name;
$('file').title=data.name;
const issues=Object.entries(data.skipped);
if(issues.length) $('warning').textContent='已跳过 '+issues.map(([k,n])=>k+' × '+n).join('、');
layers.forEach((g,i)=>{
  g.color=palette[i%palette.length];
  g.rgb=g.color.slice(1).match(/../g).map(x=>parseInt(x,16));
  g.vertices=[];
  const cache=new Map();
  function vertex(p){
    const key=p.join(',');
    if(!cache.has(key)){
      const obj={p,group:g};
      g.vertices.push(obj);
      cache.set(key,obj);
    }
    return cache.get(key);
  }
  g.points=g.points.map(vertex);
  g.lines=g.lines.map(line=>line.map(vertex));
  g.faces=g.faces.map(face=>face.map(vertex));
  g.texts=g.texts.map(([p,t])=>[vertex(p),t]);
  const row=el('div',$('layers'));
  row.className='layer';
  const label=el('label',row);
  const input=g.input=el('input',label);
  input.type='checkbox';
  input.checked=true;
  input.onchange=()=>updateLayers(false);
  el('i',label).style.background=g.color;
  el('span',label,g.name).className='name';
  const count=Object.keys(names).reduce((n,k)=>n+g[k].length,0);
  el('small',row,count);
  row.title=g.name+' · '+Object.keys(names).map(k=>names[k]+' '+g[k].length).join(' / ');
  const solo=el('button',row,'单显');
  solo.className='minor';
  solo.onclick=()=>select(x=>x===g);
});
function select(predicate){
  layers.forEach(g=>g.input.checked=predicate(g));
  updateLayers(true);
}
$('all').onclick=()=>select(()=>true);
$('none').onclick=()=>select(()=>false);
function updateLayers(refit){
  shown=layers.filter(g=>g.input.checked);
  points=shown.flatMap(g=>g.vertices);
  $('empty').hidden=points.length>0;
  $('visible').textContent=shown.length+' / '+layers.length;
  $('stats').replaceChildren();
  $('range').replaceChildren();
  for(const [k,label] of Object.entries(names)){
    const col=el('div',$('stats'));
    el('strong',col,shown.reduce((n,g)=>n+g[k].length,0));
    el('small',col,label);
  }
  const mid=[],span=[];
  for(let k=0;k<3;k++){
    let a=Infinity,b=-Infinity;
    for(const {p} of points){a=Math.min(a,p[k]); b=Math.max(b,p[k]);}
    mid.push((a+b)/2);
    span.push(b-a);
    el('b',$('range'),'XYZ'[k]);
    el('span',$('range'),points.length?String(a):'—');
    el('span',$('range'),points.length?'～ '+String(b):'—');
  }
  if(!origin){
    origin=mid;
    const preset=!span[2]?'top':!span[1]?'front':!span[0]?'right':'iso';
    setView(preset);
  }else if(refit&&points.length){
    origin=mid;
    fit();
  }else request();
}
function pressed(id,value){$(id).setAttribute('aria-pressed',String(value));}
function setView(mode){
  for(const id in angles) pressed(id,id===mode);
  if(mode){[az,alt]=angles[mode]; fit();}
}
for(const id in angles) $(id).onclick=()=>setView(id);
function style(v){
  wire=v;
  pressed('solid',!wire); pressed('wire',wire);
  request();
}
$('solid').onclick=()=>style(false);
$('wire').onclick=()=>style(true);
$('height').onchange=e=>{zFactor=+e.target.value; fit();};
$('fit').onclick=fit;
function basis(){
  const a=az*rad,e=alt*rad,ca=Math.cos(a),sa=Math.sin(a),ce=Math.cos(e),se=Math.sin(e);
  return [[ca,sa*se,sa*ce],[sa,-ca*se,-ca*ce],[0,-ce,se]];
}
function project(){
  const [X,Y,Z]=basis();
  for(const v of points){
    const x=v.p[0]-origin[0], y=v.p[1]-origin[1], z=(v.p[2]-origin[2])*zFactor;
    v.u=x*X[0]+y*Y[0];
    v.v=x*X[1]+y*Y[1]+z*Z[1];
    v.z=x*X[2]+y*Y[2]+z*Z[2];
  }
}
function fit(){
  if(points.length){
    project();
    let l=Infinity,r=-Infinity,t=Infinity,b=-Infinity;
    for(const v of points){
      l=Math.min(l,v.u); r=Math.max(r,v.u); t=Math.min(t,v.v); b=Math.max(b,v.v);
    }
    const dx=r-l,dy=b-t;
    const width=Math.max(1,W-86*dpr), height=Math.max(1,H-94*dpr);
    zoom=dx+dy>1e-12?Math.min(width/dx,height/dy)*.90:Math.min(W,H)*.5;
    tx=-(l+r)*zoom/2; ty=-(t+b)*zoom/2;
  }
  request();
}
function resize(){
  const rect=canvas.getBoundingClientRect();
  dpr=Math.min(window.devicePixelRatio||1,2,Math.sqrt(3000000/Math.max(1,rect.width*rect.height)));
  W=canvas.width=Math.max(1,Math.round(rect.width*dpr));
  H=canvas.height=Math.max(1,Math.round(rect.height*dpr));
  image=ctx.createImageData(W,H);
  depth=new Float64Array(W*H);
  fit();
}
function request(){
  tip.hidden=true;
  if(!pending){
    pending=true;
    requestAnimationFrame(()=>{pending=false; draw();});
  }
}
// Rasterize double-sided triangles with interpolated depth. Work in local coordinates.
function fillFace([a,b,c],rgb){
  const ux=b.x-a.x,uy=b.y-a.y,uz=(b.z-a.z)*zoom;
  const vx=c.x-a.x,vy=c.y-a.y,vz=(c.z-a.z)*zoom;
  const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
  if(Math.abs(nz)<1e-8) return;
  const left=Math.max(0,Math.floor(Math.min(a.x,b.x,c.x)));
  const right=Math.min(W-1,Math.ceil(Math.max(a.x,b.x,c.x)));
  const top=Math.max(0,Math.floor(Math.min(a.y,b.y,c.y)));
  const bottom=Math.min(H-1,Math.ceil(Math.max(a.y,b.y,c.y)));
  const light=Math.sign(nz)*(-.38*nx-.60*ny+.70*nz)/Math.hypot(nx,ny,nz);
  const lum=.65+.42*light;
  const [R,G,B]=rgb.map(v=>v*lum+6);
  const t1=dpr*.60*Math.hypot(vx,vy)/Math.abs(nz),
        t2=dpr*.60*Math.hypot(ux,uy)/Math.abs(nz),
        t3=dpr*.60*Math.hypot(vx-ux,vy-uy)/Math.abs(nz);
  const pixels=image.data;
  for(let y=top;y<=bottom;y++){
    const dy=y+.5-a.y;
    for(let x=left;x<=right;x++){
      const dx=x+.5-a.x;
      const s=(dx*vy-dy*vx)/nz, t=(dy*ux-dx*uy)/nz;
      if(s< -1e-9||t< -1e-9||s+t>1.000000001) continue;
      const z=a.z+s*(b.z-a.z)+t*(c.z-a.z), n=y*W+x;
      if(z<depth[n]) continue;
      depth[n]=z;
      const contrast=s<t1||t<t2||1-s-t<t3 ? .76 : 1;
      const i=n*4;
      pixels[i]=R*contrast; pixels[i+1]=G*contrast; pixels[i+2]=B*contrast; pixels[i+3]=255;
    }
  }
}
function stroke(path,color,width,close=false){
  ctx.strokeStyle=color; ctx.lineWidth=width*dpr;
  ctx.beginPath();
  ctx.moveTo(path[0].x,path[0].y);
  for(let i=1;i<path.length;i++) ctx.lineTo(path[i].x,path[i].y);
  if(close) ctx.closePath();
  ctx.stroke();
}
function dot(p,color,size){
  ctx.beginPath();
  ctx.arc(p.x,p.y,size*dpr,0,Math.PI*2);
  ctx.fillStyle=color; ctx.fill();
  ctx.strokeStyle='#071625'; ctx.lineWidth=dpr; ctx.stroke();
}
function guides(){
  ctx.save();
  ctx.scale(dpr,dpr);
  const w=W/dpr,h=H/dpr;
  ctx.font='bold 12px system-ui'; ctx.textAlign='center';
  ctx.lineWidth=2;
  const x=62,y=h-61;
  basis().forEach(([u,v,z],k)=>{
    const color=['#ff938b','#7de2ae','#83beff'][k];
    ctx.fillStyle=ctx.strokeStyle=color;
    ctx.beginPath(); ctx.moveTo(x,y); ctx.lineTo(x+u*32,y+v*32); ctx.stroke();
    ctx.fillText('XYZ'[k],x+u*44,y+v*44+4);
  });
  const goal=85*dpr/zoom;
  const base=10**Math.floor(Math.log10(goal));
  const length=(goal/base>=5?5:goal/base>=2?2:1)*base;
  const r=w-25,l=r-length*zoom/dpr;
  ctx.strokeStyle=ctx.fillStyle='#b5cbdb';
  if(w>232&&zFactor===1){
    ctx.beginPath();ctx.moveTo(l,h-29);ctx.lineTo(l,h-23);ctx.lineTo(r,h-23);ctx.lineTo(r,h-29);ctx.stroke();
    ctx.fillText(num(length),(r+l)/2,h-34);
  }else if(zFactor!==1){
    ctx.textAlign='right';ctx.fillStyle='#ffd480';ctx.fillText('Z 放大 ×'+zFactor,r,h-24);
  }
  ctx.restore();
}
function draw(){
  project();
  for(const p of points){p.x=W/2+tx+p.u*zoom; p.y=H/2+ty+p.v*zoom;}
  ctx.clearRect(0,0,W,H);
  ctx.lineJoin='round'; ctx.lineCap='round';
  if(wire){
    for(const g of shown) for(const face of g.faces) stroke(face,g.color+'b0',.95,true);
  }else if(shown.some(g=>g.faces.length)){
    image.data.fill(0); depth.fill(-Infinity);
    for(const g of shown) for(const face of g.faces) fillFace(face,g.rgb);
    ctx.putImageData(image,0,0);
  }
  for(const g of shown) for(const path of g.lines){
    stroke(path,'#071625ac',3.9);
    stroke(path,g.color,2.15);
  }
  for(const g of shown) for(const p of g.points) dot(p,g.color,4);
  ctx.font=(12*dpr)+'px system-ui'; ctx.lineWidth=3*dpr; ctx.strokeStyle='#06121e';
  for(const g of shown) for(const [p,label] of g.texts){
    ctx.fillStyle=g.color;
    ctx.strokeText(label,p.x,p.y); ctx.fillText(label,p.x,p.y);
  }
  if(points.length) guides();
}
function local(e){
  const r=canvas.getBoundingClientRect();
  return [(e.clientX-r.left)*W/r.width,(e.clientY-r.top)*H/r.height];
}
function zoomAt(x,y,ratio){
  const next=clamp(zoom*ratio,1e-16,1e16);
  tx=x-W/2-(x-W/2-tx)*next/zoom;
  ty=y-H/2-(y-H/2-ty)*next/zoom;
  zoom=next; request();
}
canvas.addEventListener('wheel',e=>{
  e.preventDefault();
  zoomAt(...local(e),Math.exp(clamp(-e.deltaY*(e.deltaMode?0.03:.0015),-.7,.7)));
},{passive:false});
canvas.oncontextmenu=e=>e.preventDefault();
canvas.ondblclick=fit;
document.addEventListener('keydown',e=>{if(!e.ctrlKey&&!e.altKey&&!e.metaKey&&e.key.toLowerCase()==='f')fit();});
const drag=new Map();
canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId);
  drag.set(e.pointerId,local(e));
  tip.hidden=true;
};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>drag.delete(e.pointerId);
canvas.onpointerleave=()=>tip.hidden=true;
canvas.onpointermove=e=>{
  const [x,y]=local(e);
  if(!drag.has(e.pointerId)){
    if(drag.size||pending) return;
    let close=null,best=(12*dpr)**2;
    for(const p of points){
      const d=(x-p.x)**2+(y-p.y)**2;
      if(d<best||(d===best&&close&&p.z>close.z)){close=p;best=d;}
    }
    tip.hidden=!close;
    if(close) tip.textContent='邻近投影顶点 · '+close.group.name+'   '+close.p.map((v,i)=>'XYZ'[i]+' '+v).join('   ');
    return;
  }
  const [px,py]=drag.get(e.pointerId);
  drag.set(e.pointerId,[x,y]);
  if(drag.size>1){
    const [ox,oy]=Array.from(drag.entries()).find(([id])=>id!==e.pointerId)[1];
    const prev=Math.max(1,Math.hypot(px-ox,py-oy));
    zoomAt((px+ox)/2,(py+oy)/2,Math.max(1,Math.hypot(x-ox,y-oy))/prev);
    tx+=(x-px)/2; ty+=(y-py)/2;
  }else if(e.shiftKey||(e.buttons&6)){
    tx+=x-px; ty+=y-py;
  }else{
    az=(az-(x-px)*.40/dpr)%360;
    alt=clamp(alt+(y-py)*.40/dpr,-90,90);
    setView(null);
  }
  request();
};
resize();
updateLayers(true);
style(false);
window.addEventListener('resize',resize);
"""


def main():
    parser = argparse.ArgumentParser(description="将小型文本 DXF 生成为离线交互预览")
    parser.add_argument("source", type=Path, help="源 DXF")
    parser.add_argument("target", type=Path, help="新建 HTML，父目录需已存在")
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.source, args.target), ensure_ascii=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
