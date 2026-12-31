"""Opt-in synthetic UG-04 width example. No project, solver or style library writes."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets as p

plot = p.plot
FWD = "VENT_FORWARD"
REV = "VENT_REVERSE"


def trial():
    sys.path[:0] = [str(p.ROOT / "tests"), str(p.ROOT / "skills/3dmine-control/scripts")]
    from test_cad_assess import cad_vent, example, review, ink, cad_assess
    sample = cad_vent.vent_sheet(example(), 1)
    preset = p.read(p.HERE/"wind-widths.json")
    before_doc = review(sample)
    verdict = cad_assess.assess(p.json_file(before_doc).decode(), p.json_file(preset).decode())
    p.need(verdict["ok"] and verdict["applicable"] and preset["scope"] == "legend", "风向笔宽未通过工作台检查。")
    p.need(preset["data"] == {"items":{FWD:{"width":80,"sync":True},REV:{"width":60,"sync":True}}},
           "请用原版虚构风图笔宽。")
    config = {preset["scope"]:preset["data"]}
    after_doc = review(sample, **config)
    original, styled = ink.apply(sample, {}), ink.apply(sample, config)
    p.need({k:v for k,v in original.items() if k != "ops"} ==
           {k:v for k,v in styled.items() if k != "ops"}, "除画笔外有变化。")
    observed = []
    for i, (old, new) in enumerate(zip(original["ops"], styled["ops"], strict=True)):
        if old == new:
            continue
        p.need(old["type"] == "path" and old["layer"] in (FWD, REV, "LEGEND") and
               old == dict(new, width=old["width"]), "风向示例允许修改指定图符的线宽。")
        feature = FWD if old["width"] == .72 else REV
        p.need((old["width"],new["width"]) == ((.72,.80) if feature == FWD else (.67,.60)),
               "方向笔宽发生意外变化。")
        observed.append(dict(index=i, area="legend" if old["layer"] == "LEGEND" else "drawing",
                             feature=feature, before_mm=old["width"], after_mm=new["width"]))
    counts = Counter((v["area"],v["feature"]) for v in observed)
    p.need(counts == {("legend", FWD):1, ("legend", REV):2, ("drawing", FWD):3, ("drawing", REV):2},
           "请重新核对示例图的箭头笔画。")
    for doc, widths in ((before_doc, [.72, .67]), (after_doc, [.80, .60])):
        pens = doc["editable"]
        for feature, number in zip([FWD, REV], widths):
            for row in (pens["layers"][feature],pens["legend"]["items"][feature]):
                p.need(row["paper"]["width_mm"] == number and row["dxf"]["width_mm"] == plot.dxf_weight(number)/100,
                       "图例和箭头笔宽不匹配。")
    return preset, observed, (original,styled), (before_doc,after_doc)


def icon(card, ops, x, y, factor, layer, gray):
    points = [point for op in ops for point in op["xy"]]
    xx, yy = zip(*points)
    a,b = (min(xx)+max(xx))/2, (min(yy)+max(yy))/2
    for op in ops:
        card.path([(x+(i-a)*factor,y+(j-b)*factor) for i,j in op["xy"]],
                  op["width"]*factor, plot.style_color(op["color"],gray,op["layer"]),layer)


def cover(changes, variants):
    card = p.Page("UG-04    /    WIND", "黑白风向试印")
    card.section(38, 53, "01   图例箭头")
    card.txt(402, 53, "单箭头表示正向，双箭头表示反向    /    教学符号", 3.45, p.SLATE, False, "end")
    card.box(38, 59, 364, 11, p.LIGHT)
    for x,title in [(42,"风向"),(88,"样式"),(146,"原色原大"),(193,"黑白原大"),(237,"黑白放大 4 倍"),(300,"PDF 线宽"),(354,"CAD 线宽")]:
        card.txt(x,66.2,title,3.55,p.NAVY,True)
    for i,feature in enumerate([FWD,REV]):
        for j, obj in enumerate(variants):
            strokes = [obj["ops"][z["index"]] for z in changes if z["area"]=="legend" and z["feature"]==feature]
            y = 86 + (i*2+j)*28
            key = ("FWD" if i == 0 else "REV")+"_"+str(j)
            card.txt(42,y+1.35,"正向" if not i else "反向",4.05,p.NAVY,True)
            card.txt(88,y+1.35,"试用笔宽" if j else "工作台原样",3.8,p.GREEN if j else p.SLATE,bool(j))
            icon(card,strokes,153,y,1,key+"_INK",False)
            icon(card,strokes,201,y,1,key+"_GRAY",True)
            icon(card,strokes,250,y,4,key+"_CLOSE",True)
            w = strokes[0]["width"]
            card.txt(300,y+1.35,f"{w:.2f} mm",3.95,p.SLATE)
            card.txt(354,y+1.35,f"{plot.dxf_weight(w)/100:.2f} mm",4.3,p.GREEN if j else p.AMBER,True)
            card.line(38,y+14,402,y+14)
    card.section(38,197,"02   主图箭头细节")
    card.txt(38,205,"按原图角度展示，黑白放大 4 倍。",3.4,p.SLATE)
    card.txt(125,205,"原样",3.5,p.NAVY,True,"middle")
    card.txt(175,205,"试用",3.5,p.NAVY,True,"middle")
    for i, feature in enumerate([FWD,REV]):
        y = 221 + 26*i
        card.txt(38,y+1,feature,3.7,p.NAVY,True)
        for j, obj in enumerate(variants):
            sample = [obj["ops"][z["index"]] for z in changes if z["area"]=="drawing" and z["feature"]==feature]
            icon(card,sample if i else sample[:1],125+50*j,y,4,"MAIN_"+str(i)+"_"+str(j),True)
    card.line(210,191,210,257)
    card.section(221,197,"03   试用说明")
    for i, text in enumerate([
        "原样转成黑白 CAD 后，两个方向的笔宽均为 0.70 mm。",
        "试用只改正、反向图例的笔宽，并同步到主图对应箭头。",
        "主图 5 笔、图例 3 笔发生变化。方向和风量数据保持不变。",
        "请比较原大箭头是否清楚，双箭头的空隙是否仍能分辨。",
        "只供虚构样图试印。正式图符及含义应由项目另行确认。"
    ]):
        card.txt(221,208+i*10.6,text,3.55,p.SLATE,limit=175)
    return card.finish("第 2、3 页为黑白原样和试用，第 4、5 页为彩色原样和试用。按 A3 实际大小打印，放大图仅供辨形。",
                       "后页是虚构局部风网，图中存档字段为教学示意。本次没有运行通风求解，不能用于现场调风或作全矿结论。",1,5)


def build():
    preset, changes, variants, docs = trial()
    first = cover(changes,variants)
    pages = [first]
    names = ["W-01"]
    for n,(mono,idx) in enumerate([(True,0),(True,1),(False,0),(False,1)],2):
        drawing = variants[idx]
        mode = ("黑白" if mono else "彩色") + ("试用" if idx else "原样")
        # Bake the original page's monochrome pens exactly once. Geometry is unchanged.
        ops = deepcopy(list(plot.primitives(drawing, mono)))
        p.need(len(ops)==len(drawing["ops"]), "多重图元需要另核。")
        ops.append(dict(type="text",x=210,y=6.2,align="middle",layer="PROOF_NOTE",
                        color="#161616",bold=True,size=3.5,
                        value=f"虚构教学    /    {mode}    /    风向试印   0{n}"))
        pages.append(dict(drawing,ops=ops,title="局部风网　"+mode,code=f"W-{n:02d}"))
        names.append(f"W-{n:02d}")
    files = {"wind.pdf":plot.pdf(pages), "wind-widths.json":p.json_file(preset)}
    manifest = dict(schema="mining-cad-wind-ink-example/1",scope="synthetic",unit="mm",
                    note="试印演示，图上存档字样为虚构输入。并非原厂求解结果。",
                    changes=changes,pages=[],samples=[p.extract(doc) for doc in docs])
    for name,sheet in zip(names,pages,strict=True):
        data = plot.dxf(sheet)
        meta = plot.compare(data)
        manifest["pages"].append(dict(file=name+".dxf",title=sheet["title"],**meta))
        files[name+".dxf"] = data
    manifest["sha256"] = {name:p.sha256(data).hexdigest() for name,data in files.items()}
    files["wind.json"] = p.json_file(manifest)
    return files, pages


def main():
    p.need(len(sys.argv)==2,"请指定一个新目录名。")
    dest = Path(sys.argv[1]).absolute()
    p.need(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir(), "不能覆盖已有目录。")
    files,_ = build()
    dest.mkdir()
    for name,data in files.items():
        with (dest / name).open("xb") as output:
            output.write(data)
    print("已生成虚构风向试印册和独立样式。")


if __name__ == "__main__":
    main()
