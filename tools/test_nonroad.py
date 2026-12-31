"""Run the mining tests in this checkout while leaving road workflows out.

Shared catalog, permissions and disabled-button checks remain in scope.
Use the release runtime in isolated mode. No field projects are required.
"""
from pathlib import Path
import argparse
import json
import os
import sys
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKIP_FILES = {"test_hint_road", "test_cad_longitudinal"}
SKIP_METHODS = {
    "test_cad_zip": {"test_trusted_members_only_in_single_colour_and_grayscale_books",
                     "test_station_book_includes_its_csv_and_no_other_sheets"},
    "test_cad_preview_vectors": {"test_misaligned_axis_declarations_and_origin_markers",
                                 "test_synthetic_main_views"},
    "test_cad_review_flow": {"test_vector_preview_uses_the_same_seal_and_writes_nothing"},
    "test_cad_desk_extension": {
        "test_export_reads_sealed_rows_only_after_checking_bounds_and_revision",
        "test_plan_samples_match_exact_indices_and_keep_alert_bounds",
        "test_plan_only_reads_the_verified_road_in_the_selected_project",
    },
    "test_cad_sheets": {
        "test_road_profile_indices", "test_road_book", "test_road_review_book_has_one_row_per_station",
        "test_partial_or_unverified_road_output_is_not_published",
        "test_unavailable_road_dwg_leaves_checked_dxf_and_pdf_only",
    },
    "test_yunxiu": {"test_road_connectors_and_elevation"},
    "test_link_services": {"test_hint_compare_distinguishes_changes"},
    "test_mining_desk": {"test_road_from_files_through_server",
                         "test_refuse_missing_survey_and_unsupported_turn"},
    "test_mining_suite": {"test_road_only"},
    "test_native_exchange": {
        "test_separate_runs_and_immutable_inputs",
        "test_known_fields_do_not_certify_native_import",
        "test_control_point_variations",
        "test_symlink_or_hard_link_rejected",
        "test_original_paired_example_if_installed",
    },
}


def flatten(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from flatten(case)
        else:
            yield case


def main():
    ap = argparse.ArgumentParser(description="运行矿山非道路回归。默认向终端输出，不启动专业软件窗口。")
    ap.add_argument("--list", action="store_true", help="只列出选中的测试")
    ap.add_argument("--report", type=Path, help="可选，向尚不存在的 JSON 文件写入测试清单与结果")
    args = ap.parse_args()
    if args.report:
        args.report = args.report.absolute()
        if args.list or os.path.lexists(args.report) or not args.report.parent.is_dir():
            ap.error("需要新建的文件路径，且不能与 --list 同时使用。")
    os.chdir(ROOT)
    sys.dont_write_bytecode = True
    cases, omitted, seen = [], [], set()
    for case in flatten(unittest.defaultTestLoader.discover(str(ROOT / "tests"), "test_*.py")):
        name = case.id()
        module, method = name.split(".")[0], name.split(".")[-1]
        if name in seen:
            raise RuntimeError("重复测试编号 " + name)
        seen.add(name)
        if module in SKIP_FILES or method in SKIP_METHODS.get(module, ()):
            omitted.append(name)
            continue
        words = set((module + "_" + method).split("_"))
        if words.intersection({"road", "roads", "hintcad"}) or method.startswith("test_hint_"):
            ap.error("请先给新增的道路测试分类 " + name)
        cases.append(case)
    if not cases or not omitted:
        ap.error("测试目录或排除规则异常。")
    ids = [case.id() for case in cases]
    print(f"本次选中 {len(ids)} 项，排除 {len(omitted)} 项道路测试。", flush=True)
    if args.list:
        print("\n".join(ids))
        return 0
    start = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(cases))
    ok = (result.wasSuccessful() and not result.skipped and result.testsRun == len(ids))
    if args.report:
        report = dict(ok=ok, total=result.testsRun, methods=ids, excluded=omitted,
                      skipped=[t.id() for t, _ in result.skipped],
                      errors=[t.id() for t, _ in result.errors],
                      failures=[t.id() for t, _ in result.failures],
                      unexpected=[t.id() for t in result.unexpectedSuccesses],
                      seconds=round(time.monotonic() - start, 3))
        with args.report.open("x", encoding="utf8") as output:
            json.dump(report, output, ensure_ascii=False, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
