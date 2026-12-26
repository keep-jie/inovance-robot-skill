"""离线点位检查命令的黑盒测试。所有输入均在测试时用虚构数据生成。"""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check.py"
INPUTS = ("base", "draft", "plan")
EXIT_CODES = {"pass": 0, "blocked": 2, "pending": 3}


def make_case():
    base = {
        "project": "plum",
        "version": "v1",
        "points": [{"id": "p1", "name": "甲"}, {"id": "p2", "name": "甲"}],
        "steps": [{"id": "s1", "name": "看", "target": "p1"}],
    }
    draft = copy.deepcopy(base)
    draft["version"] = "v2"
    draft["steps"][0]["target"] = "p2"
    plan = {
        "project": "plum",
        "source": "v1",
        "destination": "v2",
        "coverage": "complete",
        "changes": [{"id": "s1", "field": "target", "old": "p1", "expected": "p2"}],
    }
    return {"base": base, "draft": draft, "plan": plan}


class CheckCliTests(unittest.TestCase):
    def check(self, case, status, *, raw=None):
        """每次运行均检查退出码、标准输出和输入文件是否保持原样。"""
        with tempfile.TemporaryDirectory() as directory:
            files = [Path(directory) / (key + ".json") for key in INPUTS]
            before = {}
            for key, path in zip(INPUTS, files):
                content = json.dumps(case[key], ensure_ascii=False, indent=2) + "\n"
                if raw and key in raw:
                    content = raw[key]
                path.write_bytes(content.encode("utf-8"))
                before[path] = (path.read_bytes(), path.stat().st_mtime_ns)

            completed = subprocess.run(
                [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(SCRIPT),
                 *(path.name for path in files), "--json"],
                cwd=directory,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                timeout=15,
                check=False,
            )
            for path in files:
                self.assertTrue(path.is_file(), path.name)
                self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before[path])
            self.assertEqual(completed.returncode, EXIT_CODES[status],
                             (completed.stdout, completed.stderr))
            report = json.loads(completed.stdout)
            self.assertIsInstance(report, dict)
            self.assertEqual(report.get("status"), status, report)
            self.assertIsInstance(report.get("findings"), list, report)

    def test_same_name_points_referenced_by_id(self):
        self.check(make_case(), "pass")

    def test_reordering_points_is_allowed(self):
        case = make_case()
        case["draft"]["points"].reverse()
        self.check(case, "pass")

    def test_authorized_point_and_step_renames_alongside_target_change(self):
        case = make_case()
        case["draft"]["points"][1]["name"] = "乙"
        case["draft"]["steps"][0]["name"] = "读"
        case["plan"]["changes"].extend([
            {"id": "p2", "field": "name", "old": "甲", "expected": "乙"},
            {"id": "s1", "field": "name", "old": "看", "expected": "读"},
        ])
        self.check(case, "pass")

    def test_wrong_point_with_the_same_name(self):
        case = make_case()
        for key in ("base", "draft"):
            case[key]["points"].append({"id": "p3", "name": "甲"})
        case["draft"]["steps"][0]["target"] = "p3"
        self.check(case, "blocked")

    def test_planned_change_missing(self):
        case = make_case()
        case["draft"]["steps"][0]["target"] = "p1"
        self.check(case, "blocked")

    def test_unplanned_change_in_addition_to_planned_change(self):
        case = make_case()
        case["draft"]["points"][0]["name"] = "乙"
        self.check(case, "blocked")

    def test_plan_old_value_disagrees_with_source(self):
        case = make_case()
        for key in ("base", "draft"):
            case[key]["points"].append({"id": "p3", "name": "丙"})
        case["plan"]["changes"][0]["old"] = "p3"
        self.check(case, "blocked")

    def test_draft_target_missing_even_if_plan_agrees(self):
        case = make_case()
        case["draft"]["steps"][0]["target"] = "p9"
        case["plan"]["changes"][0]["expected"] = "p9"
        self.check(case, "blocked")

    def test_source_target_missing_even_if_plan_agrees(self):
        case = make_case()
        case["base"]["steps"][0]["target"] = "p9"
        case["plan"]["changes"][0]["old"] = "p9"
        self.check(case, "blocked")

    def test_added_or_removed_rows(self):
        for key in ("base", "draft"):
            for table, row in (
                ("points", {"id": "p3", "name": "丙"}),
                ("steps", {"id": "s2", "name": "读", "target": "p1"}),
            ):
                with self.subTest(extra_in=key, table=table):
                    case = make_case()
                    case[key][table].append(row)
                    self.check(case, "blocked")

    def test_reordering_steps_is_forbidden(self):
        case = make_case()
        for key in ("base", "draft"):
            case[key]["steps"].append({"id": "s2", "name": "读", "target": "p1"})
        case["draft"]["steps"].reverse()
        self.check(case, "blocked")

    def test_partial_coverage_with_known_change_satisfied(self):
        case = make_case()
        case["plan"]["coverage"] = "partial"
        self.check(case, "pending")

    def test_partial_coverage_with_known_change_missing(self):
        case = make_case()
        case["plan"]["coverage"] = "partial"
        case["draft"]["steps"][0]["target"] = "p1"
        self.check(case, "blocked")

    def test_different_project(self):
        for key in INPUTS:
            with self.subTest(key=key):
                case = make_case()
                case[key]["project"] = "pear"
                self.check(case, "blocked")

    def test_wrong_version(self):
        for key, field in (("base", "version"), ("draft", "version"),
                           ("plan", "source"), ("plan", "destination")):
            with self.subTest(key=key, field=field):
                case = make_case()
                case[key][field] = "v9"
                self.check(case, "blocked")

    def test_duplicate_ids_within_or_across_tables(self):
        for duplicate in ("p1", "s1"):
            with self.subTest(duplicate=duplicate):
                case = make_case()
                for key in ("base", "draft"):
                    case[key]["points"].append({"id": duplicate, "name": "丙"})
                self.check(case, "blocked")

    def test_duplicate_json_keys_at_root_and_nested_levels(self):
        # 每组最后一个值均有效，可识别静默采用末值的解析方式。
        for key, marker, duplicate in (
            ("base", '"project":', '"project": "pear", "project":'),
            ("draft", '"target":', '"target": "p1", "target":'),
            ("plan", '"expected":', '"expected": "p1", "expected":'),
        ):
            with self.subTest(key=key):
                case = make_case()
                original = json.dumps(case[key], ensure_ascii=False)
                self.assertIn(marker, original)
                self.check(case, "blocked", raw={key: original.replace(marker, duplicate, 1)})

    def test_missing_required_fields(self):
        for key, table, field in (
            ("base", "points", "name"),
            ("draft", "steps", "target"),
            ("plan", "changes", "old"),
            ("plan", None, "coverage"),
        ):
            with self.subTest(key=key, field=field):
                case = make_case()
                obj = case[key][table][0] if table else case[key]
                del obj[field]
                self.check(case, "blocked")

    def test_unknown_fields(self):
        for key, table in (("base", None), ("draft", "steps"), ("plan", "changes")):
            with self.subTest(key=key, table=table):
                case = make_case()
                obj = case[key][table][0] if table else case[key]
                obj["extra"] = "未知"
                self.check(case, "blocked")

    def test_wrong_value_types(self):
        for value in (None, True, 7, ["甲"], {"name": "甲"}):
            with self.subTest(value=value):
                case = make_case()
                for key in ("base", "draft"):
                    case[key]["points"][0]["name"] = value
                self.check(case, "blocked")

    def test_unknown_coverage(self):
        case = make_case()
        case["plan"]["coverage"] = "unknown"
        self.check(case, "blocked")

    def test_malformed_json_still_returns_json_report(self):
        self.check(make_case(), "blocked", raw={"draft": '{"project":"plum",'})


if __name__ == "__main__":
    unittest.main()
