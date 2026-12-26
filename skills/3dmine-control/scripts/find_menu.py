"""只读查询 3DMine 中文菜单。示例：python -X utf8 find_menu.py 创建 剖面 --limit 8"""
import argparse
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


DEFAULT = Path(r"D:\3DMine Plus H版免安装程序\common\cui"
               r"\3dmine_profile_chinese\00_标准界面\menu_default.xml")
import os
_root=os.environ.get('THREEDMINE_HOME','').strip()
if _root and Path(_root).is_absolute() and not _root.startswith(('\\\\','//')):
    DEFAULT=Path(_root)/'common/cui/3dmine_profile_chinese/00_标准界面/menu_default.xml'


def load_xml(path):
    # H 版使用数字开头的根标签，部分注释含连续连字符。只在内存中规范化。
    text = path.read_text(encoding="utf-8-sig")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<(/?)3dmine_", r"<\1mine_", text)
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"{path} 解析失败 {exc}") from exc


def bindings(menu, filename, tag, warnings):
    path = menu.with_name(filename)
    if not path.is_file():
        warnings.append(f"缺少 {path}，无法核对 {tag}")
        return {}
    root = load_xml(path)
    result = {}
    for item in root:
        func, key = item.find("MenuFunc"), item.find(tag)
        if func is None or key is None:
            continue
        if tag == "Alias":
            value = key.get("name", "")
        else:
            value = "+".join(filter(None, (key.get("accKeys"), key.get("AccelChar"))))
        result[func.attrib["name"]] = value
    return result


def read_menu(menu, warnings):
    root = load_xml(menu)
    if root.find(".//menu_item") is None:
        raise ValueError(f"{menu} 未找到 menu_item，请指定 menu_default.xml")
    aliases = bindings(menu, "alias_default.xml", "Alias", warnings)
    shortcuts = bindings(menu, "accelerator_default.xml", "KeyCombo", warnings)

    def walk(node, parents):
        for child in node:
            if child.tag not in ("menu_group", "menu_item"):
                continue
            label = re.sub(r"\(\^.\)$", "", child.attrib["name"])
            names = parents + [label]
            if child.tag == "menu_group":
                yield from walk(child, names)
                continue
            fn, vis, help_node = child.find("Function"), child.find("Visibility"), child.find("Help")
            if fn is None or vis is None:
                raise ValueError(f"{names} 缺少 Function 或 Visibility")
            func = fn.attrib["name"]
            yield dict(path=" → ".join(names), visible=vis.get("value") == "yes",
                       alias=aliases.get(func, ""), shortcut=shortcuts.get(func, ""),
                       function=func, tip=help_node.get("Tip", "") if help_node is not None else "")

    return walk(root, [])


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="只读查找本地菜单配置，实际可用性需在当前界面核对。",
        epilog="退出码 0 有匹配，1 无匹配，2 参数或配置错误。")
    parser.add_argument("terms", nargs="*", help="菜单路径包含的词，或完整别名、快捷键。多个词同时满足，忽略大小写")
    parser.add_argument("--menu", type=Path, default=DEFAULT, help="menu_default.xml 路径")
    parser.add_argument("--all", action="store_true", help="含隐藏项")
    parser.add_argument("--limit", type=int, default=20, help="最多返回多少项，默认 20")
    parser.add_argument("--json", action="store_true", help="输出 UTF-8 JSON")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit 须为正整数")
    terms = [word.casefold() for text in args.terms for word in text.split()]
    warnings = []
    matches = []
    try:
        for row in read_menu(args.menu, warnings):
            if not args.all and not row["visible"]:
                continue
            path = row["path"].casefold()
            keys = (row["alias"].casefold(), row["shortcut"].casefold())
            if all(term in path or term in keys for term in terms):
                matches.append(row)
    except (OSError, ValueError, KeyError) as exc:
        print(f"读取菜单失败 {exc}", file=sys.stderr)
        return 2

    shown = matches[:args.limit]
    if args.json:
        print(json.dumps(dict(menu=str(args.menu), total=len(matches), warnings=warnings,
                              results=shown), ensure_ascii=False))
    else:
        for warning in warnings:
            print(warning, file=sys.stderr)
        print(f"{args.menu}  匹配 {len(matches)} 项，显示 {len(shown)} 项")
        for row in shown:
            fields = [row["path"], row["alias"], row["shortcut"], row["tip"]]
            if not row["visible"]:
                fields.insert(0, "[隐藏]")
            print(" | ".join(filter(None, fields)))
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())
