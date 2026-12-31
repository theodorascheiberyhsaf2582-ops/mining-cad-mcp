"""One local workbench shared by the MCP App and the Windows WebView2 host."""
from __future__ import annotations

import base64
import functools
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
SCRIPTS=HERE.parents[1]/"3dmine-control"/"scripts"
for path in (HERE,SCRIPTS):
    if str(path) not in sys.path:sys.path.insert(0,str(path))
import mine_link as L
from mine_link import need
import sync_model as M
import sync_store as S
import sync_scenarios as C
import sync_geometry as G
import sync_live_api as LiveAPI
import sync_roads as R

VERSION="2.9.16"
DEFAULT=Path.home()/"Documents"/"3DMine项目"

def encode(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False)

def decode(raw):
    api=L.api()
    return json.loads(raw,object_pairs_hook=api.unique,parse_constant=api.invalid_constant)

def public_error(exc):
    if isinstance(exc,PermissionError):return "文件正在被占用或没有写入权限。请检查工作副本及交接记录。"
    if isinstance(exc,OSError):return "本机文件不可用，请检查占用、路径长度和磁盘空间。"
    if isinstance(exc,ValueError) and not isinstance(exc,(UnicodeError,json.JSONDecodeError)):
        return str(exc)[:410] or "输入不符合要求。"
    return "未完成。请检查资料是否齐全、版本和文件格式是否正确。"

def _case_html(script,emit):
    """Build a fixed, read-only example. Never interpolate a workspace file into HTML."""
    root=HERE/"yunxiu"
    layout=(root/"viewer.html").read_text("utf8").split("<body>",1)[1].split("<noscript>",1)[0]
    css=(root/"viewer.css").read_text("utf8").replace("html,body,#shell",":host,#shell").replace(":root",":host")
    app="\n".join(script((root/name).read_text("utf8")) for name in ("viewer.js","embed.js"))
    return ('<dialog id="yxCase" aria-label="云岫铜矿 · 井上下联合示范">'
            '<div id="yxWait"><span id="yxStatus">正在加载井上下教学模型…</span>'
            '<button type="button" data-do="yxBack">返回工作台</button></div><div id="yxHost" hidden></div></dialog>'
            '<template id="yxShell"><style>'+css+'</style>'+layout+'</template>'
            '<script type="application/json" id="yxPacked"></script><script>'+emit(app)+'</script>')



def _desktop_script(source):
    """Fit desktop and self-contained MCP scripts while preserving lines and strings.

    Only local .js sources pass through here. A template literal or a
    continued string can contain significant indentation on the next line,
    so leave that entire file unchanged if either construct is possible.
    """
    if "`" in source or "\\\n" in source or "\r" in source:
        return source
    def compact(line):
        line=line.lstrip(" \t")
        # Keep line numbering, block-comment boundaries, directives, credits,
        # and any code following a Unicode line terminator.
        if (line.startswith("// ") and "*/" not in line and "\u2028" not in line
                and "\u2029" not in line and "@" not in line and "©" not in line
                and not any(key in line.lower() for key in ("copyright","license","spdx"))):
            return ""
        return line
    return "\n".join(compact(line) for line in source.split("\n"))


def _pack_styles(page):
    """Leave room for startup arguments within WebView2's UTF-16 limit.

    Only pack the known local stylesheets, preserving order and DOM nodes.
    Shadow CSS lives inside inert templates and is restored before cloning.
    Never include a session, snapshot, executable script or application data.
    """
    import gzip
    parts=[]
    anchors = ['<style id="'+k+'">' for k in ('cadStyle','deskBase','deskShelf','deskWind')]
    anchors += ['<template id="'+k+'"><style>' for k in ('yxShell','overlayShell','cadSkin')]
    for tag in anchors:
        lead,sep,tail=page.partition(tag)
        style,end,rest=tail.partition('</style>')
        need(sep and end and style and tag not in style and tag not in rest
             and '<script' not in style.lower() and '</template' not in style.lower(),
             '工作台样式入口不完整。')
        parts.append(style)
        page=lead+sep+end+rest
    raw=encode(parts).encode('utf8')
    value=base64.b64encode(gzip.compress(raw,compresslevel=9,mtime=0)).decode('ascii')
    return page.replace('</head>',
        '<style id="deskWait">html{visibility:hidden}</style>'
        '<script id="desktopCSS" type="application/octet-stream">'+value+'</script></head>',1)

# Trusted classic scripts in desk.html order. The case and overlay each append
# one script through their existing static asset builders. No DOM data, user
# input, snapshot or IPC payload can reach this loader.
_UI_SCRIPTS=(
    "desk_view.js","compare.js","quantity.js","desk_air.js","desk_f5.js",
    "mine_profile.js","wind_controls.js","road_quantities.js","surface_quantities.js","workbench_nav.js","cad_style_transfer.js","cad_pick.js","cad_check.js","cad_trial.js","cad_appearance.js",
    "desk_share.js","route_graph.js","route_canvas.js","desk_route.js","route_lesson.js",
    "desk_plans.js","desk_classroom.js","desk_cut.js","desk_contour.js","desk_depth.js",
    "desk_lens.js","desk_marks.js","report_scene.js","desk_sections.js","desk_studies.js",
    "desk_live.js","desk_live_profile.js","desk_station.js","desk_facility_map.js",
    "desk_controls.js","desk_saved_flows.js","desk_realtime.js","desk_examples.js",
)


