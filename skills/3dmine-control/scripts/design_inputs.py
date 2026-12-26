"""Traceable source-to-field mapping for geological and mine planning data.
Plain text and tables are evidence only. No macros, template evaluation or external links.
"""
from __future__ import annotations
from pathlib import Path
from decimal import Decimal as D
import csv,hashlib,json,math,re,unicodedata
from collections import OrderedDict,defaultdict
from design_checks import dec,valid_ring

VER="3dmine-design/2"
MAP="3dmine-source-map/2"
# Keys, titles, canonical units. Labels match whole cells, never substrings.
FIELDS={}
def register(role, body):
    for line in body.strip().splitlines():
        key,title,unit=line.split()
        FIELDS[key]=(role,title,unit)
register('geo',"""
name 矿区名称 文本
crs 平面坐标系 文本
z_datum 高程基准 文本
zmin 矿权最低标高 m
zmax 矿权最高标高 m
basis.area_m2 矿权登记面积 m²
basis.mineral 矿种 文本
basis.component 计价组分 文本
basis.grade_basis 品位与密度基准 文本
basis.model_date 资源估算基准日 文本
basis.model_ore_t 模型原矿总量 t
basis.model_waste_t 模型废石总量 t
basis.model_grade_pct 模型原矿平均品位 %
basis.model_scope 模型统计范围 文本
basis.rock 工程地质结论 文本
basis.water 水文地质结论 文本
basis.environment 环境地质结论 文本
basis.geology 矿体与构造 文本
basis.exploration 勘查与估算依据 文本
""")
register('basis',"""
mode 开采方式 文本
site.mine 矿区核对名称 文本
site.mineral 设计矿种 文本
site.crs 设计坐标系 文本
site.z_datum 设计高程基准 文本
site.revision 设计依据版次 文本
site.asof 采用资源基准日 文本
site.method 采矿方法及比选 文本
site.land 场地与占地 文本
site.water 防排水依据 文本
site.rock 稳定性与支护依据 文本
site.safety 安全设施与应急 文本
site.transport 开拓与运输依据 文本
site.disposal 废石处置依据 文本
site.product 产品与加工依据 文本
site.power 供电与通信依据 文本
site.supply 供水与消防依据 文本
site.ventilation 通风依据 文本
site.environment 环境保护依据 文本
site.closure 复垦与闭坑依据 文本
site.permit 权属与许可核对 文本
site.phasing 基建与达产依据 文本
site.staff 劳动组织 文本
site.mix 混入来源说明 文本
site.freight 采运系统说明 文本
site.haul_t 运输单次有效载重 t
site.trips 单台班有效趟数 次
site.shifts 日班数 班
site.availability 设备可用率 小数
site.available_units 配置台数 台
site.plant_capacity_tpy 加工能力 t/年
site.yield_rate 产品产率 小数
site.dump_m3 接纳空间 m³
site.swell 松散系数 倍
site.access_limit_pct 开拓中心线坡度核对值 %
open.floor_z 坑底标高 m
open.height 台阶高度 m
open.benches 台阶数量 个
open.berm 平台宽度 m
open.face_deg 台阶坡面角 °
open.road_width 道路宽度 m
open.max_grade_pct 道路纵坡核对值 %
underground.width 巷道参考宽度 m
underground.height 巷道参考高度 m
production.ore_per_year_t 年采出混合矿量 t/年
production.recovery 采矿回采率 小数
production.dilution 混入废石占混合矿比例 小数
production.workdays 年工作日 天
production.cutoff_pct 边界品位 %
production.categories 纳入资源类别 序列
production.order 生产顺序 序列
economics.price_yuan_t 混合矿计价 元/t
economics.cost_yuan_t 混合矿变动成本 元/t
economics.waste_yuan_t 废石单价 元/t
economics.fixed_yuan_y 年固定成本 元/年
economics.capex_yuan 初始投资 元
""")
# Singular columns under array members, with # standing for a zero-based index.
register('geo',"""
blocks.#.id 块号 文本
blocks.#.x 块心东 m
blocks.#.y 块心北 m
blocks.#.z 块心高 m
blocks.#.dx 东向长度 m
blocks.#.dy 北向长度 m
blocks.#.dz 垂直厚度 m
blocks.#.material 物料 文本
blocks.#.grade_pct 块品位 %
blocks.#.density 体积质量 t/m³
blocks.#.category 资源类别 文本
boundary.#.0 矿界东 m
boundary.#.1 矿界北 m
open.terrain.vertices.#.0 地表东 m
open.terrain.vertices.#.1 地表北 m
open.terrain.vertices.#.2 地表高 m
open.terrain.triangles.#.0 顶点一 零基
open.terrain.triangles.#.1 顶点二 零基
open.terrain.triangles.#.2 顶点三 零基
""")
register('basis',"""
open.bottom.#.0 底界东 m
open.bottom.#.1 底界北 m
open.road.#.0 路中东 m
open.road.#.1 路中北 m
open.road.#.2 路中高 m
underground.levels.# 中段标高 m
underground.access.#.0 开拓东 m
underground.access.#.1 开拓北 m
underground.access.#.2 开拓高 m
underground.drifts.#.id 巷道号 文本
underground.drifts.#.path.#.0 巷道东 m
underground.drifts.#.path.#.1 巷道北 m
underground.drifts.#.path.#.2 巷道高 m
underground.stopes.#.id 采场号 文本
underground.stopes.#.zmin 采场底标高 m
underground.stopes.#.zmax 采场顶标高 m
underground.stopes.#.ring.#.0 采场东 m
underground.stopes.#.ring.#.1 采场北 m
""")
SINGULAR={v[1]:k for k,v in FIELDS.items() if '#' not in k}
def seq(prefix,n):
    return tuple(f'{prefix}.#.{i}' for i in range(n))
