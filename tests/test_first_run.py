"""按第一次解压时的操作复测中文提示、路径和局部保留项。"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(ROOT / "scripts" / "check.py")]


class FirstRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.folder = self.work / "我的 复核"
        self.folder.mkdir()
        self.args = []
        for src, name in zip(("base", "fixed", "plan"), ("基准", "草案", "变更单")):
            f = self.folder / (name + ".json")
            f.write_bytes((ROOT / "examples" / (src + ".json")).read_bytes())
            self.args.append(str(f.relative_to(self.work)))

    def run_tool(self, args, code):
        p = subprocess.run([*CLI, *args], cwd=self.work, capture_output=True,
                           encoding="utf-8", timeout=15, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, code, (p.stdout, p.stderr))
        return p.stdout + p.stderr

    def read_input(self, index):
        return json.loads((self.work / self.args[index]).read_bytes())

    def write_input(self, index, data):
        (self.work / self.args[index]).write_text(json.dumps(data, ensure_ascii=False),
                                                  encoding="utf-8")

    def test_repeated_or_abbreviated_project_is_rejected(self):
        for flags in (
            ["--project", "river", "--project", "paper-moon"],
            ["--project=river", "--project=paper-moon"],
            ["--project", "paper-moon", "--project", "river"],
            ["--project", "paper-moon", "--project", "paper-moon"],
            ["--project", "river", "--p", "paper-moon"],
            ["--p", "paper-moon"],
        ):
            with self.subTest(flags=flags):
                result = self.run_tool([*flags, *self.args, "--json"], 2)
                report = json.loads(result)
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["findings"][0]["code"], "invalid")

    def test_missing_project_id_is_actionable(self):
        for flags in (["--project", "--json"], ["--json", "--project"]):
            with self.subTest(flags=flags):
                report = json.loads(self.run_tool([*self.args, *flags], 2))
                self.assertEqual(report["status"], "blocked")
                self.assertIn("工程 ID", report["findings"][0]["message"])
        self.assertIn("工程 ID", self.run_tool([*self.args, "--project"], 2))

    def test_single_project_with_equals(self):
        result = self.run_tool(["--project=paper-moon", *self.args, "--json"], 0)
        self.assertEqual(json.loads(result)["status"], "pass")

    def test_display_name_instead_of_target_id(self):
        draft = self.read_input(1)
        draft["steps"][0]["target"] = "星幕"
        self.write_input(1, draft)
        self.assertIn("点位 ID", self.run_tool(self.args, 2))

    def test_project_guard_reports_malformed_input_role(self):
        for index, role in enumerate(("基准", "草案", "变更单")):
            original = self.read_input(index)
            missing = original.copy()
            del missing["project"]
            for data in (None, missing):
                with self.subTest(role=role, null=data is None):
                    self.write_input(index, data)
                    result = self.run_tool(["--project", "paper-moon", *self.args, "--json"], 2)
                    first = json.loads(result)["findings"][0]
                    self.assertEqual(first["code"], "invalid")
                    self.assertIn(role, first["message"])
            self.write_input(index, original)

    def test_project_mismatch_before_different_points(self):
        draft = self.read_input(1)
        draft["project"] = "river"
        draft["points"].append({"id": "bank", "name": "河岸"})
        self.write_input(1, draft)
        for flags in ([], ["--project", "paper-moon"]):
            with self.subTest(flags=flags):
                result = self.run_tool([*flags, *self.args, "--json"], 2)
                self.assertIn("工程不一致", json.loads(result)["findings"][0]["message"])

    def partial_plan(self, keep):
        plan = self.read_input(2)
        plan["coverage"] = "partial"
        if keep:
            plan["changes"].append(dict(id="cue-show", field="target",
                                        old="moon-west", expected="moon-west"))
        self.write_input(2, plan)

    def test_partial_coverage_and_preserved_targets(self):
        kept = {"id": "cue-show", "field": "target", "value": "moon-west"}
        for covered, preserved in ((1, []), (2, [kept])):
            with self.subTest(covered=covered):
                self.partial_plan(keep=bool(preserved))
                report = json.loads(self.run_tool([*self.args, "--json"], 3))
                self.assertEqual(report["checked"], 7)
                self.assertEqual(report.get("covered"), covered)
                self.assertEqual(report.get("preserved"), preserved)

    def test_keep_changed_precedes_unverified(self):
        self.partial_plan(keep=True)
        draft = self.read_input(1)
        draft["points"][0]["name"] = "西侧星幕"
        draft["steps"][1]["target"] = "moon-east"
        self.write_input(1, draft)
        report = json.loads(self.run_tool([*self.args, "--json"], 2))
        codes = [item["code"] for item in report["findings"]]
        self.assertEqual(codes, ["keep_changed", "unverified", "partial"])
        self.assertEqual(report.get("preserved"), [])

    def test_partial_all_fields_still_requires_scope_confirmation(self):
        base, plan = self.read_input(0), self.read_input(2)
        plan["coverage"] = "partial"
        for row in base["points"] + base["steps"]:
            for field in ("name", "target"):
                if field in row and (row["id"], field) != ("cue-open", "target"):
                    plan["changes"].append(dict(id=row["id"], field=field,
                                                old=row[field], expected=row[field]))
        self.write_input(2, plan)
        report = json.loads(self.run_tool([*self.args, "--json"], 3))
        self.assertEqual((report["checked"], report["covered"]), (7, 7))
        self.assertEqual(len(report["preserved"]), 6)
        self.assertEqual(report["status"], "pending")
        self.assertIn("确认范围", report["findings"][0]["message"])

    def test_demo_is_clear_outside_root(self):
        result = self.run_tool(["--demo"], 0)
        self.assertIn("预期", result.splitlines()[0])
        self.assertIn("5/5", result)

    def test_quoted_names_from_another_folder(self):
        self.assertIn("[符合]", self.run_tool(self.args, 0))

    def test_missing_file_diagnostic_does_not_expose_full_path(self):
        self.args[1] = str(self.folder / "打错了.json")
        error = json.loads(self.run_tool([*self.args, "--json"], 2))
        msg = error["findings"][0]["message"]
        self.assertIn("草案", msg)
        self.assertIn("找不到", msg)
        self.assertNotIn(str(self.folder), msg)

    def test_space_split_help(self):
        self.assertIn("双引号", self.run_tool(" ".join(self.args).split(), 2))

    def test_wrong_argument_order(self):
        a, b, c = self.args
        self.assertIn("顺序", self.run_tool([a, c, b], 2))
        self.assertIn("放反", self.run_tool([b, a, c], 2))

    def test_broken_json_reports_location(self):
        (self.work / self.args[2]).write_text('{\n  "id":\n}', encoding="utf-8")
        msg = self.run_tool(self.args, 2)
        self.assertIn("变更单", msg)
        self.assertIn("第 3 行", msg)
        self.assertIn("第 1 列", msg)

    def test_partial_keep_requirement(self):
        self.partial_plan(keep=True)
        self.assertIn("[待核]", self.run_tool(self.args, 3))
        draft = self.work / self.args[1]
        data = json.loads(draft.read_bytes())
        data["steps"][1]["target"] = "moon-east"
        draft.write_text(json.dumps(data), encoding="utf-8")
        report = json.loads(self.run_tool([*self.args, "--json"], 2))
        self.assertEqual([x["code"] for x in report["findings"]], ["keep_changed", "partial"])
        self.assertEqual(report["findings"][0]["expected"], "moon-west")
        self.assertEqual(report.get("preserved"), [])

    def test_wrong_project_guard(self):
        ok = self.run_tool(["--project", "paper-moon", *self.args], 0)
        self.assertIn("[符合]", ok)
        msg = self.run_tool(["--project", "river", *self.args, "--json"], 2)
        r = json.loads(msg)
        self.assertEqual(r["status"], "blocked")
        self.assertIn("指定工程", r["findings"][0]["message"])

    def test_complete_unchanged_instruction_remains_invalid(self):
        plan = self.work / self.args[2]
        doc = json.loads(plan.read_bytes())
        doc["changes"][0]["expected"] = "foyer"
        plan.write_text(json.dumps(doc), encoding="utf-8")
        r = json.loads(self.run_tool([*self.args, "--json"], 2))
        self.assertEqual(r["findings"][0]["code"], "invalid")


if __name__ == "__main__":
    unittest.main()
