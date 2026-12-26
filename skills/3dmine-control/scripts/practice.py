"""3DMine 编号练习。出题、材料副本、作答和 H 版回导检查共用一个本地进度目录。"""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, json, os, re, sys, tempfile, zipfile, uuid
from decimal import Decimal,InvalidOperation
from pathlib import Path, PurePosixPath
from functools import lru_cache

SCRIPT = Path(__file__).resolve().parent
BASE = SCRIPT.parent
ASSETS = BASE/'assets'
if not sys.path or sys.path[0]!=str(SCRIPT):
    sys.path.insert(0,str(SCRIPT))
import practice_returns as native
import practice_tables as tables
import practice_geometry as geometry
import practice_design as design
CHECKERS=[native,geometry,tables,design]
EXTRA_CODES=set()
if (SCRIPT/'practice_extra.py').is_file():
    import practice_extra
    if Path(practice_extra.__file__).resolve().parent!=SCRIPT:
        raise ImportError('文件核对扩展应与 practice.py 位于同一目录。')
    CHECKERS.append(practice_extra)
    EXTRA_CODES.update(practice_extra.RULES)
RULES={k:v for m in CHECKERS for k,v in m.RULES.items()}
if len(RULES)!=sum(len(m.RULES) for m in CHECKERS):
    raise ValueError('文件核对规则的题号重复。')
NEEDS_REVIEW=('待订正','待复核','记录待核')
REV='3dmine-practice/1'
DEF_HOME=Path.home()/'Documents'/'3DMine练习'
BOOK='3DMine 矿山建模与设计教程（合订本）.pdf'
def tutorial_folder():
    override=os.environ.get('THREEDMINE_TUTORIAL','').strip()
    if override and Path(override).is_absolute() and not override.startswith(('\\\\','//')):
        return Path(override)
    top=BASE.parent.parent
    for location in (top,top.parent):
        for name in ['3DMine 合订教程与插件练习','交付','教程']:
            if (location/name/BOOK).is_file():return location/name
    return top/'教程'
LOCAL=tutorial_folder()
MAX=24*1024*1024
def require(ok,why):
    if not ok:raise ValueError(why)
def stamp():
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')
def sha(b):return hashlib.sha256(b).hexdigest()
def jsonbytes(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,indent=2).encode()
def load(p,limit=2_000_000):
    if p.is_symlink() or not p.is_file() or p.stat().st_size>limit:raise ValueError('无效或超大的文件 '+p.name)
    return json.loads(p.read_text(encoding='utf-8-sig'))
def safe_dir(p):
    p=Path(os.path.abspath(Path(p).expanduser()))
    require(not str(p).startswith(('\\\\','//')),'练习目录须在本机')
    for a in (p,*p.parents):
        require(not a.is_symlink() and not getattr(a,'is_junction',lambda:False)(),'不能通过目录链接写入 '+str(a))
    return p
def rootpath(p=None):
    r=safe_dir(p or DEF_HOME)
    protected=[BASE,LOCAL]
    if BASE.name=='练习组件':protected.append(BASE.parent/'127讲跟做')
    for q in protected:
        require(not r.is_relative_to(q.resolve()),'请把练习进度放在技能和原始资料目录以外')
    return r
def relative(s):
    f=PurePosixPath(s)
    require(bool(s) and not f.is_absolute() and '..' not in f.parts and ':' not in s and '\\' not in s and f.as_posix()==s,'非法材料名')
    return f
def course_id(raw):
    s=re.sub(r'\s+','',str(raw)).upper()
    if re.fullmatch('[VPD][1-9]',s):s=s[0]+'0'+s[1]
    require(s in index()['cards'],'请注明 V01–V80、P01–P47 或综合题 D01。不同系列的同号题目不同。')
    return s
@lru_cache(maxsize=1)
def curriculum():
    obj=load(ASSETS/'curriculum.json')
    require(len(obj['items'])==127,'视频课程需要 127 条。')
    obj['items']['D01']=dict(title='青岚铜矿 · 从报告到方案',group='综合设计',lessons=[],url='',menus=['块体/文件/导入质心点文件'],goal='地质报告 钻孔 四表 矿山设计 地下 生产计划')
    return obj