TABLES={
 '矿权拐点':seq('boundary',2),
 '地表顶点':seq('open.terrain.vertices',3),
 '地表面片':seq('open.terrain.triangles',3),
 '矿岩块段':tuple(k for k in FIELDS if k.startswith('blocks.')),
 '坑底拐点':seq('open.bottom',2),
 '路中控制点':seq('open.road',3),
 '中段清单':('underground.levels.#',),
 '开拓中心线':seq('underground.access',3),
 '巷道中心线':('underground.drifts.#.id',*seq('underground.drifts.#.path',3)),
 '采场轮廓':('underground.stopes.#.id','underground.stopes.#.zmin','underground.stopes.#.zmax',*seq('underground.stopes.#.ring',2)),
}
def headers(name):
    return [name]+[FIELDS[k][1]+('（'+FIELDS[k][2]+'）' if FIELDS[k][2]!='文本' else '') for k in TABLES[name]]
def identify(target):
    if target in FIELDS and '#' not in target:return target
    if not isinstance(target,str) or len(target)>160:raise ValueError('未知字段')
    for k in FIELDS:
        if '#' in k and re.fullmatch(re.escape(k).replace(r'\#',r'(?:0|[1-9][0-9]{0,5})'),target):return k
    raise ValueError('未定义目标字段 '+target)
def canonical(v):
    s=unicodedata.normalize('NFKC',str(v)).replace(' ','').replace('　','').strip()
    return {'米':'m','吨':'t','天/年':'天','百分数':'%','度':'°','立方米':'m3','平方米':'m2','吨/年':'t/年','万吨/年':'万t/年','元/吨':'元/t','吨/立方米':'t/m3','公顷':'ha','平方千米':'km2'}.get(s,s)

def cook(pat, raw, unit):
    expected=FIELDS[pat][2]
    text=raw.strip()
    if not text or len(text)>4000 or any(ord(c)<32 and c not in '\t\n\r' for c in text):
        raise ValueError('空值、控制字符或文本过长')
    u,v=canonical(unit),canonical(expected)
    if expected in ('文本','序列'):
        if u!=v:raise ValueError(f'字段要求 {v}')
        if pat=='mode':
            options={'露天':'open','露天开采':'open','地下开采':'underground','地下':'underground','open':'open','underground':'underground'}
            if text not in options:raise ValueError('开采方式需有露天或地下的明确依据')
            return options[text]
        if pat=='blocks.#.material':
            options={'矿石':'ore','废石':'waste','ore':'ore','waste':'waste'}
            if text not in options:raise ValueError('物料须明确矿石或废石')
            return options[text]
        if v=='序列':
            seq=[i.strip() for i in re.split('[，、,]',text)]
            if any(not i for i in seq) or len(set(seq))!=len(seq):raise ValueError('列表存在空项或重复')
            return seq
        return text
    conversions={('km','m'):'1000',('cm','m'):'.01',('mm','m'):'.001',('km2','m2'):'1000000',('ha','m2'):'10000',
                 ('万吨','t'):'10000',('万t','t'):'10000',('万t/年','t/年'):'10000',('万m3','m3'):'10000',
                 ('%','小数'):'.01',('小数','%'):'100',('g/t','%'):'.0001',('kg/m3','t/m3'):'.001',
                 ('g/cm3','t/m3'):'1',('万元','元'):'10000',('万元/年','元/年'):'10000'}
    if u!=v and (u,v) not in conversions:raise ValueError('单位不兼容 '+unit+' → '+expected)
    n=unicodedata.normalize('NFKC',text).replace('−','-')
    if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,2})?',n):
        raise ValueError('数值应为单一数字，范围、千分符和单位请拆开核对')
    number=dec(n)*D(conversions.get((u,v),'1'))
    if v in ('个','班','台','零基','天','次'):
        if abs(number)>100000000:raise ValueError('整数超出允许范围')
        if int(number)!=number:raise ValueError('数量或索引应为整数')
        return int(number)
    if abs(number)>D(10)**18 or (number and abs(number)<D('1e-15')):raise ValueError('输入量级异常')
    if D(str(float(number)))!=number:raise ValueError('数值超过可无损转换的有效精度')
    return float(number)

