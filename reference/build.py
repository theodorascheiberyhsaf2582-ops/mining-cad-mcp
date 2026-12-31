"""Build the standalone drawing guide from a pristine, trusted development kit."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile


HERE = Path(__file__).resolve().parent
VERSION = "2.9.16-r14"
RULES = "2027.01.01.4"
MANIFEST = "d0c8c4b890a5185a74a4b26d8427c1382fff093b21aa3c0cdfe837ce3bcf9c6f"
TITLE = "制图标准速查.html"
ARCHIVE = "矿山工作台-制图参考-AI资料包.zip"
TAG = "cad_standards.json"
GROUP = {"frame": "图框", "layers": "图层", "legend": "图例"}


def require(value, message):
    if not value:
        raise ValueError(message)


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def raw(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def render(dataset):
    # Escape all HTML start tags in the script element. No dynamic code or remote assets.
    html = (HERE / "template.html").read_text(encoding="utf-8")
    require(html.count("__DATA__") == 1, "速查页数据占位有误。")
    html = html.replace("__DATA__", compact(dataset).replace("<", "\\u003c"))
    for name in ("style", "script"):
        matches = re.findall(f"<{name}>(.*?)</{name}>", html, re.S)
        require(len(matches) == 1, "速查页脚本或样式数量有误。")
        hashed = hashlib.sha256(matches[0].encode()).digest()
        html = html.replace("__" + name.upper() + "__", base64.b64encode(hashed).decode())
    return html.encode()


def fixture_checks(scripts, node):
    """Small synthetic fixtures from the test suite. No user project or workbook."""
    from test_cad_assess import (
        cad, cad_pit_section, cad_report, cad_vent, example, geo, mine_state,
        model, pit_model, plan, plot, profile, review, road, surface, underground,
    )
    plot._fonts()
    pages = [
        cad.pit_sheet(pit_model(), "露天", "a"*64),
        cad_pit_section.pit_section_sheet(surface(), "露天", "a"*64),
        cad.mine_sheet(mine_state(), 1, False), cad.mine_sheet(mine_state(), 1, True),
        cad.normal_sheet(mine_state(), 1), cad_vent.vent_sheet(example(), 1),
        plan(road()), cad.cross_sheet(road(), "合成路线", "a"*64, 1, series=True),
        profile(model([(0, 100, 101), (50, 102, 101)])),
    ]
    mine = underground()
    report = cad_report.read_sheets(
        (code, geo.plot(mine, code=code, **opts).encode()) for code, opts in [
            ("P01", {}), ("A–A′", dict(section=True)), ("L01", dict(plane=15)),
            ("M00", dict(section=True, detail=True)), ("M01", dict(plane=15, detail=True))])
    pages.append(report[0])
    source = {}
    for page in pages:
        doc = review(page)
        doc["page"] = dict(number=1, total=1, family_count=1, scope="family")
        source[doc["sheet"]] = doc
    return exchange(scripts, node, source)


def exchange(scripts, node, source):
    # Use the actual workbench exchange filter so the fixtures follow the UI format.
    cmd = """
        global.window={};
        require(process.argv[1]);
        const src=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
        const out=Object.fromEntries(Object.entries(src).map(([k,v])=>[k,JSON.parse(window.CadCheck.exchange(v,true))]));
        process.stdout.write(JSON.stringify(out));
    """
    return json.loads(subprocess.run([node, "-e", cmd, str(scripts / "cad_check.js")],
                                   input=compact(source).encode(), stdout=subprocess.PIPE, check=True).stdout)


def query(sheet, preset):
    return dict(tool="cad_style_assess",
                arguments=dict(check_json=compact(sheet), preset_json=compact(preset)))


def evaluate(scripts, request):
    # Exercise the same read-only stdin interface an offline assistant will use.
    result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(scripts / "cad_ai.py")],
                            input=compact(request).encode(), stdout=subprocess.PIPE, check=True)
    reply = json.loads(result.stdout)
    require(reply["ok"], "命令行复核失败。")
    return reply


def impact_example(scripts, node):
    """In-memory counterpart of Trial.test_impact_uses_original_slots_across_missing_and_synced_ground."""
    from test_cad_sheets import cad, road_data
    import cad_appearance as ink
    import cad_trial

    # Build only the synthetic batch. No Desk, workspace, library or publication.
    road = road_data()
    road["sections"][0][6:] = [None, None, .4, 0]
    road["sections"][2][6:] = [[[0, 302.5], [-4, 301.9]], [[0, 302.5], [4, 301.94]], 0, .04]
    road["gaps"] = [[0, "left", .4], [100, "right", .04]]
    ref = dict(type="road", name="合成路线", pin="b"*64, batch=0)
    originals = cad._road_drawings(road, dict(flagged=2, ground=True), ref, ref["pin"])
    config = dict(legend=dict(items=dict(EXISTING_GROUND=dict(sync=True, color="#112233"))))
    styles = ink.normalize({"RD-02": config})
    sheets = [ink.apply(sheet, config) for sheet in originals]
    args = dict(project="教学项目", workspace_id="a"*64, source=ref, page=0, mono=False, styles=styles)
    reports = {str(i+1): cad._check_page(dict(args, page=i), sheets, ink.describe(sheet),
                                        dict(original=sheet, config=config)) for i, sheet in enumerate(originals)}
    checks = exchange(scripts, node, reports)
    preset = dict(schema="mining-cad-preset/1", scope="legend", name="仅改地面线颜色",
                  data=dict(items=dict(EXISTING_GROUND=dict(color="#331122"))))
    ticket = cad._ticket(args, sheets, ref["pin"], styles)
    result = cad_trial.preview(args, compact(preset), reports["1"], originals, sheets,
                               ref["pin"], ticket, cad._ticket, dict(number=1, mono=False))
    # Use the UI's count-only copy operation. Never include its pictures, ticket or layer locations.
    cmd = """
        global.window={};
        require(process.argv[1]);
        const {doc,reply}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
        process.stdout.write(JSON.stringify(window.CadTrial.impactData(doc,reply)));
    """
    payload = dict(doc=checks["1"], reply={k: result[k] for k in ("impact", "scope", "display", "changed")})
    impact = json.loads(subprocess.run([node, "-e", cmd, str(scripts / "cad_trial.js")],
                        input=compact(payload).encode(), stdout=subprocess.PIPE, check=True).stdout)
    require(impact == dict(schema="mining-cad-impact/1", sheet="RD-02", page_family="RD-02",
                           scope="legend", origin=1, total=2, family_count=2, columns=["drawing", "legend", "frame"],
                           rows=[dict(number=1, color=[0, 1, 0], mono=[0, 0, 0]),
                                 dict(number=2, color=[2, 1, 0], mono=[0, 0, 0])]), "逐页变化与样例不符。")
    assessments = {k: evaluate(scripts, query(doc, preset)) for k, doc in checks.items()}
    first, second = assessments["1"], assessments["2"]
    require(first["applicable"] and second["applicable"] and "family_link" in first["changes"][0]["flags"]
            and not first["legend_effects"] and first["review_scope"]["possible_links"] == ["items.EXISTING_GROUND.color"]
            and sorted(e["layer"] for e in second["legend_effects"]) == ["CENTER_GROUND", "EXISTING_GROUND"],
            "请核对跨页同步提示及地面线、地面点的影响。")
    return dict(checks=checks, assessments=assessments, preset=preset, impact=impact)


def build_data(kit, node, guide):
    scripts = kit / "skills/mining-cad/scripts"
    sys.path[:0] = [str(kit / "tests"), str(scripts), str(kit / "skills/3dmine-control/scripts")]
    import cad_ai
    index = cad_ai.process("cad_standards", {})
    require((index["version"], index["rule_count"], len(index["sources"])) == (RULES, 44, 19),
            "请核对内置制图索引。")
    by_sheet = {row["sheet"]: cad_ai.process("cad_standards", {"sheet": row["sheet"]})
                for row in index["sheets"]}
    docs = fixture_checks(scripts, node)
    require(len(by_sheet) == 10 and set(by_sheet) == set(docs), "样页与图种不一致。")
    for code, doc in docs.items():
        require(len(raw(doc)) <= 128*1024, "样页超过核对上限。" + code)
        result = evaluate(scripts, query(doc, doc["editable"]["example"]))
        require(result["applicable"], "本页预设不适用。" + code)
    examples = [dict(tool="cad_standards", arguments=dict(sheet="RD-02"))]
    examples.extend(json.loads(line) for line in guide.splitlines()
                    if line.startswith('{"tool":"cad_style_preview"'))
    presets, results = {}, {}
    for request in examples[1:]:
        row = request["arguments"]
        code = row["sheet"]
        leaf = GROUP[row["scope"]] + "-" + row["name"] + ".json"
        require(re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9-]+\.json", leaf) and leaf not in presets,
                "示例名称不正确或重复。")
        preview = evaluate(scripts, request)
        item = preview["import_json"]
        item = json.loads(item) if isinstance(item, str) else item
        result = evaluate(scripts, query(docs[code], item))
        require(result["applicable"] and item["scope"] == row["scope"], "样式与本页不匹配。" + code)
        presets[leaf] = dict(sheet=code, data=item)
        results[leaf] = result
    require(len(presets) == 4, "缺少指南中的样式示例。")
    schemas = {}
    for code, row in by_sheet.items():
        schemas[code] = {}
        for scope in GROUP:
            if scope == "legend" and not row["legend_keys"]:
                continue
            structure = cad_ai.process("cad_standards", dict(sheet=code, schema_scope=scope))
            require(structure["properties"]["scope"] == {"const": scope}, "分组不符。" + code)
            schemas[code][scope] = structure
    require(sum(map(len, schemas.values())) == 29 and "legend" not in schemas["UG-03"], "缺少样式结构。")
    return dict(index=index, by_sheet=by_sheet, examples=examples, checks=docs, presets=presets,
                schemas=schemas, results=results, impact_example=impact_example(scripts, node))


START = """矿山工作台　制图参考资料
资料版本 2027.01.01.4　　工作台 2.9.16-r14