@lru_cache(maxsize=1)
def index():
    x=load(ASSETS/'practice-cards.json')
    require(x['schema']==REV and set(x['cards'])==set(curriculum()['items']) and len(x['cards'])==128,'题库与课程不一致')
    return x
def file_rule(code):
    # RULES is also part of the saved exercise fingerprint. Keep existing rounds readable.
    return native.V06_HINT if code=='V06' else RULES.get(code,'')
def card(code):
    r=curriculum()['items'][code];c=index()['cards'][code]
    return dict(code=code,title=r['title'],group=r['group'],task=c['task'],files=c['files'],questions=[list(v[:2]) for v in c['questions']],pages=[91,85,108] if code=='D01' else [int(code[1:])+36] if code.startswith('P') else [v+6 for v in r['lessons']],menus=r['menus'],url=r['url'],file_rule=file_rule(code),scope=c.get('scope',''))
def search(query='',series='',file_only=False):
    terms=query.lower().split()
    terms=[t[0]+'0'+t[1] if re.fullmatch('[vpd][1-9]',t) else t for t in terms]
    for code in index()['cards']:
        c=card(code);r=curriculum()['items'][code]
        if len(terms)==1 and re.fullmatch('[vpd][0-9]{2}',terms[0]) and terms[0]!=code.lower():continue
        if series and not code.startswith(series):continue
        if file_only and code not in RULES:continue
        keywords=' '.join((code,c['title'],c['group'],c['task'],c['file_rule'],c['scope'],r.get('goal',''),*(x[0] for x in c['questions']),*c['menus'],*c['files'],*['第%d课'%k for k in r['lessons']])).lower()
        if all(t in keywords for t in terms):yield c
def plain(c,folder=None):
    out=[c['code']+'　'+c['title']+'　｜　合订本第 '+'、'.join(map(str,c['pages']))+' 页',c['task']]
    if folder:out+=['本轮工作目录　'+str(folder),'另存成果到　'+str(folder/'提交')]
    out+=['','开始材料']
    out.extend(str(folder/'材料'/s) if folder else s for s in c['files'])
    if c['code']=='D01':out+=['从练习窗口点「生成方案」，或运行 practice.py model D01。']
    if c['menus']:out+=['','相关菜单（按本题步骤选用）']+[' › '.join(z.split('/')) for z in c['menus']]
    out+=['','按顺序提交读数，单位已给出']
    out+=[f'{j}. {k}'+(f'（{u}）' if u else '') for j,(k,u) in enumerate(c['questions'],1)]
    if c['file_rule']:out+=['','可另交文件核对',c['file_rule'],'请在新目录中另存操作结果。核对只说明数据相符，不能证明实际执行过哪条命令。']
    else:out+=['本题以填入的读数计分。原生操作需结合图件核对。']
    if c['code'] in tables.MAP:out.append('扩展作业可用本轮目录的「成果模板.csv」。保留表头，另存至「提交」。交过读数后可用带标识列的「复核底表.csv」。')
    if c['scope']:out.append(c['scope'])
    out.extend(['','可对 Codex 说“用 $3dmine-control 核对 '+c['code']+'，我的结果是……”',c['url']])
    return '\n'.join(out)
def schema_id(code,*,legacy=False):
    c=index()['cards'][code]
    rule=None if legacy and code in EXTRA_CODES else RULES.get(code)
    prior=index().get('prior_material_hashes',{}) if legacy else {}
    return sha(jsonbytes([REV,code,c,[prior.get(v,index()['files'][v]) for v in c['files']],rule]))
def materials(name):
    expected=index()['files'][name];relative(name)
    with zipfile.ZipFile(ASSETS/'practice-files.zip') as z:
        require(z.getinfo(name).file_size<=MAX,'材料超过单件上限')
        data=z.read(name)
    require(sha(data)==expected,'内置材料与版本不符 '+name)
    return data
def ready_home(code,home):
    return safe_dir(rootpath(home)/course_id(code))
