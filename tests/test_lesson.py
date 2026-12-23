"""Only synthetic text fixtures are created, in a temporary directory."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Inches

BASE = Path(__file__).resolve().parents[1] / "skills" / "teaching-ppt-director"
sys.path.insert(0, str(BASE / "scripts"))
import animator
import lesson


def fixture(data, dest, duplicate=False):
    prs = Presentation()
    for page in data["slides"]:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        values = {}
        for q in page["questions"]:
            values[q["ask"]] = q["question"]
            values[q["reveal"]] = q["answer"]
        keys = list(dict.fromkeys(lesson.normalize(x)["name"] for g in page["steps"] for x in g))
        if duplicate:
            keys.append(page["title"])
        for i, name in enumerate(keys):
            shp = slide.shapes.add_textbox(Inches(.5), Inches(.2 + i*.67), Inches(8), Inches(.55))
            shp.name = name
            shp.text = values.get(name, name)
    prs.save(dest)


class Lesson(unittest.TestCase):
    def setUp(self):
        self.plan = lesson.readplan(BASE / "references" / "demo.json")
        self.first, self.second, self.third = self.plan["slides"]
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.src = Path(temp.name) / "input.pptx"
        self.dst = Path(temp.name) / "output.pptx"

    def bad(self):
        with self.assertRaises(ValueError):
            lesson.validate(self.plan)

    def test_direction_uses_matching_powerpoint_preset_and_filter(self):
        for direction, expected in (("left", "8"), ("up", "1"), ("down", "4"), ("right", "2")):
            with self.subTest(direction=direction):
                op = {"name": "细节", "fx": "wipe", "direction": direction}
                tree = animator.timing([[op]], {"细节": "3"})
                node = tree.find('.//{*}cTn[@presetID="22"]')
                self.assertEqual(node.get("presetSubtype"), expected)
                self.assertEqual(node.find(".//{*}animEffect").get("filter"), f"wipe({direction})")
        self.assertEqual(lesson.normalize({"name": "旧示例", "fx": "wipe"})["direction"], "left")
        with self.assertRaises(ValueError):
            lesson.normalize({"name": "细节", "fx": "wipe", "direction": "around"})

    def test_observation_and_expression_wait_for_teacher(self):
        def click_of(page, name):
            return next(i for i, group in enumerate(page["steps"])
                        if any(lesson.normalize(x)["name"] == name for x in group))
        self.assertLess(click_of(self.first, "裂开种子"), click_of(self.first, "结论"))
        self.assertLess(click_of(self.third, "任务"), click_of(self.third, "样句"))
        self.assertEqual(click_of(self.third, "样句"), click_of(self.third, "顺序词"))
        self.assertGreater(self.third["steps"][-1][-1]["delay"], self.third["steps"][-1][0]["ms"])

    def test_missing_goal(self):
        del self.first["evidence"]
        self.bad()

    def test_missing_answer(self):
        self.first["questions"][0]["answer"] = "   "
        self.bad()

    def test_answer_leak(self):
        self.third["steps"][1].append(self.third["steps"][2].pop())
        del self.third["steps"][2]
        self.bad()

    def test_wrong_delay(self):
        self.first["steps"][2][2] = {"name": "叶片底签", "delay": 800}
        self.bad()

    def test_bad_correction(self):
        self.second["steps"][2][0]["delay"] = 50
        self.bad()

    def test_late_title(self):
        self.third["steps"][0], self.third["steps"][1] = self.third["steps"][1], self.third["steps"][0]
        self.bad()

    def test_cross_page_answer(self):
        fixture(self.plan, self.src)
        self.first["questions"].append(dict(ask="标题", question="种子变了吗？",
            answer_page=3, reveal="样句", answer="种皮先裂开", why="可回看记录图。"))
        self.assertEqual(lesson.report(self.src, lesson.validate(self.plan)), 3)
        self.first["questions"][-1]["answer"] = "这是另一个版本的答案"
        with self.assertRaises(ValueError):
            lesson.report(self.src, self.plan)
        self.first["questions"][-1]["answer_page"] = 4
        self.bad()

    def test_ambiguous_name(self):
        fixture(self.plan, self.src, duplicate=True)
        with self.assertRaises(ValueError):
            animator.apply(self.plan, self.src, self.dst)
        self.assertFalse(self.dst.exists())

    def test_existing_destination(self):
        fixture(self.plan, self.src)
        self.dst.write_bytes(b"original")
        with self.assertRaises(ValueError):
            animator.apply(self.plan, self.src, self.dst)
        self.assertEqual(self.dst.read_bytes(), b"original")

    def test_native_roundtrip(self):
        fixture(self.plan, self.src)
        original = self.src.read_bytes()
        animator.apply(self.plan, self.src, self.dst)
        self.assertEqual(original, self.src.read_bytes())
        self.assertEqual(len(Presentation(self.dst).slides), 3)
        with ZipFile(self.dst) as z:
            slides = [lesson.parse(z.read(p)) for p in lesson.slide_paths(z)]
            for doc, clicks in zip(slides, [2, 3, 2]):
                ids = [e.get("id") for e in doc.findall(".//{*}cTn")]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(len(doc.findall('.//{*}cTn[@nodeType="clickEffect"]')), clicks)
                self.assertIn("transition", list(lesson.before(doc)))
            self.assertEqual(len(slides[0].findall(".//{*}animMotion")), 1)
            self.assertEqual(len(slides[1].findall('.//{*}animEffect[@transition="out"]')), 2)
            self.assertEqual(len(slides[2].findall(".//{*}animClr")), 1)
        with self.assertRaises(ValueError):
            animator.apply(self.plan, self.dst, self.dst.with_name("duplicate.pptx"))

    def test_only_selected_pages_change(self):
        fixture(self.plan, self.src)
        self.plan["slides"] = [self.first]
        self.plan["goals"] = ["观察"]
        animator.apply(lesson.validate(self.plan), self.src, self.dst)
        with ZipFile(self.src) as orig, ZipFile(self.dst) as out:
            changed = [p for p in out.namelist() if orig.read(p) != out.read(p)]
        self.assertEqual(changed, ["ppt/slides/slide1.xml"])


if __name__ == "__main__":
    unittest.main()
