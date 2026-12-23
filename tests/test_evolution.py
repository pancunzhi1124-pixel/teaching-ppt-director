"""Synthetic plans and disposable local Git repositories. No GitHub requests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]/"skills"/"teaching-ppt-director"
sys.path.insert(0, str(BASE/"scripts"))
import evolve as ev
import lesson
import animator
from test_lesson import fixture

A = {"visual-focus": {"when":"展示剖面图时", "do":"同屏指出观察部位。", "check":"指示线落在对应部位。"}}
B = {"visual-focus": {**A["visual-focus"], "check":"检查提示位置和遮挡。"}}


class Sync(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.repo, self.server = root/"checkout", root/"remote.git"
        self.skill, self.state = root/"skill",root/"state"
        ev.write(self.skill/ev.LEDGER, {})
        self.key = ev.queue(self.state, {}, A)
        self.pending = self.state/"pending"/(self.key+".json")

    def test_updates_reuse_id(self):
        self.assertEqual(ev.queue(self.state,A,A), "unchanged")
        self.assertEqual(ev.merge(A,ev.plan(A,B)),B)
        self.assertRaises(ValueError, ev.plan, A, {"another-key":A["visual-focus"]})
        self.assertRaises(ValueError, ev.merge, B, ev.read(self.pending))

    def test_no_profile_or_malformed_data(self):
        self.assertRaises(FileNotFoundError, ev.sync, self.state, self.skill, self.key)
        self.assertTrue(self.pending.exists())
        for s in ("C:\\example.pptx", "示例用户@example.test","第 11 页", "123456789", "file.mp4"):
            with self.subTest(s=s),self.assertRaises(ValueError):
                ev.validate({"sensitive":{**A["visual-focus"],"do":s}})
        self.assertRaises(ValueError, ev.plan, A, {"visual-focus":None})

    def test_tamper_and_revocation(self):
        ev.write(self.state/"publish.json",{"enabled":False})
        self.assertRaises(ValueError, ev.sync,self.state,self.skill,self.key)
        ev.write(self.pending,ev.plan({},B))
        self.assertRaises(ValueError,ev.sync,self.state,self.skill,self.key)
        self.assertTrue(self.pending.exists())

    def setup_git(self):
        g = ev.git
        self.repo.mkdir()
        g(self.repo,"init","-b","main")
        g(self.repo,"config","user.email","test@example.invalid")
        g(self.repo,"config","user.name","Test")
        g(self.repo,"init","--bare",str(self.server))
        ev.write(self.repo/ev.TRACKED,{})
        g(self.repo,"add",ev.TRACKED)
        g(self.repo,"commit","-m","test")
        g(self.repo,"remote","add","origin",str(self.server))
        g(self.repo,"push","origin","main")

    def test_binding_guards_destination(self):
        self.setup_git()
        ev.write(self.state/"publish.json", {"enabled":True,"origin":"https://github.com/test/fake.git",
                                              "repo":str(self.repo),"branch":"main"})
        self.assertRaises(ValueError,ev.binding,self.state)

    def test_publish_retry_and_unrelated_stage(self):
        self.setup_git()
        g = ev.git
        (self.repo/"private.txt").write_text("private")
        g(self.repo,"add","private.txt")
        with patch.object(ev,"binding",return_value=self.repo):
            ev.git(self.repo,"remote","set-url","origin",str(self.server.parent/"missing"))
            self.assertRaises(ValueError,ev.sync,self.state,self.skill,self.key)
            self.assertTrue(self.pending.exists())
            g(self.repo,"remote","set-url","origin",str(self.server))
            saved = ev.read(self.pending)
            revision = ev.sync(self.state,self.skill,self.key)
            self.assertFalse(self.pending.exists())
            self.assertEqual(ev.read(self.skill/ev.LEDGER),A)
            self.assertEqual(g(self.server,"ls-tree","-r","--name-only",revision),ev.TRACKED)
            self.assertEqual(g(self.repo,"diff","--cached","--name-only"),"private.txt")
            ev.write(self.pending,saved)
            self.assertEqual(ev.sync(self.state,self.skill,self.key),revision)
            updated = ev.queue(self.state,A,B)
            self.assertNotEqual(ev.sync(self.state,self.skill,updated),revision)
            self.assertEqual(ev.read(self.skill/ev.LEDGER),B)


class Screen(unittest.TestCase):
    def setUp(self):
        self.plan = lesson.readplan(BASE/"references"/"demo.json")
        self.page = self.plan["slides"][0]
        self.page["questions"][0]["choices"]={"甲":"甲","乙":"乙"}
        self.page["initial"]=["甲","乙"]

    def test_choices_must_precede_answers_and_remain(self):
        lesson.validate(self.plan)
        self.page["initial"].pop()
        self.assertRaises(ValueError,lesson.validate,self.plan)
        self.page["steps"][-1].append("乙")
        self.assertRaises(ValueError,lesson.validate,self.plan)
        self.page["steps"][-1].pop()
        self.page["steps"][0].append("乙")
        self.page["steps"][1].append({"name":"乙","fx":"out"})
        self.assertRaises(ValueError,lesson.validate,self.plan)

    def test_screen_objects_required(self):
        with TemporaryDirectory() as tmp:
            fp=Path(tmp)/"fixture.pptx"
            fixture(self.plan,fp)
            self.assertRaises(ValueError,lesson.report,fp,lesson.validate(self.plan))
            self.page["initial"]=[]
            self.page["steps"][0].extend(["甲","乙"])
            fixture(self.plan,fp)
            self.assertEqual(lesson.report(fp,lesson.validate(self.plan)),3)
            self.page["questions"][0]["choices"]["甲"]="甲 不匹配"
            self.assertRaises(ValueError,lesson.report,fp,self.plan)

    def test_visible_title_and_varied_text(self):
        self.page["initial"].append("标题")
        self.page["steps"][0][0]={"name":"标题","fx":"pulse"}
        lesson.validate(self.plan)
        tree=animator.timing([[{"name":"标题","fx":"pulse"}],
          [{"name":"词"+op,"fx":op} for op in ("zoom","side","rise")]],
          {"标题":1,"词zoom":2,"词side":3,"词rise":4})
        self.assertEqual(len(tree.findall(".//{*}animScale")),2)
        self.assertEqual(len(tree.findall(".//{*}anim")),2)
        self.assertEqual(len(tree.findall(".//{*}set")),3)
        self.assertEqual(len(tree.findall('.//{*}cTn[@nodeType="clickEffect"]')),1)
        self.assertIsNotNone(tree.find('.//{*}animScale/{*}cBhvr/{*}cTn[@autoRev="1"]'))
        self.page["steps"][0].append("标题")
        self.assertRaises(ValueError,lesson.validate,self.plan)


if __name__ == "__main__":
    unittest.main()
