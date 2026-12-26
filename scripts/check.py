"""离线比较两个简化点表和一份独立变更单。仅输出到终端。"""
import argparse
import json
from copy import deepcopy
from pathlib import Path
import re
import sys
import unicodedata

EXIT = {"pass": 0, "blocked": 2, "pending": 3}
LABEL = {"pass": "符合", "blocked": "拦截", "pending": "待核"}
LIMIT = 1_000_000
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LABELS = ("第 1 份基准 base", "第 2 份草案 draft", "第 3 份变更单 plan")


class Invalid(ValueError):
    """只展示受控的诊断信息。"""


def require(ok, message):
    if not ok:
        raise Invalid(message)


def invalid(message):
    return {"status": "blocked", "findings": [{"code": "invalid", "message": message}]}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "JSON 键重复")
        result[key] = value
    return result


def read(path, label):
    try:
        require(not path.is_symlink(), "请选择本地文件本身，不使用符号链接")
        require(path.exists(), "找不到文件，请核对当前目录、文件名和扩展名")
        require(path.is_file(), "请选择文件，不能传入文件夹或特殊文件")
        with path.open("rb") as handle:
            data = handle.read(LIMIT + 1)
        require(len(data) <= LIMIT, "文件过大")
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    except Invalid as exc:
        raise Invalid(f"{label} · {exc}") from None
    except json.JSONDecodeError as exc:
        raise Invalid(f"{label} · JSON 第 {exc.lineno} 行第 {exc.colno} 列附近有误，请检查逗号、双引号和括号") from None
    except UnicodeDecodeError:
        raise Invalid(f"{label} · 编码不正确，请将副本另存为 UTF-8") from None
    except (OSError, RecursionError, ValueError):
        raise Invalid(f"{label} · 无法读取，请检查文件和 UTF-8 JSON 格式") from None


def shape(obj, keys, location):
    require(isinstance(obj, dict) and set(obj) == set(keys.split()),
            f"{location} · 对象字段不符，应为 {keys}")


def valid_text(value, location, *, name=False, target=False):
    if target:
        location += " · 请填写点位 ID，不能用显示名代替"
    require(isinstance(value, str), f"{location} · 需要字符串")
    if not name:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value),
                f"{location} · 标识格式错误")
    else:
        require(1 <= len(value) <= 80 and value.strip() == value
                and all(c.isprintable() for c in value)
                and unicodedata.normalize("NFC", value) == value,
                f"{location} · 请检查名称是否为空、首尾有空格、超长或含不支持的字符")


def inventory(doc, label):
    shape(doc, "project version points steps", label)
    valid_text(doc["version"], f"{label}.version")
    points, steps = {}, {}
    for kind, store, keys in (("points", points, "id name"),
                              ("steps", steps, "id name target")):
        rows = doc[kind]
        require(isinstance(rows, list) and rows, f"{label}.{kind} · 需要非空数组")
        for index, row in enumerate(rows):
            loc = f"{label}.{kind}[{index}]"
            shape(row, keys, loc)
            for key in keys.split():
                where = f"{loc}.{key}"
                if key == "target":
                    where += f"（第 {index + 1} 个步骤）"
                valid_text(row[key], where, name=key == "name", target=key == "target")
            uid = row["id"]
            require(uid not in points and uid not in steps, f"{loc} · ID 重复")
            store[uid] = row
    return points, steps


def intentions(plan, points, rows):
    require(plan["coverage"] in ("complete", "partial"), "plan.coverage · 范围不明")
    require(isinstance(plan["changes"], list), "plan.changes · 需要数组")
    expected = {}
    for index, change in enumerate(plan["changes"]):
        loc = f"plan.changes[{index}]"
        shape(change, "id field old expected", loc)
        uid, field = change["id"], change["field"]
        valid_text(uid, loc + ".id")
        require(uid in rows and field in ("name", "target") and field in rows[uid],
                f"{loc} · 对象或字段不存在")
        require((uid, field) not in expected, f"{loc} · 指令重复")
        value = change["expected"]
        valid_text(value, loc + ".expected", name=field == "name", target=field == "target")
        require(change["old"] == rows[uid][field], f"{loc} · 原值与基准不符")
        require(change["old"] != value or plan["coverage"] == "partial",
                f"{loc} · 完整清单无需列出原值相同的保留项")
        require(field != "target" or value in points, f"{loc} · 目标点不存在")
        expected[uid, field] = value
    return expected


