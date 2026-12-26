"""Assemble an evidence-linked review workspace using the local design CLI engines."""
from __future__ import annotations

import argparse
import contextlib
import html
import io
import json
import math
import os
import re
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from urllib.parse import quote

import design
import design_drifts
import design_forms
import design_inputs as fields
import design_road
import design_systems

ROLES = {"geo": "地质", "basis": "设计条件", "combined": "综合", "support": "仅索引"}
EXTRAS = {"mapping": "字段映射", "drill": "钻孔模型", "systems": "配套工况",
          "road": "道路条件", "drifts": "井巷断面"}
MODES = {"open": "露天", "underground": "地下"}
AUDIT, FORMS, PLAN = "01_核查", "02_补表", "03_方案"
GRID, SYSTEMS, ROAD, DRIFTS = "04_原块", "05_配套", "06_道路", "06_井巷"
TEMPLATE = "工况空表.json"
WARNING = ("本稿只供方案复核。工程地质、水文、稳定性、通风、安全设施、环保、用地、"
           "复垦、许可和投资等由相应专业另核。未验证 3DMine 原生导入与回导，不能据此施工或签批。")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_path(path):
    require(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)(),
            "拒绝重定向路径 " + str(path))


def local_file(base, relative):
    """The project can only name regular files under its own folder."""
    require(isinstance(relative, str) and 0 < len(relative) <= 1024, "输入路径须为相对文件名")
    path = base
    for part in re.split(r"[\\/]", relative):
        require(part not in {"", ".", ".."} and not part.endswith((" ", "."))
                and not re.search(r'[<>:"|?*\x00-\x1f]', part)
                and not (os.path.isreserved(part) if hasattr(os.path, "isreserved")
                         else PureWindowsPath(part).is_reserved()), "拒绝输入路径 " + relative)
        path /= part
        check_path(path)
    require(path.is_file() and path.resolve().is_relative_to(base), "输入缺失或越界 " + relative)
    return path


def project_inputs(project):
    config = design.load(project)
    require(isinstance(config, dict) and config.get("schema") == "3dmine-project/1",
            "项目须声明 schema 为 3dmine-project/1")
    extra = config.keys() - ROLES.keys() - EXTRAS.keys() - {"schema", "grade", "word", "sheets"}
    require(not extra, "未知项目字段 " + "、".join(sorted(extra)))
    require(not ("road" in config and "drifts" in config), "分开建立露天和地下项目")
    for key in ("word", "sheets"):
        require(type(config.get(key, True)) is bool, key + " 仅允许 true 或 false")
    grade = config.get("grade", "GRADE")
    require(isinstance(grade, str), "grade 须为原块品位列名")
    design_forms.validate_field(grade)
    files, used, names = [], set(), set()

    def register(path, role):
        rel = path.relative_to(project.parent).as_posix()
        require(rel.casefold() not in used, "同一文件被重复指定 " + rel)
        used.add(rel.casefold())
        files.append(dict(file=rel, role=role, bytes=path.stat().st_size, sha256=design.sha(path)))
        return path

    register(project, "项目")
    paths = {}
    for key, title in ROLES.items():
        refs = config.get(key, [])
        require(isinstance(refs, list), key + " 须为相对路径数组")
        paths[key] = []
        for ref in refs:
            file = register(local_file(project.parent, ref), title)
            require(file.name.casefold() not in names, "原件文件名重复 " + file.name)
            names.add(file.name.casefold())
            paths[key].append(file)
    require(paths["geo"] or paths["combined"], "请提供 geo 或 combined 地质资料")
    for key, title in EXTRAS.items():
        if key in config:
            path = local_file(project.parent, config[key])
            require(path.suffix.lower() == ".json", title + " 须为 JSON")
            paths[key] = register(path, title)
    if "drill" in paths:
        drill = paths["drill"]
        tabs = design.load(drill)["files"]
        require(isinstance(tabs, dict) and set(tabs) == {"collar", "survey", "assay"},
                "建模配置需指向定位、测斜、化验三表")
        for tab, title in (("collar", "定位"), ("survey", "测斜"), ("assay", "化验")):
            file = local_file(drill.parent, tabs[tab]["file"])
            require(file.parent == drill.parent and file.suffix.lower() == ".csv", "钻孔三表须为同目录 CSV")
            register(file, title)
    return config, paths, files