def attempts(code,home):
    p=ready_home(code,home)
    if not p.exists():return []
    return sorted([f for f in p.iterdir() if re.fullmatch(r'\d{8}-\d{6}-\d{6}-[0-9a-f]{6}',f.name) and not f.is_symlink() and not getattr(f,'is_junction',lambda:False)() and (f/'题目.json').is_file()],reverse=True)
def validate_round(code,folder):
    m=load(folder/'题目.json')
    tags={schema_id(code),schema_id(code,legacy=True)}
    require(m['schema']==REV and m['code']==code and m['tag'] in tags and m['id']==folder.name,'练习题目或版本不匹配，请新开一轮，原作业可保留。')
def session(code,home,aid=None):
    folders=attempts(code,home)
    if aid:folders=[f for f in folders if f.name==aid]
    require(bool(folders),'先开始本题，或指定已经存在的作答轮次。')
    folder=folders[0];validate_round(code,folder)
    return folder
def begin(code,home,*,redo=False):
    code=course_id(code);path=ready_home(code,home)
    if not redo and path.is_dir() and attempts(code,home):return session(code,home)
    c=card(code);path.mkdir(parents=True,exist_ok=True)
    key=dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f-')+uuid.uuid4().hex[:6]
    final=path/key
    with tempfile.TemporaryDirectory(dir=path,prefix='.preparing-') as tmp:
        work=Path(tmp)/key;dst=work/'材料';dst.mkdir(parents=True)
        (work/'提交').mkdir();(work/'记录').mkdir()
        for rel in c['files']:
            b=materials(rel);f=dst/relative(rel)
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('xb') as stream:stream.write(b)
        tables.write_template(code,work)
        (work/'任务.txt').write_text(plain(c,final),encoding='utf-8-sig')
        (work/'题目.json').write_bytes(jsonbytes(dict(schema=REV,id=key,created=stamp(),tag=schema_id(code),**c)))
        require(not final.exists(),'练习目录已存在')
        work.rename(final)
    return final
