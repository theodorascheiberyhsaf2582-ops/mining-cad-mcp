#!/usr/bin/env python3
"""Verify locally recorded 3DMine artifacts without loading or starting them."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys


SCHEMA = "3dmine-local-profile/1"


def _profile_errors(profile):
    """Reject incomplete profiles rather than silently skipping evidence groups."""
    errors = []
    def path_value(value, label, absolute=True):
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            errors.append(label + ": invalid_path")
            return
        path = Path(value)
        if absolute and not path.is_absolute():
            errors.append(label + ": absolute_path_required")
        if not absolute and (path.is_absolute() or path.drive or ".." in path.parts):
            errors.append(label + ": workspace_relative_path_required")
    def entry(value, label, absolute=True, role=False, compiled=False):
        if not isinstance(value, dict):
            errors.append(label + ": object_required")
            return
        path_value(value.get("path"), label + ".path", absolute)
        if not isinstance(value.get("sha256"), str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value["sha256"]):
            errors.append(label + ": invalid_sha256")
        if role and (not isinstance(value.get("role"), str) or not value["role"].strip()):
            errors.append(label + ": role_required")
        if compiled:
            path_value(value.get("compiled_workspace_root"), label + ".compiled_workspace_root")
    path_value(profile.get("workspace_root"), "workspace_root")
    path_value(profile.get("python_executable"), "python_executable")
    entry(profile.get("application"), "application")
    for group in ("reports", "native_plugins", "protected_installation_files"):
        values = profile.get(group)
        if not isinstance(values, list) or not values:
            errors.append(group + ": nonempty_list_required")
            continue
        for i, value in enumerate(values):
            entry(value, group + "[" + str(i) + "]",
                  absolute=group == "protected_installation_files",
                  role=group != "protected_installation_files", compiled=group == "native_plugins")
    reports = profile.get("reports")
    if isinstance(reports, list):
        roles = [r.get("role") for r in reports if isinstance(r, dict)]
        if len(roles) != 2 or roles.count("increment") != 1 or roles.count("roundtrip") != 1:
            errors.append("reports: exactly_one_increment_and_roundtrip_required")
    return errors


def _entry(checks, category, role, path, ok, error=None):
    item = {"category": category, "role": role, "path": str(path), "ok": bool(ok)}
    if error:
        item["error"] = error
    checks.append(item)


def _hash_check(checks, category, role, path, expected):
    try:
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        ok = actual.lower() == str(expected).lower()
        _entry(checks, category, role, path, ok, None if ok else "sha256_mismatch")
        return ok
    except OSError as exc:
        _entry(checks, category, role, path, False, "unreadable_or_missing: " + str(exc))
        return False


def check_environment(profile_path, project_root=None):
    """Return a JSON-serializable verification report; never inspects live UI/API state."""
    profile_path = Path(profile_path).expanduser()
    checks = []
    result = {
        "profile": str(profile_path), "checks": checks,
        "historical_evidence_verified": False,
        "file_checks_passed": False,
        "ui_state_checked": False,
        "live_api_tested": False,
        "application_ready": False,
    }
    try:
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        if isinstance(profile, dict) and profile.get("schema") == "3dmine-portable-profile/1":
            root = Path(__file__).resolve().parent.parent
            runtime = root / "runtime/python.exe"
            _entry(checks, "portable", "python", runtime, runtime.is_file())
            home = Path(os.environ.get("THREEDMINE_HOME") or r"D:\3DMine Plus H版免安装程序")
            if not home.is_absolute() or home.drive.startswith("\\\\") or ".." in home.parts:
                raise ValueError("invalid THREEDMINE_HOME")
            app = home / "bin/nt_x64/VisualMine.exe"
            known = profile.get("application_sha256", "")
            if not isinstance(known, str) or not re.fullmatch("[0-9a-f]{64}", known):
                raise ValueError("invalid application digest")
            from report_source import _local
            matched = _hash_check(checks, "application", "VisualMine", _local(app), known)
            result.update(portable=True, file_checks_passed=(runtime.is_file() and matched),
                          portable_python_available=runtime.is_file(), h_build_matched=matched,
                          note="只核对随包解释器与登记程序文件。未加载 H 版或检查窗口，不携带旧实验档案。")
            return result
        if not isinstance(profile, dict) or profile.get("schema") != SCHEMA:
            raise ValueError("unsupported_or_missing_schema")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        _entry(checks, "profile", "profile", profile_path, False, "invalid_profile: " + str(exc))
        result["error"] = "profile_unavailable_or_invalid"
        return result

    if profile.get('python_executable')=='@runtime/python.exe':
        profile['python_executable']=str(Path(__file__).resolve().parent.parent/'runtime/python.exe')
    errors = _profile_errors(profile)
    if errors:
        for error in errors:
            _entry(checks, "profile", "profile", profile_path, False, error)
        result["error"] = "profile_unavailable_or_invalid"
        return result

    recorded_root = Path(profile.get("workspace_root", "")).expanduser()
    evidence_root = Path(project_root).expanduser() if project_root else recorded_root
    result["workspace_root"] = str(evidence_root)
    result["historical_scope"] = profile.get("historical_scope")
    # Historical UI text is returned as a note only and is never interpreted as live state.
    result["historical_ui_state_note"] = profile.get("historical_ui_state")

    root_matches = _same_path(evidence_root, recorded_root)
    if project_root is not None:
        _entry(checks, "binding", "workspace_root", evidence_root, root_matches,
               None if root_matches else "compiled_workspace_binding_mismatch")
    result["compiled_workspace_binding_matches"] = root_matches

    python_path = Path(profile.get("python_executable", "")).expanduser()
    _entry(checks, "runtime", "python_executable", python_path, python_path.is_file(),
           None if python_path.is_file() else "missing_runtime")

    app = profile.get("application")
    if isinstance(app, dict):
        _hash_check(checks, "application", "application", Path(app.get("path", "")), app.get("sha256", ""))
    else:
        _entry(checks, "application", "application", "", False, "invalid_application_entry")

    for report in _list_or_empty(profile.get("reports")):
        role = str(report.get("role", "unknown"))
        path = _evidence_path(report.get("path", ""), evidence_root)
        if _hash_check(checks, "report", role, path, report.get("sha256", "")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                field = "accepted" if role == "increment" else "passed" if role == "roundtrip" else None
                valid = isinstance(data, dict) and (field is None or data.get(field) is True)
                _entry(checks, "report_content", role, path, valid,
                       None if valid else ("invalid_json_report" if not isinstance(data, dict) else "acceptance_field_not_true"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                _entry(checks, "report_content", role, path, False, "invalid_json_report: " + str(exc))

    for item in _list_or_empty(profile.get("native_plugins")):
        role = str(item.get("role", "unknown"))
        compiled = Path(item.get("compiled_workspace_root", "")).expanduser()
        bound = _same_path(compiled, recorded_root) and _same_path(evidence_root, recorded_root)
        _entry(checks, "binding", role, item.get("path", ""), bound,
               None if bound else "compiled_workspace_binding_mismatch")
        _hash_check(checks, "native_plugin", role, _evidence_path(item.get("path", ""), evidence_root), item.get("sha256", ""))

    for item in _list_or_empty(profile.get("protected_installation_files")):
        path = Path(item.get("path", "")).expanduser()
        _hash_check(checks, "installation", path.name or "installation_file", path, item.get("sha256", ""))

    result["file_checks_passed"] = bool(checks) and all(c["ok"] for c in checks)
    result["historical_evidence_verified"] = result["file_checks_passed"] and root_matches
    result["application_ready"] = False
    return result


def _list_or_empty(value):
    return value if isinstance(value, list) else []


def _evidence_path(value, root):
    path = Path(value).expanduser()
    return path if path.is_absolute() else root / path


def _same_path(left, right):
    try:
        return Path(left).resolve(strict=False) == Path(right).resolve(strict=False)
    except (OSError, RuntimeError):
        return str(left).casefold() == str(right).casefold()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    default_profile = Path(__file__).resolve().parent.parent / "references" / "local-profile.json"
    parser.add_argument("--profile", default=str(default_profile), help="local profile JSON")
    parser.add_argument("--project-root", help="root for relative evidence paths")
    args = parser.parse_args(argv)
    result = check_environment(args.profile, args.project_root)
    # ASCII JSON remains lossless when Windows redirects stdout using a legacy
    # code page; callers can always decode it as UTF-8 before json.loads().
    print(json.dumps(result, indent=2, ensure_ascii=True))
    if result.get("portable"):
        return 0 if result["file_checks_passed"] else 1
    return 0 if result["historical_evidence_verified"] and result["file_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
