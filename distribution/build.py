"""Build the two fictional lessons from the public checkout and an original offline ZIP."""
import argparse
import base64
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).absolute().parent
ROOT = HERE.parent


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v = load(HERE / "verify.py")
require = v.require


def put(path, data):
    v.local(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def copy_program(kit, root):
    """The developer tree also contains tests, tools and historical patches. Never copy it wholesale."""
    raw = v.read(kit / "checksums.json")
    files = v.manifest(raw)
    put(root / v.MANIFEST, raw)
    for key, expected in files.items():
        v.valid(key)
        data = v.read(kit / key)
        require(v.digest(data) == expected, "程序文件与清单不符。" + key)
        put(root / v.APP / key, data)


def check_scene(scene):
    """Reconstruct the GLB byte lanes exactly as the offline viewer does."""
    packed = gzip.decompress(base64.b64decode(scene["glb"], validate=True))
    start = 28 + struct.unpack_from("<I", packed, 12)[0]
    meta = json.loads(packed[20:start-8])
    glb = bytearray(len(packed))
    glb[:start] = packed[:start]
    cursor = start
    for component, stride in scene["blocks"]:
        spans = [meta["bufferViews"][a["bufferView"]] for a in meta["accessors"]
                 if a["componentType"] == component]
        length = sum(span["byteLength"] for span in spans)
        require(length % stride == 0, "云岫图层长度无效。")
        block = bytearray(length)
        for i in range(stride):
            end = cursor + length // stride
            block[i::stride] = packed[cursor:end]
            cursor = end
        offset = 0
        for view in spans:
            pos = start + view["byteOffset"]
            size = view["byteLength"]
            glb[pos:pos+size] = block[offset:offset+size]
            offset += size
    require(cursor == len(glb) == scene["length"] and v.digest(glb) == scene["sha256"]
            and len(meta["nodes"]) == 406, "云岫三维场景校验失败。")


def check_desktop(app, work, lesson):
    with lesson.isolated(work):
        lesson.inspect_initial(work)
    import desk_api as api
    import manage
    require(len(manage.verify()) == 6, "程序组件校验失败。")
    for desktop, encoding in ((True, "utf-16-le"), (False, "utf8")):
        page = api.html(desktop=desktop)
        require(len(page.encode(encoding)) < 2088960 and "{{desk." not in page, "工作台页面不完整或超限。")
    desk = api.Desk(work, desktop=True)
    try:
        home = desk.home()
        require(home.get("desk_patch") == v.VERSION and
                all(home.get(k) for k in ("cad_sheets", "cad_vectors", "cad_profiles", "cad_zip", "cad_vent", "cad_styles", "cad_check")),
                "工作台版本或 CAD 功能未就绪。")
        tool = api._review_link()
        require(tool and tool["sha256"] == v.REVIEW_SHA and Path(tool["path"]) == app / v.REVIEW,
                "离线复核组件不匹配。")
        import cad_standards
        catalog = cad_standards.catalog("RD-02")
        require(catalog["recommended_layers"]["DESIGN_LINE"]["width"] == 70 and
                any(r["id"] == "road-cross" for r in catalog["rules"]), "道路制图依据未加载。")
        check_scene(desk._case_data({}))

        def preview(project, page, **source):
            item = desk.request("export", dict(kind="cad_sheet", workspace_id=home["workspace_id"],
                                task="preview", project=project, page=page, mono=False, vectors=True, source=source))
            return item["pages"], item["vectors"]["measure"]

        pit = next(p for p in home["projects"] if p["name"] == v.PIT)
        pages, m = preview(v.PIT, 1, type="pit", name=v.PIT, pin=pit["modelStamp"])
        require([row["code"] for row in pages] == ["OP-01", "OP-02"] and m["axes"] == ["E", "Z"] and
                len(m["snap"]) == 39 and all(a["layer"].startswith("PIT_SEC_") for a in m["snap"]),
                "青峰 A–A′ 剖面不符。")
        west = api.S.status(work, v.WEST, verify=True)
        _, m = preview(v.CLOUD, 2, type="mine", name=v.WEST, pin=west["revision"], airway=88)
        x = [p[0] for g in m["snap"] if g["layer"] == "SECTION_PROFILE" for p in g["points"]]
        require(m["axes"] == ["U", "V"] and x and abs((max(x)-min(x))*m["world"][2]-5.6) < 1e-8,
                "西翼 V088 法向断面宽度错误。")
        wind = dict(type="mine", name=v.WEST, pin=west["revision"], airway=88, vent=True)
        view = desk.request("export", dict(kind="cad_sheet", workspace_id=home["workspace_id"], task="preview",
                            project=v.CLOUD, page=0, mono=False, vectors=True, source=wind, review=True,
                            styles={"UG-04": {"frame": {"border": "corner", "banner": "通风图核对"}}}))
        require([s["code"] for s in view["pages"]] == ["UG-04"] and
                view["appearance"]["family"] == "UG-04" and view["appearance"]["legend"] and
                view["review"]["sheet"] == "UG-04" and view["review"]["version"] == catalog["version"] and
                "KA 30-2026" in view["review"]["sources"] and view["vectors"]["pick"]["targets"] and
                view["vectors"]["measure"]["axes"] == ["E", "N"] and "通风图核对" in view["vectors"]["svg"],
                "V088 通风图或自定义图框预览失败。")
    finally:
        desk.close()


def task(job):
    """Only the freshly staged, validated Python runtime runs this worker."""
    root = v.local(Path.cwd())
    app, work = root / v.APP, root / v.WORK
    require(sys.flags.isolated and sys.dont_write_bytecode and Path(sys.executable) == app / v.PY,
            "需使用临时程序目录内的隔离运行库。")
    v.manifest(v.read(root / v.MANIFEST))

    def offline(event, args):
        if event in ("subprocess.Popen", "socket.connect", "socket.getaddrinfo", "os.startfile", "os.system"):
            raise RuntimeError("教学构建禁止联网及启动外部应用。")
    sys.addaudithook(offline)
    sys.path[:0] = [str(app / "examples/dual"), str(app / "skills/mining-cad/scripts"), str(app)]
    import start as lesson
    lesson.check_app(app)
    if job == "create":
        with lesson.start_guard(app):
            require(not os.path.lexists(work), "禁止复用已有教学工作区。")
            require(lesson.prepare(app) == work, "教学工作区位置异常。")
        return
    require(job == "check" and lesson.existing(work) == work, "教学入口异常。")
    for key, data in lesson.seed(lesson.HERE / v.PIT).items():
        require(v.read(work / "全矿项目" / v.PIT / key) == data, "青峰教学资料不匹配。")
    import native_cab
    for model in work.rglob("*.3dp"):
        for raw in native_cab.unpack(v.read(model)).values():
            screen(raw, (), False)
    check_desktop(app, work, lesson)


def worker(job, root, sandbox):
    sandbox.mkdir()
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "COMSPEC") if key in os.environ}
    for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "TMPDIR", "HOME",
                "WEBVIEW2_USER_DATA_FOLDER", "VENTSIM_DESIGN_HOME"):
        env[key] = str(sandbox)
    subprocess.run([str(root / v.APP / v.PY), "-I", "-B", "-X", "utf8", str(HERE / "build.py"),
                    "_worker", job], env=env, cwd=root, check=True, timeout=600,
                   stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def screen(data, markers, text):
    """Check generated data, never try to redact or modify a signed artifact."""
    lower = data.lower()
    require(not any(token in lower for token in markers), "检测到本机目录信息。")
    raw = lower.replace(b"\0", b"")
    require(not re.search(rb"[a-z]:[\\/]+users[\\/]|github_pat_[a-z0-9_]{20,}|-----begin [a-z ]*private key-----",
                          raw), "检测到本机标识或凭据。")
    if text:
        require(not re.search(rb"(?<![a-z])[a-z]:[\\/]|\\\\[^\\\s]+\\", raw), "教学资料中有绝对路径。")


def snapshot(root, markers=()):
    files, empty = {}, set()

    def fail(error):
        raise error

    for current, dirs, names in os.walk(root, onerror=fail):
        folder = Path(current)
        for child in dirs:
            v.local(folder / child)
        if not dirs and not names:
            empty.add(folder.relative_to(root).as_posix())
        for name in names:
            path = folder / name
            key = path.relative_to(root).as_posix()
            v.valid(key)
            raw = v.read(path)
            if key.startswith(v.WORK + "/"):
                screen(raw, markers, path.suffix.lower() in {".json", ".txt", ".csv", ".dxf"})
            files[key] = v.digest(raw)
    return files, empty


def pack(root, dest, markers):
    files, empty = snapshot(root, markers)
    v.check_files(lambda key: v.read(root / key), files, empty)
    doc = dict(version=v.VERSION, files=files, empty_dirs=sorted(empty))
    index = (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    with zipfile.ZipFile(dest, "x") as z:
        def add(key, data):
            info = zipfile.ZipInfo(v.PREFIX + key)
            info.create_system = 0
            info.external_attr = 0x10 if key.endswith("/") else 0x20
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

        for key in sorted(files):
            data = v.read(root / key)
            require(v.digest(data) == files[key], "构建期间文件有变化。")
            add(key, data)
        for key in sorted(empty):
            add(key + "/", b"")
        add(v.INDEX, index)
    return files | {v.INDEX: v.digest(index)}, empty


def unpack(dest, root, files, empty):
    # Only materialise names from the validated source inventory, never ZIP-provided paths.
    with zipfile.ZipFile(dest) as z:
        for key, pin in files.items():
            v.valid(key)
            data = z.read(v.PREFIX + key)
            require(v.digest(data) == pin, "解压回读校验失败。")
            put(root / key, data)
    for key in empty:
        v.valid(key)
        v.local(root / key).mkdir(parents=True)


def build(release, output, scratch_parent=None):
    require(os.name == "nt" and sys.version_info >= (3, 12), "请使用 Windows 和 Python 3.12 或更高版本。")
    release, dest = v.local(release), v.local(output)
    require(release.is_file() and not os.path.lexists(dest) and
            (not dest.is_relative_to(ROOT) or dest.parent == ROOT / "dist"), "请选择源码外或 dist 直属的新目录。")
    prep = load(v.local(ROOT / "tools" / ("prepare_" + v.REVISION + ".py")))
    require(prep.build.TARGETS["Portable"] == v.MANIFEST_SHA and prep.build.REVIEW_SHA == v.REVIEW_SHA,
            "构建器与公开源码版本不匹配。")
    parent = v.local(scratch_parent if scratch_parent is not None else tempfile.gettempdir())
    require(parent.is_dir() and not parent.is_relative_to(ROOT),
            "请用 --scratch-parent 指定源码树外的本机短目录。")
    with tempfile.TemporaryDirectory(prefix="mc-", dir=parent) as scratch:
        tmp = v.local(Path(scratch))
        kit = prep.prepare(release, tmp / "kit")
        root = tmp / "stage"
        copy_program(kit, root)
        worker("create", root, tmp / "generate")
        for name, data in v.guides().items():
            put(root / name, data)
        paths = (Path.home(), ROOT, tmp, dest, release)
        tokens = {s for p in paths for s in (str(p), str(p).replace("\\", "\\\\"), p.as_posix())}
        markers = {s.encode(codec).lower() for s in tokens for codec in ("utf8", "utf-16-le")}
        dest.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(prefix=".delivery-", dir=dest.parent) as staging:
            ready = Path(staging) / "ready"
            ready.mkdir()
            archive = ready / v.ARCHIVE
            files, empty = pack(root, archive, markers)
            with archive.open("rb") as stream:
                stamp = hashlib.file_digest(stream, "sha256").hexdigest()
            put(ready / (v.ARCHIVE + ".sha256.txt"), (stamp + "  " + v.ARCHIVE + "\n").encode())
            v.verify(archive, stamp)
            checked = tmp / "解压 验证"
            unpack(archive, checked, files, empty)
            require(snapshot(checked) == (files, empty), "解压目录与清单不符。")
            worker("check", checked, tmp / "check")
            require(snapshot(checked) == (files, empty), "程序检查期间产生了额外文件或修改。")
            require(v.verify(archive)[0] == stamp, "成包内容发生变化。")
            require(not os.path.lexists(v.local(dest)), "输出目录已被占用。")
            ready.rename(dest)
    return dest / v.ARCHIVE, stamp


def main():
    if sys.argv[1:2] == ["_worker"] and len(sys.argv) == 3:
        return task(sys.argv[2])
    parser = argparse.ArgumentParser(description="从原版 ZIP 和公开源码离线生成双案例便携包。")
    parser.add_argument("release", type=Path, help="原版 Portable 或 Complete ZIP")
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / ("portable-" + v.REVISION),
                        help="尚不存在的本机输出目录")
    parser.add_argument("--scratch-parent", type=Path,
                        help="已存在的本机短目录，仅在其中新建临时子目录，完成后清理")
    args = parser.parse_args()
    try:
        path, stamp = build(args.release, args.output, args.scratch_parent)
        print("双案例便携包已验证", path, stamp)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        if getattr(exc, "winerror", None) == 206:
            parser.error("路径过长。请用 --scratch-parent 指定较短的本机临时目录，并缩短 --output 路径。")
        parser.error(str(exc))


if __name__ == "__main__":
    main()