def check_word(saved, rebuilt):
    # ZIP member timestamps vary. Bound all comparisons by the trusted rebuilt member sizes.
    with zipfile.ZipFile(saved) as a, zipfile.ZipFile(rebuilt) as b:
        require(a.namelist() == b.namelist(), "Word 部件清单变化")
        for x, y in zip(a.infolist(), b.infolist()):
            require(x.file_size == y.file_size and a.read(x) == b.read(y), "Word 部件变化 " + y.filename)


def compare_plan(saved, rebuilt):
    """Rebuild from originals, then reuse the validated package for manifest-bound satellites."""
    design.verify(saved)
    old, new = (design.load(p / "manifest.json") for p in (saved, rebuilt))
    require(old.keys() == new.keys() and old["status"] == new["status"], "方案状态变化")
    left, right = old["files"], new["files"]
    require(left.keys() == right.keys(), "原件重建所得方案文件清单不同")
    for name in right:
        if name == "方案复核稿.docx":
            check_word(saved / name, rebuilt / name)
        else:
            require(left[name] == right[name], "与原件重建的方案不符 " + name)


def make_forms(out, case, mode=None, grade=None):
    opts = SimpleNamespace(command="blank" if mode else "centroids", case=case,
                           out=out, mode=mode, grade=grade)
    with contextlib.redirect_stdout(io.StringIO()):
        design_forms.make(opts)
    return design.load(out / "记录.json")


