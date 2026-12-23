"""核对教学计划，按实际页序检查或写入 PPTX。Python 3.10+。"""
import argparse
import json
import math
import posixpath
import re
import sys
from pathlib import Path
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile

ENTER = {"fade", "wipe", "rise", "side", "zoom"}
OPS = ENTER | {"out", "move", "color", "pulse"}
WIPE_SUBTYPES = {"up": 1, "right": 2, "down": 4, "left": 8}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def names(items):
    return isinstance(items, list) and bool(items) and all(map(nonblank, items))


def normalize(action):
    a = {"name": action} if isinstance(action, str) else dict(action)
    require(nonblank(a.get("name")), "动作缺少对象名")
    a.setdefault("fx", "fade")
    op = a["fx"]
    require(op in OPS, f"未知动作 {op}")
    allowed = {"name", "fx", "ms", "delay"}
    if op == "wipe":
        allowed.add("direction")
        direction = a.setdefault("direction", "left")
        require(isinstance(direction, str) and direction in WIPE_SUBTYPES,
                "擦入方向请选择 up、right、down 或 left")
    if op == "move":
        allowed.update(["dx", "dy"])
        for key in ("dx", "dy"):
            num = a.get(key, 0)
            require(type(num) in (float, int) and math.isfinite(num) and abs(num) <= 1, "位移单位为画布比例")
        require(a.get("dx") or a.get("dy"), "位移不能为零")
    if op == "color":
        allowed.add("color")
        require(re.fullmatch("[a-fA-F0-9]{6}", a.get("color", "")), "颜色用六位 RGB")
    require(not a.keys() - allowed, f"未知参数 {a.keys() - allowed}")
    a.setdefault("ms", 400)
    a.setdefault("delay", 0)
    for key in ("ms", "delay"):
        require(type(a[key]) is int and int(key == "ms") <= a[key] <= 60000, f"{key} 毫秒参数有误")
    return a


def validate(data):
    goals, slides = data["goals"], data["slides"]
    require(names(goals) and len(set(goals)) == len(goals), "目标应为非空、不重复的字符串")
    require(isinstance(slides, list) and slides, "没有计划页")
    prev, done = 0, set()
    states, pending = {}, []
    for s in slides:
        page = s["page"]
        require(type(page) is int and page > prev, "页号必须递增且唯一")
        prev = page
        tag = f"第 {page} 页"
        for key in ("source", "task", "handoff", "title"):
            require(nonblank(s.get(key)), f"{tag} 缺少 {key}")
        for goal, result in s.get("evidence", {}).items():
            require(goal in goals and nonblank(result), f"{tag} 目标或证据有误 {goal}")
            done.add(goal)
        require(s.get("transition") in (None, "fade", "wipe"), f"{tag} 切换不支持")
        require(isinstance(s["steps"], list) and s["steps"], f"{tag} 没有出场计划")
        require(isinstance(s["questions"], list), f"{tag} 须列出问答，无题写 []")
        initial = s.get("initial", [])
        require(initial == [] or (names(initial) and len(set(initial)) == len(initial)),
                f"{tag} initial 应为不重复的对象名数组")
        opened, closed, path, other = dict.fromkeys(initial, (0, 0)), {}, set(), []
        for k, group in enumerate(s["steps"]):
            require(isinstance(group, list) and group, f"{tag} 空点击 {k}")
            for raw in group:
                a = normalize(raw)
                name, op = a["name"], a["fx"]
                when = (k, a["delay"])
                if op in ENTER:
                    require(name not in opened and name not in closed, f"{tag} 重复或逆序入场 {name}")
                    opened[name] = when
                elif op == "out":
                    require(name not in closed and (name not in opened or k > opened[name][0]), f"{tag} 退场错误 {name}")
                    closed[name] = when
                else:
                    if op == "move":
                        require(name not in path, f"{tag} 多段运动请用完整效果库 {name}")
                        path.add(name)
                    other.append((name, when))
        for name, t in other:
            require(opened.get(name, (0, 0)) <= t < closed.get(name, (math.inf, 0)), f"{tag} 对象不可见时安排了动作 {name}")
        require(opened.get(s["title"], (-1, 0))[0] == 0, f"{tag} 标题须入页自动出现")
        states[page] = opened, closed
        for q in s["questions"]:
            for key in ("question", "answer", "why", "ask", "reveal"):
                require(nonblank(q.get(key)), f"{tag} 问答缺少 {key}")
            pending.append((page, q))
        for swap in s.get("swaps", []):
            old, new = swap["old"], swap["new"]
            require(names(old) and names(new) and set(old).isdisjoint(new), f"{tag} 替换对象无效")
            times = {closed.get(x) for x in old} | {opened.get(x) for x in new}
            require(None not in times and len(times) == 1 and next(iter(times))[0] > 0,
                    f"{tag} 前后图文必须同拍替换")
    for page, q in pending:
        at = q.get("answer_page", page)
        require(type(at) is int and at >= page and at in states, f"第 {page} 页的答案页不存在或早于题目")
        tag = f"第 {page} 页"
        ask, reveal = q["ask"], q["reveal"]
        opened, closed = states[at]
        require(ask in states[page][0] and reveal in opened and
                (page < at or states[page][0][ask][0] < opened[reveal][0]),
                f"{tag} 先给题目，另一次点击再揭晓 {reveal}")
        choices = q.get("choices", {})
        require(isinstance(choices, dict) and ("choices" not in q or len(choices) >= 2) and
                all(nonblank(k) and nonblank(v) for k, v in choices.items()),
                f"{tag} 选择题须登记所有选项和实际文字")
        waiting, exits = states[page]
        limit = opened[reveal][0] if at == page else math.inf
        for key in (ask, *choices):
            require(key in waiting and waiting[key][0] < limit and
                    (key not in exits or exits[key][0] > limit),
                    f"{tag} 题目与选项须留到揭晓 {key}")
        if "frame" in q:
            require(q["frame"] != reveal and opened.get(q["frame"]) == opened[reveal],
                    f"{tag} 答案和底签应同步入场 {reveal}")
            require(closed.get(q["frame"]) == closed.get(reveal), f"{tag} 答案与底签不同步退场")
    require(done == set(goals), f"目标缺少检查证据 {sorted(set(goals)-done)}")
    return data