def rows(src):
    groups=OrderedDict()
    for r in src['records']:
        m=re.fullmatch(r'(T[0-9]+)?R([0-9]+)C([0-9]+)',r['loc'])
        if m:
            group=m[1] or 'CSV'; row,col=map(int,m.groups()[1:])
        else:
            m=re.fullmatch(r'(S[0-9]+)!([A-Z]+)([0-9]+)',r['loc'])
            if not m:continue
            group=m[1];row=int(m[3]);col=0
            for c in m[2]:col=26*col+ord(c)-64
        groups.setdefault(group,{}).setdefault(row,{})[col]=r
    return groups


def propose(sources,roles):
    """Recognize only complete, unambiguous table headers. All proposed mappings are editable."""
    if not sources or len(sources)!=len(roles):raise ValueError('需说明每个文件的来源类型')
    if len({s['name'].casefold() for s in sources})!=len(sources):raise ValueError('请区分不同来源的同名文件')
    if any(v not in ('geo','basis','combined','support') for v in roles):raise ValueError('无效资料角色')
    plan={'schema':MAP,'sources':[], 'bindings':[], 'issues':[]}
    blocked=plan['issues']
    for number,(src,role) in enumerate(zip(sources,roles),1):
        sid=f'S{number:02}'
        plan['sources'].append(dict(id=sid,name=src['name'],role=role,sha256=src['sha256']))
        if role=='support':continue
        def bind(key,r,u,where):
            plan['bindings'].append(dict(field=key,source=sid,loc=r['loc'],unit=u,unit_loc=where))
        for ident,group in rows(src).items():
            if not group:continue
            hdr=group[min(group)]
            if len(hdr)>64 or set(hdr)!=set(range(1,len(hdr)+1)):continue
            h=[hdr[i]['text'].strip() for i in range(1,len(hdr)+1)]
            fixed=h[:3]==['项目','记录值','单位']
            if not fixed and (not h or h[0] not in TABLES):continue
            try:
                for r in hdr.values():quote_value({},r)
            except ValueError as e:
                blocked.append(f'{sid} {ident} 表头应为直接证据，{e}');continue
            if not fixed and h!=headers(h[0]):
                blocked.append(f'{sid} {ident} 表头或单位与表 {h[0]} 不一致');continue
            previous=None; members=set();pidx=-1;idx=-1
            for rnum,cells in sorted(group.items()):
                if rnum==min(group) or not any(r['text'].strip() for r in cells.values()):continue
                if fixed:
                    if not cells.get(1,{}).get('text','').strip() in SINGULAR:continue
                    try:quote_value({},cells[1])
                    except ValueError as e:
                        blocked.append(f'{sid} {ident} 第 {rnum} 行字段名有误，{e}');continue
                    key=SINGULAR[cells[1]['text'].strip()]
                    if not cells.get(2,{}).get('text','').strip():continue
                    if 3 not in cells:
                        blocked.append(f'{sid} {ident} 第 {rnum} 行未给单位');continue
                    bind(key,cells[2],cells[3]['text'].strip(),cells[3]['loc'])
                    continue
                idx+=1
                if any(not cells.get(j,{}).get('text','').strip() for j in range(1,len(h)+1)) or max(cells)>len(h):
                    blocked.append(f'{sid} {ident} 第 {rnum} 行缺项或多列');continue
                try:
                    for c in cells.values():quote_value({},c)
                except ValueError as e:
                    blocked.append(f'{sid} {ident} 第 {rnum} 行有问题，{e}');continue
                # Point numbers follow the explicit ordering shown in the guide.
                n=idx if h[0]=='地表顶点' else idx+1
                if cells[1]['text'].strip()!=str(n):
                    blocked.append(f'{sid} {ident} 第 {rnum} 行序号需核对，期望 {n}')
                multi=h[0] in ('巷道中心线','采场轮廓')
                if multi:
                    groupkey=cells[2]['text'].strip()
                    attributes=tuple(cells[j]['text'].strip() for j in range(2,5 if h[0]=='采场轮廓' else 3))
                    if groupkey!=previous:
                        if groupkey in members:blocked.append(f'{sid} {ident} {groupkey} 未按同一对象连续给点')
                        members.add(groupkey);previous=groupkey;pidx=0;attr=attributes
                    else:
                        pidx+=1
                        if attr!=attributes:blocked.append(f'{sid} {ident} {groupkey} 同一对象参数有异')
                for j,k in enumerate(TABLES[h[0]],2):
                    if multi:
                        if k.count('#')==1 and pidx:continue
                        field=k.replace('#',str(len(members)-1),1).replace('#',str(pidx))
                    else:field=k.replace('#',str(idx))
                    bind(field,cells[j],FIELDS[k][2],hdr[j]['loc'])
    return plan

