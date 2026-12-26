"""H 版四表、教学成果表和筛选质心。只有本套教学数据使用这些对照值。"""
from __future__ import annotations
import csv, io, json, re, zipfile
from decimal import Decimal,InvalidOperation
from pathlib import Path
from collections import Counter
from functools import lru_cache

DRILL_NAMES=('定位表.csv','测斜表.csv','岩性表.csv','化验表.csv')
DRILL={'V35','V39','P07','P08'}
ALIASES={'工程号':'孔号','开孔坐标E':'东坐标','开孔坐标N':'北坐标','开孔坐标R':'孔口高程','最大孔深':'终孔深度','深度':'测深','TFE':'品位','岩性名称':'岩性'}
# code -> source, key columns, checked columns, optional row filter
MAP={}
def add(codes,f,keys,fields,subset=''):
    for code in codes.split():
        MAP[code]=(f,keys.split(),fields.split(),subset)
add('P01 V01','terrain/V01_layers.csv','源图层','图元 对象数')
add('V29','geo/29_转换对照.csv','图X 图Y','E N Z 里程')
add('V34','geo/34_平面复核.csv','图层','Z 实切m2')
add('V36','geo/36_轨迹.csv','孔号 测深','E N Z 竖深')
add('V38','geo/38_偏距.csv','孔号 Z','E N 投影N 北向偏距')
add('P09','geo/36_轨迹.csv','孔号 测深','E N Z','ZK10')
add('V40','geo/40_矿段.csv','段号','孔号 从 至 孔内长 品位百分数 夹石长')
add('P10','geo/43_组合样.csv','样号','孔号 从 至 长度 品位百分数')
add('V41 P28','geo/41_开采子集.csv','块号','E N Z 材料 体积m3 密度t每m3 吨位t')
add('V42','geo/42_分层报告.csv','下界','上界 矿m3 岩m3 矿t 岩t','不含总计')
add('P27','geo/42_分层报告.csv','下界','上界 矿t 岩t','层90')
add('V44','geo/44_待估块.csv','块号','E N Z 体积m3')
add('P23','geo/47_IDW估值.csv','块号','品位百分数 样数 孔数','B5_0_8')
add('P26','geo/45_OK估值.csv','块号','品位百分数 方差 负权数','B5_0_8')
add('V45','geo/45_OK估值.csv','块号','品位百分数 方差 样数 孔数')
add('V47','geo/47_IDW估值.csv','块号','品位百分数 样数 孔数')
add('V50 V51 P33','plan/51_cases.csv','方案','块数 矿_t 岩_t 净值')
add('V52','plan/52_benches.csv','台阶','顶_m 底_m 体积_m3')
add('V53','plan/53_cuts.csv','期 台阶','块数 体积_m3')
add('V54 P32','plan/54_years.csv','期','期初_t 采矿_t 剥岩_t 期末_t 累计采出_m3')
add('V58','plan/58_compare.csv','目标','三维长_m 总费用')
add('V67','plan/67_network.csv','工程','长度_m')
add('V68','plan/68_rooms.csv','采房','中心X 起底Z 体积_m3 吨位_t')
add('V69','geo/69_分区面积.csv','分区','水平m2 坡面m2')
add('V73 P16','geo/73_平行断面.csv','起N 止N','起面积m2 止面积m2 法向距m 体积m3')
add('V74','geo/74_地质块段.csv','块段','体积m3 密度t每m3 吨位t')
add('V75','geo/75_断面配对.csv','起N 止N','起面积m2 止面积m2 体积m3')
add('V78 P31 P34','plan/78_bands.csv','期 版本','面积_m2 采出_m3')
add('V80','plan/80_sections.csv','里程_m','底高程_m 深_m 沟口宽_m 挖方面积_m2')
add('P14','extra/P14_volumes.csv','tri','area_m2 pos_m3 neg_m3 net_m3')
add('P15','extra/P15_volumes.csv','tri','area_m2 pos_m3 neg_m3 net_m3')
add('P17','extra/P17_shells.csv','layer','area_m2 signed_m3')
add('P18','extra/P18_shells.csv','layer','signed_m3')
add('P19','extra/P19_volumes.csv','x0 x1','area0_m2 mid_m2 area1_m2 prism_m3')
add('P24','geo/P24_基础统计.csv','域','样段数 总长m 算术均值 长度加权均值')
add('P25','geo/P25_距组.csv','距组','对数 平均距离m 实验半方差')
add('P36','extra/P36_stats.csv','hole','n used_m absent_m mean_pct')
add('P45','mining/M45_report.csv','group key','area_m2 ore_t rock_t total_t','ALL')
add('P46','mining/M46_dates.csv','stope month','days advance_m')
add('P47','extra/P47_nodes.csv','node','incoming outgoing in_minus_out')
RULES={k:'填写「成果模板.csv」后另存，核对 '+Path(v[0]).stem+' 的各行数据。' for k,v in MAP.items()}
for c in ('V41','P28'):RULES[c]='交开采子集 CSV，或交 H 版筛选 MAT>0 后另存、重开的质心 TXT。'
RULES['P07']='选择 H 版回导的四表目录。需有「工程号」等回导列，保留各 CSV 文件名。'
for c in ('V35','V39','P08'):RULES[c]='交整套四表的目录。保留定位表、测斜表、岩性表、化验表的 CSV 文件名。'
def parse(raw,block=False):
    try:s=raw.decode('utf-8-sig')
    except UnicodeDecodeError:s=raw.decode('gb18030')
    if '\0' in s:raise ValueError('需要 UTF-8 或 GB18030 的逗号分隔表。')
    lines=csv.reader(io.StringIO(s,newline=''),strict=True)
    if block:
        first=next(lines,[])
        if len(first)!=2 or first[0].strip()!='3DMine块体模型' or not re.fullmatch(r'旋转角度[+-]?0+(?:\.0+)?',first[1].strip()):raise ValueError('需要 H 版未旋转的质心点 TXT。')
    def trim(row):
        if block and row and not row[-1].strip():row=row[:-1]
        return [x.strip() for x in row]
    head=trim(next(lines,[]))
    if not head or len(set(head))!=len(head) or '' in head:raise ValueError('列名为空或有重复。请使用提供的表头。')
    result=[]
    for number,row in enumerate(lines,3 if block else 2):
        if not row:continue
        if len(result)>=5000:raise ValueError('该练习表不应超过 5,000 行。')
        row=trim(row)
        if len(row)!=len(head):raise ValueError(f'第 {number} 行有 {len(row)} 列，表头有 {len(head)} 列。')
        result.append(dict(zip(head,row)))
    if not result:raise ValueError('没有数据行。')
    return head,result