class Review:
    def __init__(self, project, root, prior):
        self.project, self.root, self.prior = project, root, prior
        self.config, self.paths, self.files = project_inputs(project)
        self.steps, self.rows, self.links = [], [], []
        self.study = False
        self.case = root / PLAN

    def row(self, kind, item, value=None, unit="", note="", link=""):
        self.rows.append([kind, item, value, unit, note, link])

    def step(self, title, state, note="", link=""):
        self.steps.append([title, state, note, link])

    def compare(self, title, value, ref, unit, link):
        require(math.isfinite(value) and math.isfinite(ref), "对账值无效 " + title)
        delta = value - ref
        require(math.isclose(value, ref, rel_tol=2e-8, abs_tol=1e-6),
                f"{title} 差异 {delta:g} {unit}")
        self.row("对账", title + "差值", delta, unit, f"{value:,.8g} 与 {ref:,.8g}", link)

    def error(self, step, exc):
        detail = str(exc).replace(str(self.root), "本轮").replace(str(self.project.parent), "资料目录")
        detail = re.sub(r"(\.(?:design|forms|road|drifts|systems)-)[\w-]+", "临时目录", detail)
        self.step(step, "未完成", f"{type(exc).__name__} · {detail[:500]}")

    def attempt(self, step, fn):
        # Each engine commits only to its own new folder. Never mark a failed branch as completed.
        try:
            fn()
        except Exception as exc:
            self.error(step, exc)

    def run(self):
        p = self.paths
        kw = dict(geo=p["geo"], conditions=p["basis"], combined=p["combined"], refs=p["support"],
                  drill=p.get("drill"), mapping=p.get("mapping"))
        audit_dir = self.root / AUDIT
        limited = False
        try:
            audit = design.build(out=audit_dir, extract_only=True, **kw)
        except Exception as exc:
            if not (kw["drill"] or kw["mapping"]):
                raise
            self.error("附加取证", exc)
            limited = True
            audit = design.build(out=audit_dir, extract_only=True, **{**kw, "drill": None, "mapping": None})
        self.step("资料核查", "仅原件" if limited else "有阻断" if audit["errors"] else "已取证",
                  f'{audit["record_count"]} 条摘录，{audit["binding_count"]} 条绑定。'
                  + ("未采用指定映射和钻孔试算，停止设计。" if limited else ""), f"{AUDIT}/index.html")
        spec = design.load(audit_dir / "design.json")
        self.name = spec.get("name") or "待核实项目"
        self.mode = spec.get("mode")
        self.teaching = audit["teaching"]
        for mode in ([self.mode] if self.mode in MODES else MODES):
            label = MODES[mode]
            folder = f"{FORMS}/{label}"
            empty = make_forms(self.root / folder, audit_dir, mode)
            self.step(label + "补表", "已生成", f'按缺项列出 {empty["tables"]} 张空表，请另核已出现的表格。',
                      folder + "/补表说明.md")
            self.links.append((label + "字段字典", folder + "/字段字典.csv"))
        if limited or audit["errors"]:
            self.step("方案及专项", "已阻断", "先核对资料版本、字段出处和缺项。", AUDIT + "/问题清单.csv")
        else:
            try:
                audit = self.build_plan(kw)
            except Exception as exc:
                self.error("方案及专项", exc)
            else:
                for file in ("design.json", "evidence.json", "mapping.json", "sources/sources.json"):
                    require(design.sha(audit_dir / file) == design.sha(self.case / file),
                            "核查与方案依据发生变化 " + file)
                if self.prior is not None:
                    compare_plan(self.prior / PLAN, self.case)
                    self.case = self.prior / PLAN
                self.study = audit["status"] == "study" and not audit["errors"]
                if self.study:
                    self.step("方案", "已计算", "仅限本次资料和给定条件。", PLAN + "/index.html")
                    self.summarize(spec)
                    self.attempt("原块", self.grid)
                    self.attempt("配套", self.systems)
                    if not (self.root / SYSTEMS / "systems.json").is_file():
                        fields.json_write(self.root / TEMPLATE, design_systems.template(spec, design.sha(self.case / "design.json")))
                        self.links.append(("工况空表", TEMPLATE))
                    self.attempt("道路" if self.mode == "open" else "井巷", self.transport)
                else:
                    self.step("方案及专项", "已阻断", "进一步核对几何及计量。", PLAN + "/问题清单.csv")
        prefix = PLAN if self.case.is_dir() else AUDIT
        for issue in audit["errors"]:
            self.row("阻断", "核查", note=issue, link=prefix + "/问题清单.csv")
        for item in audit["supplement"]:
            self.row("待补", fields.title(item), link=prefix + "/问题清单.csv")
        for note in audit["notices"]:
            self.row("复核", "核查提示", note=note, link=prefix + "/问题清单.csv")
        require(self.files == project_inputs(self.project)[2], "计算中来源版本发生变化")
        return self.export()

    def build_plan(self, kw):
        settings = {key: self.config.get(key, True) for key in ("word", "sheets")}
        # If an optional renderer fails, retain the core study and any other usable format.
        for key, title in (("sheets", "图册"), ("word", "Word 报告")):
            if not settings[key]:
                self.step(title, "未请求")
        while True:
            try:
                result = design.build(out=self.case, exchange=True, phases=True, **settings, **kw)
                break
            except Exception as exc:
                frames = []
                tb = exc.__traceback__
                while tb:
                    frames.append(Path(tb.tb_frame.f_code.co_filename).name)
                    tb = tb.tb_next
                if "design_sheets.py" in frames and settings["sheets"]:
                    self.error("图册", exc)
                    settings["sheets"] = False
                elif "design_write.py" in frames and settings["word"]:
                    self.error("Word 报告", exc)
                    settings["word"] = False
                else:
                    raise
        if result["status"] == "study":
            for key, title, file in (("sheets", "图册", "方案图册.pdf"), ("word", "Word 报告", "方案复核稿.docx")):
                if settings[key]:
                    require((self.case / file).is_file(), title + "缺失")
                    self.step(title, "已生成", "须人工复核图面、页码和版次。", PLAN + "/" + file)
        return result

    def summarize(self, spec):
        def read(rel):
            return design.load(self.case / rel)

        self.geom = g = read("geometry/geometry.json")["metrics"]
        self.calc = calc = read("parts/calc.json")
        self.capacity = cap = read("capacity/capacity.json")
        m = calc["metrics"]
        x = read("exchange/exchange.json")
        phase = read("phases/phases.json")
        self.step("交换与分期", "已生成", f'原块 {x["blocks"]} 个，原计划 {phase["plans"]["base"]} 年。',
                  PLAN + "/phases/index.html")
        self.links.extend((title, PLAN + "/" + link) for title, link in (
            ("主图 DXF", "geometry/design.dxf"), ("三维模型", "geometry/model.html"),
            ("原块模型", "exchange/blocks.html"), ("裁切模型", "exchange/cut.html"),
            ("分组交量", "cut/parts.csv"), ("分组计量", "parts/groups.csv"),
            ("年计划", "parts/schedule.csv"), ("原安排校核", "capacity/原安排校核.csv"),
            ("方案条件", "design.json")))
        if cap["scenario"]:
            self.links.append(("能力约束试算", PLAN + "/capacity/能力约束试算.csv"))
        self.row("条件", "方案版本", spec["site"].get("revision"), note=spec["site"].get("method", ""))
        self.row("条件", "模型日期", spec["basis"].get("model_date"),
                 note=spec["crs"] + " · " + spec["z_datum"])
        self.row("条件", "组分", spec["basis"]["component"], note=spec["basis"].get("grade_basis", ""))
        self.row("条件", "模型原矿", spec["basis"].get("model_ore_t"), "t",
                 spec["basis"].get("model_scope", ""), PLAN + "/字段出处.csv")
        for key, title, unit in (
            ("target_m3", "几何目标", "m³"), ("total_m3", "纳入计量体积", "m³"),
            ("gap_m3", "计量覆盖缺口", "m³"), ("ore_t", "入选原矿", "t"),
            ("grade_pct", "原矿品位", "%"), ("waste_t", "明确废石", "t"),
            ("excluded_t", "排除量", "t"), ("recovered_t", "回收矿量", "t"),
            ("dilution_t", "混入量", "t"), ("mixed_t", "采出混合矿", "t"),
            ("mixed_grade_pct", "采出品位", "%"), ("life_y", "等效年限", "年"),
            ("years", "原计划生产期", "年"), ("balance_after_capex_yuan", "扣投资后简化收支", "元")):
            self.row("计量" if m.get(key) is not None else "待补", title, m.get(key), unit,
                     "仅作方案比较，未折现。" if unit == "元" else "", PLAN + "/parts/calc.json")
        self.row("产能", "给定年产量", spec["production"]["ore_per_year_t"], "t/年",
                 "采出混合矿口径", PLAN + "/design.json")
        for key, title, unit in (("scenario_years", "能力约束试算", "年"), ("fleet_capacity_tpy", "年运输能力", "t/年"),
                                 ("space_balance_m3", "废石接纳空间余量", "m³")):
            value = cap["metrics"].get(key)
            self.row("产能" if value is not None else "待补", title, value, unit, link=PLAN + "/capacity/capacity.json")
        for row in cap["baseline"]:
            for key, title in (("fleet_gap_t", "运输"), ("plant_gap_t", "加工")):
                gap = row[key]
                if gap is None or gap > 1e-6:
                    self.row("待补" if gap is None else "缺口", f'原计划第 {row["year"]} 年{title}', gap, "t",
                             link=PLAN + "/capacity/原安排校核.csv")
        self.compare("交换原块与方案块数", x["blocks"], len(spec["blocks"]), "块", PLAN + "/exchange/exchange.json")
        self.compare("裁切模型与原始交量", x["total_m3"], m["raw_total_m3"], "m³", PLAN + "/exchange/exchange.json")
        self.compare("年度回放与采出量", phase["mixed_t"], m["mixed_t"], "t", PLAN + "/phases/phases.json")
        if "drill" in self.paths:
            self.step("钻孔试算", "已计算", "核对地质域、孔迹、未估块与整孔留验。", PLAN + "/drilling/model.json")
            self.links.extend((title, PLAN + "/drilling/" + file) for title, file in (
                ("钻孔及块心", "钻孔与块心.dxf"), ("试算块段", "矿岩块段.csv"),
                ("整孔留验", "整孔留验.csv"), ("未估块", "未估块.csv")))
            dm = read("drilling/model.json")["metrics"]
            self.compare("钻孔已估与原块", dm["estimated"], x["blocks"], "块", PLAN + "/drilling/model.json")
            for key, title in (("estimated", "已估"), ("unestimated", "未估"), ("partial", "跨域")):
                self.row("钻孔", title, dm[key], "块", link=PLAN + "/drilling/model.json")
        if self.mode == "open":
            self.row("露天", "理想坑体", g["pit_volume_m3"], "m³", link=PLAN + "/geometry/geometry.json")
            terrain = g.get("terrain_cut_m3")
            self.row("露天" if terrain is not None else "待补", "地形限制下切方", terrain, "m³",
                     "未嵌入道路。缺地表时仅核理想坑体。", PLAN + "/geometry/geometry.json")
        else:
            self.row("地下", "采场体积", g["stope_volume_m3"], "m³", "未扣井巷交叠。", PLAN + "/geometry/geometry.json")
        for note in calc["warnings"]:
            self.row("复核", "计量口径", note=note, link=PLAN + "/parts/calc.json")

    def grid(self):
        info = make_forms(self.root / GRID, self.case, grade=self.config.get("grade", "GRADE"))
        self.compare("质心文本与原块", info["count"], design.load(self.case / "exchange/exchange.json")["blocks"],
                     "块", GRID + "/记录.json")
        self.step("原块质心", "已生成", f'{info["mode"]}自检 · {info["component"]} 使用列 {info["grade"]}。',
                  GRID + "/导入说明.md")
        self.links.extend([("质心文本", GRID + "/质心.txt"), ("文本自检", GRID + "/输入自检/summary.txt")])

    def systems(self):
        if "systems" not in self.paths:
            self.step("配套", "待补", "依据生成的工况空表补充有出处的条件。", TEMPLATE)
            return
        data = design_systems.build(self.case / "design.json", self.paths["systems"], self.root / SYSTEMS)
        kind = data["source"]["schedule"]
        annual = data["annual"]
        schedule = self.calc["schedule"] if kind == "baseline" else self.capacity["scenario"]
        require([r["year"] for r in schedule] == [r["year"] for r in annual] and annual, "配套与生产年份不同")
        for key, title in (("mixed_t", "混合矿"), ("waste_t", "废石"), ("excluded_t", "排除量")):
            if all(row.get(key) is not None for row in annual):
                dif = max(abs(a[key] - b[key]) for a, b in zip(schedule, annual))
                self.compare("配套与年表" + title + "最大绝对", dif, 0, "t", SYSTEMS + "/生产年表.csv")
            else:
                self.row("待补", "配套与年表" + title + "未逐年对齐", link=SYSTEMS + "/生产年表.csv")
        for group in data["overview"]:
            for key, title in (("shortage", "有缺口"), ("mismatch", "不闭合"), ("paths", "待核通路"), ("pending", "待补")):
                self.row("配套" if not group[key] else "待补" if key == "pending" else "异常",
                         group["case"] + " · " + title, group[key], "项",
                         "按工况、年份和指标逐行统计。", SYSTEMS + "/异常与缺项.csv")
        self.step("配套", "已计算", design_systems.SCHEDULE[kind] + "。各工况分列，不改变原计划。",
                  SYSTEMS + "/index.html")
        self.links.extend([("配套工况对照", SYSTEMS + "/工况对照.csv"), ("工况出处", SYSTEMS + "/工况出处.csv")])

    def transport(self):
        file = self.case / "design.json"
        g = self.geom
        if self.mode == "open":
            require("drifts" not in self.paths, "露天方案不适用井巷条件")
            if "road" not in self.paths:
                self.step("道路", "待补", "未给道路专项条件，仅保留方案中心线核查。")
                return
            cond = design_road.load(self.paths["road"])
            require(isinstance(cond, dict), "道路条件须为 JSON 对象")
            require("crossfall_pct" in cond, "缺少有据的左右横坡，暂缓道路平台量算")
            data = design_road.build(design_road.load(file), self.root / ROAD, cond)
            m, link = data["metrics"], ROAD + "/road.json"
            if data["road_source"] == "open.road":
                self.compare("道路与方案中心线", m["horizontal_m"], g["road_horizontal_m"], "m", link)
            else:
                self.row("复核", "补充线位与方案平距差", m["horizontal_m"] - g["road_horizontal_m"], "m",
                         "另给路线。不得据此修改原境界、工程量或排产。", link)
            self.row("道路", "路线平距", m["horizontal_m"], "m", link=link)
            for key, title in (("grade_within_limit", "纵坡"), ("mine_inside", "平面矿界"),
                               ("mine_z_inside", "标高范围"), ("land_inside", "用地边界")):
                if m.get(key) is not True:
                    self.row("待补" if m.get(key) is None else "异常", "道路 · " + title,
                             note="缺资料" if m.get(key) is None else "超出给定范围，请复核。", link=link)
            self.row("道路", "平台缺测", m["missing_m2"], "m²", link=link)
            for key, title in (("cut_m3", "平台切方"), ("fill_m3", "平台填方"),
                               ("common_cut_m3", "与坑内切方重复"), ("additional_cut_m3", "扣重后新增切方")):
                value = (m["quantities"] or {}).get(key)
                self.row("道路" if value is not None else "待补", title, value, "m³", "仅核平台投影。", link)
            for note in data["notes"]:
                self.row("复核", "道路边界", note=note, link=link)
            self.step("道路", "已计算", "单独量算平台，未并入坑体。", ROAD + "/index.html")
            self.links.append(("道路与坑壳", ROAD + "/overlay.dxf"))
        else:
            require("road" not in self.paths, "地下方案不适用露天道路条件")
            if "drifts" not in self.paths:
                self.step("井巷", "待补", "未给断面和轴向条件，仅保留方案参考矩形。")
                return
            data = design_drifts.build(file, self.root / DRIFTS, self.paths["drifts"])
            m, link = data["metrics"], DRIFTS + "/drifts.json"
            self.compare("井巷与方案线路", m["length_m"], g["access_length_m"] + g["drift_length_m"], "m", link)
            self.compare("井巷与方案矩形", m["original_rectangle_m3"], g["reference_excavation_m3"], "m³", link)
            self.row("井巷", "井巷总长", m["length_m"], "m", link=link)
            self.row("井巷", "实体毛掘进量", m["gross_m3"], "m³", "未扣交叉和采场重叠。", link)
            self.row("井巷", "毛量减矩形参考量", m["gross_m3"] - g["reference_excavation_m3"], "m³",
                     "核对断面形状和接头。", link)
            self.row("井巷", "相交段对", m["overlap_pairs"], "对", "两两交量不能直接累加扣重。", DRIFTS + "/contacts.csv")
            for note in data["warnings"]:
                self.row("复核", "井巷接触", note=note, link=link)
            self.step("井巷", "已计算", "单独量算实体毛量，未并入净工程量。", DRIFTS + "/review.html")
            self.links.extend([("井巷实体", DRIFTS + "/viewer.html"), ("井巷 DXF", DRIFTS + "/drifts.dxf")])

    def export(self):
        status = "blocked" if not self.study else "partial" if any(
            row[1] == "未完成" for row in self.steps) else "study"
        links = [("问题清单", AUDIT + "/问题清单.csv"), ("字段出处", AUDIT + "/字段出处.csv"),
                 ("原件清单", AUDIT + "/资料清单.csv"), ("原文摘录", AUDIT + "/sources/sources.json"),
                 ("勘验问题", AUDIT + "/candidates/勘验问题.md"), ("字段映射", AUDIT + "/mapping.json"),
                 *self.links, ("总览表", "总览.csv"), ("项目记录", "project.json")]
        columns = ["分类", "项目", "数值或状态", "单位", "口径及复核意见", "成果位置"]
        data = dict(schema="3dmine-project-result/1", status=status, name=self.name,
                    teaching=self.teaching, mode=MODES.get(self.mode, "待核实"), files=self.files,
                    steps=self.steps, columns=columns, rows=self.rows, links=links, limits=WARNING)
        fields.json_write(self.root / "project.json", data)
        fields.csv_write(self.root / "总览.csv", [
            columns, ["范围", self.name, status, "", WARNING, "project.json"],
            *[["步骤", title, state, "", note, path] for title, state, note, path in self.steps],
            *self.rows, *[["来源", r["role"], r["file"], "", r["sha256"], "project.json"] for r in self.files]])
        for path in {r[-1] for r in [*self.rows, *self.steps, *links] if r[-1]}:
            require((self.root / path).is_file(), "总览目标不存在 " + path)
        (self.root / "index.html").write_text(page(data), encoding="utf-8")
        return data