def number(text,unit):
    raw=str(text).strip().replace('−','-').replace('，',',').replace('％','%')
    require(0<len(raw)<=48,'请填入一个有限数值')
    if unit.strip() in ('%','％') and raw.endswith('%'):raw=raw[:-1].strip()
    if ',' in raw:
        require(re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?',raw),'千位逗号位置有误，逐项提交时请用空格分隔')
        raw=raw.replace(',','')
    require(re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d{1,3})?',raw),'请输入数值，单位已标在题目旁')
    result=Decimal(raw)
    require(result.is_finite() and (result.is_zero() or -60<=result.adjusted()<=60),'数值超出练习范围')
    return result
def grade(code,values):
    q=index()['cards'][code]['questions']
    require(len(values)==len(q),f'{code} 需要 {len(q)} 项读数，已收到 {len(values)} 项。')
    rows=[]
    for n,((name,unit,val,eps,helptext),given) in enumerate(zip(q,values),1):
        try:v=number(given,unit)
        except (ValueError,InvalidOperation) as exc:raise ValueError(f'第 {n} 项输入有误。{exc}') from exc
        with __import__('decimal').localcontext() as ctx:
            ctx.prec=155
            offset=v-Decimal(str(val));ok=abs(offset)<=Decimal(str(eps))
        side='偏高' if offset>0 else '偏低'
        rows.append({'n':n,'label':name,'unit':unit,'answer':str(given).strip(),'ok':ok,'tolerance':eps,'tip':('相符' if not offset else '在允许误差内') if ok else side+'。'+helptext})
    return {'ok':all(x['ok'] for x in rows),'correct':sum(x['ok'] for x in rows),'total':len(q),'items':rows}

def check_file(code,p,attempt,*,expected=None):
    rule=RULES.get(code)
    require(rule,'本题只核对读数。所选文件没有评分规则。')
    p=safe_dir(p)
    require(p.exists(),'没有找到提交的文件或文件夹。')
    require(p.is_dir() or (p.is_file() and 0<p.stat().st_size<=MAX),'请选择不超过 24 MiB 的非空文件。')
    def fingerprints():
        def one(f):
            require(not f.is_symlink() and f.is_file(),'缺少有效的提交文件 '+f.name)
            require(0<f.stat().st_size<=MAX,'文件为空或超过大小限制 '+f.name)
            return sha(f.read_bytes())
        if p.is_dir():
            require(code in tables.DRILL,'本题应选择单个文件。')
            return {n:one(p/n) for n in tables.DRILL_NAMES}
        return {p.name:one(p)}
    hashes=fingerprints()
    if expected is not None:
        require(hashes==expected,'提交文件的名称或内容已变化，指纹与原记录不符。')
    assessment=next(m for m in CHECKERS if code in m.RULES).check(code,p)
    require(hashes==fingerprints(),'文件在检查时变化，请保存后再交。')
    require(type(assessment['ok']) is bool,'核对程序返回异常')
    srcs=[index()['files'][f] for f in card(code)['files']]
    srcs.extend(index().get('prior_material_hashes',{}).get(f) for f in card(code)['files'])
    duplicate=all(t in srcs for t in hashes.values())
    if code=='D01' and p.is_file():
        duplicate=duplicate or next(iter(hashes.values()))==tables.gold().get('D01_input','')
    return dict(**assessment,checked_at=stamp(),source=str(p),hashes=hashes,
                round_at_check=str(attempt),rule_tag=schema_id(code),same_as_input=duplicate,
                scope='只比对提交时的数据。'+('内容与起步材料一致，未证明自行操作。' if duplicate else '无法据此判定实际操作过程。'))
def records(folder):
    dr=safe_dir(folder/'记录')
    return sorted((p for p in dr.glob('*.json') if re.fullmatch(r'\d{8}-\d{6}-\d{6}-[a-f0-9]{8}\.json',p.name)),reverse=True)
def evidence_path(folder,proof):
    """以本轮为锚点。复制练习树后，即使旧位置仍在，也不能替代当前轮次的文件。"""
    src=Path(proof['source'])
    require(src.is_absolute() and '..' not in src.parts and not str(src).startswith(('\\\\','//')),
            '提交文件路径无效，需重新选择本机成果。')
    old=proof.get('round_at_check')
    if old:
        anchor=Path(old)
        require(anchor.is_absolute() and anchor.name==folder.name and anchor.parent.name==folder.parent.name,
                '文件记录与本轮目录不匹配。')
    else:
        # 2.2 的记录仅含绝对路径。只按完整题号与轮次号匹配，不按文件名猜测。
        anchor=next((x for x in (src,*src.parents)
                     if x.name==folder.name and x.parent.name==folder.parent.name),None)
    if anchor and src.is_relative_to(anchor):
        return safe_dir(folder/src.relative_to(anchor))
    require(not anchor or anchor==folder,'练习目录已迁移，原文件在本轮目录外，需重新选择。')
    return safe_dir(src)

def recheck_proof(code,folder,proof):
    proof=dict(proof)
    original=proof.pop('submitted_ok',proof.get('ok'))
    for key in ('current_source','review_reason','relocated'):
        proof.pop(key,None)
    proof['ok']=original
    hashes=proof.get('hashes')
    if original is False and not hashes:
        require(isinstance(proof.get('summary'),str) and isinstance(proof.get('scope'),str),'文件核对记录不完整。')
        return proof
    try:
        require(type(original) is bool and isinstance(hashes,dict) and bool(hashes),'旧记录缺少有效的提交指纹。')
        require(code not in EXTRA_CODES or proof.get('rule_tag')==schema_id(code),'旧版只记录读数，尚未按本题新增规则核对文件。')
        current=evidence_path(folder,proof)
        proof['current_source']=str(current)
        proof['relocated']=current!=Path(proof['source'])
        if proof['relocated']:
            require(current.exists(),'练习目录已迁移，本轮缺少原提交文件或文件夹。')
        fresh=check_file(code,current,folder,expected=hashes)
        require(fresh['ok']==original,'现行核对结果与原记录不同。')
        for key in ('summary','details','same_as_input','scope'):
            proof[key]=fresh.get(key,[] if key=='details' else '')
    except (ValueError,TypeError,IndexError,KeyError,OSError,RuntimeError,ArithmeticError,UnicodeError,csv.Error) as exc:
        proof.update(ok=None,submitted_ok=original,review_reason=str(exc) or '无法复核原提交文件。',
                     summary='待复核',details=[],scope='原提交结论仅供查阅，当前文件未确认。')
    return proof

def read_record(folder,path):
    m=load(path)
    code=folder.parent.name
    require(m['id']==folder.name and m['code']==code and m['schema']==REV and isinstance(m['time'],str),'练习记录不匹配')
    a=m.get('numbers');b=m.get('evidence')
    require(a is not None or b is not None,'提交记录无读数或文件。')
    if a is not None:
        m['numbers']=grade(code,[r['answer'] for r in a['items']])
    if b is not None:
        require(isinstance(b,dict) and isinstance(b.get('source'),str),'无法识别提交文件记录。')
        m['evidence']=recheck_proof(code,folder,b)
    m['status']=state(code,m.get('numbers'),m.get('evidence'))
    return m

def latest(folder):
    ls=records(folder)
    return read_record(folder,ls[0]) if ls else None
def return_types(code):
    if code=='V06':return 'DXF 或 H 版 3DS',native.V06_SUFFIXES
    if code in {'P21','P22','D01'}:return '质心 TXT',('.txt',)
    if code in {'P28','V41'}:return 'CSV 或质心 TXT',('.csv','.txt')
    if code in tables.MAP:return '成果 CSV',('.csv',)
    return 'DXF 图件',('.dxf',)
def find_return(code,work):
    d=safe_dir(work/'提交')
    require(code in RULES,'该题只核对读数。')
    if code in tables.DRILL:
        def full(q):return all((q/n).is_file() for n in tables.DRILL_NAMES)
        out=[q for q in [d,*d.iterdir()] if q.is_dir() and not q.is_symlink() and not getattr(q,'is_junction',lambda:False)() and full(q)]
    else:
        _,types=return_types(code)
        out=[q for q in d.iterdir() if q.is_file() and q.suffix.lower() in types and not q.is_symlink() and not q.name.startswith('~$')]
    require(len(out)==1,'「提交」目录没有唯一可核对的成果。请另存后重试，或手动选择。')
    return out[0]
def state(code,nums,proof):
    if proof and proof.get('review_reason'):return '待复核'
    if nums and not nums['ok'] or proof and not proof['ok']:return '待订正'
    if nums and nums['ok']:
        if code in RULES:return '双项通过' if proof and proof['ok'] else '读数通过'
        return '读数通过'
    if proof and proof['ok']:return '文件相符'
    return '练习中'
def textreport(info):
    a=info['numbers'];b=info['evidence']
    out=[info['code']+'　'+info['status']+'　'+info['time'],'本轮　'+info['id']]
    if a:
        out+=['','读数　'+str(a['correct'])+' / '+str(a['total'])]
        for r in a['items']:
            out+=['{}. {}　{} {}　{}'.format(r['n'],r['label'],r['answer'],r['unit'],r['tip'])]
    else:out+=['读数未提交。']
    if b and b.get('review_reason'):
        out+=['','文件待复核　'+b['review_reason'],'请在原位置恢复文件后刷新，或选择新成果重新核对。','原提交　'+b['source']]
        if b.get('relocated'):out+=['本轮位置　'+b['current_source']]
    elif b:
        out+=['','文件　'+('相符' if b['ok'] else '需要检查')+'　'+Path(b['source']).name+'　'+b.get('checked_at',''),b['summary'],*map(str,b.get('details',[])),b['scope']]
        if b.get('relocated'):out+=['已在迁移后的本轮目录复核　'+b['current_source']]
    elif info['code'] in RULES:out+=['','尚未核对回导文件。'+file_rule(info['code'])]
    else:out+=['本题只核对读数。']
    if a and info['code'] in tables.MAP:out+=['工作目录已有「复核底表.csv」。可填数据列，另存后交表。']
    return '\n'.join(out)
def submit(code,home,answers=None,file=None,aid=None):
    code=course_id(code)
    require(answers is not None or file is not None,'请提交读数或回导文件。')
    work=session(code,home,aid);prev=latest(work) or {}
    nums=grade(code,answers) if answers is not None else prev.get('numbers')
    proof=prev.get('evidence')
    if file is not None:
        try:proof=check_file(code,file,work)
        except (ValueError,TypeError,IndexError,KeyError,OSError,RuntimeError,ArithmeticError,UnicodeError,csv.Error) as exc:
            if code not in RULES:raise
            proof=dict(ok=False,checked_at=stamp(),source=str(file),summary='未能核对。'+str(exc),details=[file_rule(code)],scope='本次文件未通过。上次结果仍保留在历史记录中。',hashes={})
    now=state(code,nums,proof)
    if answers is not None and code in tables.MAP:
        tables.write_template(code,work,keys_only=True)
    payload=dict(schema=REV,id=work.name,code=code,time=stamp(),status=now,numbers=nums,evidence=proof,submitted={'numbers':answers is not None,'file':file is not None})
    key=dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f-')+uuid.uuid4().hex[:8]
    target=safe_dir(work/'记录')/key
    require(target.parent.is_dir(),'记录目录不存在')
    with target.with_suffix('.txt').open('x',encoding='utf-8-sig') as f:f.write(textreport(payload)+'\n')
    with target.with_suffix('.json').open('xb') as f:f.write(jsonbytes(payload))
    return payload
def solution(code,home,aid=None):
    work=session(code,home,aid);prev=latest(work)
    require(prev and prev.get('numbers'),'先提交一次读数，才显示参考值。')
    return [{'label':s,'unit':u,'value':val,'tolerance':eps,'method':hint} for s,u,val,eps,hint in index()['cards'][code]['questions']]
def study_notes(code,m):
    a=m.get('numbers');b=m.get('evidence')
    todo=[];hints=[]
    if not a:
        todo.append('未交读数')
        hints.append('按题目顺序填写读数，核对单位后提交。')
    else:
        for row in a['items']:
            if not row['ok']:
                todo.append(f"第{row['n']}项 {row['label']}")
                hints.append(f"第{row['n']}项{row['tip']}")
    if b and b.get('review_reason'):
        todo.append('提交文件待复核')
        hints.append('恢复原件后刷新，或将新成果另存到本轮「提交」目录，重新核对。')
    elif b and b['ok'] is False:
        todo.append('文件未通过')
        hints.append('按「核对与订正」中的差异修正后重交。'+file_rule(code))
    elif not b and code in RULES:
        todo.append('未核对文件')
        hints.append(file_rule(code))
    return dict(review_items='、'.join(todo),suggestion=' '.join(hints) or '可继续下一题。')

def status_one(code,home):
    result=dict(code=code,status='未开始',rounds=0)
    try:
        hs=attempts(code,home)
        if not hs:
            return dict(result,review_items='',suggestion='开始练习，按任务说明打开材料副本。')
        f=hs[0];result.update(rounds=len(hs),id=f.name,folder=str(f))
        validate_round(code,f);m=latest(f) or {}
        a=m.get('numbers') or {};b=m.get('evidence') or {}
        result.update(status=m.get('status','练习中'),correct=a.get('correct'),total=a.get('total'),
                      file=b.get('ok'),review_reason=b.get('review_reason',''),relocated=b.get('relocated',False),
                      time=m.get('time',''),**study_notes(code,m))
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,RecursionError) as exc:
        result.update(status='记录待核',review_reason=str(exc),review_items='无法读取原记录',
                      suggestion='保留原目录，检查题目版本及本轮记录，必要时重做一轮。')
    return result