def read(path,block=False):
    if path.suffix.lower()!=('.txt' if block else '.csv'):raise ValueError('请按说明选择相应的 TXT 或 CSV。')
    try:return parse(path.read_bytes(),block)
    except csv.Error as err:raise ValueError('检查 CSV 列分隔符和引号。') from err
def normalize(v):
    v=v.strip()
    if len(v)>96:raise ValueError('单元格内容过长。')
    if not re.fullmatch(r'[+-]?(?:0|[1-9]\d*)(?:\.\d*)?(?:[eE][+-]?\d{1,2})?',v):
        return v
    return Decimal(v)
def same(a,b,eps):
    x,y=normalize(a),normalize(b)
    if isinstance(x,Decimal) and isinstance(y,Decimal):return abs(x-y)<=eps
    return x==y
@lru_cache(maxsize=1)
def gold():
    with zipfile.ZipFile(Path(__file__).resolve().parent.parent/'assets/practice-files.zip') as z:
        return json.loads(z.read('_checks.json'))
def select(code,raw):
    f,keys,cols,kind=MAP[code];h,rows=parse(raw)
    if kind=='不含总计':rows=[r for r in rows if r['下界']!='总计']
    if kind=='ZK10':rows=[r for r in rows if r['孔号']==kind]
    if kind=='层90':rows=[r for r in rows if r['下界']=='90']
    if kind=='B5_0_8':rows=[r for r in rows if r['块号']==kind]
    if kind=='ALL':rows=[r for r in rows if r['group']=='ALL']
    if not rows:raise ValueError('参考数据缺失 '+code)
    return dict(keys=keys,cols=cols,rows=[{k:r[k] for k in keys+cols} for r in rows])