STYLE = """
*{box-sizing:border-box}body{margin:auto;max-width:1260px;padding:2vw;font:16px/1.62 'Microsoft YaHei',sans-serif;
color:#18383d;background:#f4f6f2}header{background:#103e47;color:#fff;padding:24px 28px;border-top:6px solid #c28d43}
h1{font-size:clamp(1.5rem,4vw,2.1rem);margin:.5rem 0}h2{font-size:1.2rem;margin:1.6rem 0 .65rem}
header p{margin:.3rem 0;color:#e1edec}nav{padding:.7rem 0}a{color:#00645d;text-underline-offset:3px}
nav a{display:inline-block;margin:4px 8px 2px 0;padding:.28rem .6rem;border-radius:4px;border:1px solid #b9d0c8;background:white}
.box{overflow:auto}table{width:100%;border-collapse:collapse;background:white;font-size:.93rem}
th,td{text-align:left;padding:.52rem .68rem;border-bottom:1px solid #d9e2df;vertical-align:top}
th{background:#dce7e5;color:#163941;white-space:nowrap}td{min-width:90px;overflow-wrap:anywhere}
td:nth-child(2){min-width:150px}td:last-child{width:80px}td:nth-child(3){font-variant-numeric:tabular-nums}
.alert{background:#fff2dd;color:#7e3613}summary{cursor:pointer;font-weight:bold}details{margin:1.2rem 0}
@media print{.box{overflow:visible}td,th{font-size:8pt;min-width:0!important;padding:3px}tr{break-inside:avoid}}
"""


