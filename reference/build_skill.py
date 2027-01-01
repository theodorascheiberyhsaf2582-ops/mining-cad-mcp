"""Render and check the read-only drafting skill using the pinned public data.

Default: reproduce all cards in memory and compare to the committed files.
--cards writes a new directory for review. --zip packs only verified text files.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAME = "mine-drawing-standards"
KIT = HERE / NAME
AI = HERE / "ai"
CODE = "2.9.16-r14"
VERSION = "2027.01.01.4"
BASE = "https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/reference/ai/"
sys.path[:0] = [str(ROOT/"skills/mining-cad/scripts"),str(ROOT/"skills/3dmine-control/scripts")]
from cad_ai import process


def require(value, why):
    if not value:
        raise ValueError(why)


def load(path):
    return json.loads(path.read_bytes())


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",",":"), allow_nan=False)


def line(values):
    return " ".join(map(str,values))


def block(obj):
    return ["```json", json.dumps(obj, ensure_ascii=False, indent=2), "```"]


def finish(lines):
    return ("\n".join(lines).strip()+"\n").encode("utf-8")


def example(code):
    # Independent synthetic examples, never templates applied to a live drawing.
    demos = {
        "OP-01": ("采场境界深蓝", "layers", {"PIT_RIM":{"color":"#17436b"}}),
        "OP-02": ("台阶线加粗", "layers", {"PIT_SEC_BENCH":{"width":70}}),
        "UG-01": ("深青单框", "frame", {"color":"#14635a","width":50}),
        "UG-02": ("突出所选巷道", "layers", {"FOCUS_AXIS":{"color":"#843681","width":80}}),
        "UG-03": ("青蓝菱形点", "layers", {"SECTION_POINT":{"color":"#124878","fill":"#c5f3ee","point":120,"symbol":"diamond"}}),
        "UG-04": ("紫色风门", "legend", {"items":{"VENT_DOOR":{"color":"#5b2178","width":70,"sync":True}}}),
        "RD-01": ("路线中线颜色", "layers", {"ALIGNMENT":{"color":"#944119"}}),
        "RD-02": ("深青双框", "frame", {"border":"double","color":"#156c69","width":50}),
        "RD-03": ("纵断面地面线", "layers", {"PROFILE_GROUND":{"color":"#145351"}}),
        "REPORT": ("图框深灰", "frame", {"color":"#344551"}),
    }
    name,scope,data=demos[code]
    return dict(schema="mining-cad-preset/1",scope=scope,name=name,data=data)


def assess(page, preset):
    result = process("cad_style_assess",dict(check_json=compact(page),preset_json=compact(preset)))
    require(result.get("ok") and result.get("applicable") and result["sheet"]==page["sheet"],
            "示例不适用于该虚构图页")
    return result


def source_links(r, sources):
    title = r["source"]
    item = sources[title]
    refs = item.get("references",[])
    route = []
    if title=="GB 50162-92":
        prefixes = re.findall(r"(?<![\d.])([23]\.\d+)(?=\.|$)", r["clause"])
        route = [v for v in refs if v["clause"].split()[0] in prefixes]
        if r["id"]=="road-pens":
            route += [v for v in refs if v["clause"]=="表 2.4.2"]
    elif title=="GB 16423-2020":
        route = [v for v in refs if r["clause"] in v["clause"]]
    elif r["id"]=="vent-current":
        route = [v for v in refs if "7.4" in v["clause"]]
    elif r["id"]=="vent-door-type":
        route = [v for v in refs if "4.0.6" in v["clause"]]
    elif r["id"] in ("mine-size","mine-index"):
        route = [v for v in refs if "节选" in v["clause"] or "预览" in v["clause"]]
    link = (route[0] if route else item)["url"]
    also = "".join(f' [另见 {v["clause"]}]({v["url"]})' for v in route[1:])
    return f'[{title} · {r["clause"]}]({link}){also}'


def rules_table(rule):
    result = ["## 图纸依据", "",
              "下表是核对摘要。题录和目录用于定位，不能据此推定图符尺寸或强制数值。"
              "条文选读和公示案例要回正式文本核对版本和适用条件。默认值和教学样式属于工作台。", "",
              "| 核查项 | 依据 | 核对深度 | 怎样核 |", "| --- | --- | --- | --- |"]
    priority = {"标准题录":3,"目录定位":2,"政府公示案例":1}
    for r in sorted(rule["rules"],key=lambda r:priority.get(r["evidence"],0)):
        result.append(f'| {r["title"]} | {source_links(r,rule["sources"])} | {r["evidence"]} | {r["text"]} |')
    return result


def map_fields(rules, editable, scopes):
    labels = rules["labels"]
    answer = ["## 选对象", "",
              "先按当前图页的 `editable` 核实字段。图层、图框和图例各用一份样式。"
              "只有示例时可给待试方案，别把示例里的可选字段当作本页实测结果。","",
              "| 分组 | 对象键 | 名称 | 虚构样页的可调字段 |","| --- | --- | --- | --- |"]
    def row(group,key,label,fields):
        value = "`"+line(sorted(fields))+"`" if fields else "本例未列，查实际页"
        answer.append(f"| {group} | `{key}` | {label} | {value} |")
    row("图框","frame","直接写入 data",editable["frame"]["fields"])
    if "legend" in scopes:
        row("图例","legend","直接写入 data",editable["legend"]["fields"])
        for key in rules["legend_keys"]:
            item = editable["legend"]["items"].get(key,{})
            row("图例项",key,labels[key],item.get("fields",[]))
    for key in rules["layer_keys"]:
        item = editable["layers"].get(key,{})
        row("图层",key,labels[key],item.get("base",{}))
    answer += ["", "- 图层用 `scope=layers`，修改 `data.图层键.字段`。图框用 `scope=frame`，修改 `data.字段`。"]
    if "legend" in scopes:
        answer += ["- 图例用 `scope=legend`。整组修改 `data.字段`，单项修改 `data.items.图例键.字段`。",
                   "- `sync` 省略时保留原联动。true 让该图例明确设置的画笔接管相应主图，false 会解除接管。"
                   "只改图例前先查原状态。解除已有联动也可能改变主图。"]
    else:
        answer += ["- 本图种没有独立图例。断面轮廓和测点通过对应图层调整。"]
    v = editable["values"]
    sizes = editable["size_max"]
    answer += [
        "- 颜色为小写 `#rrggbb`。`width` 单位为 0.01 mm，0.70 mm 写 70。可选 `"+line(v["width"])+"`。",
        "- `dash` 的 `solid dash dot axis` 依次表示实线、虚线、点线、点划线。"
        "`weight` 选 `bold regular`。`size` 是字高百分比，可选 `"+
        line(i for i in v["size"] if i <= sizes["default"])+"`。"]
    if "legend" in scopes and sizes["legend_item"]>sizes["default"]:
        answer += ["- 单个原生图例条目的字号还可选 `"+
                   line(i for i in v["size"] if sizes["default"]<i<=sizes["legend_item"])+"`。"]
    if rules["symbol_layers"] or rules["symbol_legends"]:
        answer += ["- 只有实际页列出字段的点样可换形。`symbol` 选 `"+line(v["symbol"])+"`，`point` 是百分比，可选 `"+line(v["point"])+"`。"]
    if "border" in editable["frame"]["fields"]:
        answer += ["- 图框 `border` 选 `"+line(v["border"])+"`，依次为单框、双框和角标。"]
    if "sample" in editable["legend"]["fields"]:
        answer += ["- 图例线样长度 `sample` 选 `"+line(v["sample"])+"`。"]
    limits = editable["text_limits"]
    permitted = set(editable["frame"]["fields"]) | set(editable["legend"]["fields"])
    if "legend" in scopes:
        permitted.add("label")
    if permitted & limits.keys():
        answer.append("- 文字长度上限为 "+ "、".join(f"`{k}` {n} 字" for k,n in limits.items() if k in permitted)+"。实际排版仍需看图。")
    if "legend" in scopes:
        answer += ["", "### 本例的图例联动", "",
                   "只改图例又要主图保持原样时，先查原同步状态、已设字段及接管前的画笔。"
                   "如果维持和解除联动都会改变主图，说明两者的差异，暂不交回会改主图的样式。"
                   "图层由多个设施共用时，整层补色也可能影响其他设施。","",
                   "| 图例项 | 可能联动的主图层 | 关联画笔 |","| --- | --- | --- |"]
        for key,it in editable["legend"]["items"].items():
            count=0
            for layer,info in editable["layers"].items():
                fields=set(info.get("bindings",{}).get(key,[])).intersection(it["fields"])
                if not fields or "sync" not in it["fields"]:
                    continue
                answer.append(f'| `{key}` | `{layer}` | `{line(sorted(fields))}` |')
                count+=1
            if not count:
                answer.append(f'| `{key}` | 此页未见可联动主图层 | 另查本组其他页 |')
        answer += ["","表中仅为虚构单页能关联的字段。实际接管查图层的 `overrides` 和图例的 `controls`。"
                   "用逐页影响检查其他页，尤其留意缺测标注和只出现图例的页面。"]
    return answer


def card(code, route, proof):
    rules = load(AI/route["rules"])
    page = load(AI/route["check"])
    require(rules["sheet"]==page["sheet"]==code and page["version"]==rules["version"]==VERSION,code)
    preset = example(code)
    check = assess(page,preset)
    scopes = route["schemas"]
    require(rules==process("cad_standards",dict(sheet=code)), "图种规则已变，请重建制图目录")
    for k, path in scopes.items():
        schema=process("cad_standards",dict(sheet=code,schema_scope=k))
        require(load(AI/path)==schema,path)
        narrow=process("cad_standards",dict(sheet=code,schema_scope=k,check_json=compact(page)))
        data=narrow["properties"]["data"]["properties"]
        ed=page["editable"]
        if k=="frame":
            require(sorted(data)==sorted(ed[k]["fields"]),code+" 图框")
        elif k=="legend":
            require(sorted(data)==sorted(ed[k]["fields"]),code+" 图例")
            for key,item in ed[k]["items"].items():
                require(sorted(data["items"]["properties"][key]["properties"])==sorted(item["fields"]),key)
        else:
            for key,item in ed[k].items():
                require(sorted(data[key]["properties"])==sorted(item["base"]),key)
    legend={"layers":"图层","frame":"图框","legend":"图例"}
    links = " · ".join(f'[{legend[k]}结构]({BASE+v})' for k,v in scopes.items())
    body = [f'# {code}　{rules["label"]}', "",
            f'矿山工作台 {CODE}　·　制图资料 {VERSION}　·　{rules["scope"]}', "",
            "## 给助手的任务", "",
            "按用户指定的对象和用途核对。只查依据时，列出适用条款和仍需核实的证据。"
            "需要试样式时，按本页可调字段，仅写用户指定的变更。"
            "不要把样式用于改工程数据、代替签字或判定工程合规。", "",
            f'[图种规则]({BASE+route["rules"]}) · [虚构核对表]({BASE+route["check"]}) · {links}', "",
            "## 试一份样式","",
            "以下 JSON 用同版虚构彩色样页核对过。只展示写法。实际使用时为样式取 1 至 40 字的简短名称，"
            "避免路径符号。只修改有依据且用户指定的字段，未改的字段应省略。用户要求直接导入时，每次交回一个完整 JSON 对象，不附带说明文字。","",
            *block(preset),""]
    if any("approximate" in v["flags"] for v in check["changes"]):
        body += ["原始笔画有近似档。即使填写与控件相同的数值，也可能改变纸面。请核 `paper`、`dxf` 和 `original`。",""]
    if check["legend_effects"]:
        affected = sorted({x["layer"] for x in check["legend_effects"]})
        body += ["本例显式开启联动，影响图层 `"+line(affected)+"`。"
                 "按字段核查接管范围。图例改色不会改变风门类别、风量和状态。",""]
    body += ["在「CAD 出图 → 出图核对 → 试用样式」中比较当前图面和试用图面。分开核对主图、图例、图框及灰度。"
             "试用未执行时保留待核说明。用户要求另存时才按已核对的样式保存。","",
             *map_fields(rules,page["editable"],scopes),"",*rules_table(rules),"",
             "## 黑白试笔","",
             f'默认虚构试笔册 P-{proof["p_page"]:02d} 有 {proof["samples"]} 支可分离的笔样，'
             f'{len(proof["shifted"])} 支的 PDF 纸面值和 DXF 档位不同。实际出图需复核设备、打印样式和图层覆盖。']
    for group in proof["same_gray_cad"]:
        body.append(f'- 本例 {group["tag"]} 组的 `{line(group["keys"])}` 黑白 CAD 笔样相同。'
                    '还要看完整图符、相对位置及方向。')
    body += ["","规则只作定位和核对。当前图纸需核版本、设计阶段、现场记录和适用范围。"
             "使用真图时尽量只提供本次必要的字段，不随核对要求发送完整工程。"]
    return finish(body)


def coal_note():
    code="GB/T 50593-2010"
    sources=load(ROOT/"skills/mining-cad/scripts/cad_standards.json")["sources"]
    entry=sources[code]
    return (f'另行选标时可查 [{code}《{entry["label"]}》]({entry["url"]})'
            '及[发布公告](https://www.chinabuilding.com.cn/article-1068.html)。'
            +entry["scope"]+"本清单不覆盖煤矿图件。")


def register():
    basis=load(HERE/"register/basis.json")
    sample=load(HERE/"register/example-brief.json")
    require(sample["schema"]=="mining-drawing-register-brief/1" and basis["revision"]==sample["basis"],
            "现状图清单版本不符")
    result=["# 现状图盘点","",
            f'矿山工作台　·　清单 {basis["revision"]}　·　{basis["scope"]}',"",basis["limits"],"",coal_note(),"",
            "收到 `mining-drawing-register-brief/1` 时先看矿种、阶段、井巷专项范围和 `reportedMissing`。"
            "分别列明已明确缺图的分项、收图待查、图上标注待查、签认待查和系统填报待查。"
            "只在有相应记录时陈述事实。", "",sample["evidencePolicy"],"",basis["partPolicy"],"",
            "## 适用情境",""]
    for key,context in basis["contexts"].items():
        who = context["label"] if key=="open" else "地下 · "+context["label"]
        result.append(f'- **{who}**　{context["timing"]}　`{line(context["refs"])}`')
    result += ["",basis["ventScope"],"",basis["timingNote"],"",basis["filing"],""]
    for key,title in [("open","露天图件"),("underground","地下图件"),("marking","地下图上标注"),("vent","全矿通风图标注")]:
        result += ["## "+title,"","| 编号 | 内容 | 怎么查 | 依据键 |","| --- | --- | --- | --- |"]
        for item in basis["groups"][key]:
            label=item["name"]
            if "parts" in item:
                label += "（"+"、".join(v["id"]+" "+v["name"] for v in item["parts"])+"）"
            result.append(f'| {item["id"]} | {label} | {item["hint"]} | {line(item["refs"])} |')
        result.append("")
    result+=["## 核对依据",""]
    for key,item in basis["sources"].items():
        result.append(f'- `{key}` [{item["code"]} · {item["clause"]}]({item["url"]})　{item["title"]}')
    result += ["","## 需要另核",""]+["- "+t for t in basis["cautions"]]
    return finish(result)


def review():
    packet=load(HERE/"proof/example-brief.json")
    preset=load(HERE/"proof/wind-widths.json")
    page=load(AI/"checks/UG-04.json")
    proof=assess(page,preset)
    require(packet["schema"]=="mining-cad-pen-brief/1" and packet["version"]==VERSION and
            packet["count"]==2 and len(proof["legend_effects"])>0,"试笔示例已变")
    impact=load(AI/"impact/result.json")
    require(impact["columns"]==["drawing","legend","frame"] and
            [x["color"] for x in impact["rows"]]==[[0,1,0],[2,1,0]] and
            all(not any(x["mono"]) for x in impact["rows"]), "逐页影响示例已变")
    return finish(["# 试笔和影响范围","",
        f"矿山工作台 {CODE}　·　制图资料 {VERSION}。以下均为虚构教学数据。", "",
        "## 先认输入", "",
        "| schema | 适合做什么 | 不能据此推断什么 |","| --- | --- | --- |",
        "| mining-cad-check/1 | 读取本页 editable 的对象和字段，核对单份预设 | 其他页也有该对象 |",
        "| mining-cad-pen-brief/1 | 核对选中的纸面笔样、换档和联动 | 真实坐标、完整图符和其他组员 |",
        "| mining-cad-impact/1 | 定位同图种受影响的页码和分区 | 某一图元的位置或资料是否齐备 |",
        "| mining-cad-preset/1 | 在试用样式中导入一组差异 | 已经应用或已保存 |","",
        "## 先看笔，再看图", "",
        "`width_mm` 是 PDF 纸面值，`cad_mm` 是 DXF 线宽档。预设 `width` 用 0.01 mm 的整数档，"
        "从 `preset.widths` 中选。`color` 是原色，`gray` 是工作台黑白输出。"
        "`dash_mm` 是纸面节距。核对表的 `dxf_mixed` 或 `mixed` 若列出多值，不能选第一项代表整层。"
        "控件可能近似原线宽，检查 `original`、`paper` 和 `dxf`。", "",
        "`same_gray_cad` 同字母仅在同张核对表里比较。相同的笔样仍可能画出不同箭头和线形。"
        "筛选、点选或跳过多值记录都会使输入不完整。黑白同组可以提醒试印，不能据此判定工程合规。", "",
        "## 核图例联动", "",
        "`legend_bindings` 列出可能接管当前图层的图例和字段。`sync` 为 null 时原设置未指定，"
        "false 表示明确关闭，true 表示开启。`explicit` 是图例自己已设置的笔画，`applies` 按字段列出主图接管范围。"
        "all 为相关图例合计覆盖该字段，partial 表示部分覆盖。同一图例可能关联多个图层。"
        "需要完整范围时回查整页 `overrides` 和图例 `controls`。", "",
        "用户只改图例时，先核之前是否联动。已开启时，继续改色和关闭联动都可能改变主图。"
        "若要求主图保留原貌，应说明冲突并分别比较复原方案，不把 `sync:false` 当作保留当前主图的保证。", "",
        "例如四类设施共用虚构风图的 `VENT_ANCHOR`。整层补回风门原色可能同时改掉风窗等设施的定位点。"
        "若无法满足主图保持原样，先说明影响，不擅自改共享图层。只想保留原同步设置时，省略 `sync`。不要把摘要中的 null 填入样式。"
        "需要明确开启或关闭联动时，只给支持该字段的图例项传布尔值。", "",
        "### 两支风向笔样", "",
        "| 图层 | PDF 毫米 | CAD 毫米 | 黑白色 |","| --- | --- | --- | --- |",
        *[f'| {s["key"]} | {s["width_mm"]:.2f} | {s["cad_mm"]:.2f} | {s["gray"]} |' for s in packet["samples"]],
        "", "虚构练习只要求改变正反风向笔宽，并让相应图例与主图联动。回传的试用样式如下。", "",
        *block(preset),"", "本例保留原色和箭头。风向、风量和风阻由工程资料决定。"
        "局部试印不能替代全矿通风系统图或求解记录。", "",
        "## 比较相邻图页","",
        "按 `columns` 指定的顺序读取每行，`number` 是原册页码。`color` 与 `mono` 分开列出。"
        "只覆盖对应图种。不要把数值当成图纸数量或变更的工程量。", "",
        *block(impact),"",
        "同一项图例改色在第 1 页只影响一处图例，第 2 页还影响两处主图。"
        "两页的灰度均无变化。只看第 1 页或只看灰度都会漏掉主图影响。", "",
        "## 实际试用","",
        "若有同版工具，用 `cad_standards` 查适用范围。传入 `sheet`、`schema_scope` 和本页 `check_json`"
        " 可收窄结构，图层或图例可再传 `object_key`。用 `cad_style_assess` 传入字符串格式的 "
        "`check_json` 及 `preset_json` 复核。需要看当前样式库差异时可运行 `cad_style_preview`。", "",
        "没有工具时明确标记为待试。在「试用样式 → 对照图面 → 逐页影响」查看非零页，回到对应页核实际位置。"
        "若要送打印，先用 A3 横向实际大小量 100 mm 双向标尺，再看线宽、标注、遮挡和打印样式。"])


def cards():
    ai=load(AI/"index.json")
    pens=load(HERE/"proof/index.json")
    require(ai["workbench"]==CODE and ai["version"]==pens["version"]==VERSION and
            pens["synthetic"] and set(ai["sheets"])==set(pens["sheets"]), "索引版本不一致")
    return {**{k+".md":card(k,v,pens["sheets"][k]) for k,v in ai["sheets"].items()},
            "register.md":register(),"review.md":review()}


def contents():
    data={"references/"+k:v for k,v in cards().items()}
    for key in ("agents/openai.yaml","SKILL.md"):
        data[key]=(KIT/key).read_bytes()
    require((KIT/"SKILL.md").read_text(encoding="utf8").startswith("---\nname: "+NAME+"\ndescription: "),
            "技能名称已变")
    for p in KIT.rglob("*"):
        require(not p.is_symlink() and not getattr(p,"is_junction",lambda:False)(), "技能目录含链接")
        if p.is_file():
            rel=p.relative_to(KIT).as_posix()
            require(rel in data and p.read_bytes()==data[rel], "未核实的文件或内容变化 "+rel)
    for name,raw in data.items():
        text=raw.decode("utf8")
        require((KIT/name).is_file() and b"\r" not in raw and b"\x00" not in raw, name)
        require(len(raw)<26000 and not re.search(r"(?i)(?:[a-z]:[\\/](?!/)|[\\/]users[\\/]|TODO|PLACEHOLDER)",text),name)
        if name.startswith("references/"):
            require("("+name+")" in data["SKILL.md"].decode(),"缺少说明入口 "+name)
        for link in re.findall(r"\]\(([^)]+)\)",text):
            require(link.startswith("https://") or link in data, "未收录的引用 "+link)
    return data


def archive(data):
    buf=BytesIO()
    with ZipFile(buf,"w") as z:
        for k,raw in sorted(data.items()):
            h=ZipInfo(NAME+"/"+k,(2027,1,1,0,0,0))
            h.create_system=0
            z.writestr(h,raw,compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(buf) as z:
        require(not z.testzip() and len(z.namelist())==len(data) and
                all(z.read(NAME+"/"+k)==v for k,v in data.items()),"解压回读不一致")
    return buf.getvalue()


def main():
    ap=argparse.ArgumentParser(description="复核、导出只含公开文字的矿山制图技能。")
    options=ap.add_mutually_exclusive_group()
    options.add_argument("--cards",type=Path,help="生成新的对照目录供审核")
    options.add_argument("--zip",type=Path,help="写入尚不存在的新压缩文件")
    args=ap.parse_args()
    if args.cards:
        data=cards()
        args.cards.mkdir()
        for k,raw in data.items():
            with (args.cards/k).open("xb") as f:
                f.write(raw)
        print("已生成",len(data),"份说明。请核对后再发布。")
        return
    data=contents()
    print("已核对",len(data),"份纯文本文件。")
    if args.zip:
        require(args.zip.suffix.lower()==".zip","请使用 .zip 文件名")
        raw=archive(data)
        with args.zip.open("xb") as f:
            f.write(raw)
        require(args.zip.read_bytes()==raw,"文件落盘不一致")
        print("ZIP SHA-256",sha256(raw).hexdigest())


if __name__=="__main__":
    main()
