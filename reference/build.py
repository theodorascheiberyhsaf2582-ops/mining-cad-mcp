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
VERSION = "2.9.16-r13"
RULES = "2027.01.01.4"
MANIFEST = "e5c1c785cdd5fba9c0c90c1a5eed9cb8c35b0bf7f0a5dde9d716387dcb7b4db0"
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
                schemas=schemas, results=results)


START = """矿山工作台　制图参考资料
资料版本 2027.01.01.4　　工作台 2.9.16-r13

1　打开《制图标准速查.html》。按图号看条款、来源和适用范围。点击外部来源才会访问对应网站。
2　选择「配样式」。用虚构样页练习，或者粘贴同图种的本版核对表。线色和填充色各自勾选。
3　选择图层、图框或图例。同一组内可修改多个对象，已勾选的值合并为一份 JSON。切换图种保留，关闭网页前请保存。
4　打开工作台「CAD 出图 → 出图核对 → 试用样式」。将结果粘贴到输入框后点「对照图面」。核对图例同步和灰度后再决定是否采用。
5　给 AI 使用时可先读 manifest.json 和《制图与AI调用指南.md》。「按图号」保存实际查询结果，「虚构样页」可供离线复核。
6　「可导入样式」收录四份单独的样式。「复核示例」给出相应预期结果。「请求示例.jsonl」每行是一条独立的只读请求。
7　「样式结构」含 29 份 JSON Schema。按 manifest.json 的 sheets → 图号 → schemas 选择分组，导入前校验交换格式。
8　没有 MCP 也可以按指南调用 cad_ai.py。工作台不会自动发送资料。实际核对表仅交给已获准的接收方。

OP 代表露天，UG 代表地下，RD 代表厂矿道路，REPORT 代表封存报告图。
本资料只作复核。部分标准仅核到题录和状态。全矿通风、实测、施工及签字等须核对原始资料和正式要求。
"""


def files(dataset, catalog, guide):
    guide = guide.replace("../skills/mining-cad/scripts/cad_standards.json", TAG)
    guide = guide.replace("[返回 r13 上手指南](r13.md)　·　[查样式交换方法](r9.md)",
                          "[打开离线速查页](制图标准速查.html)")
    guide = guide.replace("在「CAD 出图」打开一张图",
                          "[打开离线速查页](制图标准速查.html)，可直接查阅或选择「配样式」。\n\n在「CAD 出图」打开一张图", 1)
    require("../skills/" not in guide and "(r13.md)" not in guide, "指南含失效的相对地址。")
    out = {
        "从这里开始.txt": START.replace("\n", "\r\n").encode("utf-8-sig"),
        "制图与AI调用指南.md": guide.encode(), TAG: catalog, TITLE: render(dataset),
    }
    manifest = dict(schema="mining-cad-guide/1", workbench=VERSION, version=RULES,
                    verified_on=dataset["index"]["verified_on"], guide="制图与AI调用指南.md",
                    standards=TAG, read_only=["cad_standards", "cad_style_preview", "cad_style_assess"],
                    new_preset_after_confirmation="cad_style_save_as", interactive=TITLE,
                    examples="请求示例.jsonl", sheets={}, styles=[])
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
            "需要受信任的原版 r13 开发目录。")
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
    parser.add_argument("--kit", type=Path, default=HERE.parent / "dist/workbench-r13")
    parser.add_argument("--output", type=Path, default=HERE.parent / "dist/drawing-reference")
    args = parser.parse_args()
    try:
        generate(args.kit.absolute(), args.output.absolute())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
