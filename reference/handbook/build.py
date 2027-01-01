"""Assemble an offline drawing reference exclusively from the published teaching materials."""
from __future__ import annotations

import argparse
import hashlib
from html import escape
from html.parser import HTMLParser
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREFIX = "矿山制图助手/"
REMOTE = "https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/"
VER = "2027.01.01.4"
APP = "2.9.16-r14"
SKILL = "reference/mine-drawing-standards"
INDEX = "reference/ai/index.json"
HOME = "打开制图助手.html"
PICKER = "给AI的制图说明.html"
ATLAS = "制图标准速查.html"
PICKER_SHA = "4a65051d9f2baa8b719bb2ace23ae85fdfe0c4b5f43b18df0cfe576da8147fb3"
ATLAS_SHA = "59fa1f8434212c93dd8240b2e904050d2acac73e08e5cce6e1ebe49ee7e68850"
GROUPS = [
    ("露天", ("OP-01", "OP-02")),
    ("道路", ("RD-01", "RD-02", "RD-03")),
    ("地下", ("UG-01", "UG-02", "UG-03", "UG-04")),
    ("报告图", ("REPORT",)),
]
FIXED = (
    "llms.txt", "docs/drawing-review.md", "skills/mining-cad/scripts/cad_standards.json",
    "reference/ai/README.md", "reference/ai/sha256.json",
    *("reference/share/" + k for k in ("reply.js", "brief.js", "cli.cjs", "CLI.md")),
    *("reference/register/" + k for k in ("offline.html", "basis.json", "README.md",
                                           "example-brief.json", "example-form.json")),
    *("reference/proof/" + k for k in ("index.json", "example-brief.json", "wind-widths.json", "README.md")),
    SKILL + "/SKILL.md", SKILL + "/agents/openai.yaml",
    *(SKILL + "/references/" + k + ".md" for k in
      [code for _, codes in GROUPS for code in codes] + ["review", "register"]),
)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def read(path, expected=None):
    p = path.absolute()
    need(p.is_file() and p.resolve() == p and p.stat().st_size <= 3_000_000,
         "需要普通文件，且每份不超过 3 MB。")
    raw = p.read_bytes()
    raw.decode("utf-8")
    need(not expected or sha(raw) == expected, "输入摘要不同，请检查资料版本和换行。")
    return raw


def section(group, sheets):
    name, codes = group
    body = []
    for code in codes:
        entry = sheets[code]
        body.append(
            '<div class="row"><div><code>' + code + '</code><strong>' + escape(entry["label"]) +
            '</strong></div><div class="links"><a href="' + entry["pick"] + '">点图</a>'
            '<a href="' + entry["lookup"] + '">查依据</a><a href="' + entry["card"] +
            '">说明</a></div></div>')
    return '<article><h3>' + name + '</h3>' + "".join(body) + '</article>'


def render(sheets):
    rows = [section(group, sheets) for group in GROUPS]
    blocks = ('<div class="col">' + rows[0] + rows[1] + '</div>'
              '<div class="col">' + rows[2] + rows[3] + '</div>')
    text = read(HERE / "template.html").decode("utf8")
    for key, value in [("@VERSION@", VER), ("@RELEASE@", APP), ("@GROUPS@", blocks)]:
        need(text.count(key) == 1, "首页模板占位符异常。")
        text = text.replace(key, value)
    return text.encode()


def related(name, ref):
    return posixpath.normpath(posixpath.join(posixpath.dirname(name), ref.split("#")[0]))


def portable_md(text, name, files):
    # Keep local references. Developer tools and additional docs remain on GitHub.
    def link(m):
        ref = m[1]
        if ref.startswith(("#", "https://")):
            return m[0]
        key = related(name, ref)
        need(not key.startswith(("../", "/")) and ":" not in key, "资料引用越界。")
        if key in files:
            return m[0]
        need((ROOT / key).exists(), "文档链接未找到 " + ref)
        more = "#" + ref.split("#", 1)[1] if "#" in ref else ""
        return "](" + REMOTE + key + more + ")"
    return re.sub(r"\]\(([^)]+)\)", link, text)


class Links(HTMLParser):
    def __init__(self, files):
        super().__init__()
        self.files, self.refs = files, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs)["href"]
            need(href.split("#")[0] in self.files, "首页引用缺少文件 " + href)
            self.refs.append(href)
        need(tag not in {"script", "iframe", "object", "base", "form"}, "首页应保持静态。")