def _module_loader(parts):
    """Restore one classic script per file inside the existing async startup."""
    import gzip
    need(len(parts)==len(_UI_SCRIPTS)+2 and all(parts),'工作台模块不完整。')
    # Keep the view bookmarks source inspectable, at its original position.
    index=_UI_SCRIPTS.index('desk_marks.js')
    marks=parts[index]
    literal=('String.raw`'+marks+'`' if '`' not in marks and '${' not in marks
             and not marks.endswith('\\') else encode(marks))
    raw=encode(parts[:index]+parts[index+1:]).encode('utf8')
    value=base64.b64encode(gzip.compress(raw,compresslevel=9,mtime=0)).decode('ascii')
    return r"""
/* workbench modules */
try{
  const data=Uint8Array.from(atob('%s'),c=>c.charCodeAt(0));
  const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'));
  const files=await new Response(stream).json();
  if(!Array.isArray(files)||files.length!==%d||files.some(s=>typeof s!=='string'||!s))throw Error();
  files.splice(%d,0,%s);
  for(const code of files){
    const node=document.createElement('script');
    node.textContent=code+"\n;document.currentScript.dataset.loaded='1';";
    const failed=event=>event.preventDefault();
    window.addEventListener('error',failed);
    try{
      document.head.appendChild(node);
      if(node.dataset.loaded!=='1')throw Error();
    }finally{
      window.removeEventListener('error',failed);
      node.remove();
    }
  }
}catch{
  document.documentElement.dataset.ready='error';
  document.body.textContent=typeof DecompressionStream==='undefined'?
    '当前浏览器无法解压工作台模块，请更新 WebView2 或浏览器后重试。':
    '工作台模块加载失败，请核对本机安装文件与浏览器运行库后重试。';
  $('deskWait')?.remove();
  return;
}
/* end workbench modules */
""" % (value,len(parts)-1,index,literal)


def html(*,snapshot=None,desktop=False):
    # Snapshots and MCP Apps are standalone. The desktop preloads the pinned graphics bundle.
    page=(HERE/"desk.html").read_text("utf8")
    def script(s):
        return s.replace("</script","<\\/script").replace("<!--","<\\!--")
    modules={}
    if snapshot is None:
        tags=''.join('<script>{{'+name+'}}</script>\n' for name in _UI_SCRIPTS)
        block='{{WIND_LAB}}\n'+tags+'{{YUNXIU}}\n<script>{{desk.js}}</script>'
        need(page.count(block)==1,'工作台模块入口或顺序不完整。')
        page=page.replace(block,block.replace(tags,''))
    for name in ["project_cover.js","project_report.js","project_atlas.js","project_segments.js","project_landing.js","cad_ui.css","cad_skin.css","cad_tools.js","desk_clearance.js","cad_move.js","desk.css","compare.css","quantity.css","quantity.js","route.css","route_graph.js","route_canvas.js","desk_route.js","route_lesson.js","vendor/three.min.js","desk_view.js","compare.js","desk_air.js","desk_f5.js","desk_share.js","desk_plans.js","desk_classroom.js","desk_live.js","realtime.html","realtime.css","desk_live_profile.js","desk_station.js","desk_facility_map.js","desk_controls.js","desk_saved_flows.js","desk_realtime.js","desk_examples.js","desk_studies.css","desk_cut.js","desk_contour.js","desk_depth.js","desk_lens.js","desk_marks.js","report_scene.js","desk_sections.js","desk_studies.js","mine_profile.js","wind_controls.js","road_quantities.js","surface_quantities.js","workbench_nav.js","cad_style_transfer.js","cad_pick.js","cad_check.js","cad_trial.js","cad_appearance.js","desk.js"]:
        if desktop and name=="vendor/three.min.js" and snapshot is None:
            page=page.replace('<script>{{vendor/three.min.js}}</script>',
                              '<script data-bundled-graphics="preload">if(!window.THREE)throw Error("三维引擎未载入。");</script>')
            continue
        src=(HERE/name).read_text("utf8")
        if name=="desk.css":
            src+='\n'+'\n'.join((HERE/(key+'.css')).read_text('utf8') for key in
                                ('mine_profile','wind_controls','road_quantities','surface_quantities'))
        if desktop and snapshot is None and name=="cad_skin.css":
            # Same textContent contract as the original inert CSS template.
            src='<style>'+src+'</style>'
        if name=="desk.js" and snapshot is None:
            src=src.replace("/*LOCAL_PROJECTS*/",(HERE/"project_shelf.js").read_text("utf8"))
            src=src.replace("/*CAD_SHEETS*/",(HERE/"cad_sheet.js").read_text("utf8"))
        if snapshot is None and name.endswith(".js") and not name.startswith("vendor/"):
            src=_desktop_script(src)
        if snapshot is None and name in _UI_SCRIPTS:
            modules[name]=script(src)
            continue
        page=page.replace("{{"+name+"}}",src if name.endswith(".css") else script(src))
    payload=encode(snapshot).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    case=""
    import wind_lab
    if snapshot is None:
        import mine_scene
        parts=[modules[name] for name in _UI_SCRIPTS]
        def emit(src):
            parts.append(src)
            return ""
        case=_case_html(lambda src:script(_desktop_script(src)),emit)
        sheets=('project_shelf','workbench_nav','cad_appearance','cad_style_transfer','cad_trial')
        styles='\n'.join((HERE/(key+'.css')).read_text('utf8') for key in sheets)
        case+=mine_scene.shell(lambda src:emit(script(src)))+'<style id="deskShelf">'+styles+'</style>'
        entry="const sheet=$('desktopCSS');"
        need(page.count(entry)==1,'工作台启动入口不完整。')
        page=page.replace(entry,_module_loader(parts)+entry)
    design,lab=wind_lab.parts() if snapshot is None else ("","")
    if desktop and snapshot is None:
        need(design.startswith('<style>') and design.endswith('</style>'),'通风样式入口不完整。')
        design=design.replace('<style>','<style id="deskWind">',1)
    page=(page.replace("{{WIND_STYLE}}",design).replace("{{WIND_LAB}}",lab)
          .replace("{{YUNXIU}}",case).replace("{{SNAPSHOT}}",payload))
    return _pack_styles(page) if desktop and snapshot is None else page