def insert(obj,k,v):
    path=k.split('.')
    for i,seg in enumerate(path):
        last=i+1==len(path)
        new=v if last else [] if path[i+1].isdigit() else {}
        if isinstance(obj,dict):
            if last and seg in obj:raise ValueError('字段重复 '+k)
            obj=obj.setdefault(seg,new)
        elif isinstance(obj,list):
            if not seg.isdigit() or int(seg)>=200000:raise ValueError('数组引用越界')
            j=int(seg)
            if j>len(obj)+10000:raise ValueError('数组编号跨度过大')
            if j>=len(obj):obj.extend([None]*(j+1-len(obj)))
            if obj[j] is None:obj[j]=new
            elif last:raise ValueError('数组字段重复 '+k)
            obj=obj[j]
        else:raise ValueError('字段类型冲突 '+k)
def quote_value(m,r):
    raw=r['text']
    if r.get('cell_type') in ('b','d','e') or r.get('numeric_format')=='review':
        raise ValueError('日期、逻辑值、错误值或存储量纲不明的格式需回原件核对')
    if r.get('merged') or r.get('revisions'):
        raise ValueError('合并续格或修订文字需另行核实')
    if 'formula' in r or r.get('formula_range'):
        raise ValueError('公式单元格需另行复核和显式数值依据，不能将缓存直接用于设计')
    if r.get('vMerge')=='continue' or r.get('hMerge')=='continue' or r.get('nested_tables'):
        raise ValueError('请定位实际有值的原表格或独立表格')
    if 'quote' in m:
        quote=m['quote']
        if not isinstance(quote,str) or not quote or raw.count(quote)!=1:
            raise ValueError('引文需在定位记录内唯一且完全匹配')
        raw=quote
        if 'start' in m or 'end' in m:
            start,end=m['start'],m['end']
            if type(start)!=int or type(end)!=int or not 0<=start<end<=len(raw):raise ValueError('引文下标无效')
            raw=raw[start:end]
    elif 'start' in m or 'end' in m:raise ValueError('截取前需提供唯一引文')
    return raw
def explicit_unit(value,text):
    """Do not infer m from km, % from ‰, tonnes from ten thousand tonnes, or length from m²."""
    want=canonical(value)
    joined=unicodedata.normalize('NFKC',str(text)).replace(' ','').replace('　','').strip()
    if canonical(joined)==want:return True
    forms={'m':'米','t':'吨','m2':'平方米','m3':'立方米','km2':'平方千米','ha':'公顷','万t/年':'万吨/年','t/年':'吨/年',
        '万t':'万吨','t/m3':'吨/立方米','°':'度','%':'百分数','元/t':'元/吨','天':'天/年'}
    candidates={unicodedata.normalize('NFKC',value).strip(),want}
    if want in forms:candidates.add(forms[want])
    # Numeric magnitude may immediately precede unit. Longer surrounding units may not.
    for u in candidates:
        if not u:continue
        if re.search(r'(?<![A-Za-z亿万千百十兆分微纳厘毫平立方/公元])'+re.escape(u)+r'(?![A-Za-z0-9/^年])',joined):return True
    return False

