"""离线测试。只读随包样例，所有副本均放在系统临时目录。"""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/teaching-ppt-director/scripts"))
import effects as lib

fx = lib.engine()


def signature(path):
    """比较每页实际动作、触发、时长、目标、转场及同物配对。"""
    result = []
    with ZipFile(path) as z:
        for slide in fx.slides(z):
            tree = fx.E.fromstring(z.read(slide))
            graph = []
            for c in tree:
                if c.tag in (fx.P+"timing", fx.P+"transition", fx.M+"AlternateContent"):
                    graph.extend((e.tag, sorted(e.attrib.items()), e.text) for e in c.iter())
            result.append((graph, fx.placements(tree)))
    return result


class Effects(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="试装 skill ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_complete_library_and_all_variants(self):
        with redirect_stdout(StringIO()):
            self.assertEqual(lib.doctor(), 0)
        copies = 0
        for n, rec in lib.catalog().items():
            for num, rel in enumerate(rec["samples"], 1):
                with self.subTest(effect=n, variant=num):
                    dst = self.root / f"演示 {n}-{num}.pptx"
                    lib.demo(n, dst, num)
                    self.assertEqual(dst.read_bytes(), (lib.LIB / rel).read_bytes())
                    with ZipFile(dst) as deck:
                        self.assertIsNone(deck.testzip())
                        self.assertTrue(fx.slides(deck))
                        for page in fx.slides(deck):
                            self.assertIn(page, deck.namelist())
                    copies += 1
        self.assertEqual(copies, 88)

    def test_all_recipes_rebuild_playback(self):
        for n in range(701, 761):
            with self.subTest(effect=n):
                src = self.root / f"{n}.pptx"
                plan = self.root / f"{n}.json"
                dst = self.root / f"{n} 新.pptx"
                lib.demo(n, src, plain=True)
                self.assertFalse(any(x[0] for x in signature(src)))
                with redirect_stdout(StringIO()):
                    lib.main(["plan", "--effect", str(n), "--out", str(plan)])
                    lib.main(["run", str(src), "--plan", str(plan), "--out", str(dst)])
                ref = lib.LIB / lib.record(n)["samples"][0]
                self.assertEqual(signature(dst), signature(ref))
                self.assertTrue(any(x[0] for x in signature(dst)))

    def test_all_transitions(self):
        src = self.root / "未加动画.pptx"
        lib.demo(741, src, plain=True)
        options = lib.load(lib.DOCS / "切换参数.json")
        self.assertEqual(len(set(options)), 59)
        for i, name in enumerate(options):
            with self.subTest(transition=name):
                out = self.root / f"转场{i}.pptx"
                fx.apply(src, out, [{"page": 2, "transition": name}])
                pages = signature(out)
                self.assertFalse(pages[0][0])
                self.assertTrue(pages[1][0])

    def test_presenter_click_mode(self):
        count = 0
        for n in range(701, 761):
            spec = lib.load(lib.LIB / lib.record(n)["skill"]["animations"])
            if not any(g["mode"] == "trigger" for page in spec["pages"] for g in page["groups"]):
                continue
            with self.subTest(effect=n):
                src = self.root / f"例{n}.pptx"
                dst = self.root / f"翻页笔{n}.pptx"
                lib.demo(n, src, plain=True)
                with redirect_stdout(StringIO()):
                    lib.main(["apply", str(src), "--effect", str(n), "--click-only", "--out", str(dst)])
                self.assertNotIn("interactiveSeq", str(signature(dst)))
                self.assertIn("clickEffect", str(signature(dst)))
                count += 1
        self.assertEqual(count, 9)

    def test_fails_without_overwriting_or_sharing_user_files(self):
        dst = self.root / "已有.pptx"
        lib.demo(712, dst)
        original = dst.read_bytes()
        with self.assertRaises(FileExistsError):
            lib.demo(760, dst)
        with self.assertRaises(FileExistsError):
            fx.apply(dst, dst, [{"effect": 712, "page": 1}])
        self.assertEqual(dst.read_bytes(), original)
        out = self.root / "冲突.pptx"
        with self.assertRaises(ValueError):
            fx.apply(dst, out, [{"effect": 712, "page": 1}])
        self.assertFalse(out.exists())
        with self.assertRaises(ValueError):
            lib.demo(1, out, plain=True)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
