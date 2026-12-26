"""针对演示工程，核实诊断原因和具体字段。"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, "-I", "-S", "-B", "-X", "utf8",
           str(ROOT / "scripts" / "check.py"), "--json"]


def run_cli(*args, exit_code=2):
    result = subprocess.run([*COMMAND, *args], capture_output=True, encoding="utf-8",
                            stdin=subprocess.DEVNULL, timeout=15)
    if result.returncode != exit_code or result.stderr:
        raise AssertionError((result.returncode, result.stderr, result.stdout))
    return json.loads(result.stdout)


def sample(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text(encoding="utf-8"))


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.base, self.draft, self.plan = map(sample, ("base", "fixed", "plan"))

    def report(self, exit_code=2, data=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / f"{i}.json" for i in range(3)]
            for path, obj in zip(files, [self.base, self.draft, self.plan]):
                path.write_text(json.dumps(obj), encoding="utf-8-sig")
            if data is not None:
                files[1].write_bytes(data)
            return run_cli(*files, exit_code=exit_code)

    def test_demo_conclusions(self):
        items = run_cli("--demo", exit_code=0)
        self.assertEqual([i["report"]["status"] for i in items],
                         ["blocked", "blocked", "blocked", "pending", "pass"])
        self.assertTrue(all(i["matched"] for i in items))
        self.assertEqual([i["report"]["checked"] for i in items], [7] * 5)

    def test_same_label_diagnostic(self):
        self.draft = sample("wrong")
        finding, = self.report()["findings"]
        self.assertEqual([finding[k] for k in ("code", "id", "field", "old", "actual", "expected")],
                         ["same_name", "cue-open", "target", "foyer", "moon-west", "moon-east"])

    def test_two_findings_and_preserved_value(self):
        self.draft["steps"][0]["target"] = "foyer"
        self.draft["steps"][1]["target"] = "moon-east"
        missed, extra = self.report()["findings"]
        self.assertEqual((missed["code"], missed["id"]), ("missed", "cue-open"))
        self.assertEqual((extra["code"], extra["id"], extra["expected"]),
                         ("extra", "cue-show", "moon-west"))

    def test_partial_must_not_invent_a_goal(self):
        self.draft["steps"][1]["name"] = "弯月"
        self.plan["coverage"] = "partial"
        self.plan["changes"] = []
        first, second, last = self.report(3)["findings"]
        self.assertEqual([f["code"] for f in (first, second, last)],
                         ["unverified", "unverified", "partial"])
        self.assertIsNone(first["expected"])
        self.assertIsNone(second["expected"])

    def test_partial_cannot_hide_a_broken_reference(self):
        self.plan["coverage"] = "partial"
        self.draft["steps"][1]["target"] = "missing"
        first, last = self.report()["findings"]
        self.assertEqual((first["code"], last["code"]), ("broken", "partial"))

    def test_duplicate_instructions(self):
        self.plan["changes"] *= 2
        self.assertEqual(self.report()["findings"][0]["code"], "invalid")

    def test_no_change_with_complete_scope(self):
        self.draft = dict(self.base, version="r2")
        self.plan["changes"] = []
        self.assertEqual(self.report(0)["findings"], [])

    def test_invalid_or_oversized_input(self):
        for data in (b"\xff", b" " * 1_000_000 + json.dumps(self.draft).encode()):
            with self.subTest(size=len(data)):
                self.assertEqual(self.report(data=data)["findings"][0]["code"], "invalid")

    def test_global_replacement_changes_an_unrelated_step(self):
        self.draft = sample("wrong")
        for step in self.draft["steps"]:
            if step["target"] == "moon-west":
                step["target"] = "moon-east"
        finding, = self.report()["findings"]
        self.assertEqual([finding[k] for k in ("code", "id", "field", "actual", "expected")],
                         ["extra", "cue-show", "target", "moon-east", "moon-west"])

    def test_damaged_demo_returns_one_error_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            script = folder / "scripts" / "check.py"
            script.parent.mkdir()
            script.write_bytes((ROOT / "scripts" / "check.py").read_bytes())
            examples = folder / "examples"
            examples.mkdir()
            for name in ("base", "plan", "wrong", "fixed"):
                data = json.dumps(sample(name)) if name != "plan" else "{"
                (examples / (name + ".json")).write_text(data, encoding="utf-8")
            cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8",
                   str(script), "--demo", "--json"]
            proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", timeout=15)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stderr, "")
            report = json.loads(proc.stdout)
            self.assertEqual(report["status"], "blocked")
            self.assertEqual(report["findings"][0]["code"], "invalid")

    def test_name_comparison_is_exact(self):
        self.plan["changes"].append({"id": "moon-east", "field": "name",
                                     "old": "星幕", "expected": "Blue"})
        self.draft["points"][1]["name"] = "blue"
        finding, = self.report()["findings"]
        self.assertEqual((finding["code"], finding["actual"], finding["expected"]),
                         ("wrong", "blue", "Blue"))


if __name__ == "__main__":
    unittest.main()