def adjacent_unit(loc,unitloc,unit,unit_record):
    """Only local evidence: same numeric phrase, column heading, or a row's own unit."""
    if loc==unitloc:return True
    def split(pos):
        hit=re.fullmatch(r'(T\d+)?R(\d+)C(\d+)',pos)
        if hit:return hit[1] or 'CSV',int(hit[2]),int(hit[3])
        hit=re.fullmatch(r'(S\d+)!([A-Z]+)(\d+)',pos)
        if hit:return hit[1],int(hit[3]),hit[2]
    value,heading=split(loc),split(unitloc)
    if value is None or heading is None or value[0]!=heading[0]:return False
    if value[2]==heading[2] and value[1]>heading[1]:return True
    return value[1]==heading[1] and canonical(unit_record['text'])==canonical(unit)

def numeric_full_entry(m,r,raw,unitloc):
    """Manual excerpts must cover a complete number. Units in prose must belong to that value."""
    if 'quote' not in m:return
    start=r['text'].index(m['quote'])+m.get('start',0)
    before=unicodedata.normalize('NFKC',r['text'][:start]).rstrip().replace('−','-')
    after=unicodedata.normalize('NFKC',r['text'][start+len(raw):]).lstrip().replace('−','-')
    if m['field']=='zmax' and re.search(r'\d\s*(?:m|米)\s*[~至到]\s*$',before):
        # A declared upper endpoint following a separately unit-labelled lower elevation.
        before=before[:-1]
    if re.search(r'(?:[+\-±.0-9负~至到×^÷—–＜＞<>≤≥≈]|[0-9][eE,])$',before) or re.match(r'(?:\d|[.,]\d|[eE][+-]?\d|[~至到×^÷—–])',after):
        raise ValueError('截取内容不是完整数值，需包括正负号、小数和指数，不得截取千分位的一部分')
    # Numbers in prose must be immediately followed by the declared unit, never borrow another value's unit.
    if unitloc==m['loc']:
        u=unicodedata.normalize('NFKC',m['unit']).replace(' ','')
        if not after.replace(' ','').startswith(u) or not explicit_unit(m['unit'],after.replace(' ','')[:len(u)+1]):
            raise ValueError('原文中数字后必须紧跟指定单位。需按出现位置核对量纲')
    elif after and re.match(r'[A-Za-z%‰°或万亿兆千百厘毫微分平方米立方吨元公天班个]',after):
        raise ValueError('原文数字后有疑似单位，请就近标注，不能借用其他量纲')