1　打开《制图标准速查.html》。按图号看条款、来源和适用范围。点击外部来源才会访问对应网站。
2　选择「配样式」。用虚构样页练习，或者粘贴同图种的本版核对表。线色和填充色各自勾选。
3　选择图层、图框或图例。同一组内可修改多个对象，已勾选的值合并为一份 JSON。切换图种保留，关闭网页前请保存。
4　打开工作台「CAD 出图 → 出图核对 → 试用样式」。将结果粘贴到输入框后点「对照图面」。核对图例同步和灰度后再决定是否采用。
5　给 AI 使用时可先读 manifest.json 和《制图与AI调用指南.md》。「按图号」保存实际查询结果，「虚构样页」可供离线复核。
6　「可导入样式」收录四份单独的样式。「复核示例」给出相应预期结果。「请求示例.jsonl」每行是一条独立的只读请求。
7　「样式结构」含 29 份 JSON Schema。按 manifest.json 的 sheets → 图号 → schemas 选择分组，导入前校验交换格式。
8　「逐页影响」含两页虚构道路横断面。对照两页核对表、同一份图例样式和各页预估，再读逐页影响.json。第 1 页仅图例改色，第 2 页还改变原地面线和中桩地面点。两页灰度均无变化。
9　没有 MCP 也可以按指南调用 cad_ai.py。工作台不会自动发送资料。实际核对表仅交给已获准的接收方。

