"""Create empty evidence tables for missing fields or prepare the original regular blocks for H. No project defaults."""
from __future__ import annotations
import argparse,csv,json,sys,re,tempfile,subprocess
from pathlib import Path
from decimal import Decimal as D
import design,design_inputs as di
from design_inputs import field, headers, FIELDS, TABLES

MODES={'露天':'open','地下':'underground','open':'open','underground':'underground'}
ROOTS={'矿权拐点':'boundary','地表顶点':'open.terrain.vertices','地表面片':'open.terrain.triangles',
       '矿岩块段':'blocks','坑底拐点':'open.bottom','路中控制点':'open.road','中段清单':'underground.levels',
       '开拓中心线':'underground.access','巷道中心线':'underground.drifts','采场轮廓':'underground.stopes'}
def number(n):return format(n,'f')
def writecsv(p,rows):
    with p.open('x',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
def docfile(p,text):
    with p.open('x',encoding='utf8',newline='\n') as f:f.write(text)
def forms(mode,out,case=None):
    """Generate a neutral worklist. Do not recycle unverified values."""
    mode=MODES[mode]
    prefix='地下' if mode=='underground' else '露天'
    omit='open.' if mode=='underground' else 'underground.'
    roles={'geo':'地质','basis':'条件'}
    spec={};ledger=[]
    if case:
        case=Path(case); design.verify(case)
        spec=design.load(case/'design.json')
        if spec.get('mode',mode)!=mode:raise ValueError('已有开采方式与本次不符。请先处理来源冲突')
        if design.load(case/'audit.json')['errors']:ledger.append('该资料包仍有阻断项。已取值不代表来源已获确认，请逐条查看原问题清单。')
    req=set(di.MANDATORY)|{'open.'+q for q in 'bottom floor_z height benches berm face_deg road road_width max_grade_pct'.split()}|{'underground.'+q for q in 'width height levels access drifts stopes'.split()}
    files=[];dictionary=[];empty=set()
    def need(k):
        if k.startswith('open.terrain'):return '实切需补'
        if k in req:return '方案必需'
        if k.startswith('economics.'):return '费用需补'
        return '专题核对'
    def add(key,k,filename):
        role,label,u=FIELDS[key]
        supplied=field(spec,k) is not None
        if not supplied:empty.add(k)
        dictionary.append([roles[role],key,label,u,need(k),('已有取值' if supplied else '待填'),'' if supplied else filename])
    for role,tag in roles.items():
        name=tag+'_项目字段.csv';rows=[['项目','记录值','单位','来源文件、页表、版次及核定说明']]
        for k,(r,v,u) in FIELDS.items():
            if r!=role or '#' in k or k.startswith(omit) or (mode=='open' and k=='site.ventilation'):continue
            add(k,k,name)
            if k in empty:rows.append([v,'',u,''])
        if len(rows)>1:
            writecsv(out/name,rows);files.append([role,name])
    for t,cols in TABLES.items():
        k=ROOTS[t]
        if k.startswith(omit):continue
        role=FIELDS[cols[0]][0];name=roles[role]+'_'+t+'.csv'
        for key in cols:add(key,k,name)
        if k in empty:
            writecsv(out/name,[headers(t)]);files.append([role,name])
    writecsv(out/'字段字典.csv',[['资料角色','内部字段名','表头','单位','用途','状态','空表文件'],*dictionary])
    a=['# '+prefix+'方案补表','',*ledger,'','本目录没有填入任何设计数值。空表只列未出现的字段。已有项目出现重复、单位错误或分组不完整时，先在保留原版的前提下另附更正依据，再重新核查。','',
       '1. 在字段字典查看每项用途。按来源复制并填写空表，保留表头、列序、单位和项目名称。不得整批将字典或本说明作为地质证据。只填写有依据的值，数值不带单位或千分符，未知留空。独立清单记录数组表的出处。建议另列版次、页码、行号、原文和复核人。',
       '2. 项目字段可填第四列来记录出处。列表用顿号分隔。开采方式写露天或地下。生产顺序按确认的上到下台阶代码或采场号。百分数值 35 表示 35%，小数值 0.35 表示比例 35%。不同组分或资源类别不得合写成平均数。',
       '3. 每张多行表的首列填连续序号。地表顶点从 0 起，其余从 1 起。面片引用顶点序号。多段线按顺序给点，闭环不再重复首点。分组表中同一巷道或采场的行必须相邻，序号跨组连续。坐标统一为东、北、高，单位为米。物料写矿石或废石。未估块先单列审查。若启用 --drill，勿重复附加它生成的矿岩块段。',
       '4. 把已填且已核的表与原件一起运行 audit。冲突不通过时先处理记录。以不同文件名保存新版本，勿同时提交同一数值的重复来源。确认每份表是否适用后，才按下列参数传入。','']
    a+=[f'- --{role} "{file}"' for role,file in files]
    if not files:a.append('未检测到缺项。请检查现有依据和问题清单。')
    a+=['','生成时间以文件系统记录为准。空间表只按整个表是否出现判断，程序不自动填补截断的行、缺号或冲突。']
    docfile(out/'补表说明.md','\n'.join(a)+'\n')
    return dict(mode=mode,tables=len(files),dictionary=len(dictionary),unfilled_groups=len(empty),source_hash=design.sha(case/'manifest.json') if case else None)
def validate_field(s):
    if not re.fullmatch(r'[A-Z][A-Z0-9_]{0,7}',s) or s in 'X Y Z SLOT MAT CAT DENS'.split():raise ValueError('品位列请使用不重复的1至8位大写字母、数字与下划线，首位为字母')
def export_h(case,out,gradefield):
    validate_field(gradefield)
    case=Path(case)
    if design.verify(case)['status']!='study':raise ValueError('仅接受已经通过方案复算的成果包')
    paths=[case/'exchange'/name for name in ('centroids.csv','numeric.csv')]
    if not all(p.is_file() for p in paths):raise ValueError('请用 --exchange 生成原块质心表')
    info=design.load(case/'design.json');blocks=info['blocks']
    with paths[0].open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    with paths[1].open(encoding='utf-8-sig',newline='') as f: vals=list(csv.reader(f))
    if not len(rows)==len(vals)==len(blocks) or len(rows)>500000:raise ValueError('原块数量不一致或超出范围')
    fields='x y z dx dy dz code material_code category_code density grade_pct'.split()
    sizes=set();labels={};raw=[]
    for i,(r,b,w) in enumerate(zip(rows,blocks,vals),1):
        if [r[k] for k in fields]!=w or int(r['code'])!=i:raise ValueError('原块文本与带表头的交换表不一致')
        if r['id']!=di.safe_cell(b['id']) or r['category']!=di.safe_cell(b['category']) or r['material']!=b['material']:raise ValueError('原块编号或类别不一致')
        for k in fields[:6]+fields[9:]:
            if D(r[k])!=D(str(b[k])):raise ValueError('原块与交换表不一致 '+str(i))
        data=list(map(D,w))
        if not all(x.is_finite() for x in data):raise ValueError('拒绝非有限值')
        if any(len(number(x))>32 for x in data):raise ValueError('字段过长')
        if any(x!=round(x,5) for x in data[:3]) or any(x!=round(x,3) for x in data[3:6]):raise ValueError('H 质心文本回读可能损失坐标或尺寸，请按原精度换用多面网')
        sizes.add(tuple(data[3:6]))
        labels.setdefault(r['category_code'],r['category'])
        if labels[r['category_code']]!=r['category']:raise ValueError('编码冲突')
        raw.append(data)
    if len(sizes)!=1:raise ValueError('有不同尺寸。请保留块表，并按实际几何使用 DXF，多尺寸模型请分区核对')
    size=next(iter(sizes))
    lo=[min(w[j] for w in raw)-d/2 for j,d in enumerate(size)]
    hi=[max(w[j] for w in raw)+d/2 for j,d in enumerate(size)]
    shape=[(h-l)/d for h,l,d in zip(hi,lo,size)]
    if any(q!=int(q) for q in shape) or shape[0]*shape[1]*shape[2]>500000:raise ValueError('范围不是基本格整倍数或超过 50 万格')
    full=len(rows)==int(shape[0]*shape[1]*shape[2])
    cols=['SLOT','MAT','CAT','DENS',gradefield]
    with (out/'质心.txt').open('x',encoding='gb18030',newline='') as f:
        f.write('3DMine块体模型,旋转角度0.0000\r\n X,Y,Z,X长度,Y长度,Z长度,'+','.join(cols)+',\r\n')
        for a in raw:f.write(','.join(map(number,a))+',\r\n')
    writecsv(out/'对照.csv',[['x','y','z','dx','dy','dz',*cols,'id','source_line']]+[[*map(number,w),r['id'],i] for i,(w,r) in enumerate(zip(raw,rows),1)])
    import h_grid
    args=['--origin',*map(number,lo),'--end',*map(number,hi),'--cell',*map(number,size),'--unit','m','--ref',str(out/'对照.csv'),'--ref-unit','m','--fields',*cols]
    if not full:args.extend(['--mode','subset'])
    cmd=[sys.executable,'-B','-X','utf8',str(Path(h_grid.__file__).resolve()),str(out/'质心.txt'),str(out/'输入自检'),*args]
    proc=subprocess.run(cmd,capture_output=True,timeout=120)
    if proc.returncode:raise ValueError('质心文件自检未通过，请核对基本格对齐及重复情况')
    args[args.index('--ref')+1]='"对照.csv"'
    # Temporary directories have to be relocated after completion. Leave stable relative references.
    summary=out/'输入自检'/'summary.txt'
    summary.write_text(summary.read_text('utf-8-sig').replace(str(out/'对照.csv'),'对照.csv'),encoding='utf-8-sig')
    qc=out/'输入自检'/'report.json'; rec=design.load(qc)
    for key,filename in [('h','质心.txt'),('ref','对照.csv')]:rec[key]['path']=filename
    rec['arguments']=['质心.txt','输入自检',*[v.strip('"') for v in args]]
    qc.write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding='utf8')
    ti='全表' if full else '子集'
    code=info['basis']['component']
    a=['# 原始块质心交换','',f"原设计有 {len(rows)} 个原始块。取最小包围网格进行{ti}核对，边界未必等于原设计矿权边界。包含未切割的原块，勿将其直接汇总为境界内矿岩量。",'',
       '1. 在空图使用「块体 → 文件 → 导入质心点文件」。选择质心.txt，分隔符为英文逗号，起始行填 2。确认预览首行是列名，第一条数值位于源文件第 3 行。检查坐标和尺寸，依次为 X、Y、Z、X 长、Y 长、Z 长。',
       f'2. 再把 SLOT、MAT、CAT 设为整数，DENS 和 {gradefield} 设为实数。SLOT 与原始 code 一致，原块号见对照表。MAT 中 1 是矿，2 是废石。DENS 单位 t/m³。品位列对应 {code}，为百分数值。CAT 按本项目编码表解释。','',
       *[f'- {k} 对应 {v}' for k,v in labels.items()],'',
       '3. 确认实际导入行数、模型范围、上界下界和类别。BLK、回导质心和核对输出均另存到本轮项目目录以外。不要向已建移交基线的目录写入文件。用「我的地质报告」中的「核对 H 回导」选本轮项目根目录和包外 TXT。','',
       '带移交基线的项目也可在技能目录中运行以下 PowerShell 命令，按实际位置替换路径。','',
       r'    & ".\runtime\python.exe" -I -B -X utf8 ".\scripts\project_workbench.py" check "D:\项目\本轮" --h-export "D:\项目\另存\回导.txt"','',
       '单独生成的原块表可用以下命令。对照表指向原块目录，回导检查使用全新的包外目录。','',
       r'    & ".\runtime\python.exe" -I -B -X utf8 ".\scripts\h_grid.py" "D:\项目\另存\回导.txt" "D:\项目\另存\回导检查" '+' '.join(args).replace('"对照.csv"',r'"D:\项目\本轮\成果\04_原块\对照.csv"'),'',
       '4. 先按原值逐项核对。仅在核实品位导出精度后，才可在工作台选择「H 品位仅四位小数」，其余字段仍精确核对。保留原始差异，密度差异另核。分类码不能放宽，原始估值不以舍入值替代。详见技能 references/h-grid.md。','',
       '输入自检仅确认文本与对照表相符，未操作 3DMine。坐标为米制，零旋转。']
    docfile(out/'导入说明.md','\n'.join(a)+'\n')
    return dict(count=len(raw),mode=ti,grade=gradefield,component=code,categories=labels,source_hash=design.sha(case/'manifest.json'),shape=list(map(int,shape)),arguments=rec['arguments'])