def members(picker, atlas):
    out = {PICKER: read(picker, PICKER_SHA), ATLAS: read(atlas, ATLAS_SHA)}
    for key in FIXED:
        need(key not in out, "文件重复。")
        out[key] = read(ROOT / key)
    manifest = json.loads(out["reference/ai/sha256.json"])
    need(len(manifest) == 65, "核对资料数目不符。")
    for key, digest in manifest.items():
        need(re.fullmatch(r"(?:[a-z]+/)?[A-Za-z0-9_.-]+\.json", key) and ".." not in key and
             key != "sha256.json", "无效的资料名。")
        name = "reference/ai/" + key
        out[name] = read(ROOT / name, digest)
    original = json.loads(out[INDEX])
    codes = [code for _, group in GROUPS for code in group]
    need(original["workbench"] == APP and original["version"] == VER and
         original["fixtures"] == "synthetic" and set(original["sheets"]) == set(codes),
         "本包只适用于指定版本虚构样页。")
    sheets = {}
    for code in codes:
        meta = original["sheets"][code]
        sheets[code] = dict(
            label=meta["label"], pick=PICKER + "#" + code, lookup=ATLAS + "#" + code,
            card=SKILL + "/references/" + code + ".md", rules=related(INDEX, meta["rules"]),
            check=related(INDEX, meta["check"]),
            schemas={k: related(INDEX, f) for k, f in meta["schemas"].items()})
        row = sheets[code]
        need(all(k in out for k in (row["card"], row["rules"], row["check"], *row["schemas"].values())),
             "缺少图种资料。")
        need(json.loads(out[row["check"]])["sheet"] == code and
             json.loads(out[row["rules"]])["sheet"] == code, "图号不匹配。")
    out[HOME] = render(sheets)
    out["index.json"] = dump(dict(
        schema="mining-cad-handbook/1", version=VER, workbench=APP, fixtures="synthetic",
        instruction="llms.txt", skill=SKILL + "/SKILL.md", directory=INDEX, home=HOME,
        guide=related(INDEX, original["guide"]), catalog=related(INDEX, original["catalog"]),
        register="reference/register/basis.json", pens="reference/proof/index.json",
        reply_check="reference/share/CLI.md", sheets=sheets))
    start = ("# 矿山制图助手 · 离线版\n\n"
             "请先读 [图种目录](index.json)，只取所需图种的 card 和 rules。"
             "需要读取样式结构时，按 schemas 选择 layers、frame 或 legend。"
             "check 是虚构样页。实际修改以本图核对表和用户明确允许的范围为准。"
             "页面和 JSON 可直接读取。安装技能或运行配套脚本均为可选。"
             "程序开发、窗口工具和其他未随附的说明链接指向 GitHub。\n\n")
    out["llms.txt"] = (start + out["llms.txt"].decode("utf8")).encode()
    for name, data in out.items():
        if name.endswith(".md") or name == "llms.txt":
            out[name] = portable_md(data.decode("utf8"), name, out).encode()
    out["sha256.json"] = dump({k: sha(v) for k, v in sorted(out.items())})
    validate(out)
    return out


def validate(out):
    digests = json.loads(out["sha256.json"])
    need(set(out) == set(digests) | {"sha256.json"} and
         all(sha(out[k]) == v for k, v in digests.items()), "包内摘要不符。")
    need(len({k.casefold() for k in out}) == len(out), "文件名冲突。")
    html = Links(out)
    html.feed(out[HOME].decode())
    need(len(html.refs) == 40, "首页链接数量异常。")
    for name, data in out.items():
        text = data.decode("utf8")
        need(PurePosixPath(name).as_posix() == name and not name.startswith("/") and ".." not in name and
             ":" not in name and "\\" not in name, "包内路径异常。")
        need(not re.search(r"(?i)(?:[a-z]:[\\/](?!/)|[\\/]users[\\/]|[a-z]:\\\\|github_pat_|gh[pousr]_[0-9a-z]{28,})", text),
             "请检查是否包含本机标识 " + name)
        if name.endswith(".json"):
            json.loads(text)
        if name.endswith(".md") or name == "llms.txt":
            for ref in re.findall(r"\]\(([^)]+)\)", text):
                need(ref.startswith(("https://", "#")) or related(name, ref) in out, "失效链接 " + ref)


def archive(entries):
    validate(entries)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as handle:
        for key, data in sorted(entries.items()):
            info = zipfile.ZipInfo(PREFIX + key, (2027, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0x20
            handle.writestr(info, data)
    raw = buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw)) as handle:
        need(len(handle.namelist()) == len(entries) and
             all(handle.read(PREFIX + k) == v for k, v in entries.items()), "压缩回读失败。")
    return raw


def main():
    ap = argparse.ArgumentParser(description="用同版本的虚构教学页面和公开资料组装离线制图助手。")
    ap.add_argument("picker", type=Path, help=PICKER)
    ap.add_argument("atlas", type=Path, help=ATLAS)
    ap.add_argument("output", type=Path, help="新的 ZIP 文件名")
    args = ap.parse_args()
    if args.output.suffix.lower() != ".zip":
        ap.error("输出应为新的 ZIP。")
    files = members(args.picker, args.atlas)
    raw = archive(files)
    with args.output.open("xb") as f:
        f.write(raw)
    need(raw == args.output.read_bytes(), "生成文件复核失败。")
    print(len(files), len(raw), sha(raw))


if __name__ == "__main__":
    main()