def check_plan(plan,sources,roles):
    if not isinstance(plan,dict) or set(plan)!={'schema','sources','bindings','issues'} or plan['schema']!=MAP:raise ValueError('不支持的映射结构')
    current=propose(sources,roles)
    if plan['sources']!=current['sources']:raise ValueError('文件名称、内容摘要、次序或角色有变，请重新提取并核对数据来源')
    if not isinstance(plan['issues'],list) or not all(isinstance(s,str) for s in plan['issues']) or not isinstance(plan['bindings'],list):raise ValueError('映射清单格式不符')
    # An automatically identified conflict cannot disappear merely by removing its issue string.
    errors=list(dict.fromkeys(current['issues']+plan['issues']))
    notices=[]
    index={a['id']:{r['loc']:r for r in s['records']} for a,s in zip(plan['sources'],sources)}
    rs={a['id']:a['role'] for a in plan['sources']}
    spec={'schema':VER}
    trail=[]
    auto={tuple(m[k] for k in ('source','loc','field','unit')):m['unit_loc'] for m in current['bindings']}
    seen=set()
    for i,m in enumerate(plan['bindings'],1):
        try:
            if not isinstance(m,dict) or set(m)-set('field source loc quote start end unit unit_loc note'.split()):raise ValueError('无效映射键')
            k=m['field'];pat=identify(k);source=m['source'];loc=m['loc'];unit=m['unit']
            if not isinstance(unit,str) or not unit:raise ValueError('请提供单位')
            if rs[source] not in (FIELDS[pat][0],'combined'):raise ValueError('来源类型不匹配 '+k)
            if k in seen:raise ValueError('重复来源或值，需先核对 '+k)
            r=index[source][loc];raw=quote_value(m,r)
            percent_cell=r.get('numeric_format')=='percent'
            if percent_cell and (canonical(unit) not in ('%','小数') or 'quote' in m):
                raise ValueError('百分比格式须以完整原数值引用，表头或单位栏须注明 % 或小数')
            v=cook(pat,raw,'小数' if percent_cell else unit)
            if not isinstance(m.get('note',''),str):raise ValueError('出处说明应为文本')
            auto_bind=(source,loc,k,unit) in auto
            if auto_bind and 'quote' in m:raise ValueError('不能截短自动识别的原件数值或字段')
            unitloc=m.get('unit_loc','')
            if auto_bind and auto[(source,loc,k,unit)]!=unitloc:raise ValueError('单位位置与原表不符')
            if not auto_bind:
                if not m.get('note','').strip():raise ValueError('人工映射请记录取值、单位和选用理由')
                if unit not in ('文本','序列'):
                    numeric_full_entry(m,r,raw,unitloc)
                    if not unitloc or not adjacent_unit(loc,unitloc,unit,index[source][unitloc]):
                        raise ValueError('异位单位须在同表同列上方或同行独立单位格，不得借用其他列或其他段落')
                    if not explicit_unit(unit,quote_value({},index[source][unitloc])):
                        raise ValueError('请用 unit_loc 定位明示原始单位的记录')
            elif unitloc:
                if unitloc not in index[source]:raise ValueError('缺少单位记录')
                quote_value({},index[source][unitloc])
            if percent_cell:
                msg='工作表百分比格式按原始比例读取。已核对表示单位并仅换算一次。'
                if msg not in notices:notices.append(msg)
            seen.add(k)
            insert(spec,k,v)
            trail.append(dict(field=k,title=FIELDS[pat][1],source=source,loc=loc,raw=raw,unit=unit,
                              unit_loc=unitloc,value=v,target_unit=FIELDS[pat][2],
                              note=(m.get('note','')+(' 工作表百分比格式，原值为小数比例。' if percent_cell else '')).strip(),
                              method='表头匹配' if auto_bind else '指定映射'))
        except (ValueError,TypeError,AttributeError,KeyError,IndexError) as e:
            errors.append(f'第 {i} 条映射 {e}')
    unused=set(auto)-{(m['source'],m['loc'],m['field'],m['unit']) for m in trail}
    if unused:
        for s,l,k,u in sorted(unused):
            errors.append(f'已识别字段未采用或单位有变化 {s} {l} {k}，请核对冲突并另附订正版')
    if any(r['method']=='指定映射' for r in trail):notices.append('存在按原文片段定位的字段，须核对前后文。')
    def gaps(obj,path):
        if obj is None:errors.append('编号不连续 '+path)
        elif isinstance(obj,dict):
            for k,v in obj.items():gaps(v,path+'.'+k)
        elif isinstance(obj,list):
            for k,v in enumerate(obj):gaps(v,path+'.'+str(k))
    gaps(spec,'')
    return spec,trail,errors,notices


MANDATORY=('name crs z_datum zmin zmax basis.mineral basis.component basis.grade_basis basis.model_date basis.model_scope '
           'basis.model_ore_t basis.model_grade_pct boundary blocks mode site.mine site.mineral site.crs site.z_datum '
           'site.asof site.revision site.method site.mix production.ore_per_year_t production.recovery production.dilution '
           'production.workdays production.cutoff_pct production.categories production.order').split()
SUBJECTS=('basis.exploration basis.geology basis.water basis.rock basis.environment basis.area_m2 basis.model_waste_t '
          'site.permit site.rock site.water site.safety site.transport site.land site.disposal site.product site.environment '
          'site.power site.supply site.closure site.phasing site.staff site.freight site.available_units site.haul_t '
          'site.trips site.shifts site.availability site.plant_capacity_tpy site.yield_rate site.dump_m3 site.swell '
          'economics.price_yuan_t economics.cost_yuan_t economics.waste_yuan_t economics.fixed_yuan_y economics.capex_yuan').split()
def field(spec,k):
    cur=spec
    for key in k.split('.'):
        if not isinstance(cur,dict):return None
        cur=cur.get(key)
    return cur
def title(k):
    other={'boundary':'矿权水平多边形','blocks':'带空间位置的矿岩块体表','open.bottom':'坑底边界','open.road':'道路控制点',
           'open.terrain':'地形顶点与三角网','underground.levels':'中段标高','underground.access':'开拓中心线',
           'underground.drifts':'分层巷道中心线','underground.stopes':'采场轮廓及标高'}
    return FIELDS[k][1] if k in FIELDS else other.get(k,k)
