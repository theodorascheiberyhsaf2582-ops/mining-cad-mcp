"""Model Desk library of sealed road surfaces, independent of a live HintCAD host."""
from __future__ import annotations
from pathlib import Path
import math,json,os,base64,gzip,hashlib
import mine_link as L
from mine_link import need
import sync_store as S
ROOT="道路三维"

def build(work,name,source):
    L.mod("hint_road")
    import hint_mesh
    need(Path(hint_mesh.__file__).resolve().parent==L.BASE/"hintcad-control/scripts","缺少同版道路适配器。")
    dest=S.directory(work,ROOT,name,ensure=True)
    source=S.file(source,64*1024**2)
    need(not source.is_relative_to(dest.parent),"不可使用道路交付目录作为输入。")
    return hint_mesh.build(source,dest)

def from_work(work,name,project):
    source=L.api().document(L.folder(work),project,(".prj",".pm",".3dr"))
    return build(work,name,source)

def metadata(work,name):
    p=S.directory(work,ROOT,name)
    f=p/'road.json'
    doc=L.data(f)
    need(doc["schema"]=="hint-surface/1" and doc['axes']=='ENZ' and doc['units']=='m'
         and doc['closed_solid'] is False and isinstance(doc['files'],dict),"需要本版道路三维成果。")
    return p,doc,L.sha(f)

def verify(work,name,expected_sha256=None):
    p,doc,h=metadata(work,name)
    need(L.match(h,expected_sha256),"道路成果摘要不一致。")
    actual=S.tree(p)
    need(actual.pop("road.json")==h and actual==doc["files"],"道路三维成果有缺失、额外文件或内容被修改。")
    return dict(ok=True,name=name,sha256=h,pinned=expected_sha256 is not None,folder=str(p),
                **{k:doc[k] for k in ('plan_m','triangles','station_count','width_m','closed_solid','ground_checked','native')},
                open_ends=len(doc['open_ends']) if doc["ground_checked"] else None,verified_files=len(actual))

def catalog(work):
    parent=S.directory(work,ROOT)
    result=[]
    if parent.is_dir():
        for child in parent.iterdir():
            if child.name.startswith('.'):continue
            try:
                _,d,pin=metadata(work,child.name)
                result.append(dict(name=child.name,sha256=pin,stations=d['station_count'],length=d['plan_m'],
                                   gaps=len(d['open_ends']) if d["ground_checked"] else None))
            except (ValueError,KeyError,OSError,TypeError,RuntimeError):continue
    return sorted(result,key=lambda a:a['name'])

def entries(work):
    top=S.directory(work,L.FOLDER)
    result=[]
    if top.is_dir():
        for root in top.iterdir():
            try:
                p=S.directory(work,L.FOLDER,root.name)/L.MANIFEST
                d=L.data(p,16*1024**2)
                if 'shared' in d["results"] and d["batch"]==root.name:
                    result.append(dict(name=root.name,sha256=L.sha(p),teaching=bool(d.get('teaching')),
                                       count=d['results']['shared']['requested']))
            except (ValueError,KeyError,OSError,TypeError,RuntimeError):continue
    return sorted(result,key=lambda a:a["name"])

class Road:
    def __init__(self):
        self.key=None
        self.data=None
    def open(self,work,name,sha):
        need(sha and isinstance(sha,str),"需要道路模型摘要。")
        card=verify(work,name,sha)
        folder,manifest,pin=metadata(work,name)
        need(pin==sha,"读取期间项目已改变。")
        blob=S.file(folder/"road.json.gz",64*1024**2).read_bytes()
        key=hashlib.sha256(blob).hexdigest()
        need(key==manifest["files"]["road.json.gz"],"道路视图与成果不符。")
        self.data,self.key=blob,key
        return dict(info=card,bytes=len(blob),key=key)
    def chunk(self,key,offset,size):
        need(self.key and key==self.key and type(offset)==type(size)==int and 0<=offset<len(self.data)
             and 1<=size<=768*1024,"分片请求已过期或范围无效。")
        return dict(offset=offset,base64=base64.b64encode(self.data[offset:offset+size]).decode("ascii"))