def page(d):
    def esc(x):
        return html.escape(str(x))

    def fmt(x):
        if x is None:
            return "—"
        return f"{x:,.8g}" if isinstance(x, float) else esc(x)

    def anchor(text, path):
        return f'<a href="{quote(path)}">{esc(text)}</a>' if path else ""

    def table(cols, rows):
        head = "".join(f"<th>{esc(s)}</th>" for s in cols)
        body = []
        for row in rows:
            mark = ' class="alert"' if any(v in {"有阻断", "阻断", "已阻断", "未完成", "异常", "缺口", "待补"}
                                         for v in row[:2]) else ""
            cells = "".join(f"<td>{fmt(v)}</td>" for v in row[:-1])
            body.append(f'<tr{mark}>{cells}<td>{anchor("打开", row[-1])}</td></tr>')
        return f'<div class="box"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'

    status = {"study": "方案已算 · 仍须复核", "partial": "方案已算 · 部分步骤未完成",
              "blocked": "计算暂停 · 先核资料与问题"}[d["status"]]
    name = esc(d["name"])
    label = "虚构教学 · " if d["teaching"] else ""
    nav = "".join(anchor(*p) for p in d["links"])
    result = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{name} · 方案总览</title>
<style>{STYLE}</style><body><header>{label}{esc(d["mode"])}　/　{status}<h1>{name}</h1>
<p>{esc(d["limits"])}</p></header><nav>{nav}</nav>
<h2>本轮范围</h2>""", table(["步骤", "状态", "说明", "成果"], d["steps"])]
    for title, kinds in (("阻断、缺口与待补", {"阻断", "缺口", "待补", "异常"}),
                         ("方案指标及专项", {"条件", "计量", "产能", "钻孔", "配套", "露天", "地下", "道路", "井巷"}),
                         ("同源数据对账", {"对账"}), ("专业复核提示", {"复核"})):
        rows = [r for r in d["rows"] if r[0] in kinds]
        if rows:
            result.extend([f"<h2>{title}</h2>", table(d["columns"], rows)])
    src = [[r["role"], r["file"], r["sha256"], "project.json"] for r in d["files"]]
    result.extend(["<h2>依据与版本</h2>", table(["角色", "相对路径", "SHA-256", "记录"], src),
                   "<p>同源重建只检验所列资料和程序成果的一致性。缺失值以空白或横线表示。"
                   "各专业仍需对照原件和现场条件复核。</p></body></html>"])
    return "".join(result)


def manifest(root, status):
    return dict(schema="3dmine-project-manifest/1", status=status, files=design.inventory(root))


def execute(project, target, verify=False):
    check_path(project)
    check_path(target)
    project, target = project.resolve(strict=True), target.resolve()
    require(project.is_file() and project.suffix.lower() == ".json", "请提供项目 JSON 文件")
    require(not project.is_relative_to(target), "项目文件须放在成果目录外")
    if verify:
        require(target.is_dir(), "需要已有结果目录")
        check_path(target / "manifest.json")
        prior = design.load(target / "manifest.json")
        require(prior == manifest(target, prior["status"]), "成果清单不符，有增删或改动")
        require(project_inputs(project)[2] == design.load(target / "project.json")["files"],
                "原件或项目配置的版本与成果记录不同")
        base = None
    else:
        require(not target.exists(), "输出目录已存在，请另选新目录")
        require(not any((p / "manifest.json").exists() for p in target.parents), "请将新输出放在已有核验包之外")
        target.parent.mkdir(parents=True, exist_ok=True)
        base = target.parent
    with tempfile.TemporaryDirectory(dir=base, prefix=".project-") as td:
        stage = Path(td) / "result"
        stage.mkdir()
        data = Review(project, stage, target if verify else None).run()
        new = manifest(stage, data["status"])
        if verify:
            # The plan was compared separately including Word parts and manifest-bound outputs.
            names = set(new["files"]) | set(prior["files"])
            changed = [f for f in sorted(names) if not (stage / PLAN).is_dir() or not f.startswith(PLAN + "/")
                       if new["files"].get(f) != prior["files"].get(f)]
            require(not changed and new["status"] == prior["status"], "与同源重建结果不符 " + "、".join(changed[:6]))
            require(prior == manifest(target, data["status"]) == design.load(target / "manifest.json"),
                    "核验期间成果发生变化")
        else:
            fields.json_write(stage / "manifest.json", new)
            check_path(target)
            require(not target.exists(), "输出已占用")
            stage.rename(target)
    return dict(action="同源重建一致" if verify else "已生成总览", status=data["status"],
                steps={r[0]: r[1] for r in data["steps"]}, index=str(target / "index.html"))


def main():
    parser = argparse.ArgumentParser(description="从项目资料生成矿山方案复核稿，或从相同原件重新核验")
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("project", type=Path, help="项目 JSON，各输入相对其所在目录")
    parser.add_argument("--out", required=True, type=Path, help="build 用新目录，verify 用已有总览目录")
    args = parser.parse_args()
    try:
        result = execute(args.project, args.out, args.action == "verify")
    except Exception as exc:
        parser.exit(2, f"未完成。{type(exc).__name__} · {exc}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "study" else 1


if __name__ == "__main__":
    raise SystemExit(main())