def inspect_spec(s):
    errors=[]; advisory=[]; verified={}
    required=list(MANDATORY);extras=list(SUBJECTS)
    if s.get('mode')=='open':
        required.extend('open.'+q for q in 'bottom floor_z height benches berm face_deg road road_width max_grade_pct'.split())
        extras.append('open.terrain')
        if s.get('underground'):errors.append('单次计算只采用一种开采方式，请拆分地下工作区')
    elif s.get('mode')=='underground':
        required.extend('underground.'+q for q in 'width height levels access drifts stopes'.split())
        extras.append('site.ventilation')
        if any(q!='terrain' for q in s.get('open',{})):errors.append('单次计算只采用一种开采方式，请拆分露天工作区')
    missing=[k for k in required if field(s,k) is None]
    supplement=[k for k in extras if field(s,k) is None]
    errors.extend('缺少 '+title(k) for k in missing)
    for a,b in [('name','site.mine'),('basis.mineral','site.mineral'),('crs','site.crs'),('z_datum','site.z_datum'),('basis.model_date','site.asof')]:
        v1,v2=field(s,a),field(s,b)
        if v1 is not None and v2 is not None:
            if v1!=v2:errors.append(title(a)+'与'+title(b)+'不一致')
            else:verified[a]=v1
    if 'boundary' in s:
        try:
            _,area=valid_ring(s['boundary'])
            verified['area_m2']=area
            reference=field(s,'basis.area_m2')
            if reference is not None:
                verified['area_difference_m2']=area-reference
                if reference<=0:errors.append('矿权面积必须为正数')
                elif not math.isclose(area,reference,abs_tol=1e-5,rel_tol=1e-10):
                    advisory.append('登记面积与坐标面积有差，检查单位和显示精度，不据此伸缩边界')
        except (ValueError,KeyError,TypeError,IndexError) as e:errors.append('矿界 '+str(e))
    if s.get('blocks'):
        try:
            blocks=s['blocks']; expect={k.split('.')[-1] for k in TABLES['矿岩块段']}
            for i,b in enumerate(blocks):
                if not isinstance(b,dict) or set(b)!=expect:raise ValueError(f'第 {i+1} 块字段不齐')
                if min(b[k] for k in ('dx','dy','dz','density'))<=0 or not 0<=b['grade_pct']<=100:
                    raise ValueError('块尺寸、品位或密度异常 '+b['id'])
            def tonnes(b):return b['dx']*b['dy']*b['dz']*b['density']
            ore=[b for b in blocks if b['material']=='ore']
            ton=math.fsum(tonnes(b) for b in ore)
            waste=math.fsum(tonnes(b) for b in blocks if b['material']=='waste')
            if ton<=0:raise ValueError('原模型内无正矿量的矿块')
            grade=math.fsum(tonnes(b)*b['grade_pct'] for b in ore)/ton
            for key,n in [('model_ore_t',ton),('model_grade_pct',grade),('model_waste_t',waste)]:
                stated=field(s,'basis.'+key)
                verified[key]=n
                if stated is not None:
                    verified[key+'_difference']=n-stated
                    if not math.isclose(n,stated,rel_tol=1e-8,abs_tol=1e-6):
                        errors.append(f'{title("basis."+key)} 与块表复算不符，原值 {stated:g}，复算 {n:.12g}。请查统计范围、类别、密度与未舍入明细')
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:errors.append('原始块表 '+str(e))
    site=s.get('site',{})
    for k in ['haul_t','trips','shifts','availability','available_units','plant_capacity_tpy','yield_rate','dump_m3','swell']:
        if k in site and (not site[k]>0 or k in ('availability','yield_rate') and site[k]>1):
            errors.append('参数范围错误 '+title('site.'+k))
    if 'access_limit_pct' in site and site['access_limit_pct']<0:errors.append('开拓中心线坡度核对值不得为负')
    if 'swell' in site and site['swell']<1:advisory.append('松散系数小于 1，请核实原状与松散体积定义')
    if 'shifts' in site and site['shifts']>24:advisory.append('日班数异常，请核对班次定义')
    prod=s.get('production',{})
    if s.get('mode')=='open' and prod.get('order') and field(s,'open.benches'):
        n=field(s,'open.benches')
        if n>10000:errors.append('台阶数量异常')
        elif prod['order']!=[f'B{i:02}' for i in range(n,0,-1)]:
            errors.append('本工具仅支持露天台阶按标高从上到下分组。若采用分区接续方案，请另行核准顺序与前置关系')
    if prod.get('dilution',0)>0 and 'mix' in site:
        text=canonical(site['mix'])
        zero=re.search(r'(?:零品位|品位(?:为|按|取)?(?:零|0(?:[.]0+)?%?)(?![.0-9]))',text)
        extra=re.search(r'外部|模型外|另列|另设|独立来源|单独来源|界外',text)
        bad=re.search(r'非零|不按零|不是零|不来自外部|并非外部|无外部|未确定|未知|所列废石中扣减|品位(?:为|按|取)?0[.][0-9]*[1-9]|(?:全部|均)?来自(?:模型内|已列|所列)|品位(?:为|按|取)?[1-9][0-9.]*%',text)
        negated=re.search(r'(?:无|没有|未见|缺少|并非|不属|暂缺|不具备|未提供|尚无|不再|暂不|不采用|不含)[^，。；、]{0,12}(?:外部|零品位|模型外|独立来源|单独来源|界外)|(?:外部|零品位|模型外).{0,8}(?:缺失|待核|不明|无依据|不确定|未核实|不成立)',text)
        if not (zero and extra) or bad or negated:
            errors.append('混入物须有独立于所列废石的外部零品位来源依据，其他口径需单独核算')
        else:advisory.append('需人工复核混入物确为外部零品位物料，与已列废石无重复。')
    if s.get('economics') and 'product' in site:
        text=canonical(site['product'])
        direct=re.search(r'混合矿(?:为|是|直接|作为|的|按吨|每吨|采用)?(?:计价|结算|定价|售价|单价|价格|出售|销售)',text)
        other=re.search(r'(?:精矿|成品|金属量|金属含量|原矿|荒料)[^，。；]{0,10}(?:结算|定价|单价|售价|计价|价格)|(?:结算|计价|定价)[^，。；]{0,8}(?:精矿|成品|原矿|金属量|荒料)|(?:并非|不以|不能按|未按|不是按|并未按)[^，。；]{0,4}混合矿',text)
        if not direct or other or re.search(r'(?:精矿|成品|原矿|金属量)(?:为|作|作为|按)?(?:计价|单价|售价|价格)|混合矿不计价|不按混合矿',text):
            errors.append('费用模块只支持按混合矿计价。请复核产品与加工依据和计价对象')
        else:advisory.append('收入按采出混合矿计价，需复核销售品种、价格口径及费用边界。')
    for k in required:
        v=field(s,k)
        if isinstance(v,str) and v.strip() in ('待定','待核','无','未知','缺','暂无','待补','N/A','-','—','?','？'):
            errors.append('必要依据不明确 '+title(k))
    return dict(errors=errors,notices=advisory,missing=missing,supplement=supplement,verified=verified)