def compare(base, draft, plan, project=None):
    for label, doc in zip(LABELS, (base, draft, plan)):
        require(isinstance(doc, dict), f"{label} · 顶层需要 JSON 对象")
        require("project" in doc, f"{label} · 缺少 project 工程标识")
        valid_text(doc["project"], f"{label}.project")
    require(base["project"] == draft["project"] == plan["project"],
            "三份文件工程不一致，请先核对基准、草案、变更单的 project")
    if project is not None:
        valid_text(project, "指定工程")
        require(base["project"] == project, "文件与指定工程不符，请核对三份输入的完整路径，勿混用示例")
    shape(plan, "project source destination coverage changes", LABELS[2])
    pts, steps = inventory(base, LABELS[0])
    after_pts, after_steps = inventory(draft, LABELS[1])
    require(base["version"] == plan["source"] and draft["version"] == plan["destination"]
            and base["version"] != draft["version"], "版本不匹配或版本相同，请检查前两份文件是否放反，并对照变更单的源版本和目标版本")
    require(pts.keys() == after_pts.keys(), "点位 ID 集合有变化")
    require(list(steps) == list(after_steps), "步骤 ID 或顺序有变化")
    for uid, step in steps.items():
        require(step["target"] in pts, f"base · {uid} 引用了不存在的点")
    before, after = pts | steps, after_pts | after_steps
    goals = intentions(plan, pts, before)
    partial = plan["coverage"] == "partial"
    findings = []
    preserved = []
    checked = 0
    for uid, row in before.items():
        for field in ("name", "target"):
            if field not in row:
                continue
            checked += 1
            old, actual = row[field], after[uid][field]
            goal = goals.get((uid, field))
            if field == "target" and actual not in pts:
                code, note = "broken", "草案引用不存在的点，先核实点位 ID"
            elif goal is not None and actual != goal:
                if goal == old:
                    code, note = "keep_changed", "要求保留的字段被改动，请核对原值"
                elif actual == old:
                    code, note = "missed", "漏改，草案仍为原值"
                elif field == "target" and pts[actual]["name"] == pts[goal]["name"]:
                    code, note = "same_name", "同名错引，基准中两个点同名但 ID 不同"
                else:
                    code, note = "wrong", "错改，目标与变更单不一致"
            elif goal is None and actual != old:
                if partial:
                    code, note = "unverified", "缺少这项变更依据，请补充变更单"
                else:
                    code, note = "extra", "多改，完整变更单未要求改动此项"
            else:
                if partial and goal == old == actual:
                    preserved.append(dict(id=uid, field=field, value=actual))
                continue
            findings.append(dict(code=code, id=uid, field=field, old=old, actual=actual,
                                 expected=goal if partial or goal is not None else old,
                                 message=note))
    if partial:
        findings.sort(key=lambda item: item["code"] == "unverified")
        note = ("已列出全部字段，但清单标记为 partial，仍需独立确认范围是否完整"
                if len(goals) == checked else "变更单只覆盖部分范围，需补齐依据")
        findings.append(dict(code="partial", message=note))
    blocked = any(f["code"] not in ("partial", "unverified") for f in findings)
    status = "blocked" if blocked else ("pending" if partial else "pass")
    return dict(status=status, project=base["project"], source=base["version"],
                destination=draft["version"], checked=checked, coverage=plan["coverage"],
                covered=len(goals) if partial else checked, preserved=preserved, findings=findings)


def audit(*paths, project=None):
    try:
        base, draft, plan = (read(p, k) for p, k in zip(paths, LABELS))
        if (isinstance(plan, dict) and "steps" in plan or
                any(isinstance(d, dict) and "changes" in d for d in (base, draft))):
            raise Invalid("请核对文件顺序，应依次为基准、草案、变更单")
        return compare(base, draft, plan, project)
    except Invalid as exc:
        return invalid(str(exc))