def make(args):
    target=args.out.absolute()
    if target.exists() or target.is_symlink():raise ValueError('输出目录须为新路径')
    target.parent.mkdir(parents=True,exist_ok=True)
    if args.case and target.resolve().is_relative_to(args.case.resolve()):raise ValueError('补表和质心文本须存入成果包外部')
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.forms-') as d:
        out=Path(d)/'run';out.mkdir()
        rep=forms(args.mode,out,args.case) if args.command=='blank' else export_h(args.case,out,args.grade)
        rep['files']=design.inventory(out)
        di.json_write(out/'记录.json',rep)
        if target.exists() or target.is_symlink():raise ValueError('目标已被占用')
        out.rename(target)
    print('已生成',len(rep['files'])+1,'个文件。',target)
def main():
    p=argparse.ArgumentParser(description='按缺项生成设计补表，或为 H 版准备原始规则块质心')
    sub=p.add_subparsers(dest='command',required=True)
    for k in ('blank','centroids'):
        q=sub.add_parser(k)
        q.add_argument('--out',type=Path,required=True)
        q.add_argument('--case',type=Path,required=k=='centroids',help='design.py 核验包目录')
        if k=='blank':q.add_argument('--mode',choices=MODES,required=True)
        else:q.add_argument('--grade',default='GRADE',help='品位列名称，默认 GRADE')
    a=p.parse_args()
    try:make(a)
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError,RuntimeError,subprocess.SubprocessError) as ex:p.exit(2,'未完成。'+str(ex)+'\n')
if __name__=='__main__':main()