@functools.lru_cache(maxsize=1)
def resource():
    page=html()
    uri="ui://mining-cad/workbench-"+VERSION+"-"+hashlib.sha256(page.encode()).hexdigest()[:12]+".html"
    return uri,page

def offline_road(work,name,sha):
    road=R.Road()
    card=road.open(work,name,sha)
    return html(snapshot=dict(road=base64.b64encode(road.data).decode("ascii"),name=name,key=card['key']))

def offline_mine(work,session):
    result=S.status(work,session,verify=True)
    viewport_frames(work,result)
    return html(snapshot=dict(name=session,model=result['model'],no=result['no']))

def section_directions(base,segments):
    """Release only route orientation vectors to the in-memory CAD viewport."""
    if base.get('kind')=='network':
        info=base['placement']
        custom=info.get('up_by_id',{})
        def direction(row):
            return custom.get(str(row['airway_id']),info['up'])
    else:
        conditions=base['data']['conditions']['routes']
        up={r['id']:r['up'] for r in conditions}
        need(len(up)==len(conditions),"报告巷道的断面方向重复。")
        def direction(row):
            return up[row['route']]
    result={}
    for row in segments:
        vector=direction(row)
        need(isinstance(vector,(tuple,list)) and len(vector)==3 and all(M.finite(v) for v in vector)
             and any(vector),"断面方向无效。")
        result[str(row['airway_id'])]=list(vector)
    need(len(result)==len(segments),"风路编号重复，无法匹配断面。")
    return result


def viewport_frames(work,result):
    """Attach directions to a response copy. Never rewrite sealed version files."""
    model=result.get('model')
    if not model or 'segments' not in model:return
    try:
        root=S.directory(work,S.ROOT,result['session'])
        head=S._record(root)
        need(head['history'][-1]['sha256']==result['revision'],"当前版本已更新，请重新读取。")
        _,base=S.source(root,head)
        directions=section_directions(base,model['segments'])
        result['model']=dict(model,section_up=directions)
    except (KeyError,TypeError,IndexError,ArithmeticError,OSError,ValueError,RuntimeError,L.LinkError):
        # A failed optional display enhancement must not hide an earlier commit
        # or make a successful fork appear to have failed.
        result['model']=dict(model,section_warning="未核对断面方向，已暂停移动。请刷新并核对来源。")