def readplan(file):
    return validate(json.loads(Path(file).read_text(encoding="utf-8-sig")))


def parse(blob):
    from lxml import etree as E
    return E.fromstring(blob, parser=E.XMLParser(no_network=True, resolve_entities=False))


def slide_paths(z):
    rel = parse(z.read("ppt/_rels/presentation.xml.rels"))
    mapping = {n.get("Id"): unquote(n.get("Target")) for n in rel
               if n.get("Type", "").endswith("/slide") and n.get("TargetMode") != "External"}
    doc = parse(z.read("ppt/presentation.xml"))
    for el in doc.findall("./{*}sldIdLst/{*}sldId"):
        key = next((v for k, v in el.attrib.items() if k.endswith("}id")), None)
        require(key in mapping, "无效的页引用")
        yield posixpath.normpath(posixpath.join("ppt", mapping[key])).lstrip("/")


def objects(slide):
    table = {}
    for obj in slide.find("./{*}cSld/{*}spTree"):
        if obj.tag.rsplit("}", 1)[-1] not in ("pic", "sp", "grpSp", "graphicFrame", "cxnSp"):
            continue
        meta = obj.find("./*/{*}cNvPr")
        if meta is not None:
            text = "".join(t.text or "" for t in obj.findall(".//{*}t"))
            table.setdefault(meta.get("name", ""), []).append((meta.get("id"), text))
    return table


def bind(s, slide, data=None):
    index = objects(slide)
    resolved = {}
    for key in s.get("initial", []):
        require(len(index.get(key, [])) == 1, f"第 {s['page']} 页缺少唯一的入页对象 {key}")
        resolved[key] = index[key][0][0]
    for group in s["steps"]:
        for a in group:
            key = normalize(a)["name"]
            require(len(index.get(key, [])) == 1, f"第 {s['page']} 页对象名缺失或不唯一 {key}")
            resolved[key] = index[key][0][0]
    for other in (data["slides"] if data else [s]):
        for q in other["questions"]:
            if other["page"] == s["page"]:
                for key, expected in q.get("choices", {}).items():
                    require(len(index.get(key, [])) == 1, f"选项对象缺失或重名 {key}")
                    actual = index[key][0][1]
                    require("".join(expected.split()) in "".join(actual.split()),
                            f"第 {s['page']} 页选项文字不匹配 {key}")
            for key, msg in (("ask", "question"), ("reveal", "answer")):
                at = other["page"] if key == "ask" else q.get("answer_page", other["page"])
                if at != s["page"]:
                    continue
                require(len(index.get(q[key], [])) == 1, f"问答对象缺失或重名 {q[key]}")
                text = index[q[key]][0][1]
                if not text.strip():
                    print(f"第 {s['page']} 页 {q[key]} 无可提取文字，请目视核对")
                else:
                    require("".join(q[msg].split()) in "".join(text.split()),
                            f"第 {s['page']} 页 {q[key]} 的屏幕文字与计划不同")
    return resolved


def before(slide):
    for el in slide:
        for kind in ("timing", "transition"):
            if el.tag.endswith("}"+kind) or (el.tag.endswith("}AlternateContent") and
                                              el.find(".//{*}"+kind) is not None):
                yield kind


def report(file, data=None):
    by_page = {p["page"]: p for p in data["slides"]} if data else {}
    with ZipFile(file) as z:
        files = list(slide_paths(z))
        require(len(files) and max(by_page, default=0) <= len(files), "计划页码超过实际页数")
        for i, path in enumerate(files, 1):
            doc = parse(z.read(path))
            if i in by_page:
                bind(by_page[i], doc, data)
            ids = {e.get("id") for e in doc.findall(".//{*}cNvPr")}
            targets = {e.get("spid") for e in doc.findall(".//{*}spTgt") if e.get("spid")}
            require(targets <= ids, f"第 {i} 页动画指向不存在的对象")
            clicks = len(doc.findall('.//{*}cTn[@nodeType="clickEffect"]'))
            flags = list(before(doc))
            if doc.get("show") in ("0", "false"):
                flags.append("隐藏页")
            if doc.find(".//{*}videoFile") is not None:
                flags.append("视频")
            if data is None:
                labels = [k + ("（重名）" if len(v) > 1 else "") for k,v in objects(doc).items()]
                print(i, clicks, " ".join(flags), " / ".join(labels))
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("file")
    p = sub.add_parser("check")
    p.add_argument("plan")
    p.add_argument("--pptx")
    p = sub.add_parser("apply")
    for arg in ("plan", "source", "out"):
        p.add_argument(arg)
    args = parser.parse_args()
    try:
        if args.cmd == "inspect":
            print("页数", report(args.file))
            return 0
        data = readplan(args.plan)
        if args.cmd == "apply":
            from animator import apply
            apply(data, args.source, args.out)
        elif args.pptx:
            report(args.pptx, data)
        print("已核对计划页", len(data["slides"]), "页内推进次数", sum(len(p["steps"])-1 for p in data["slides"]))
        return 0
    except (OSError, BadZipFile, ImportError, TypeError, ValueError, KeyError, AttributeError, IndexError) as exc:
        print("检查未通过", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