def ordered_history(code,home):
    rows=[]
    for work in attempts(code,home):
        row=dict(id=work.name,folder=str(work),checks=None)
        try:
            validate_round(code,work);row['checks']=len(records(work))
            m=latest(work) or {};b=m.get('evidence') or {}
            row.update(status=m.get('status','练习中'),review_reason=b.get('review_reason',''),relocated=b.get('relocated',False))
        except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,RecursionError) as exc:
            row.update(status='记录待核',review_reason=str(exc))
        rows.append(row)
    return rows

def csv_cell(value):
    # Excel 可能忽略公式前的空白和零宽字符。跨行字段也统一成单行。
    text=re.sub(r'[\x00-\x1f\x7f-\x9f\ufeff\u200b-\u200f\u2028-\u202e\u2060-\u206f]+',' ',str(value)).strip()
    return "'"+text if text.startswith(('=','+','-','@','＝','＋','－','＠')) else text

def export_progress(home,out,*,wrong=False):
    home=rootpath(home);out=safe_dir(out)
    require(out.suffix.lower()=='.csv' and ':' not in out.name,'请选择新的 CSV 文件。')
    rootpath(out.parent)
    if out.is_relative_to(home):
        require(out.relative_to(home).parts[0].upper() not in index()['cards'],'请将进度表保存到各题目录以外。')
    require(not out.exists(),'文件已存在，请另选文件名。')
    rows=[]
    for code in index()['cards']:
        s=status_one(code,home)
        if wrong and s['status'] not in NEEDS_REVIEW:continue
        c=card(code)
        file_state=('待复核' if s['status']=='待复核' else '记录待核' if s['status']=='记录待核' else
                    '相符' if s.get('file') else '未通过' if s.get('file') is False else '未提交' if code in RULES else '仅读数')
        rows.append([code,c['title'],s['status'],s['rounds'],s.get('id',''),s.get('time',''),
                     s.get('correct') if s.get('correct') is not None else '',len(c['questions']),file_state,
                     s['review_items'],s.get('review_reason',''),s['suggestion'],'、'.join(map(str,c['pages']))])
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,quoting=csv.QUOTE_ALL)
        writer.writerow(['题号','题目','状态','轮数','最近轮次','最近提交时间','读数正确数','读数总数','文件核对','需复习项','待复核原因','复做建议','合订本页码'])
        writer.writerows([csv_cell(v) for v in row] for row in rows)
    return dict(path=str(out),rows=len(rows),wrong=wrong)
