"""A small fictional deck exercises the lightweight edit branch without network or user material."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1] / "skills" / "teaching-ppt-director"
sys.path.insert(0, str(ROOT / "scripts"))
import ready_ppt as tool
from ready_ppt import A, P, E, parse, slide_paths


def make_deck(dest):
    doc = Presentation()
    for i in range(4):
        s = doc.slides.add_slide(doc.slide_layouts[6])
        for row, line in enumerate([
                ["种子的一天", "猜猜要发生什么", "Spring"],
                ["种子先长出什么？", "先长出根。", "观察结果"],
                ["回到花园", "你观察到了什么？", "说一说"],
                ["备用", "隐藏页", "Spring"]][i]):
            item = s.shapes.add_textbox(Inches(1), Inches(.6+row*1.5), Inches(7), Inches(.85))
            item.name = "相同名称"
            item.text = line
            r = item.text_frame.paragraphs[0].runs[0]
            r.font.size = Pt(24)
            r.font.bold = True
            r.font.name = "Arial"
        if i == 0:
            group = s.shapes.add_group_shape()
            group.shapes.add_textbox(Inches(1),Inches(5),Inches(4),Inches(.6)).text = "小组观察"
            t = s.shapes.add_table(1,1,Inches(1),Inches(6),Inches(4),Inches(.7)).table
            t.cell(0,0).text = "发芽"
        if i == 2:
            tool.animate(s._element, [[],[3]])
        if i == 3:
            s._element.set("show","0")
        s.notes_slide.notes_text_frame.text = "保留原备注"
    doc.save(dest)


class ReadyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)/"src.pptx"
        self.dst = self.src.with_name("new.pptx")
        make_deck(self.src)
        self.plan = {1:[["3:side"]],2:{"steps":[[],[3,4]], "qa":[[2,3,4]],"transition":"fade"}}

    def test_both_duplicate_names_group_table_and_untouched_parts(self):
        before = self.src.read_bytes()
        report = tool.process(self.src,self.dst,self.plan)
        self.assertEqual(report["点击"],1)
        self.assertEqual(report["隐藏"],[4])
        self.assertEqual(report["已保留交互"],[3])
        self.assertEqual(self.src.read_bytes(),before)
        with ZipFile(self.src) as old, ZipFile(self.dst) as new:
            paths = list(slide_paths(old))
            self.assertEqual([k for k in old.namelist() if old.read(k)!=new.read(k)],paths[:3])
            for n, expected in enumerate((4,3,3)):
                root = parse(new.read(paths[n]))
                self.assertEqual([r.find(A+"rPr/"+A+"ea").get("typeface") for r in tool.runs(root)],["KaiTi"]*expected)
            self.assertEqual(E.tostring(parse(old.read(paths[2])).find(P+"timing")),
                             E.tostring(parse(new.read(paths[2])).find(P+"timing")))
            first = parse(new.read(paths[0]))
            self.assertIn("小组观察",tool.describe(first,False))
            self.assertIn("@",tool.describe(first,True))
            self.assertEqual(len(list(first.iter(A+"ea"))),4)
            second = parse(new.read(paths[1]))
            self.assertEqual(len(second.findall('.//{*}cTn[@nodeType="clickEffect"]')),1)
            self.assertEqual(set(x.get("spid") for x in second.iter(P+"spTgt")),{"3","4"})
        output = Presentation(self.dst)
        run = output.slides[0].shapes[0].text_frame.paragraphs[0].runs[0]
        self.assertEqual((run.text,run.font.name,run.font.bold,run.font.size.pt),("种子的一天","Arial",True,24))
        self.assertEqual(output.slides[0].notes_slide.notes_text_frame.text,"保留原备注")

    def test_font_only_uses_selected_pages(self):
        tool.process(self.src,self.dst,{},pages=[1])
        with ZipFile(self.src) as a, ZipFile(self.dst) as b:
            paths = list(slide_paths(a))
            self.assertEqual([f for f in a.namelist() if a.read(f)!=b.read(f)],paths[:1])
            self.assertIsNone(parse(b.read(paths[0])).find(P+"timing"))

    def test_motion_only_with_synchronised_movement(self):
        tool.process(self.src,self.dst,{2:[[],[{"id":[3,4],"fx":"move","dx":.05,"ms":720}]]},False)
        with ZipFile(self.dst) as z:
            root = parse(z.read(list(slide_paths(z))[1]))
            self.assertFalse(list(root.iter(A+"ea")))
            motions = list(root.iter(P+"animMotion"))
            self.assertEqual(len(motions),2)
            self.assertEqual(motions[0].get("path"),motions[1].get("path"))

    def test_reject_overwrite_missing_targets_bad_timing_and_early_answers(self):
        with self.assertRaises(ValueError):
            tool.process(self.src,self.src,self.plan)
        for plan in ({3:[[3]]},{4:[[3]]},{7:[[2]]},{2:[[],[99]]},{2:[[],[2,3,4]]},
                     {2:{"steps":[[3,4]],"qa":[[2,3,4]]}},
                     {2:{"steps":[[],[3],[4]],"qa":[[2,3,4]]}}):
            with self.subTest(plan=plan),self.assertRaises(ValueError):
                tool.process(self.src,self.dst,plan)
            self.assertFalse(self.dst.exists())

    def test_media_and_existing_transition(self):
        with ZipFile(self.src) as z:
            root = parse(z.read(next(slide_paths(z))))
        E.SubElement(root,P+"transition")
        with self.assertRaises(ValueError):
            tool.animate(root,{"transition":"fade"})
        E.SubElement(root.find(".//"+P+"nvPr"),A+"videoFile")
        with self.assertRaises(ValueError):
            tool.animate(root,[[],[2]])

    def test_processing_follows_show_order(self):
        custom = self.src.with_name("reordered.pptx")
        with ZipFile(self.src) as z, ZipFile(custom,"w") as out:
            for key in z.namelist():
                data = z.read(key)
                if key=="ppt/presentation.xml":
                    doc = parse(data)
                    seq = doc.find(P+"sldIdLst")
                    seq.insert(0,seq[1])
                    data = E.tostring(doc)
                out.writestr(key,data)
        tool.process(custom,self.dst,{1:[[],[3]]},False)
        with ZipFile(self.dst) as z:
            self.assertIsNotNone(parse(z.read("ppt/slides/slide2.xml")).find(P+"timing"))
            self.assertIsNone(parse(z.read("ppt/slides/slide1.xml")).find(P+"timing"))

    def test_safe_plan_keys(self):
        p = self.src.with_name("plan.json")
        p.write_text('{"1":[[3]],"1":[[4]]}',encoding="utf-8")
        with self.assertRaises(ValueError):
            tool.readplan(p)
        p.write_text(json.dumps(self.plan),encoding="utf-8")
        self.assertEqual(self.plan,tool.readplan(p))


if __name__ == "__main__":
    unittest.main()
