"""Versioned, isolated working copies. Transactions never write a sealed project or user source."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from collections import defaultdict
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import json
import hashlib
import stat
import errno

import mine_link as L
from mine_link import need
import sync_model as M
import sync_returns as R

ROOT="实时联用"
WORK="工作副本"
VERSIONS="版本"
SEED="来源"
RECORD="会话.json"
MARK="写入中.json"
TX="交接记录"
LIMIT=64*1024**2
STAMP=r"v[0-9]{6}-[a-f0-9]{12}"
_MUTEX=threading.RLock()

def local(path):
    return L.api().local(Path(path))

def file(path,limit=LIMIT):
    return L.api().regular(path,limit)

def editable(path):
    # A failed save can leave a zero-byte return. Permit archiving and restoring that file only.
    path=local(path)
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not (getattr(info,"st_file_attributes",0)&0x406)
         and info.st_size<=LIMIT,"工作副本应是普通本地文件，最大 64 MiB，不能是链接。")
    return path

def directory(work,folder,name=None,ensure=False):
    parent=L.folder(Path(work))
    need(folder in (ROOT,"道路三维","联合建模"),"未知项目目录。")
    top=local(parent/folder)
    if ensure:top.mkdir(exist_ok=True,parents=True)
    if name is None:return top
    dest=local(top/L.single(name))
    need(dest.parent==top and not dest.name.startswith('.'),"会话路径无效。")
    return dest

def save(path,doc):
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(doc,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        f.flush();os.fsync(f.fileno())

def write(path,doc):
    local(path)
    if path.exists():file(path)
    temp=path.parent/("state-"+uuid.uuid4().hex+".tmp")
    save(temp,doc)
    os.replace(temp,path)

def _newmove(src,target,root):
    # Source and destination are always ordinary files directly inside an isolated session.
    need(src!=target and all(local(f).is_relative_to(root) for f in (src,target))
         and not os.path.lexists(target),"交接期间出现了同名新文件，已保留两份副本。")
    editable(src)
    if os.name=='nt':src.rename(target)
    else:
        os.link(src,target)
        src.unlink()

def tree(path):
    """Do not traverse symlinks, Windows junctions or other reparse points."""
    found={}
    def scan(current,depth):
        need(depth<=6 and local(current).is_dir(),"受控目录无效。")
        for f in current.iterdir():
            local(f)
            if f.is_dir():scan(f,depth+1)
            else:
                need(len(found)<1024,"版本文件异常。")
                found[f.relative_to(path).as_posix()]=L.sha(file(f,256*1024**2))
    scan(path,0)
    return found

class SessionBusy(L.LinkError):
    """Only a failed, non-mutating lock acquisition may be retried."""


@contextmanager
def locked(root, *, wait=0):
    # Never replay the transaction. Bound contention waits for live readers only.
    with _MUTEX:
        with file(root/"lock.dat").open("r+b") as fd:
            until = time.monotonic() + wait
            while True:
                try:
                    if os.name=='nt':
                        import msvcrt
                        msvcrt.locking(fd.fileno(),msvcrt.LK_NBLCK,1)
                    else:
                        import fcntl
                        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except OSError as e:
                    if e.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):
                        raise L.LinkError("会话锁不可用，请核对工作区。") from e
                    left = until - time.monotonic()
                    if left <= 0:
                        raise SessionBusy("其他窗口正在提交此会话，请稍后刷新。") from e
                    time.sleep(min(left,.018))
            yield

def location(root,key):
    need(isinstance(key,str) and re.fullmatch(STAMP,key),"版本号无效。")
    return local(root/VERSIONS/key)

def _record(root):
    h=L.data(root/RECORD,16*1024**2)
    need(h['schema']=='mine-sync/1' and h['session']==root.name and isinstance(h['history'],list)
         and h['history'] and h['history'][-1]['no']==len(h['history']),"会话记录或目录名不匹配。")
    if 'layout_origin' in h:
        import sync_layout
        sync_layout.verify_origin(h)
    return h

def receipt(root,head,index):
    need(type(index)==int and 1<=index<=len(head['history']),"版本超出本会话范围。")
    a=head['history'][index-1]
    path=location(root,a['key'])
    rec=L.data(path/'回执.json',16*1024**2)
    need(rec['entry']=={k:v for k,v in a.items() if k!='sha256'} and a['sha256']==M.digest(rec)
         and a['no']==index and rec['seed']==head['seed'] and
         rec['parent']==(head['history'][index-2]['sha256'] if index>1 else None),"版本回执和历史不匹配。")
    return path,rec


def version(root,head,index=None,verify=True):
    if index is None:index=len(head['history'])
    path,rec=receipt(root,head,index)
    a=head['history'][index-1]
    need(L.sha(file(path/'model.json'))==rec['files']['model.json'],"联用模型已被外部修改。")
    doc=L.data(path/'model.json',LIMIT)
    if 'layout_origin' in head or 'layout_origin' in doc or doc.get('source_kind')=='layout_study':
        import sync_layout
        sync_layout.verify_origin(head,doc,model=True)
    need(doc["schema"]=="mine-sync-model/1" and set(doc['files'])<=M.NAMES.keys()
         and all(k in M.EXPORT and (p==M.EXPORT[k] or k=='ventsim' and p=='ventsim/saved.vsm')
                 for k,p in doc['files'].items()),"导出文件目录异常。")
    if index==len(head['history']):
        need(head['copies']==a.get('working_hashes',head['copies']) and
             head['copies']=={k:rec['files'][p] for k,p in doc['files'].items()} and
             head['name']==doc['name'] and head['kind']==doc['kind'] and head['teaching']==doc['teaching'],
             "会话信息与工作副本基准不匹配。")
    if verify:
        expected=dict(rec['files'])
        expected['回执.json']=L.sha(file(path/'回执.json'))
        need(tree(path)==expected,"版本文件缺失或变动。请恢复封存版本。")
    return path,doc

def source(root,head):
    seed=local(root/SEED)
    need(M.digest(tree(seed))==head['seed'],"来源快照被改动。请从原始批次另建会话。")
    base=L.data(seed/'basis.json',192*1024**2)
    if 'layout_origin' in head or 'layout_origin' in base:
        import sync_layout
        sync_layout.verify_origin(head,base)
    example=M.training_id(head)
    if example:M.check_training(example,base)
    return seed,base

def _work(root,tag):
    need(tag in M.NAMES,"不支持此软件。")
    return local(root/WORK/M.NAMES[tag])

def scan(root,head):
    hashes={}
    for key in head["copies"]:
        path=_work(root,key)
        if not os.path.lexists(path):hashes[key]=None
        else:hashes[key]=L.sha(editable(path))
    return hashes

def open_h(work,session,revision,open_in_3dmine):
    """Launch only the current verified H-format working copy, never an incoming or sealed file."""
    need(open_in_3dmine is True,"请明确选择在 3DMine H 版打开工作副本。")
    import h_session
    import native_geometry
    root=directory(work,ROOT,session)
    with locked(root):
        head=_record(root)
        item=head["history"][-1]
        need(item["sha256"]==revision,"版本已变化，请重新核对后再打开。")
        source(root,head)
        folder,doc=version(root,head)
        need("3dmine" in doc["files"] and not os.path.lexists(root/MARK) and scan(root,head)==head["copies"],
             "副本有未交接的保存、文件缺失或中断，请先核对。")
        shared=folder/"shared"
        native_geometry.verify(shared/"source.dxf",shared/"mine")
        path=file(_work(root,"3dmine"))
        expected=head["copies"]["3dmine"]
        need(L.sha(file(shared/"mine"/M.NAMES["3dmine"]))==expected and L.sha(path)==expected,
             "工作副本与原生工程不匹配。")
        state=h_session.launch(path,expected)
        return dict(state,ok=state["app_started"] and not state["exited"],session=root.name,no=item["no"],
                    revision=revision,copy=str(path),project_sha256=expected,
                    verified_copy=True,active_view_verified=False,production_approval=False)


def _put_revision(root,head,base,spec,who,reason,changes,*,last=None,observation=None,air_receipt=None):
    tick=time.monotonic()
    number=len(head["history"])+1
    need(number<=999999,"请另建会话。")
    key=f"v{number:06d}-{uuid.uuid4().hex[:12]}"
    out=location(root,key)
    out.mkdir()
    try:
        doc=M.make(root/SEED,base,spec,out,last=last,observation=observation)
    except Exception:
        # Validation may reject an axis before any file was produced. Remove
        # only the empty directory we created; never discard incoming data.
        try:
            out.rmdir()
        except OSError:
            pass
        raise
    files=tree(out)
    entry=dict(no=number,key=key,at=datetime.now().astimezone().isoformat(timespec="seconds"),
               source=who,reason=reason,fields=changes,elapsed_s=round(time.monotonic()-tick,3),
               working_hashes={k:files[p] for k,p in doc['files'].items()},
               total_m=doc['metrics']['total_length_m'],geometry_sha256=doc['geometry_sha256'],flow_source=doc['flow_source'])
    if "report_air" in doc:
        entry.update(physical_m=doc["metrics"]["physical_length_m"],external_m=doc["metrics"]["external_length_m"])
    if "ventsim" in doc["files"]:
        info,_=L.mod("vent_bridge").read(out/doc["files"]["ventsim"],complete=True)
        need(info["sha256"]==entry["working_hashes"]["ventsim"],"封存 VSM 时文件已变化。")
        entry["vent_payload_sha256"]=info["payload_sha256"]
    if air_receipt is not None:
        need(observation is not None and air_receipt["return_sha256"]==entry["working_hashes"]["ventsim"],
             "通风复测记录与回件不符。")
        entry["air_receipt"]=air_receipt
    if number==1 and "forked_from" in base:entry["forked_from"]=base["forked_from"]
    rec=dict(entry=entry,files=files,seed=head['seed'],parent=head['history'][-1]['sha256'] if number>1 else None)
    save(out/'回执.json',rec)
    new=dict(head,history=head['history']+[dict(entry,sha256=M.digest(rec))],
             copies={k:files[p] for k,p in doc['files'].items()})
    version(root,new)
    return new,out,doc

def create(work,session,*,demo=False,batch=None,expected_sha256=None,example=None):
    if example is not None:
        need(demo is False and batch is None and expected_sha256 is None,
             "云岫练习、星岚教学和工程批次只能选择一种来源。")
        west=example=="yunxiu_west"
        base=M.training("yunxiu_air" if west else example)
        def start(seed):
            if west:
                # A reproducible edit of the pinned teaching network, never a solver result.
                edits={"node:T21":[-231,40,841.635],"node:J2":[-187,40,842.295],"edge:88:width":5.6}
                spec=M.patch(base,base["spec"],edits)
                need(M.digest(spec)=="730f7b22aaa1206b24b85b3c12a4d67172fefa1fe4c026a5bc4da6840883e25b",
                     "西翼教学参数与基准不符。")
                before=M.fields(base["spec"])
                delta={k:dict(label=M.describe(k),before=before[k],after=v) for k,v in edits.items()}
                return base,spec,"open","云岫西翼调坡加宽 · R20 → T21 → J2 纵坡 +1.50%，V088 宽 5.60 m",delta
            return base,base["spec"],"open","内置教学 · "+base["name"],{}
        return new_session(work,session,start)
    need(type(demo)==bool and ((demo and not batch and not expected_sha256) or
         (not demo and batch and expected_sha256)),"请选择内置教学或提供原联用批次及其独立摘要。")
    def prepare(seed):
        base=M.example() if demo else M.from_batch(L.folder(work),batch,expected_sha256,seed)
        return base,base["spec"],"open","内置教学" if demo else "从联用批次创建",{}
    return new_session(work,session,prepare)


def _publish_session(root, dest, head, doc, validate):
    # A Windows reader may briefly hold the new folder after we close its
    # files. Keep the staged model and identifiers, never redo preparation.
    delays = (0, .016, .032, .064, .128, .256)
    for attempt, delay in enumerate(delays):
        if delay:
            time.sleep(delay)
            need(not os.path.lexists(dest), "已存在同名会话。")
            need(local(root) == root and local(dest.parent) == root.parent.parent,
                 "会话暂存目录发生变化。")
            need(M.digest(L.data(root/RECORD, 16*1024**2)) == M.digest(head)
                 and M.digest(tree(root/SEED)) == head["seed"]
                 and scan(root, head) == head["copies"], "发布前会话或工作副本已被改动。")
            version(root, head)
        # Check both the pinned parent and the destination on every attempt.
        # A validation failure is not a rename error and must not be retried.
        if validate is not None:
            validate(doc)
        need(not os.path.lexists(dest), "已存在同名会话。")
        try:
            root.rename(dest)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == len(delays)-1:
                raise


def new_session(work,session,prepare,validate=None):
    """Stage and verify all files before publishing a new session. Never reuse a destination."""
    dest=directory(work,ROOT,session,ensure=True)
    need(not os.path.lexists(dest),"会话名已存在。请选择已有会话或另取名称。")
    with tempfile.TemporaryDirectory(prefix=".sync-",dir=dest.parent) as tmp:
        root=Path(tmp)/"new"
        root.mkdir()
        for d in (WORK,VERSIONS,SEED,TX):(root/d).mkdir()
        base,spec,origin,reason,edits=prepare(root/SEED)
        save(root/SEED/'basis.json',base)
        (root/'lock.dat').write_bytes(b'1')
        head=dict(schema="mine-sync/1",session=session,seed=M.digest(tree(root/SEED)),
                  name=base["name"],kind=base["kind"],teaching=base["teaching"],
                  source=base["source"],source_sha256=base["pin"],history=[])
        if "layout_origin" in base:
            import sync_layout
            head["layout_origin"]=sync_layout.check(base)
        if "report_air" in base:
            head["air_family"]=base["report_air"]["family_sha256"]
            head["air_variant"]=base["report_air"]["variant"]
        head,out,doc=_put_revision(root,head,base,spec,origin,reason,edits)
        for k,p in doc['files'].items():
            shutil.copyfile(out/p,_work(root,k))
        need(scan(root,head)==head['copies'] and root.resolve()==dest.parent/Path(tmp).name/'new'
             and local(dest.parent)==root.parent.parent and not os.path.lexists(dest),"工作副本校验失败或会话名已被使用。")
        save(root/RECORD,head)
        _publish_session(root, dest, head, doc, validate)
    return status(work,session,verify=True)


def _check(root):
    return root.is_dir() and (root/RECORD).is_file()

def catalog(work, *, forks=None):
    parent=directory(work,ROOT)
    result=[]
    if parent.is_dir():
        for root in parent.iterdir():
            if root.name.startswith('.'):continue
            try:
                root=directory(work,ROOT,root.name)
                if not _check(root):continue
                h=_record(root)
                a=h['history'][-1]
                # Keep one malformed index entry from breaking every project in the catalog.
                if (type(a['no']) is not int or type(a['at']) is not str or
                        not re.fullmatch(r'[0-9a-f]{64}',a['sha256'])):
                    continue
                datetime.fromisoformat(a['at'])
                result.append(dict(session=h['session'],name=h['name'],teaching=h['teaching'],kind=h['kind'],
                                   no=a['no'],at=a['at'],revision=a['sha256'],source_sha256=h['source_sha256']))
                if forks is not None and isinstance(h['history'][0],dict) and h['history'][0].get('source')=='fork':
                    forks.add(h['session'])
                if "layout_origin" in h:
                    result[-1]["layout_origin"]=h["layout_origin"]
                if (example:=M.training_id(h)):result[-1]['example']=example
                if "air_family" in h:result[-1].update(air_family=h["air_family"],air_variant=h["air_variant"])
            except (ValueError,OSError,KeyError,IndexError,TypeError,RuntimeError):continue
    return sorted(result,key=lambda x:x["at"],reverse=True)

def display_segments(rows):
    """Refresh derived captions without mutating a signed model or its controls."""
    caption=None
    visible=[]
    for row in rows:
        item=row.get("control")
        if item and item.get("kind")=="door":
            if caption is None:
                caption=L.mod("vent_bridge").VC.caption
            row=dict(row,control=dict(item,label=caption(item)))
        visible.append(row)
    return visible


def _display_model(doc):
    model={k:v for k,v in doc.items() if k!='spec'}
    model["segments"]=display_segments(doc["segments"])
    return model


def _describe(root,h,last,now,include=True):
    top=h['history'][-1];path,doc=last
    changed=[k for k,x in now.items() if x!=h['copies'][k]]
    ticket=M.digest([top['sha256'],now])
    result=dict(ok=True,session=root.name,revision=top['sha256'],no=top['no'],name=doc['name'],
        state="interrupted" if os.path.lexists(root/MARK) else ("pending" if changed else 'clean'),
        source=h['source'],source_sha256=h['source_sha256'],teaching=doc['teaching'],kind=doc['kind'],
        components=doc['components'],history=h['history'][-60:] if include else [top],
        working=str(root/WORK),folder=str(path),inputs={k:M.NAMES[k] for k in h['copies']},
        pending=changed,ticket=ticket,metrics=doc["metrics"],flow_source=doc["flow_source"],
        native_solver_verified=False,production_approval=False,warnings=doc['warnings'])
    if (example:=M.training_id(h)):result['example']=example
    if "report_air" in doc:
        report=doc["report_air"]
        result.update(air_family=report["family_sha256"],air_variant=report["variant"],
                      report_air=report if include else {k:v for k,v in report.items() if k not in ("original","fixed")})
    if include:result['model']=_display_model(doc)
    return result

def _finish(root,txn,label):
    marker=file(root/MARK)
    _newmove(marker,txn/(label+".json"),root)


def recover(root):
    """Complete a cut-over already recorded in HEAD, otherwise rewind only files we moved."""
    if not os.path.lexists(root/MARK):return
    plan=L.data(root/MARK)
    need(re.fullmatch(STAMP,plan["key"]),"交接记录的版本号无效。")
    txn=local(root/TX/plan["key"])
    h=_record(root)
    if h["history"][-1]["sha256"]==plan["new"]:
        need(h["history"][-1]["key"]==plan["key"],"中断目标与当前版本号不一致。")
        version(root,h)
        _finish(root,txn,'完成')
        return
    need(h["history"][-1]["sha256"]==plan["old"] and set(plan["before"])==set(h['copies'])
         and set(plan['after'])<=M.NAMES.keys(),"中断记录与当前版本不同，请保留交接目录人工复核。")
    old,doc=version(root,h)
    # Verify the identity of the interrupted publication before touching any working file.
    out=location(root,plan['key'])
    rec=L.data(out/"回执.json",16*1024**2)
    need(M.digest(rec)==plan['new'] and rec['parent']==plan['old'] and
         rec['entry']['key']==plan['key'] and rec['seed']==h['seed'] and
         L.sha(file(out/'model.json'))==rec['files']['model.json'],"中断目标与版本回执不匹配。")
    newer=L.data(out/'model.json',LIMIT)
    after={k:rec['files'][v] for k,v in newer['files'].items() if plan['before'].get(k)!=rec['files'][v]}
    need(plan['after']==after,"交接计划的目标摘要与版本不一致。")
    tasks=[]
    for tag,new_hash in reversed(list(after.items())):
        p=_work(root,tag)
        current=L.sha(editable(p)) if os.path.lexists(p) else None
        # Another save owns this location. Do not move it, even if the old version is recoverable.
        if current is not None and current!=new_hash:continue
        was=plan["before"].get(tag)
        copy=None
        if was:
            choices=[txn/"before"/M.NAMES[tag],txn/"changes"/M.NAMES[tag]]
            if h['copies'].get(tag)==was:choices.append(old/doc["files"][tag])
            for item in choices:
                if os.path.lexists(item) and L.sha(editable(item))==was:
                    copy=item
                    break
            need(copy is not None,"缺少摘要匹配的原件，已保留中断标志和现有文件。请核对交接记录。")
        tasks.append((p,tag,current,was,copy))
    for p,tag,current,was,copy in tasks:
        # Copy a verified original so that an interrupted recovery is itself restartable.
        if copy:
            temp=local(txn/("recover-"+uuid.uuid4().hex+".tmp"))
            shutil.copyfile(editable(copy),temp)
            need(L.sha(editable(temp))==was,"恢复时原件发生变化，已停止。")
        if current:
            if not os.path.lexists(p) or L.sha(editable(p))!=current:continue
            saved=txn/"cancelled"/(uuid.uuid4().hex+"-"+M.NAMES[tag])
            _newmove(p,saved,root)
            if L.sha(editable(saved))!=current:
                if not os.path.lexists(p):_newmove(saved,p,root)
                continue
        if copy and not os.path.lexists(p):_newmove(temp,p,root)
    _finish(root,txn,'已撤回')


def _commit(root,h,now,prepared):
    """Stage, compare, claim, publish, then advance the one atomic pointer."""
    new,out,doc=prepared
    entry=new["history"][-1]
    # A file-only ZIP can omit the empty journal of a first edition. Never
    # reconstruct a missing non-empty journal, or follow a link in its place.
    journal=local(root/TX)
    if len(h["history"])==1 and not os.path.lexists(journal):
        journal.mkdir()
    need(local(journal).is_dir(),"缺少交接记录目录，请先找回原目录。")
    txn=local(journal/entry['key'])
    txn.mkdir()
    for f in ("before","out","cancelled","changes"):(txn/f).mkdir()
    planned={k:v for k,v in new['copies'].items() if v!=now.get(k)}
    for tag,dig in planned.items():
        src=file(out/doc['files'][tag])
        copy=txn/"out"/M.NAMES[tag]
        shutil.copyfile(src,copy)
        need(L.sha(copy)==dig,"待同步副本与新版本不一致。")
    for tag,dig in now.items():
        if dig and dig!=h['copies'][tag]:
            snapshot=txn/'changes'/M.NAMES[tag]
            shutil.copyfile(editable(_work(root,tag)),snapshot)
            need(L.sha(snapshot)==dig,"建模期间回件已更新，保留新回件。")
    need(_record(root)==h and scan(root,h)==now and not os.path.lexists(root/MARK),
         "建模期间发生了新的保存操作，请重新核对。")
    version(root,h);version(root,new);source(root,h)
    for tag in new['copies'].keys()-h['copies'].keys():
        need(not os.path.lexists(_work(root,tag)),"新组件对应的文件已存在，不能覆盖。")
    plan=dict(key=entry['key'],old=h['history'][-1]['sha256'],new=entry['sha256'],before=now,after=planned)
    save(txn/"plan.json",plan)
    _newmove(txn/"plan.json",root/MARK,root)
    try:
        for tag,dig in planned.items():
            target=_work(root,tag)
            if now.get(tag):
                before=txn/"before"/M.NAMES[tag]
                _newmove(target,before,root)
                if L.sha(before)!=now[tag]:
                    if not os.path.lexists(target):_newmove(before,target,root)
                    raise L.LinkError("文件在交接时被再次保存，已终止本次发布。")
            _newmove(txn/"out"/M.NAMES[tag],target,root)
        need(scan(root,new)==new["copies"] and h==_record(root),"交接期间文件再次变化，取消写入。")
        write(root/RECORD,new)
        _finish(root,txn,"完成")
    except BaseException:
        recover(root)
        raise


def apply(work,session,expected_revision,*,mode="sync",ticket=None,changes=None,choice=None,revision_no=None,reason="",preview_sha256=None):
    """Called by the native application and stdio MCP. No implicit last-writer-wins."""
    root=directory(work,ROOT,session)
    need(mode in ("sync","edit","resolve","restore","reset","recover"),"未知同步操作。")
    need(isinstance(reason,str) and len(reason)<=256 and (not reason or reason.isprintable()),"请使用不超过 256 字的单行变更说明。")
    with locked(root):
        h=_record(root)
        need(expected_revision==h["history"][-1]["sha256"],"版本已更新，请先刷新。此次改动未写入。")
        if mode=="recover":
            recover(root)
            return status(work,session,verify=True)
        need(not os.path.lexists(root/MARK),"上次写入被中断，先执行恢复。")
        seed,base=source(root,h)
        last=version(root,h)
        _,doc=last
        now=scan(root,h)
        curr=doc['spec']; editing=now!=h["copies"]
        observed=None
        wanted={}
        who=mode
        if mode in ("restore","edit"):
            need(not editing,"软件副本有未处理的保存，请先核对此次变化。")
            if mode=="restore":
                need(revision_no is not None and revision_no!=len(h["history"]),"请指定不同的历史版本号。")
                _,old=version(root,h,revision_no)
                wanted=M.diff(curr,old["spec"])
                reason=reason or f"取回第 {revision_no} 版的几何和参数，保留全部历史"
            else:
                wanted=M.manual(doc,changes)
                who="desk"
                need(base['teaching'] or reason.strip(),"真实项目调整请填写依据。")
                reason=reason or "教学参数修改"
        else:
            need(ticket==M.digest([expected_revision,now]),"副本内容已变化，需重新查看差异。")
            if not editing:return _describe(root,h,last,now)
            if mode=="reset":
                reason=reason or "归档现有回件，恢复当前版本的工作副本"
            else:
                plan=_inspect(root,h,last,now,seed,base)
                need(not plan['errors'],"；".join(plan['errors'].values()) or "回件无效。")
                wanted=dict(plan['merged'])
                if plan["conflicts"]:
                    need(mode=="resolve" and choice in M.NAMES,"同一字段存在冲突，请选择来源后再提交。")
                    for k,a in plan['conflicts'].items():
                        need(choice in a['proposals'],"选定来源没有覆盖所有冲突，需单独核对。")
                        wanted[k]=a["proposals"][choice]
                    reason=reason or "冲突字段采用 "+M.LABEL[choice]+"，其余不冲突的修改合并"
                else:need(mode!="resolve","当前没有冲突。")
                if plan["observation"] and not wanted:
                    observed=file(_work(root,"ventsim")).read_bytes()
                    need(hashlib.sha256(observed).hexdigest()==now['ventsim'],"VSM 在核对后已变化。")
                if not wanted and observed is None:
                    return dict(_describe(root,h,last,now),state="no_change",**plan)
                sources=[k for k,d in plan["changes"].items() if d or k in plan["observation"]]
                who=sources[0] if len(sources)==1 else "merge"
                reason=reason or "接收 "+'、'.join(M.LABEL[s] for s in sources)
                if plan["marker_moves"] and "标记" not in reason:reason=reason[:238]+"（已核对节点标记）"
                if plan["observation"] and wanted:reason+="。几何或参数变化，旧风量已作废"
        spec=M.patch(base,curr,wanted)
        if preview_sha256 is not None:
            need(mode=="edit" and preview_sha256==M.draft_pin(session,expected_revision,spec),
                 "本次参数与预览不一致，请重新预览。")
        actual=M.diff(curr,spec)
        if mode=='edit':need(actual,"输入与当前版本相同。")
        before=M.fields(curr)
        summary={k:{"label":M.describe(k),"before":before[k],"after":v} for k,v in actual.items()}
        if mode=="reset" and (last[0]/"ventsim/saved.vsm").is_file():
            observed=file(last[0]/"ventsim/saved.vsm").read_bytes()
        prepared=_put_revision(root,h,base,spec,who,reason,summary,last=last,observation=observed)
        _commit(root,h,now,prepared)
        return status(work,session)


def _watch_lock(root):
    # Byte zero serializes writes. Byte one identifies a live watcher, across MCP and desktop processes.
    stream=file(root/"lock.dat").open("r+b")
    try:
        stream.seek(1)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.lockf(stream,fcntl.LOCK_EX|fcntl.LOCK_NB,1,1)
        return stream
    except OSError:
        stream.close()
        return None

def watch_elsewhere(work,name):
    stream=_watch_lock(directory(work,ROOT,name))
    if stream is None:return True
    stream.close()
    return False

def audit(work,name):
    root=directory(work,ROOT,name)
    with locked(root):
        head=_record(root)
        _,base=source(root,head)
        need(head['source_sha256']==base['pin'] and head['source']==base['source'],"来源摘要与会话不一致。")
        for i in range(len(head['history'])):version(root,head,index=i+1)
        return dict(ok=True,session=name,checked=len(head['history']),revision=head['history'][-1]['sha256'],
                    clean=scan(root,head)==head['copies'] and not os.path.lexists(root/MARK))

class Watcher:
    """One transient watcher per running workbench. User controls its lifetime."""
    def __init__(self,work,*,interval=.45,settle=.85,lease=None):
        self.work=Path(work)
        self.interval=interval;self.settle=settle
        self.gate=threading.RLock()
        self.stop_event=threading.Event()
        self.thread=None
        self.selected=None
        self.memo=None
        self.phase="paused";self.error=""
        self.handle=None
        self.lease=lease
        self.heartbeat=time.monotonic()
        self.poll_lock=threading.Lock()
        self.poll_cache={}

    @staticmethod
    def _stamps(root,h):
        # FindFirstFile provides these fields without opening individual destinations on Windows.
        names={M.NAMES[k].casefold():k for k in h['copies']}
        stamps=dict.fromkeys(h['copies'])
        with os.scandir(local(root/WORK)) as entries:
            for item in entries:
                tag=names.get(item.name.casefold())
                if tag is None:continue
                info=item.stat(follow_symlinks=False)
                stamps[tag]=(info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,
                             info.st_ctime_ns,getattr(info,'st_file_attributes',0))
        return stamps

    def poll(self,name):
        """Background hints only. Inspections, writes and audits always use a fresh full scan."""
        root=directory(self.work,ROOT,name)
        with self.poll_lock:
            h=_record(root)
            last=version(root,h,verify=False)
            key=(root,h['history'][-1]['sha256'])
            marks=self._stamps(root,h)
            at=time.monotonic()
            prev=self.poll_cache.get(key)
            if prev is not None:
                changed={tag for tag in marks if marks[tag]!=prev['marks'][tag]}
                if changed:
                    prev['marks']=marks
                    prev['dirty'].update(changed)
                    prev['changed_at']=at
                # A reader can block atomic replacement under Windows even with shared delete.
                # Debounce the entire burst before touching any sibling, including the 3DS.
                if prev['dirty'] and at-prev['changed_at']<min(.30,self.settle):
                    tentative=dict(prev['hashes'])
                    for tag in prev['dirty']:tentative[tag]='settling'
                    result=_describe(root,h,last,tentative,False)
                    result['settling']=True
                    return result
                if not prev['dirty'] and 0<=at-prev['checked_at']<5:
                    return _describe(root,h,last,prev['hashes'],False)
            # Expire hints even if an editor preserved the size and timestamps.
            hashes={}
            for tag,mark in marks.items():
                if mark is None:
                    hashes[tag]=None
                    continue
                path=editable(_work(root,tag))
                with path.open("rb") as f:
                    raw=f.read(min(mark[2],LIMIT)+1)
                need(len(raw)==mark[2],"文件仍在保存，请等待写入完成。")
                hashes[tag]=hashlib.sha256(raw).hexdigest()
                del raw
            need(marks==self._stamps(root,h),"工作副本在读取时变化，请等待保存完成。")
            self.poll_cache[key]=dict(marks=marks,hashes=hashes,checked_at=at,changed_at=at,dirty=set())
            if len(self.poll_cache)>4:del self.poll_cache[next(iter(self.poll_cache))]
            return _describe(root,h,last,hashes,False)

    def info(self,name):
        with self.gate:
            enabled=bool(self.selected and self.selected[0]==name)
            if enabled:self.heartbeat=time.monotonic()
            return dict(enabled=enabled,phase=self.phase if enabled else "paused",error=self.error if enabled else "")

    def start(self,name):
        h=status(self.work,name,verify=True,include=False)
        need(h['state']!="interrupted","上次写入被中断，请先恢复。")
        self.poll(name)
        with self.gate:
            if not self.selected or self.selected[0]!=name:
                stream=_watch_lock(directory(self.work,ROOT,name))
                need(stream is not None,"其他窗口正在监听此会话，请在原窗口暂停后重试。")
                if self.handle:self.handle.close()
                self.handle=stream
            self.selected=(name,uuid.uuid4().hex)
            self.heartbeat=time.monotonic()
            self.phase='watching';self.memo=None;self.error=''
            if not self.thread or not self.thread.is_alive():
                self.thread=threading.Thread(target=self._run,daemon=True,name="mine-save-watch")
                self.thread.start()
        return self.info(name)

    def pause(self):
        with self.gate:
            if self.handle:self.handle.close();self.handle=None
            self.selected=None;self.memo=None;self.phase='paused';self.error=''

    def close(self):
        self.pause()
        self.stop_event.set()
        if self.thread and self.thread is not threading.current_thread():self.thread.join()

    def _run(self):
        while not self.stop_event.wait(self.interval):
            with self.gate:
                active=self.selected
                if self.lease and (time.monotonic()-self.heartbeat)>self.lease:
                    self.pause();continue
            if not active:continue
            name=active[0]
            try:
                snapshot=self.poll(name)
                with self.gate:
                    if self.selected!=active:continue
                    if snapshot['state']=='interrupted':
                        self.phase='interrupted';continue
                    if snapshot.get('settling'):
                        self.phase='settling';self.memo=None;self.error='';continue
                    if not snapshot['pending']:
                        self.phase='watching';self.memo=None;self.error='';continue
                    ticket=snapshot['ticket']
                    if self.memo is None or self.memo[0]!=ticket:
                        self.memo=(ticket,time.monotonic());self.phase='settling';self.error='';continue
                    if self.phase in ('blocked','conflict','review','no_change','failed'):continue
                    if time.monotonic()-self.memo[1]<self.settle:continue
                plan=status(self.work,name,verify=True,inspect=True,include=False)
                with self.gate:
                    if self.selected!=active or plan['ticket']!=ticket:continue
                    self.phase=plan['state']
                    if self.phase!='ready':continue
                    self.phase='writing'
                # Already-started transfers always finish or roll back, even if the watcher is paused.
                apply(self.work,name,plan['revision'],ticket=ticket)
                with self.gate:
                    if self.selected==active:self.phase='watching';self.memo=None;self.error=''
            except Exception as exc:
                with self.gate:
                    if self.selected==active:
                        # A transient lock during a read must not strand a pending save.
                        if self.phase not in ('writing','failed'):self.memo=None
                        self.phase="failed";self.error=str(exc)[:280] or "读取或写入受阻。请核查文件后重试。"

def _vent_history(root,h,info):
    """Match old VSM records even when a save changes compression. Never migrate sealed v2.8 files."""
    checked=set()
    for index,entry in reversed(list(enumerate(h["history"],1))):
        # Start with the verified head and check each preceding receipt before using its payload.
        if index<len(h["history"]):receipt(root,h,index)
        raw=entry.get("working_hashes",{}).get("ventsim")
        if raw and raw in checked:continue
        pin=entry.get("vent_payload_sha256")
        if pin is None:
            if "working_hashes" in entry and raw is None:continue
            # Pre-2.9 receipts don't have a decoded digest. Validate the receipt and actual file first.
            folder,doc=version(root,h,index,verify=False)
            key=doc["files"].get("ventsim")
            if not key:continue
            _,sealed=receipt(root,h,index)
            old,_=L.mod("vent_bridge").read(file(folder/key),complete=True)
            need(old["sha256"]==sealed["files"][key] and raw in (None,old["sha256"]),
                 "历史 VSM 已变化，需先恢复封存文件。")
            raw=old["sha256"]
            pin=old["payload_sha256"]
        need(isinstance(pin,str) and re.fullmatch(L.HASH,pin),"历史 VSM 内容摘要无效。")
        checked.add(raw)
        if pin==info["payload_sha256"]:
            need(index==len(h["history"]),
                 f"这是第 {index} 版的 VSM 内容。即使重新压缩也不能覆盖新读数，请使用当前副本。")
            return


def _inspect(root,h,last,now,seed,base):
    path,doc=last
    before=M.fields(doc['spec'])
    changes={};errors={};seen={};observation=[];conflicts={};markers={}
    for key,pin in now.items():
        if pin==h["copies"][key]:continue
        if not pin:
            errors[key]="工作副本缺失。找回文件，或确认恢复本版副本。"
            continue
        try:
            def check_vent(info):
                need(info["sha256"]==pin,"工作副本在读取时变化。")
                _vent_history(root,h,info)
            moves={}
            values,saved=R.inspect(seed,base,path,doc,key,_work(root,key),vent_guard=check_vent,marker_moves=moves)
            if moves:markers[key]=moves
            if saved:observation.append(key)
            changes[key]=values
            for field,value in values.items():
                seen.setdefault(field,{})[key]=value
        except (ValueError,OSError,RuntimeError,ArithmeticError) as exc:errors[key]=str(exc)[:320]
    need(now==scan(root,h),"读取期间文件有新改动，请等待写入完成。")
    merged={}
    for key,proposals in seen.items():
        values=list(proposals.values())
        if all(M.same(x,values[0]) for x in values):merged[key]=values[0]
        else:conflicts[key]=dict(label=M.describe(key),before=before[key],proposals=proposals)
    sc=changes.get("solidcraft",{})
    for row in doc['segments']:
        start="node:"+row['start_node']
        if "node:"+row["end_node"] in sc and start in seen:
            errors["merge"]="SolidCraft 改长时其他来源移动了同段起点。请分两次保存并重新载入，以免轴长失真。"
    if merged and not errors and not conflicts:
        try:M.patch(base,doc["spec"],merged)
        except (ValueError,ArithmeticError) as exc:errors["merge"]=str(exc)[:300]
    other=[k for k,fields in changes.items() if not fields and k not in observation]
    return dict(changes=changes,observation=observation,conflicts=conflicts,errors=errors,merged=merged,unmapped=other,marker_moves=markers)

def status(work,session,*,verify=False,inspect=False,include=True,revision_no=None):
    root=directory(work,ROOT,session)
    h=_record(root)
    last=version(root,h,revision_no,verify=verify)
    if revision_no is not None:
        path,doc=last
        return dict(ok=True,session=session,no=revision_no,revision=h["history"][revision_no-1]["sha256"],
                    folder=str(path),historical=True,model=_display_model(doc))
    result=_describe(root,h,last,scan(root,h),include)
    if verify or inspect and result["pending"]:
        seed,base=source(root,h)
        if inspect and result['pending'] and result['state']!='interrupted':
            now=scan(root,h)
            need(result['ticket']==M.digest([result['revision'],now]),"文件持续变化。")
            plan=_inspect(root,h,last,now,seed,base)
            result.update(plan)
            if plan['errors']:result["state"]="blocked"
            elif plan['conflicts']:result["state"]="conflict"
            elif plan['merged'] or plan['observation']:result["state"]="review" if plan["unmapped"] or plan["marker_moves"] else "ready"
            else:result["state"]="no_change"
    return result