def safe_cell(x):
    if isinstance(x,list):x='、'.join(map(str,x))
    if isinstance(x,str) and (x.lstrip().startswith(('=','+','-','@','＝','＋','－','＠')) or x[:1] in ('\t','\n','\r')):
        return "'"+x
    return x
def csv_write(path,table):
    with Path(path).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        for row in table:w.writerow([safe_cell(x) for x in row])
def json_write(path,v):
    with Path(path).open('x',encoding='utf8') as f:
        json.dump(v,f,ensure_ascii=False,allow_nan=False,indent=2)
def export_evidence(out,plan,trail,report,spec):
    json_write(out/'mapping.json',plan)
    json_write(out/'evidence.json',trail)
    json_write(out/'audit.json',report)
    json_write(out/'design.json',spec)
    csv_write(out/'字段出处.csv',[['字段','用途','资料号','定位','原文取值','原始单位','单位位置','计算值','计算单位','方式','说明']]+
              [[r[k] for k in ('field','title','source','loc','raw','unit','unit_loc','value','target_unit','method','note')] for r in trail])
    csv_write(out/'资料清单.csv',[['资料号','来源文件','用途','SHA-256']]+
              [[s[k] for k in ('id','name','role','sha256')] for s in plan['sources']])
    csv_write(out/'问题清单.csv',[['分类','问题或补充资料']]+[['暂停计算',v] for v in report['errors']]+
              [['请复核',v] for v in report['notices']]+[['待补专题',title(k)] for k in report['supplement']])

