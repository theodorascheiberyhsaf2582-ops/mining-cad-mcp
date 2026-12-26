"""青岚教学案。不接受外来运行参数或替换后的报告。用户自己的项目走 from_report.py。"""
from pathlib import Path
import csv,datetime,hashlib,io,json,sys,subprocess,os,uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import practice_tables as tables
RULES={'D01':'从原块质心导入 H 版，在新图中保存、重开模型并回导质心 TXT。核对全部几何、属性和 Cu 精度。'}
SOURCES=['01_青岚铜矿地质报告.docx','02_地下方案设计条件.docx','映射.json','工况.json','井巷断面.json','教学手算对表.csv']
PRODUCED=['index.html','设计总说明.docx','成果/03_方案/方案图册.pdf','成果/03_方案/方案复核稿.docx','成果/03_方案/geometry/model.html','成果/03_方案/phases/index.html','成果/04_原块/质心.txt','成果/总览.csv','成果/01_核查/问题清单.csv','矿量复算/index.html']
RUNTIME=Path(__file__).resolve().parent.parent/'runtime/python.exe'
def need(ok,why):
    if not ok:raise ValueError(why)
def gold(f):
    return tables.parse(f.read_bytes(),True)[1]
def value(s):
    try:v=Decimal(s)
    except (InvalidOperation,ValueError):raise ValueError('必须是有效的数值。') from None
    need(v.is_finite() and len(s)<64 and -30<=v.adjusted()<30,'读数超出教学范围。')
    return v
def check(code,path):
    need(code=='D01','仅用于青岚综合题')
    header,rows=tables.read(Path(path),True)
    source=tables.gold()['D01']
    keys=['X','Y','Z','X长度','Y长度','Z长度','SLOT','MAT','CAT','DENS']
    need(all(t in header for t in keys+['CU']),'缺少原始尺寸或 SLOT、MAT、CAT、DENS、CU。')
    def index(rs):
        rr={}
        for row in rs:
            k=value(row['SLOT'])
            need(k not in rr,'原块编号重复 '+str(k));rr[k]=row
        return rr
    ref=index(source);got=index(rows);bad=[];rounded=0
    if len(ref)!=len(got):bad.append(f'收到 {len(got)} 块，检查空值、重复和筛选状态。')
    for k,want in ref.items():
        if len(bad)>=5:break
        if k not in got:bad.append('缺少原块 '+str(k));continue
        for col in keys:
            if value(got[k][col])!=value(want[col]):bad.append(f'原块 {k} 的 {col} 不符，核实坐标、尺寸或属性。')
        cu=value(want['CU']);sent=value(got[k]['CU'])
        if sent!=cu:
            if sent==cu.quantize(Decimal('0.0001'),rounding=ROUND_HALF_UP):rounded+=1
            else:bad.append(f'原块 {k} 的 CU 有差异，核对品位列与导出精度。')
    return dict(ok=not bad,summary='原始块、属性和 Cu 一致或满足四位小数回导精度。' if not bad else '青岚质心有差异。',details=bad[:5]+([] if bad else [f'按 SLOT 核对 {len(got)} 个原块，其中 {rounded} 个 CU 只在四位小数舍入后相同。','原块汇总不代替开采范围内交量。此项只查质心，不验收工程方案。']))
def review(out):
    need(all((out/f).is_file() and (out/f).stat().st_size for f in PRODUCED),'设计成果不完整，请检查本轮输出目录。')
    status=json.loads((out/'状态.json').read_text(encoding='utf-8-sig'))
    need(status['status']=='study','有待补条件，请先核查状态和问题清单。')
    with (out/'成果/总览.csv').open('r',encoding='utf-8-sig') as h:
        rows=list(csv.reader(h))
    info={r[1]:r[2] for r in rows if len(r)>=3 and r[0] in ('计量','对账','产能')}
    for field,v in {'纳入计量体积':'48000','计量覆盖缺口':'0','入选原矿':'86400','明确废石':'40000','回收矿量':'79488','混入量':'3312','采出混合矿':'82800','采出品位':'1.44','等效年限':'2.76','原计划生产期':'3','给定年产量':'30000','交换原块与方案块数差值':'0','裁切模型与原始交量差值':'0','年度回放与采出量差值':'0'}.items():
        need(field in info and abs(value(info[field])-Decimal(v))<Decimal('0.000001'),'请复查青岚试算的 '+field)
    result=check('D01',out/'成果/04_原块/质心.txt')
    need(result['ok'],'新生成的原始质心未通过参考数据对照。')
    return dict(folder=str(out),index=str(out/'index.html'),input=str(out/'成果/04_原块/质心.txt'),summary='已从两份教学文档及四份配套表生成青岚复核稿，检查了原块、矿量与年度汇总。请独立回读并交读数。')
def generate(core,home,aid=None):
    w=core.session('D01',home,aid)
    a=core.safe_dir(w/'材料'/'青岚')
    for s in SOURCES:
        f=core.safe_dir(a/s)
        need(f.is_file() and f.stat().st_size<=core.MAX and core.sha(f.read_bytes())==core.index()['files']['青岚/'+s],'青岚练习源文件有变化，请另起一轮。个人报告请单独走设计流程。')
    scripts=Path(__file__).resolve().parent
    app=scripts/'project_workbench.py'
    need(app.is_file(),'未找到完整设计模块。请从本机技能运行青岚案例。')
    target=core.safe_dir(w/('方案-'+datetime.datetime.now().strftime('%H%M%S-')+uuid.uuid4().hex[:5]))
    need(RUNTIME.is_file(),'便携环境不完整。请完整解压后重试。')
    engine=RUNTIME
    cmd=[engine,'-I','-B','-X','utf8',app,'build',a/SOURCES[0],'--basis',a/SOURCES[1],'--support',a/SOURCES[5],'--tables',a/SOURCES[2],'--grade','CU','--systems',a/SOURCES[3],'--drifts',a/SOURCES[4],'--out',target]
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    try:
        ret=subprocess.run([str(z) for z in cmd],cwd=scripts,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=240,creationflags=flags)
    except subprocess.TimeoutExpired as exc:raise ValueError('生成超时，请检查本轮目录。已保留生成文件。') from exc
    if ret.returncode:
        why=ret.stderr.strip()[-650:] or ret.stdout.strip()[-420:]
        raise ValueError('未生成完整教学方案，已保留工作目录。请核查设计依赖和源文件。\n'+why)
    import project_check
    audited=project_check.check(target)
    need(audited['ok'] and audited['teaching'] and audited['status']=='study',
         '青岚项目未通过移交复查，请查看本轮状态。')
    return dict(review(target),baseline_sha256=audited['baseline_sha256'])