def validate(*,codes=None):
    obj=index()
    selected=set(obj['cards']) if codes is None else set(codes)
    require(selected and selected<=obj['cards'].keys(),'没有指定有效的练习题范围。')
    used=set()
    for code,v in obj['cards'].items():
        if code not in selected:continue
        used.update(v['files'])
        c=card(code)
        require(c['task'] and len(c['questions'])>=2 and c['files'] and len(c['files'])==len(set(c['files'])),'空题或重复材料 '+code)
        for t,u,a,eps,hint in v['questions']:
            require(t and hint and isinstance(u,str) and Decimal(str(eps)).is_finite() and Decimal(str(eps))>=0,'问题或误差无效')
        right=[str(z[2]) for z in v['questions']]
        require(grade(code,right)['ok'],'参考答案核对失败 '+code)
        for j,z in enumerate(v['questions']):
            wrong=right[:];wrong[j]=str(Decimal(str(z[2]))+Decimal(str(z[3]))+1)
            require(not grade(code,wrong)['ok'],'无法识别错误 '+code)
        require(all(f in obj['files'] for f in c['files']),'未登记材料')
    for f in (obj['files'] if codes is None else sorted(used)):materials(f)
    if codes is not None:
        return dict(cards=len(selected),questions=sum(len(obj['cards'][k]['questions']) for k in selected),
                    materials=len(used),file_tasks=len(selected.intersection(RULES)))
    require(set(RULES)<=set(obj['cards']),'文件任务缺失')
    return dict(cards=len(obj['cards']),video_cards=len(obj['cards'])-1,video_questions=sum(len(c['questions']) for k,c in obj['cards'].items() if k!='D01'),questions=sum(len(c['questions']) for c in obj['cards'].values()),materials=len(obj['files']),file_tasks=len(RULES),video_file_tasks=len(RULES)-1,export_tasks=len(native.RULES)+len(geometry.RULES)+len(EXTRA_CODES),extra_tasks=len(EXTRA_CODES),four_tables=len(tables.DRILL),templates=len(tables.MAP),design_tasks=len(design.RULES))