def _export_road_ends(work,args):
    """Rebuild a filtered CSV from a verified source. The UI supplies no coordinates or paths."""
    import csv, io, uuid
    from datetime import datetime
    from decimal import Decimal, ROUND_HALF_UP
    from desk_navigation import workspace_id
    need(set(args)=={'kind','workspace_id','name','sha256','side','sign','order','count'} and
         workspace_id(work)==args['workspace_id'] and type(args['count']) is int and args['count']>0 and
         args['side'] in ('all','left','right') and args['sign'] in ('all','high','low','unknown') and
         args['order'] in ('station','magnitude'),'请重新选择道路与待核范围。')
    name=args['name']
    need(type(name) is str and type(args['sha256']) is str and len(args['sha256'])==64,'请核对道路项目。')
    R.verify(work,name,args['sha256'])
    _,doc,pin=R.metadata(work,name)
    need(pin==args['sha256'] and doc.get('ground_checked') is True,'道路成果已变化或没有原地面。')
    need(type(doc.get('open_ends')) is list and len(doc['open_ends'])<=250000,'请核对待核端点表。')
    def label(x):
        mm=int((Decimal(str(abs(x)))*1000).to_integral_value(rounding=ROUND_HALF_UP))
        km,rest=divmod(mm,1000000)
        return ('−' if x<0 else '')+f'K{km}+{rest//1000:03d}.{rest%1000:03d}'
    rows=[]
    for i,item in enumerate(doc['open_ends']):
        need(type(item) is dict and {'station','side','offset','design_z','ground_z','gap_m'}<=item.keys(),'待核端点数据不完整。')
        chain,side,off,z,ground,gap=(item[k] for k in ('station','side','offset','design_z','ground_z','gap_m'))
        need(side in ('left','right') and all(M.finite(v) for v in (chain,off,z)) and
             (ground is None and gap is None or M.finite(ground) and M.finite(gap) and abs(ground-z-gap)<1e-5),
             '待核端点与原地面高差不一致。')
        if args['side'] not in ('all',side):continue
        sign='unknown' if gap is None else 'high' if gap>0 else 'low' if gap<0 else 'zero'
        if args['sign'] not in ('all',sign):continue
        rows.append((chain,i,side,off,z,ground,gap))
    need(len(rows)==args['count'],'道路待核数量已变化，请刷新项目。')
    rows.sort(key=lambda row:row[:2] if args['order']=='station' else
              (row[-1] is None,-abs(row[-1] or 0),*row[:2]))
    sheet=io.StringIO(newline='')
    writer=csv.writer(sheet)
    # Text cells are fixed labels or a validated hash, never user-supplied formulas.
    writer.writerow(['桩号','桩号值 (m)','侧别','横向偏距 (m)','设计端点高程 (m)','原地面高程 (m)','原地面减设计高程 (m)','来源 SHA-256'])
    for chain,_,side,off,z,ground,gap in rows:
        writer.writerow([label(chain),chain,'左' if side=='left' else '右',off,z,ground,gap,pin])
    buf=sheet.getvalue().encode('utf-8-sig')
    need(len(buf)<=64*1024**2,'待核端点过多，请缩小筛选范围。')
    folder=S.local(work/'工作台导出')
    folder.mkdir(exist_ok=True,parents=True)
    side_label={'left':'左侧','right':'右侧','all':'两侧'}[args['side']]
    gap_label={'high':'地面较高','low':'地面较低','unknown':'缺地面','all':'全部高差'}[args['sign']]
    path=S.local(folder/('道路待核端点-'+side_label+'-'+gap_label+'-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.csv'))
    with path.open('xb') as f:f.write(buf)
    result=hashlib.sha256(buf).hexdigest()
    need(L.sha(S.file(path,64*1024**2))==result,'待核端点清单写入后摘要不匹配。')
    return dict(ok=True,file=str(path),sha256=result,count=len(rows),source=pin)


_INSPECTOR_SHA = '58e12c6ad8686f159a605d00edc259f556b7baef2f100f6fc1a266a513b99324'


def _inspector():
    """The only allowed document is the reviewed, empty, offline reader."""
    reader=HERE/'cad_review.html'
    # A source checkout keeps one copy, while a deployed skill is self-contained.
    if not os.path.lexists(reader):
        reader=HERE.parents[2]/'inspector'/'mining-cad-inspector-zip.html'
    path=S.file(reader,256*1024)
    need(path==reader and L.sha(path)==_INSPECTOR_SHA,'离线复核工具不完整，请核对安装文件。')
    return path


def _review_link():
    try:
        path=_inspector()
    except (OSError,ValueError):
        return None
    return dict(path=str(path),sha256=_INSPECTOR_SHA)