OP 代表露天，UG 代表地下，RD 代表厂矿道路，REPORT 代表封存报告图。
本资料只作复核。部分标准仅核到题录和状态。全矿通风、实测、施工及签字等须核对原始资料和正式要求。
"""


def impact_schema():
    """Match the closed projection copied by CadTrial.impactData."""
    import cad_keys
    import cad_standards

    def record(properties):
        return dict(type="object", properties=properties, required=list(properties), additionalProperties=False)

    sheets = list(cad_standards.FAMILIES)
    reports = sorted(cad_keys._REPORTS | {"OTHER"})
    number = dict(type="integer", minimum=1, maximum=512)
    counts = dict(type="array", minItems=3, maxItems=3, items=dict(type="integer", minimum=0, maximum=10000000))
    row = record(dict(number=dict(number, description="原册页码，从 1 开始。"),
                      color=dict(counts, description="彩色变化数，依次为主图、图例、图框。"),
                      mono=dict(counts, description="灰度变化数，按相同列序统计。")))
    schema = record(dict(
        schema={"const": "mining-cad-impact/1"},
        sheet=dict(type="string", enum=sheets),
        page_family=dict(type="string", enum=[s for s in sheets if s != "REPORT"] + reports),
        scope=dict(type="string", enum=list(GROUP)),
        origin=dict(number, description="开始试用样式的原册页码。"),
        total=dict(number, description="原册总页数，含其他组。"),
        family_count=dict(number, description="本组总页数，含未变化的页面。"),
        columns={"type": "array", "minItems": 3, "maxItems": 3, "const": ["drawing", "legend", "frame"]},
        rows=dict(type="array", minItems=1, maxItems=512, items=row)))
    # Enforce the finite sheet/family pairs and the zero columns of each scope.
    def zeros(values):
        vector = dict(prefixItems=values)
        return dict(properties=dict(rows=dict(items=dict(properties=dict(color=vector, mono=vector)))))

    pairs = [dict(properties=dict(sheet={"const": s}, page_family=dict(enum=reports) if s == "REPORT"
                                  else {"const": s})) for s in sheets]
    scope = {"if": dict(properties=dict(scope={"const": "frame"})),
             "then": zeros([{"const": 0}, {"const": 0}]), "else": zeros([{}, {}, {"const": 0}])}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "工作台逐页影响清单", **schema, "allOf": [dict(oneOf=pairs), scope],
            "description": "按可见变化的绘图对象计数，主图含注记等其他对象。彩色和灰度分别统计。"
                           "应用层还须核对页码严格递增且不超过 total，行数等于 family_count，包含 origin，"
                           "页码与本册同组页一致，各配色下的计数和变化页与实际试图一致。"}


def impact_files(out, example):
    def put(leaf, data):
        name = "逐页影响/" + leaf + ".json"
        require(name not in out, "重复的逐页影响资料。")
        out[name] = raw(data)
        return name

    pages = [dict(number=n, check=put(f"第{n}页-核对", example["checks"][str(n)]),
                  assessment=put(f"第{n}页-预估", example["assessments"][str(n)])) for n in (1, 2)]
    return dict(synthetic=True, sheet="RD-02", scope="legend", origin=1, pages=pages,
                preset=put("图例-仅改地面线颜色", example["preset"]),
                impact=put("逐页影响", example["impact"]), schema=put("逐页影响.schema", impact_schema()),
                columns=dict(drawing="主图，含注记等其他对象", legend="图例符号、条目文字和标题", frame="图框及图签"),
                note="两页合成示例。每份预估只核对本页。逐页影响来自工作台试图，按列列出彩色和灰度下"
                     "发生变化的绘图对象数。第 1 页缺少原地面线，第 2 页的原地面线和中桩地面点会随图例改色。")


def files(dataset, catalog, guide):
    guide = guide.replace("../skills/mining-cad/scripts/cad_standards.json", TAG)
    guide = guide.replace("[返回 r14 上手指南](r14.md)　·　[查样式交换方法](r9.md)",
                          "[打开离线速查页](制图标准速查.html)")
    guide = guide.replace("在「CAD 出图」打开一张图",
                          "[打开离线速查页](制图标准速查.html)，可直接查阅或选择「配样式」。\n\n在「CAD 出图」打开一张图", 1)
    require("../skills/" not in guide and not re.search(r"\(r\d+\.md\)", guide), "指南含失效的相对地址。")
    dataset = dataset.copy()
    example = dataset.pop("impact_example")
    out = {
        "从这里开始.txt": START.replace("\n", "\r\n").encode("utf-8-sig"),
        "制图与AI调用指南.md": guide.encode(), TAG: catalog, TITLE: render(dataset),
    }
    manifest = dict(schema="mining-cad-guide/1", workbench=VERSION, version=RULES,
                    verified_on=dataset["index"]["verified_on"], guide="制图与AI调用指南.md",
                    standards=TAG, read_only=["cad_standards", "cad_style_preview", "cad_style_assess"],
                    new_preset_after_confirmation="cad_style_save_as", interactive=TITLE,
                    examples="请求示例.jsonl", sheets={}, styles=[])
    manifest["impact_example"] = impact_files(out, example)
    for code, row in dataset["by_sheet"].items():
        rule, trial = "按图号/" + code + ".json", "虚构样页/" + code + "-核对表.json"
        out[rule] = raw(row)
        out[trial] = raw(dataset["checks"][code])
        schemas = {}
        for scope, structure in dataset["schemas"][code].items():
            schemas[scope] = "样式结构/" + code + "-" + scope + ".schema.json"
            out[schemas[scope]] = raw(structure)
        manifest["sheets"][code] = dict(label=row["label"], rules=rule, synthetic_check=trial, schemas=schemas)
    requests = list(dataset["examples"])
    for leaf, row in dataset["presets"].items():
        code, item = row["sheet"], row["data"]
        sample = "可导入样式/" + code + "-" + leaf
        expected = "复核示例/" + code + "-" + leaf
        requests.append(query(dataset["checks"][code], item))
        out[expected] = raw(dataset["results"][leaf])
        out[sample] = raw(item)
        manifest["styles"].append(dict(sheet=code, scope=item["scope"], preset=sample,
                                       expected=expected, request_line=len(requests)))
    lookups = [json.loads(line) for line in guide.splitlines()
               if line.startswith('{"tool":"cad_standards"') and '"query"' in line]
    require(len(lookups) == 4, "须保留四个检索示例。")
    requests.extend(lookups)
    examples = [json.loads(line) for line in guide.splitlines()
                if line.startswith('{"tool":"cad_standards"') and '"schema_scope"' in line]
    require(len(examples) == 1, "须保留一条结构查询示例。")
    requests.extend(examples)
    out["请求示例.jsonl"] = "".join(compact(q)+"\n" for q in requests).encode()
    out["manifest.json"] = raw(manifest)
    for name, body in out.items():
        require(not re.search(r"(?i)[\\/]Users[\\/]|[a-z]:[\\/](?!/)|BEGIN [A-Z ]+PRIVATE KEY|"
                              r"\b(?:file://|github_pat_|gh[pousr]_[0-9a-z]{28,})", body.decode("utf-8-sig")),
                "资料须检查本机路径或凭据。" + name)
        require(name == TITLE or name.endswith((".txt", ".json", ".jsonl", ".md")), "存在额外文件。")
    out["SHA256SUMS.txt"] = "".join(digest(b)+"  "+k+"\n" for k,b in sorted(out.items())).encode()
    require(len(out) == 71, "请核对资料包内的文件数量。")
    return out


def package(data):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, body in sorted(data.items()):
            info = zipfile.ZipInfo(name, date_time=(2027, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, body, compresslevel=9)
    with zipfile.ZipFile(stream) as archive:
        require(archive.testzip() is None and len(archive.namelist()) == len(data), "资料包读取失败。")
        for key, body in data.items():
            require(archive.read(key) == body, "写入后校验失败。" + key)
    return stream.getvalue()


def generate(kit, dest):
    node = shutil.which("node")
    require(node is not None, "请将 Node.js 加到 PATH。")
    require(kit.resolve() == kit and digest((kit / "checksums.json").read_bytes()) == MANIFEST,
            "需要受信任的原版 r14 开发目录。")
    require(Path(sys.executable).resolve() == kit / "skills/3dmine-control/runtime/python.exe",
            "请使用独立开发目录内的 Python。")
    require(not os.path.lexists(dest) and dest.resolve() == dest and not dest.is_relative_to(kit),
            "输出位置须是开发目录外的新文件夹。")
    dest.parent.mkdir(parents=True, exist_ok=True)
    guide = (HERE.parent / "docs/drawing-review.md").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".drawing-reference-") as tmp:
        tmp = Path(tmp)
        for k in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOME", "CODEX_HOME", "TEMP", "TMP", "TMPDIR"):
            folder = tmp / k
            folder.mkdir()
            os.environ[k] = str(folder)
        catalog = (kit / "skills/mining-cad/scripts" / TAG).read_bytes()
        dataset = build_data(kit, node, guide)
        out = files(dataset, catalog, guide)
        data = package(out)
        stage = tmp / "guide"
        stage.mkdir()
        # Only the named reference files, never the development tree or the test profile.
        for name, body in {**out, ARCHIVE: data}.items():
            target = stage / name
            require(target.resolve().is_relative_to(stage), "输出路径不正确。")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(body)
            require(target.read_bytes() == body, "资料写入校验失败。")
        require(not os.path.lexists(dest), "输出位置已被占用。")
        stage.rename(dest)
    print(len(out), "个文件", len(data), "字节", digest(data))
    print(dest / ARCHIVE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, default=HERE.parent / "dist/workbench-r14")
    parser.add_argument("--output", type=Path, default=HERE.parent / "dist/drawing-reference")
    args = parser.parse_args()
    try:
        generate(args.kit.absolute(), args.output.absolute())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