def cli(argv=None):
    ap=argparse.ArgumentParser(description='按合订本课号在 3DMine 中练习，核对读数与回导文件。')
    commands=ap.add_subparsers(dest='cmd',required=True)
    for op in ['list','show','start','check','review','history','status','export','gui','model','verify']:
        sp=commands.add_parser(op)
        sp.add_argument('--root',type=Path,default=DEF_HOME,help='本机练习进度目录，默认在文档/3DMine练习')
        sp.add_argument('--json',action='store_true')
        if op in ('show','start','check','review','history','model'):sp.add_argument('code')
        if op in ('gui','status'):sp.add_argument('code',nargs='?',default='')
        if op=='list':
            sp.add_argument('keyword',nargs='?',default='')
            sp.add_argument('--series',choices=['P','V','D'],default='')
            sp.add_argument('--returns',action='store_true')
        if op=='start':sp.add_argument('--redo',action='store_true')
        if op in ('review','check'):sp.add_argument('--round',dest='aid')
        if op=='check':
            sp.add_argument('--answers',nargs='+',help='按顺序提交题目读数，以空格隔开')
            fg=sp.add_mutually_exclusive_group()
            fg.add_argument('--file',type=Path,help='H 版另存的文件，四表题选目录')
            fg.add_argument('--saved',action='store_true',help='查当前轮次「提交」内唯一的成果，不覆盖文件')
        if op=='review':sp.add_argument('--reveal',action='store_true')
        if op in ('status','export'):sp.add_argument('--wrong',action='store_true',help='只列待订正、待复核和记录待核题目')
        if op=='export':sp.add_argument('--out',type=Path,required=True,help='导出最新轮次进度到新的 CSV 文件')
    a=ap.parse_args(argv);op=a.cmd;ret=0;txt=None
    try:
        home=rootpath(a.root)
        code=course_id(a.code) if getattr(a,'code',None) else ''
        if op=='gui':
            import practice_ui
            practice_ui.main(home,code or 'P12');return 0
        if op=='verify':v=validate()
        elif op=='model':
            require(code=='D01','生成方案只用于青岚综合练习 D01。')
            v=design.generate(sys.modules[__name__],home)
            txt=v['summary']+'\n'+v['index']+'\nH 版导入用 '+v['input']
        elif op=='list':
            v=list(search(a.keyword,a.series,a.returns))
            txt='\n'.join(f"{c['code']}　{c['group']} / {c['title']}"+('　可查文件' if c['file_rule'] else '') for c in v) or '没有匹配的题目'
        elif op=='show':
            v=card(code);txt=plain(v)
        elif op=='start':
            work=begin(code,home,redo=a.redo);v=dict(**card(code),folder=str(work),id=work.name)
            txt=plain(v,work)
        elif op=='check':
            path=a.file
            if a.saved:path=find_return(code,session(code,home,a.aid))
            v=submit(code,home,a.answers,path,a.aid);txt=textreport(v)
            if v['status'] in NEEDS_REVIEW:ret=1
        elif op=='review':
            folder=session(code,home,a.aid);info=latest(folder)
            require(bool(info),'此轮尚未提交。')
            v={'last':info};txt=textreport(info)
            if a.reveal:
                v['reference']=solution(code,home,a.aid)
                txt+='\n\n参考值\n'+'\n'.join(f"{x['label']}　{x['value']} {x['unit']}　允许误差 ±{x['tolerance']}　{x['method']}" for x in v['reference'])
        elif op=='history':v=ordered_history(code,home)
        elif op=='export':
            v=export_progress(home,a.out,wrong=a.wrong)
            txt=f"已导出 {v['rows']} 题　{v['path']}"
        elif op=='status':
            v=[status_one(k,home) for k in ([code] if code else index()['cards'])];v=[r for r in v if r['status']!='未开始' and (not a.wrong or r['status'] in NEEDS_REVIEW)]
            txt='\n'.join(f"{r['code']}　{r['status']}　{r['rounds']} 轮　{r.get('folder','')}　{r.get('review_reason','')}" for r in v) or '没有匹配的练习记录。'
        print(json.dumps(v,ensure_ascii=False,indent=2) if a.json or txt is None else txt)
    except (OSError,TypeError,KeyError,IndexError,AttributeError,ValueError,zipfile.BadZipFile,RuntimeError,InvalidOperation,ImportError) as exc:
        ap.exit(2,'未完成。'+str(exc)+'\n')
    return ret
if __name__=='__main__':raise SystemExit(cli())