class Desk:
    def __init__(self,work=DEFAULT,*,desktop=False,practice_root=None):
        self.practice_root=practice_root
        self.work=L.folder(work)
        self.desktop=desktop
        self.transfers={}
        self.style_parts={}
        self.studies=None
        self.live=LiveAPI.Hub(self.work,desktop)
        self.watch=S.Watcher(self.work,lease=None if desktop else 120)
        self.road=R.Road()

    def close(self):
        self.transfers.clear()
        self.style_parts.clear()
        self.live.close()
        self.watch.close()

    def home(self, *, report_preview=False):
        forks=set()
        data=dict(ok=True,version=VERSION,desktop=self.desktop,workspace=str(self.work),
                    sessions=S.catalog(self.work,forks=forks),roads=R.catalog(self.work),batches=[] if report_preview else R.entries(self.work),
                    monitored=self.watch.selected[0] if self.watch.selected else None)

        import project_shelf
        import desk_navigation
        data['workspace_id']=desk_navigation.workspace_id(self.work)
        data['projects']=project_shelf.catalog(self.work,data,forks=forks,report_preview=report_preview)
        if not report_preview:
            data['project_bar']=desk_navigation.project_bar(self.work,data['projects'])
            data['theme']=desk_navigation.desk_theme(self.work)
            data['positions']=True
            data['road_frame']=True
            data['road_outline']=True
            data['cad_sheets']=True
            data['cad_vectors']=True
            data['cad_profiles']=True
            data['cad_styles']=True
            data['cad_check']=True
            data['cad_trial']=True
            data['cad_vent']=True
            data['cad_zip']=True
            data['desk_patch']=VERSION+'-r13'
        return data

    def attach(self,result):
        session=result["session"]
        info=self.watch.info(session)
        info['elsewhere']=not info['enabled'] and S.watch_elsewhere(self.work,session)
        result['monitor']=info
        viewport_frames(self.work,result)
        return result

    def monitor(self,session,enabled):
        need(type(enabled) is bool,"请选择监听开关。")
        if enabled:
            self.watch.start(session)
        elif self.watch.selected:
            need(self.watch.selected[0]==session,"请在正在监听的会话内关闭监听。")
            self.watch.pause()
        return self.attach(dict(ok=True,session=session))

    def switch(self,selected):
        need(self.desktop,"只可在独立软件内切换项目根目录。")
        need(not self.live.active(),"请先在联动窗口断开原生连接。")
        need(not self.watch.selected,"请先暂停当前窗口的保存监听。")
        need(self.studies is None or not self.studies.active(),"报告建模正在进行，请完成后再切换工作区。")
        dest=L.folder(Path(selected))
        need(not any(k.casefold() in L.project_inputs.RESERVED for k in dest.parts),
             "请选包含联合建模、道路三维或实时联用的上一层工作区。")
        need(dest.is_dir() or dest==DEFAULT,"请选择已有工作区。")
        # Check the new root first. A rejected switch must not disturb the current view.
        S.catalog(dest);R.catalog(dest);R.entries(dest)
        self.watch.close()
        self.transfers.clear()
        self.style_parts.clear()
        self.work=dest
        self.cad_folder=None
        self.live=LiveAPI.Hub(dest,self.desktop)
        self.studies=None
        self.watch=S.Watcher(dest)
        self.road=R.Road()
        return self.home()

    def export(self,args):
        from datetime import datetime
        import uuid
        if args.get('kind')=='cad_preset_transfer':
            import cad_style_transfer
            return cad_style_transfer.transfer(self.work,{k:v for k,v in args.items() if k!='kind'},
                                                desktop=self.desktop)
        if args.get('kind')=='cad_style_library':
            import cad_appearance, cad_styles_store
            return cad_styles_store.service({k:v for k,v in args.items() if k!='kind'}, cad_appearance.validate,
                                                check_lettering=cad_appearance.check_lettering)
        if args.get('kind')=='cad_sheet':
            import cad_sheet
            answer=cad_sheet.request(self,args)
            if args['task']=='publish':
                if self.desktop:
                    self.cad_folder=(self.work,Path(answer['folder']),answer['manifest_sha256'])
                answer['inspector']=_review_link()
            return answer
        if args.get('kind')=='road_ends':return _export_road_ends(self.work,args)
        if args.get('kind')=="road":
            page=offline_road(self.work,args["name"],args["sha256"])
            label="道路"
        else:
            name=args["session"]
            data=S.status(self.work,name,verify=True)
            viewport_frames(self.work,data)
            need(data['state']=='clean' and args.get("revision")==data['revision'],
                 "当前副本有变化，请先核对后再导出。")
            page=html(snapshot=dict(name=name,model=data["model"],no=data["no"]))
            label="井巷-第"+str(data["no"])+"版"
        folder=S.local(self.work/"工作台导出")
        folder.mkdir(exist_ok=True,parents=True)
        stamp=datetime.now().strftime("%Y%m%d-%H%M%S")
        path=S.local(folder/(label+"-"+stamp+"-"+uuid.uuid4().hex[:6]+".html"))
        with path.open("xb") as out:out.write(page.encode("utf8"))
        digest=hashlib.sha256(page.encode("utf8")).hexdigest()
        need(L.sha(S.file(path,128*1024**2))==digest,"离线网页写入后摘要不匹配。")
        return dict(ok=True,file=str(path),sha256=digest)

    @staticmethod
    def _case_data(args):
        need(type(args) is dict and not args,"内置案例不接受路径或项目参数。")
        return decode(S.file(HERE/"yunxiu/scene.json",890000).read_bytes())

    def project_transfer(self, args):
        """Keep model data out of the MCP template and limit each UI reply."""
        import gzip
        size=128*1024
        if set(args)=={'action','body'}:
            action=args['action']
            body=args['body']
            need(action in ('project_model','project_scene','case_data') or
                 (action=='desk_nav' and type(body) is dict and set(body)=={'stage_preview'}) or
                 (action=='export' and type(body) is dict and body.get('kind')=='cad_sheet' and
                  body.get('task')=='preview' and body.get('vectors') is True),
                 '仅支持分片读取项目模型。')
            data=self._case_data(body) if action=='case_data' else self.request(action,body)
            raw=encode(data).encode('utf8')
            need(len(raw)<=128*1024**2, '模型过大，请拆分后再查看。')
            buf=gzip.compress(raw,compresslevel=2,mtime=0)
            key=hashlib.sha256(buf).hexdigest()
            # More than one app may share the same stdio server.
            cache=self.transfers
            cache.pop(key,None)
            cache[key]=buf
            while len(cache)>3:
                cache.pop(next(iter(cache)))
            offset=0
        else:
            need(set(args)=={'key','offset'}, '模型分段参数不完整。')
            key,offset=args['key'],args['offset']
            need(type(key) is str and key in self.transfers,'项目数据已更新，请重新打开模型。')
            buf=self.transfers[key]
            need(type(offset) is int and 0<=offset<len(buf) and offset%size==0,'模型分段位置无效。')
            # Keep the most recently read transfers when callers share the same sidebar service.
            self.transfers[key]=self.transfers.pop(key)
        return dict(key=key,offset=offset,bytes=len(buf),
                    base64=base64.b64encode(buf[offset:offset+size]).decode('ascii'))


    def _import_road(self,args,choose):
        import project_shelf as shelf
        work=self.work
        name=args.get('name')
        # "project" remains the relative HintCAD input path, not a shelf tab.
        scoped='workspace_id' in args or 'owner' in args
        owner=args.get('owner')
        token=args.get('workspace_id')
        changed='工作区已切换，请重新打开道路导入窗口。'
        def current():
            need(self.work==work,changed)
            catalog=self.home()
            need(self.work==work and catalog['workspace_id']==token,changed)
            return catalog
        def check():
            need(self.work==work,changed)
            if scoped:
                shelf.road_target(work,current(),name,owner,token)
            else:
                S.directory(work,R.ROOT,name)
        if choose:need(self.desktop,'请在桌面版选择纬地文件，或填入工作区内相对路径。')
        check()
        if choose:
            import tkinter as tk
            from tkinter import filedialog
            window=tk.Tk()
            try:
                window.withdraw()
                selected=filedialog.askopenfilename(parent=window,title="同目录读取配套文件，原项目不写入",
                    filetypes=[("纬地项目或路线","*.Prj *.PM *.3DR")])
            finally:window.destroy()
            if not selected:return dict(cancelled=True)
            check()
            result=R.build(work,name,Path(selected))
        else:
            result=R.from_work(work,name,args['project'])
        if not scoped:return result

        # Publication has succeeded. Never report a failed refresh or an
        # exclusive-link race as a failed build, and never roll back real data.
        result.update(workspace_id=token,owner=None,ownership_verified=False)
        try:
            pin=result['sha256']
            R.verify(work,name,pin)
            home=current()
            actual=shelf.road_owner(home,name,pin)
            if actual==name and (owner is None or owner==name):
                # Creating or losing a same-named project during the build
                # leaves the group name unchanged, but changes its meaning.
                need(shelf.independent_road(work,home,name)==(owner is None),
                     '同名项目在生成期间发生变化，请核对道路归属。')
            if owner is not None and actual!=owner:
                shelf.attach(work,home,dict(kind='road',name=name,pin=pin,project=owner))
                actual=shelf.road_owner(current(),name,pin)
            result.update(owner=actual,ownership_verified=actual==(owner or name))
            if not result['ownership_verified']:
                result['ownership_warning']='项目归属与导入目标不一致。'
        except shelf.ERR as exc:
            result['ownership_warning']=public_error(exc)
            # An exclusive link may have been won by a concurrent importer.
            # Report the catalog's owner if readable without clearing the warning.
            try:result['owner']=shelf.road_owner(current(),name,result['sha256'])
            except shelf.ERR:pass
        return result

    def request(self,action,args):
        need(type(args) is dict and type(action) is str,"工作台请求无效。")
        if action=="home":return self.home()
        if action=="desk_nav":
            import desk_navigation
            return desk_navigation.request(self,args)
        if action=="live_state" and args.get("since"):
            # A periodic read may span a competing publish. SessionBusy is raised
            # before the reader acquires the lock. One new bounded read is safe.
            try:
                return self.live.request(action,args)
            except S.SessionBusy:
                return self.live.request(action,args)
        if action.startswith("live_"):return self.live.request(action,args)
        if action=="study":
            import desk_studies
            if self.studies is None:self.studies=desk_studies.Studies(self.work,self.desktop)
            return self.studies.request(**args)
        if action=="project_transfer":return self.project_transfer(args)
        if action=='project_model':
            import project_shelf
            if 'layer_link' not in args:
                return project_shelf.model(self.work,self.home(),args)
            # Recheck on disk without sending the entire mine mesh through
            # the WebView / MCP channel a second time.
            body=dict(args)
            code=body.pop('layer_link')
            need(type(code) is str and 0<len(code)<=256 and body.get('session') is None and
                 set(body)=={'project','session'},'请从全矿总览选择井巷图层。')
            current=project_shelf.model(self.work,self.home(),body)
            hits=[r for r in current['layers'] if r['layer']==code]
            need(current.get('sessionName') and current.get('sessionRevision') and
                 len(hits)==1 and hits[0].get('airwayIds') and
                 hits[0].get('displayGroup') in ('巷道中心线','巷道断面','巷道实体'),
                 '报告阶段或巷道关联已变化，请刷新全矿总览。')
            return dict(sessionName=current['sessionName'],sessionRevision=current['sessionRevision'],
                        layer=code,displayGroup=hits[0]['displayGroup'],airwayIds=hits[0]['airwayIds'])
        if action in ("project_create","project_attach"):
            import project_shelf
            method=project_shelf.create if action=="project_create" else project_shelf.attach
            return method(self.work,self.home(),args)
        if action=="project_scene":
            import mine_scene
            return mine_scene.read_project(self.work,args)
        if action=="case_data":
            need(self.desktop,"侧栏请按分段方式读取内置案例。")
            return self._case_data(args)
        if action=="self_check":
            need(not args,"教学自检不需要指定项目。")
            import desk_check
            return desk_check.run()
        if action=="lesson":
            import desk_classroom
            return desk_classroom.request(self.practice_root,self.desktop,args)
        if action=="preview":return dict(model=M.preview())
        if action=="open_road":return self.road.open(self.work,args["name"],args["sha256"])
        if action=="road_chunk":return self.road.chunk(args["key"],args["offset"],args["size"])
        if action in ("build_road","choose_road"):
            return self._import_road(args,action=="choose_road")
        if action=="export":return self.export(args)
        if action=="workspace":
            need(self.desktop,"对话工作区由 MCP 登记决定。")
            need(not self.watch.selected,"请先暂停当前窗口的保存监听。")
            if args.get("default") is True:return self.switch(DEFAULT)
            import tkinter as tk
            from tkinter import filedialog
            window=tk.Tk()
            try:
                window.withdraw()
                selected=filedialog.askdirectory(parent=window,mustexist=True,title="选择包含各项目和「联合建模」的上级工作区")
            finally:window.destroy()
            return self.switch(selected) if selected else dict(cancelled=True)
        if action=="air_choose":
            need(self.desktop and not args,"请在桌面版选择通风表，或填写相对路径。")
            import desk_studies
            return desk_studies.choose(self.work,"air_word")
        if action=="air_folder":
            need(self.desktop and set(args)=={"file"},"仅支持在桌面版查看补充表所在文件夹。")
            import sync_air
            sync_air._file(self.work,args["file"])
            p=L.api().document(self.work,args["file"],(".docx",))
            need(p.parent.is_relative_to(self.work),"补充表须在工作区内。")
            os.startfile(p.parent,"explore")
            return dict(ok=True)
        if action=="open_h":
            need(self.desktop and set(args)=={"session","revision","open_in_3dmine"},"请在独立软件内确认打开当前 3DMine 副本。")
            return S.open_h(self.work,**args)
        if action=="reveal":
            need(self.desktop,"仅桌面窗口可打开目录。")
            target=args["target"]
            if target=="road":
                p=Path(R.verify(self.work,args['name'],args['sha256'])['folder'])
            elif target in ('working','folder'):
                p=Path(S.status(self.work,args["session"],verify=True,include=False)[target])
            elif target=="export":p=S.local(self.work/"工作台导出")
            elif target in ("cad_output","cad_inspector"):
                item=getattr(self,'cad_folder',None)
                need(item and set(args)=={'target','digest'} and args['digest']==item[2] and item[0]==self.work,
                     "请重新核对当前出图记录。")
                p=S.local(item[1])
                output=p.parent if p.name=='图纸' and p.parent.name.startswith('CAD-') else p
                need(output.parent==self.work/'工作台导出' and
                     L.sha(S.file(p/'图纸清单.json',64*1024**2))==item[2],"出图目录或清单有变化。")
                if target=="cad_inspector":
                    # Explicit native click. Never open a path or URL supplied by the caller.
                    os.startfile(_inspector(),"open")
                    return dict(ok=True)
                p=output
            elif target=="workspace":
                p=L.folder(self.work)
                p.mkdir(exist_ok=True,parents=True)
            else:raise L.LinkError("仅支持工作区、当前会话、当前版本和道路目录。")
            need(S.local(p).is_relative_to(self.work) and p.is_dir(),"该项目路径不可用。")
            os.startfile(p,"explore")
            return dict(ok=True)
        if action=="legacy":
            need(self.desktop and args.get("tool") in ("link","project","practice","suite"),"请使用桌面版中的本地工具。")
            code=args["tool"]
            if code=="suite":code="link"
            program=SCRIPTS/(code+"_ui.py")
            py=Path(sys.executable)
            subprocess.Popen([str(py),"-I","-B","-X","utf8",str(S.file(HERE/"desk_host.py")),"--launch",args['tool']],
                cwd=program.parent,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            return dict(ok=True)
        if action=="route_lesson":
            import sync_route_lesson
            need(args.keys()<={"code","session","revision","changes"},"不支持的改线练习参数。")
            return sync_route_lesson.request(self.work, **args)
        name=L.single(args["session"]).name
        if action=="route_open":
            import sync_alignment
            need(set(args)=={"session","alignment"},"请指定完整的改线定位参数。")
            return sync_alignment.for_editor(self.work, **args)
        if action=="route_step":
            import sync_alignment
            required={"session","revision","nodes","mode"}
            need(required<=args.keys()<=required|{"prior","delta_m","grade_pct","width_m","height_m"},
                 "请指定当前版本、连续节点和一组路线参数。")
            return sync_alignment.step(self.work, **args)
        if action in ("quantities","quantity_export"):
            import sync_quantities as Q
            required={"session","revision"}
            if action=="quantity_export":required.add("quantity_sha256")
            need(required<=args.keys()<=required|{"revision_no","solidcraft"},"请指定会话和当前摘要，导出时同时提供计量摘要。")
            request={k:v for k,v in args.items() if k!="quantity_sha256"}
            report=Q.review(self.work,**request)
            if action=="quantities":return report
            import desk_quantities
            return desk_quantities.export(self.work,report,args["quantity_sha256"])
        if action in ("f5_prepare","f5_check","f5_accept","f5_folder","f5_recent"):
            import sync_f5 as f5
            required={"session","revision"}
            extra=set()
            if action not in ("f5_prepare","f5_recent"):required.update(("run_id","task_sha256"))
            if action in ("f5_check","f5_accept"):extra.add("observation")
            if action=="f5_accept":
                required.add("review_sha256")
                extra.add("reason")
            need(required<=args.keys()<=required|extra,"请核对会话、复测编号及回执。")
            if action=="f5_prepare":return f5.prepare(self.work,**args)
            if action=="f5_recent":return f5.recent(self.work,**args)
            if action=="f5_check":return f5.check(self.work,**args)
            if action=="f5_folder":
                need(self.desktop,"仅桌面版可打开本轮目录。")
                data=f5.check(self.work,**args)
                p=S.local(Path(data["folder"]))
                need(p.is_dir() and p.is_relative_to(self.work),"复测目录不在当前项目内。")
                os.startfile(p,"explore")
                return dict(ok=True)
            return self.attach(f5.accept(self.work,**args))
        if action in ("air_template","air_preview","air_fork"):
            import sync_air
            required={"session","revision"}
            if action=="air_fork":required.update(("file","new_session","preview_sha256","variant"))
            optional={"air_template":{"example"},"air_preview":{"file"},"air_fork":set()}[action]
            need(required<=args.keys()<=required|optional,"请核对报告会话、版本及补充表参数。")
            if action=="air_template":return sync_air.template(self.work,**args)
            if action=="air_preview":return sync_air.preview(self.work,**args)
            return self.attach(sync_air.fork(self.work,**args))
        if action in ("share_preview","share_fork"):
            required={"session","revision","target_session","target_revision"}
            optional={"decisions"}
            if action=="share_fork":
                required.update(("preview_sha256","new_session"))
                optional.add("reason")
            need(required<=args.keys()<=required|optional,"请指定来源、目标及对应的版本摘要，写入时还需新会话名和预览摘要。")
            if action=="share_preview":return G.preview(self.work,**args)
            return self.attach(G.fork(self.work,**args))
        if action in ("plan","fork") and "layout" in args:
            import sync_layout
            result=sync_layout.layout_action(self.work,args,publish=action=="fork")
            return self.attach(result) if action=="fork" else result
        if action=="plan":return C.preview(self.work,name,args["revision"],args["changes"])
        if action in ("compare","comparison_export"):
            options={k:args[k] for k in ("from_no","to_no","other_session","other_revision") if k in args}
            result=C.compare(self.work,name,args["revision"],**options)
            if action=="compare":return result
            import desk_report
            return desk_report.export(self.work,result,args["comparison_sha256"])
        if action=="fork":
            options={k:args[k] for k in ("from_no","changes","reason","preview_sha256") if k in args}
            return self.attach(C.fork(self.work,name,args["revision"],args["new_session"],**options))
        if action=="state":
            if args.get('include') is False and args.get('inspect') is False and not args.get('verify'):
                return self.attach(self.watch.poll(name))
            data=S.status(self.work,name,include=args.get('include',True) is True,
                          inspect=args.get('inspect',True) is True,verify=args.get('verify',False) is True)
            return self.attach(data)
        if action=="audit":return S.audit(self.work,name)
        if action=="watch":return self.monitor(name,args['enabled'])
        if action=="new":
            data=S.create(self.work,name,demo=args.get("demo",False),batch=args.get("batch"),
                          expected_sha256=args.get("expected_sha256"),example=args.get("example"))
            return self.attach(data)
        if action=="apply":
            need("layout" not in args, "报告巷道移动只能预览后另建独立方案，不能直接更新原会话。")
            optional = {"ticket", "changes", "choice", "revision_no", "reason", "preview_sha256"}
            required = {"session", "revision", "mode"}
            need(required <= args.keys() <= required | optional, "版本操作参数不完整或含未知字段。")
            mode=args["mode"]
            need(mode in ("edit","sync","restore","resolve","reset","recover"),"请选择明确的版本操作。")
            data=S.apply(self.work,name,args['revision'],mode=mode,
                **{k:args[k] for k in ("ticket","changes","choice","revision_no","reason","preview_sha256") if k in args})
            return self.attach(data)
        raise L.LinkError("未知请求。请重新打开工作台。")
