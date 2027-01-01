"""Offline review of synthetic observations and minimal slide XML."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[1] / "skills" / "teaching-ppt-director"
sys.path.insert(0, str(SKILL / "scripts"))
import harness_review as harness


def deck(path, show):
    """The first slide in presentation order is slide2.xml."""
    ns = "http://schemas.openxmlformats.org"
    rel = f"{ns}/officeDocument/2006/relationships"
    p = f"{ns}/presentationml/2006/main"
    a = f"{ns}/drawingml/2006/main"
    with ZipFile(path, "w") as z:
        z.writestr("ppt/presentation.xml", f"""
            <p:presentation xmlns:p="{p}" xmlns:r="{rel}"><p:sldIdLst>
            <p:sldId id="257" r:id="rId2"/><p:sldId id="256" r:id="rId1"/>
            </p:sldIdLst></p:presentation>""")
        z.writestr("ppt/_rels/presentation.xml.rels", f"""
            <Relationships xmlns="{ns}/package/2006/relationships">
            <Relationship Id="rId1" Type="{rel}/slide" Target="slides/slide1.xml"/>
            <Relationship Id="rId2" Type="{rel}/slide" Target="slides/slide2.xml"/>
            </Relationships>""")
        for i, visible, text in [(1, 1, "Other"), (2, show, "Q?")]:
            z.writestr(f"ppt/slides/slide{i}.xml", f"""
                <p:sld xmlns:p="{p}" xmlns:a="{a}" show="{visible}">
                <p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{text[0]}</a:t></a:r>
                <a:r><a:t>{text[1:]}</a:t></a:r><a:br/><a:r><a:t>next</a:t></a:r>
                </a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>""")


def plan(**versions):
    checks = {
        "q": dict(rule="screen-question", page=1, kind="manual", criterion="题目上屏"),
        "click": dict(rule="retain-approved-work", page=1, kind="manual", criterion="作答后才出现答案"),
    }
    observations = {}
    for name, (q, click) in versions.items():
        observations[name] = {"evidence": {
            "q": {"pass": q, "note": "首屏有题目" if q else "首屏没有问题"},
            "click": {"pass": click, "note": "点击后有答案" if click else "答案提前出现"},
        }}
    return {"checks": checks, "versions": observations}


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def review(self, data):
        return harness.review(data, self.root, engine="builtin")

    def assert_choice(self, data, selected, remaining):
        result = self.review(data)
        self.assertEqual(result["selected"], selected)
        self.assertIsInstance(result["pending"], list)
        self.assertEqual(len(result["pending"]), remaining)
        self.assertIs(result["ready_for_full_check"], remaining == 0)

    def test_recall_approved_rules_only(self):
        ledger = json.loads((SKILL / "references" / "experience.json").read_text(encoding="utf-8"))
        keys = ["screen-question", "retain-approved-work"]
        expected = {k: {f: ledger[k][f] for f in ("when", "do", "check")} for k in keys}
        self.assertEqual(harness.recall(keys), expected)
        with self.assertRaises(ValueError):
            harness.recall(keys + ["unapproved-rule"])

    def test_reveal_requires_a_later_answer(self):
        check = dict(kind="reveal", rule="screen-question", page=1, question="Q?", answer="Answer!")
        good = {"frames": {"1": ["Q?", "Q? Answer!"]}}
        for bad in (["Q? Answer!"], ["Answer!", "Q?", "Q? Answer!"], ["Q?"]):
            versions = {"base": {"frames": {"1": bad}}, "A": good}
            with self.subTest(frames=bad):
                self.assert_choice({"checks": {"q": check}, "versions": versions}, "A", 0)
        with self.assertRaises(ValueError):
            self.review({"checks": {"q": check}, "versions": {"base": good, "A": {"frames": {}}}})

    def test_pptx_order_visibility_and_directory_boundary(self):
        deck(self.root / "outside.pptx", 1)
        self.root = self.root / "inside"
        self.root.mkdir()
        deck(self.root / "hidden.pptx", 0)
        deck(self.root / "visible.pptx", 1)
        check = dict(kind="pptx_text", rule="screen-question", page=1, text="Q?")
        versions = {"base": {"deck": "hidden.pptx"}, "A": {"deck": "visible.pptx"}}
        data = {"checks": {"q": check}, "versions": versions}
        self.assert_choice(data, "A", 0)
        check["text"] = "Q?next"
        self.assert_choice(data, "base", 1)
        versions["A"]["deck"] = "../outside.pptx"
        with self.assertRaises(ValueError):
            self.review(data)

    def test_official_runtime_if_installed(self):
        if not ((3, 12) <= sys.version_info[:2] < (3, 14) and harness.RUNTIME.is_dir()):
            self.skipTest("Optional runtime requires Python 3.12 or 3.13 and a local installation")
        data = plan(base=(False, True), A=(True, True), B=(True, False))
        self.assertEqual(harness.review(data, self.root, engine="official")["selected"], "A")

    def test_merge_measured_not_inferred(self):
        base = dict(base=(False, False), A=(True, False), B=(False, True))
        for merged, winner in [((False, True), "base"), ((True, True), "merged")]:
            data = plan(**base, merged=merged)
            result = harness.review(data, self.root, engine="auto")
            self.assertEqual(result["selected"], winner)
            self.assertEqual(result["changes"]["A"]["fixed"], ["q"])
            self.assertEqual(result["changes"]["B"]["fixed"], ["click"])

    def test_winner_and_read_only_review(self):
        rules = SKILL / "references" / "experience.json"
        before = rules.stat().st_mtime_ns, rules.read_bytes()
        self.assert_choice(plan(base=(False, True), A=(True, True)), "A", 0)
        self.assertEqual(before, (rules.stat().st_mtime_ns, rules.read_bytes()))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_tie_and_net_gain_with_a_regression(self):
        self.assert_choice(plan(base=(False, True), A=(False, True)), "base", 1)
        data = plan(base=(False, False), A=(True, True))
        data["checks"]["keep"] = dict(data["checks"]["click"], page=2)
        for name, version in data["versions"].items():
            version["evidence"]["keep"] = {"pass": name == "base", "note": "已复查第二页的点击顺序"}
        self.assert_choice(data, "base", 2)

    def test_dominance_and_independent_merge_evidence(self):
        versions = dict(base=(False, False), A=(True, False))
        self.assert_choice(plan(**versions, B=(True, True)), "B", 0)
        self.assert_choice(plan(**versions, B=(False, True)), "base", 2)
        self.assert_choice(plan(**versions, B=(False, True), merged=(True, True)), "merged", 0)
        self.assert_choice(plan(**versions, B=(False, False), merged=(False, False)), "A", 1)

    def test_reject_unknown_or_missing_rules(self):
        for rule in (None, "", "unapproved-rule", "../rule"):
            data = plan(base=(False, True), A=(True, True))
            check = data["checks"]["q"]
            del check["rule"]
            if rule is not None:
                check["rule"] = rule
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.review(data)

    def test_require_complete_typed_evidence(self):
        for bad in (None, {"note": "  "}, {"pass": 1}, {"pass": "false"}):
            data = plan(base=(False, True), A=(True, True))
            evidence = data["versions"]["A"]["evidence"]
            if bad is None:
                del evidence["q"]
            else:
                evidence["q"].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.review(data)


if __name__ == "__main__":
    unittest.main()
