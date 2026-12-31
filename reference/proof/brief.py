"""A compact pen-only handoff. No project metadata, free text, paths or coordinates."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets as p

SCHEMA = "mining-cad-pen-brief/1"


def visible(spec, focus=False):
    if not spec:
        return []
    return [v for v in spec["samples"] if not focus or
            v["cad_mm"] != v["width_mm"] or "same_gray_cad" in v]


def select(doc, focus=False, keys=()):
    spec = p.extract(doc)
    catalog = p.rule(spec["sheet"])
    controls = catalog["style_fields"]
    editable = doc["editable"]
    items = editable.get("legend", {}).get("items", {})
    p.need(isinstance(items, dict), "图例索引无效。")
    samples = []
    keys = set(keys)
    for row in visible(spec, focus):
        if keys and row["key"] not in keys:
            continue
        # Only return fields chosen from this release's allowlist. Rebuild labels in extract.
        key = row["key"]
        layer = editable["layers"][key]
        base = layer.get("base", {})
        bindings = layer.get("bindings", {})
        p.need(type(base) is dict and type(bindings) is dict, "画笔绑定无效。")
        overrides = layer.get("overrides", {})
        p.need(type(overrides) is dict,"主图接管数据无效。")
        allowed = [k for k in controls["pen"] if k in base and
                   (k != "symbol" or key in catalog["symbol_layers"])]
        sample = dict(row, layers_fields=allowed)
        targets = []
        for tag in catalog["legend_keys"]:
            fields = bindings.get(tag, [])
            if not fields or tag not in items:
                continue
            it = items[tag]
            p.need(type(fields) is list and type(it) is dict and type(it.get("fields")) is list and
                   type(it.get("style", {})) is dict, "图例绑定无效。")
            qualified = [k for k in allowed if k in fields and k in it["fields"] and
                         (k != "symbol" or tag in catalog["symbol_legends"])]
            if not qualified:
                continue
            style = it.get("style", {})
            sync = style.get("sync")
            p.need(type(sync) is bool or "sync" not in style, "联动状态无效。")
            applied = {}
            for field in qualified:
                if field not in overrides:
                    continue
                control = overrides[field]
                p.need(type(control) is dict and type(control.get("keys")) is list and
                       control.get("scope") in ("all", "partial"), "主图接管范围无效。")
                if tag in control["keys"]:
                    p.need(sync is True and field in style, "图例设置与目前主图接管不一致。")
                    applied[field] = control["scope"]
            targets.append(dict(key=tag, fields=qualified, sync_supported="sync" in it["fields"],
                                sync=sync, explicit=[k for k in qualified if k in style], applies=applied))
        if targets:
            sample["legend_bindings"] = targets
        samples.append(sample)
    p.need(not keys or len(samples)==len(keys), "请仅选择当前显示的笔样。")
    return dict(schema=SCHEMA, version=catalog["version"], sheet=spec["sheet"],
                label=spec["title"], filter="selected" if keys else "shift_or_coincidence" if focus else "all_samples",
                units=dict(width_mm="纸面 mm", cad_mm="DXF 线宽档 mm", width=controls["width_unit"]),
                count=len(samples), samples=samples,
                preset=dict(schema="mining-cad-preset/1", widths=controls["values"]["width"],
                            layers="data.<图层键>.width", legend="data.items.<图例键>.width",
                            hint="一次仅提一个 scope。仅在明确要求开启联动且可用时设 sync 为 true。省略时保留原设置。"),
                notes=["同字母仅表示不同原笔在本页黑白 CAD 笔样相同。选取后组员可能不全。箭头、完整图符和工程含义需另查。",
                       "layers_fields 是图层可选画笔。legend_bindings 对应本页图例。sync 为 null 表示未指定。",
                       "explicit 列出图例已设字段。applies 按字段显示主图接管范围，all 为该字段全覆盖，partial 为部分覆盖。",
                       "同一字段可受多个图例联合接管。图例可能对应多个图层，请在整页核对表试用。",
                       "只供选笔。未列出多值或无法单独试印的图层。先核对差异，不自动写入项目或样式库。"])


def index():
    """Measured default samples. All routes point inside the synthetic reference tree."""
    result = dict(schema="mining-cad-pen-index/1", version=p.rule("UG-04")["version"],
                  synthetic=True, workbench="2.9.16-r14", example="example-brief.json",
                  preset="wind-widths.json", docs="README.md", brief_schema=SCHEMA,
                  notes=["所有文件相对本目录。按图种读 rules，再看 check 中允许调整的字段。",
                         "p_page 是默认试笔册的页号。换档比较 PDF 纸面与 DXF 线宽档，单位 mm。",
                         "组内笔样来自虚构样页，不能推断实际图纸或相邻图层是否难以辨认。"],
                  sheets={})
    route = p.read(p.AI/"index.json")
    page = 3
    for tag in p.SEQUENCE:
        pointers = route["sheets"][tag]
        spec = p.extract(p.read(p.AI/pointers["check"]))
        samples = spec["samples"]
        shifted = [dict(key=s["key"], width_mm=s["width_mm"], cad_mm=s["cad_mm"])
                   for s in samples if s["width_mm"] != s["cad_mm"]]
        result["sheets"][tag] = dict(label=spec["title"],p_page=page,
            check="../ai/"+pointers["check"], rules="../ai/"+pointers["rules"],
            schemas={k:"../ai/"+v for k,v in pointers["schemas"].items()},
            samples=len(samples), focus=len(visible(spec,True)), shifted=shifted,
            same_gray_cad=spec["same_gray_cad"])
        page += (len(samples)+p.UPPER-1)//p.UPPER
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description="从同版的彩色整页核对 JSON 提取可独立试印的笔样。")
    ap.add_argument("input", nargs="?", type=Path, help="省略时使用标准输入")
    ap.add_argument("--focus", action="store_true", help="只显示换档或黑白 CAD 同笔的笔样")
    ap.add_argument("--key", action="append", default=[], help="指定显示范围中的图层，可多次使用")
    ap.add_argument("--index", action="store_true", help="仅概览自带的十个虚构示例")
    args = ap.parse_args(argv)
    if args.index:
        if args.input or args.key or args.focus:
            ap.error("--index 请单独使用。")
        sys.stdout.buffer.write(p.json_file(index()))
        return
    try:
        doc = p.read(args.input) if args.input else p.decode(sys.stdin.buffer.read(2*1024**2+1))
        body = p.json_file(select(doc, args.focus, args.key))
    except (KeyError, TypeError, AttributeError, OverflowError, RecursionError, ValueError, OSError):
        ap.exit(2, "请核对所选图层及输入。需要同版彩色整页核对表，UTF-8，不超过 2 MiB。\n")
    sys.stdout.buffer.write(body)


if __name__ == "__main__":
    main()