def display(report):
    context = ""
    if "project" in report:
        context = (f'{report["project"]} {report["source"]} → {report["destination"]}'
                   f' · 检查 {report["checked"]} 个字段')
    print(f'[{LABEL[report["status"]]}] {context}')
    if report.get("coverage") == "partial":
        print(f'  依据覆盖 {report["covered"]}/{report["checked"]} 个字段，'
              f'未覆盖 {report["checked"] - report["covered"]} 个')
        for item in report["preserved"]:
            print(f'  已按要求保留 {item["id"]}.{item["field"]} = {json.dumps(item["value"], ensure_ascii=False)}')
    for f in report["findings"]:
        if "field" in f:
            values = [json.dumps(f[k], ensure_ascii=False) if f[k] is not None else "未知"
                      for k in ("old", "actual", "expected")]
            print(f'  {f["id"]}.{f["field"]}  原值 {values[0]}  草案 {values[1]}  要求 {values[2]}')
        print("  " + f["message"])


def demo(machine):
    try:
        base, wrong, fixed, plan = [read(EXAMPLES / (s + ".json"), s)
                                    for s in ("base", "wrong", "fixed", "plan")]
        missed = dict(deepcopy(base), version="r2")
        broken = deepcopy(fixed)
        broken["steps"][0]["target"] = "moon-north"
        partial = dict(plan, coverage="partial")
        cases = [
            ("同名错引", wrong, plan, "blocked", ["same_name"]),
            ("漏改", missed, plan, "blocked", ["missed"]),
            ("引用缺失", broken, plan, "blocked", ["broken"]),
            ("依据不全", fixed, partial, "pending", ["partial"]),
            ("按单修正", fixed, plan, "pass", [])
        ]
        results = []
        for title, draft, request, status, codes in cases:
            report = compare(base, draft, request)
            ok = report["status"] == status and [f["code"] for f in report["findings"]] == codes
            results.append({"title": title, "matched": ok, "report": report})
    except (Invalid, KeyError, IndexError, TypeError, ValueError):
        error = invalid("请核实演示文件")
        if machine:
            print(json.dumps(error, ensure_ascii=False))
        else:
            display(error)
        return 2
    count = sum(item["matched"] for item in results)
    if machine:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print("虚构演示 · 预期为 3 次拦截、1 次待核、1 次符合。请看最后的自检结果。")
        for item in results:
            print(f'\n{item["title"]}')
            display(item["report"])
        print(f"\n演示符合预期 {count}/{len(results)}")
    return 0 if count == len(results) else 2


def output(report, machine):
    if machine:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        display(report)
    return EXIT[report["status"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, exit_on_error=False)
    parser.add_argument("--demo", action="store_true", help="用内置虚构案例自检")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--project", metavar="ID", action="append", default=[],
                        help="限定三份表所属的工程，只能指定一次")
    parser.add_argument("files", nargs="*", type=Path, metavar="FILE", help="基准 草案 变更单")
    try:
        args, unknown = parser.parse_known_args()
    except argparse.ArgumentError as exc:
        hint = ("请在 --project 后填写工程 ID" if exc.argument_name == "--project"
                else "请检查命令参数，使用 --help 查看用法")
        return output(invalid(hint), "--json" in sys.argv[1:])
    if unknown:
        report = invalid("无法识别参数，请使用完整选项 --project、--json 或 --demo，三个路径请连续填写")
    elif len(args.project) > 1:
        report = invalid("--project 只能指定一次，请核实工程 ID 并删除重复参数")
    elif args.demo and (args.files or args.project):
        report = invalid("演示只使用内置数据，请移除文件路径和 --project")
    elif args.demo:
        return demo(args.json)
    elif len(args.files) != 3:
        report = invalid("按顺序提供 3 个文件（基准、草案、变更单），路径含空格时请分别加英文双引号。初次试用可加 --demo")
    else:
        report = audit(*args.files, project=args.project[0] if args.project else None)
    return output(report, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
