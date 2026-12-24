"""Synthetic classroom footage plans. These tests never submit a generation job."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = Path(__file__).resolve().parents[1] / "skills" / "teaching-ppt-director"
sys.path.insert(0, str(BASE / "scripts"))
import shot_plan


def fixture():
    guide = (BASE / "references/shot-check.md").read_text(encoding="utf-8")
    return json.loads(guide.split("```json", 1)[1].split("```",1)[0])


class Camera(unittest.TestCase):
    def setUp(self):
        self.plan = fixture()
        self.a, self.b = self.plan["shots"]
        self.line = self.plan["lines"][0]

    def test_example_and_render(self):
        self.assertEqual(shot_plan.audit(self.plan), ([], []))
        result = shot_plan.draft(self.plan)
        for row in self.plan["shots"]:
            for key in ("move", "camera", "action", "landing"):
                self.assertIn(row[key], result)
            self.assertNotIn(row["intent"], result)
        self.assertIn(self.b["bridge"], result)
        self.assertNotIn(self.plan["handoff"], result)
        self.assertEqual(result.count(self.line["text"]), 1)
        self.assertIn(self.plan["voices"][self.line["who"]], result)

    def test_outside_or_missing_time(self):
        for n in [-1, 1, 4, 7, 10, float("nan"), True, "4", None]:
            with self.subTest(start=n):
                self.b["start"] = n
                self.assertTrue(shot_plan.audit(self.plan)[0])
        self.b.update(start=3, end=6)
        self.assertTrue(shot_plan.audit(self.plan)[0])

    def test_false_precision_avoided(self):
        self.a["end"] = 0.1 + 0.2
        self.b["start"] = 0.3
        self.assertEqual(shot_plan.audit(self.plan), ([], []))

    def test_one_take_with_two_continuous_stages(self):
        self.plan["one_take"] = True
        self.assertTrue(shot_plan.audit(self.plan)[0])
        self.b.update(join="连续", bridge="从原位置开始靠近。")
        self.assertEqual(shot_plan.audit(self.plan), ([], []))

    def test_ref_limit_and_inline_id(self):
        self.plan["image_limit"] = 0
        self.assertTrue(shot_plan.audit(self.plan)[0])
        self.plan["image_limit"] = 1
        self.b["action"] += "见@图片3。"
        self.assertTrue(shot_plan.audit(self.plan)[0])
        self.b["action"] = "只参考@视频1的路径。"
        self.plan["refs"]["@视频1"] = "移镜方向"
        self.assertEqual(shot_plan.audit(self.plan), ([], []))

    def test_position_and_object_changes(self):
        self.a["out"].update({"画左":"甲", "钥匙":"左手"})
        self.b["in"].update({"画左":"乙", "钥匙":"右手"})
        errors, warnings = shot_plan.audit(self.plan)
        self.assertFalse(errors)
        self.assertEqual(len(warnings), 2)
        self.b.update(join="跳时", bridge="午后再次分组")
        self.assertEqual(shot_plan.audit(self.plan), ([], []))

    def test_fixed_lens_focus_is_allowed(self):
        self.b["move"] = "固定机位、转移焦点"
        self.assertEqual(shot_plan.audit(self.plan), ([], []))
        self.b["move"] = "固定机位同时环绕"
        self.assertTrue(shot_plan.audit(self.plan)[1])

    def test_voice_and_duration(self):
        self.plan["silent"] = True
        self.assertTrue(shot_plan.audit(self.plan)[0])
        self.plan["silent"] = False
        self.line["measured"] = 3.5
        self.assertTrue(shot_plan.audit(self.plan)[0])
        self.line["measured"] = 2.2
        self.assertEqual(shot_plan.audit(self.plan), ([], []))
        self.line["who"] = "新角色"
        self.assertTrue(shot_plan.audit(self.plan)[0])

    def test_overlap_and_voiceover(self):
        second = dict(self.line, start=2, end=5, text="好。")
        self.plan["lines"].insert(0, second)
        self.assertTrue(shot_plan.audit(self.plan)[1])
        second["overlap"] = True
        self.assertEqual(shot_plan.audit(self.plan), ([], []))
        self.assertLess(shot_plan.draft(self.plan).index(self.line["text"]),
                        shot_plan.draft(self.plan).index(second["text"]))

    def test_dense_dialogue(self):
        self.line["text"] = "请同学们都仔细看一看桌面上的纸片。"
        errors, warnings = shot_plan.audit(self.plan)
        self.assertFalse(errors)
        self.assertTrue(warnings)

    def test_silent_and_no_refs(self):
        self.plan.update(silent=True, lines=[], refs={}, voices={})
        for shot in self.plan["shots"]:
            shot.pop("refs")
        self.assertEqual(shot_plan.audit(self.plan), ([], []))

    def test_bad_inputs(self):
        for bad in [{}, None, dict(self.plan, shots=[False]), dict(self.plan, lines={}),
                    dict(self.plan, refs=4), dict(self.plan, duration=float("inf")),
                    dict(self.plan, shots=[dict(self.a, move=[]), self.b])]:
            with self.subTest(kind=type(bad)):
                self.assertTrue(shot_plan.audit(bad)[0])

    def test_cli_rejects_error_before_draft(self):
        with TemporaryDirectory() as wd:
            p = Path(wd)/"试讲.json"
            cmd = [sys.executable, "-X", "utf8", str(BASE/"scripts/shot_plan.py"), str(p), "--draft"]
            for broken, code in [(False,0),(True,1)]:
                self.plan["one_take"] = broken
                p.write_text(json.dumps(self.plan,ensure_ascii=False),encoding="utf-8-sig")
                r = subprocess.run(cmd, capture_output=True, encoding="utf-8")
                self.assertEqual(r.returncode,code,r.stderr)
                if broken:
                    self.assertEqual(r.stdout,"")
                else:
                    self.assertIn(self.a["camera"],r.stdout)


if __name__=="__main__":
    unittest.main()