def build_reference(base):
    result={code:select(code,(base/f[0]).read_bytes()) for code,f in MAP.items()}
    result['drill']={}
    for n in DRILL_NAMES:
        fld,r=parse((base/'geo/35_四表'/n).read_bytes());k=fld[:1 if n=='定位表.csv' else 2]
        result['drill'][n]=dict(keys=k,cols=fld[len(k):],rows=r)
    head,r=parse((base.parent/'实机资料/表与报告/49_子集回读.txt').read_bytes(),True)
    result['block']=dict(keys=['X','Y','Z'],cols=['X长度','Y长度','Z长度','SLOT','UNIT','MAT','DENS','TFE'],rows=r)
    return result
def write_template(code,folder,*,keys_only=False):
    if code not in MAP:return
    ref=gold()[code]
    dest=folder/('复核底表.csv' if keys_only else '成果模板.csv')
    if keys_only and dest.exists():return
    with dest.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);keys=ref['keys'];cols=ref['cols'];w.writerow(keys+cols)
        if keys_only:
            for r in ref['rows']:w.writerow([r[k] for k in keys]+['']*len(cols))
def compare(spec,header,rows,name,exact=False):
    keys=spec['keys'];cols=spec['cols']
    missing=[k for k in keys+cols if k not in header]
    if missing:raise ValueError(name+' 缺少列 '+'、'.join(missing))
    def gid(r):return tuple(normalize(r[k]) for k in keys)
    wanted={gid(r):r for r in spec['rows']}
    if len(wanted)!=len(spec['rows']):raise ValueError(name+' 的参考主键重复。')
    got={};errors=[]
    for j,row in enumerate(rows,2):
        key=gid(row)
        if key in got:errors.append(f'{name} 第 {j} 条表格行的主键重复。')
        got[key]=row
    if len(rows)!=len(wanted):errors.append(f'{name} 收到 {len(rows)} 行，应有 {len(wanted)} 行。')
    for key,ref in wanted.items():
        if len(errors)>=6:break
        label=' / '.join(ref[k] for k in keys)
        if key not in got:errors.append(name+' 缺少 '+label);continue
        for col in cols:
            eps=Decimal(0) if exact or col in ['块数','incoming','outgoing','in_minus_out','图元','对象数','拐点','样数','对数','孔数','days','n','负权数','样段数'] else Decimal('0.000051')
            if not same(ref[col],got[key][col],eps):
                errors.append(f'{name} 的 {label} 在「{col}」列不符，请查取值、单位和空白。')
    return errors
def check(code,path):
    path=Path(path);fail=[];summ=[]
    if code in DRILL:
        if not path.is_dir():raise ValueError('需要四个 CSV 所在目录。')
        for name in DRILL_NAMES:
            h,r=read(path/name)
            if code=='P07' and '工程号' not in h:raise ValueError('P07 需要 H 版四表回导件，输入表不能代替回导件。')
            h=[ALIASES.get(k,k) for k in h]
            if len(set(h))!=len(h):raise ValueError('同一意义的字段重复 '+name)
            r=[{ALIASES.get(k,k):v for k,v in row.items()} for row in r]
            fail+=compare(gold()['drill'][name],h,r,name,True)
            summ.append(f'{name} {len(r)} 行')
    elif code in ['P28','V41'] and path.suffix.lower()=='.txt':
        h,r=read(path,True)
        fail=compare(gold()['block'],h,r,'质心',True)
        summ.append(f'按 XYZ 对照 {len(r)} 块的实际边长、编号、分类、密度与 TFE。')
    else:
        h,r=read(path)
        sp=gold()[code]
        fail=compare(sp,h,r,Path(MAP[code][0]).stem)
        summ.append(f'按 {"、".join(sp["keys"])} 核对 {len(r)} 行，检查 {"、".join(sp["cols"])}。')
        summ.append('计数和主键严格相符。其余计算列绝对误差限 0.000051，建议至少保留 4 位小数。')
    return dict(ok=not fail,summary='所查字段和记录相符。' if not fail else '有差异，以下列出前几处。',details=fail[:5]+summ)

