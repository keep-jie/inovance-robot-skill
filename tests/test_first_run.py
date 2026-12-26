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
        plan = self.work / self.args[2]
        doc = json.loads(plan.read_bytes())
        doc["coverage"] = "partial"
        doc["changes"].append(dict(id="cue-show", field="target",
                                   old="moon-west", expected="moon-west"))
        plan.write_text(json.dumps(doc), encoding="utf-8")
        self.assertIn("[待核]", self.run_tool(self.args, 3))
        draft = self.work / self.args[1]
        data = json.loads(draft.read_bytes())
        data["steps"][1]["target"] = "moon-east"
        draft.write_text(json.dumps(data), encoding="utf-8")
        report = json.loads(self.run_tool([*self.args, "--json"], 2))
        self.assertEqual([x["code"] for x in report["findings"]], ["keep_changed", "partial"])
        self.assertEqual(report["findings"][0]["expected"], "moon-west")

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
