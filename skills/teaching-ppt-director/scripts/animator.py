"""Write a small, click-controlled subset of PresentationML on selected static slides."""
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from lxml import etree as E

from lesson import ENTER, WIPE_SUBTYPES, before, bind, normalize, parse, report, require, slide_paths

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def put(el, tag, **attrs):
    return E.SubElement(el, P + tag, **{k: str(v) for k, v in attrs.items()})


def delay(node, ms):
    return put(put(node, "stCondLst"), "cond", delay=ms)


def timing(steps, lookup):
    # A single parallel group per teacher advance. Delays are relative to that group.
    serial = count(1)

    def tn(parent, **kw):
        return put(parent, "cTn", id=next(serial), **kw)

    def children(t):
        return put(t, "childTnLst")

    def behavior(element, target, ms, attrs=(), **kw):
        b = put(element, "cBhvr", **kw)
        t = tn(b, dur=ms, fill="hold")
        put(put(b, "tgtEl"), "spTgt", spid=target)
        if attrs:
            names = put(b, "attrNameLst")
            for attr in attrs:
                put(names, "attrName").text = attr
        return t

    def visibility(parent, target, on, when):
        setter = put(parent, "set")
        delay(behavior(setter, target, 1, ["style.visibility"]), when)
        put(put(setter, "to"), "strVal", val="visible" if on else "hidden")

    def action(container, item, click):
        op, sid, ms = item["fx"], lookup[item["name"]], item["ms"]
        style = {"fade": ("entr", 10, 0), "wipe": ("entr", 22, 8), "out": ("exit", 10, 0),
                 "rise": ("entr", 42, 0), "side": ("entr", 42, 0),
                 "zoom": ("entr", 53, 0), "pulse": ("emph", 6, 0),
                 "move": ("path", 0, 0), "color": ("emph", 3, 0)}
        cat, preset, subtype = style[op]
        if op == "wipe":
            subtype = WIPE_SUBTYPES[item["direction"]]
        node = tn(put(container, "par"), presetClass=cat, presetID=preset, presetSubtype=subtype,
                  fill="hold", nodeType="clickEffect" if click else "withEffect")
        delay(node, item["delay"])
        group = children(node)
        if op in ENTER or op == "out":
            if op in ENTER:
                visibility(group, sid, True, 0)
            element = put(group, "animEffect", transition="out" if op == "out" else "in",
                          filter=f"wipe({item['direction']})" if op == "wipe" else "fade")
            behavior(element, sid, ms)
            if op == "out":
                visibility(group, sid, False, ms)
        if op in ("zoom", "pulse"):
            effect = put(group, "animScale", zoomContents=1)
            timer = behavior(effect, sid, ms, additive="base")
            timer.set("decel", "50000")
            if op == "pulse":
                timer.set("autoRev", "1")
                put(effect, "by", x=104000, y=104000)
            else:
                put(effect, "from", x=94000, y=94000)
                put(effect, "to", x=100000, y=100000)
        elif op in ("rise", "side"):
            axis, offset = ("ppt_y", "+0.015") if op == "rise" else ("ppt_x", "-0.014")
            effect = put(group, "anim", calcmode="lin", valueType="num")
            behavior(effect, sid, ms, [axis], additive="base").set("decel", "68000")
            frames = put(effect, "tavLst")
            for tm, suffix in [(0, offset), (100000, "")]:
                put(put(put(frames, "tav", tm=tm), "val"), "strVal", val="#"+axis+suffix)
        elif op == "color":
            element = put(group, "animClr", clrSpc="rgb", dir="cw")
            behavior(element, sid, ms, ["style.color"], override="childStyle")
            E.SubElement(put(element, "to"), A+"srgbClr", val=item["color"].upper())
        elif op == "move":
            path = f"M 0 0 L {item.get('dx', 0):.8f} {item.get('dy', 0):.8f} E"
            element = put(group, "animMotion", origin="layout", path=path, pathEditMode="relative")
            behavior(element, sid, ms, ["ppt_x", "ppt_y"])

    result = E.Element(P+"timing")
    top = tn(put(put(result, "tnLst"), "par"), dur="indefinite", restart="never", nodeType="tmRoot")
    seq = put(children(top), "seq", concurrent=1, nextAc="seek")
    main = tn(seq, dur="indefinite", nodeType="mainSeq")
    groups = children(main)
    for k, step in enumerate(steps):
        block = tn(put(groups, "par"), fill="hold")
        delay(block, "indefinite")
        if not k:
            start = put(block.find(P+"stCondLst"), "cond", evt="onBegin", delay=0)
            put(start, "tn", val=main.get("id"))
        parallel = tn(put(children(block), "par"), fill="hold")
        delay(parallel, 0)
        items = children(parallel)
        for j, act in enumerate(sorted(map(normalize, step), key=lambda a: a["delay"])):
            action(items, act, k > 0 and j == 0)
    for tag in ("prev", "next"):
        cond = put(put(seq, tag+"CondLst"), "cond", evt="on"+tag.title(), delay=0)
        put(put(cond, "tgtEl"), "sldTgt")
    return result


def add_to_page(doc, plan):
    n = plan["page"]
    defs = list(before(doc))
    require("timing" not in defs, f"第 {n} 页已有时序，请保留或先单独编排")
    require(not any(doc.find(".//{*}"+tag) is not None for tag in
                    ("videoFile", "audioFile", "media", "wavAudioFile")), f"第 {n} 页媒体需单独处理")
    ids = bind(plan, doc)
    for group in plan["steps"]:
        for raw in group:
            a = normalize(raw)
            if a["fx"] == "color":
                obj = doc.find(f"./{P}cSld/{P}spTree/{P}sp/*/{P}cNvPr[@id='{ids[a['name']]}']")
                require(obj is not None and obj.getparent().getparent().find(P+"txBody") is not None,
                        f"第 {n} 页变色对象必须是独立文本")
    ext = doc.find(P+"extLst")
    pos = len(doc) if ext is None else doc.index(ext)
    if plan.get("transition"):
        require("transition" not in defs, f"第 {n} 页已有切换，去掉计划中的 transition 以保留原效果")
        transition = E.Element(P+"transition", advClick="1", spd="fast")
        if plan["transition"] == "wipe":
            put(transition, "wipe", dir="r")
        else:
            put(transition, "fade")
        doc.insert(pos, transition)
        pos += 1
    doc.insert(pos, timing(plan["steps"], ids))
    return E.tostring(doc, encoding="UTF-8", xml_declaration=True, standalone=True)


def apply(data, src, output):
    src, output = Path(src), Path(output)
    require(src.suffix.lower() == output.suffix.lower() == ".pptx", "输入与输出须为 PPTX")
    require(not output.exists() and src.resolve() != output.resolve(), "输出必须是新文件")
    with TemporaryDirectory(dir=output.parent) as temp:
        trial = Path(temp)/"candidate.pptx"
        with ZipFile(src) as z:
            require(len(set(z.namelist())) == len(z.namelist()), "原文件包含重复包部件")
            require(not any(f.startswith("_xmlsignatures/") for f in z.namelist()), "请提供未签名的工作副本")
            files = list(slide_paths(z))
            require(max(s["page"] for s in data["slides"]) <= len(files), "计划页码超出范围")
            updated = {}
            for s in data["slides"]:
                part = files[s["page"]-1]
                updated[part] = add_to_page(parse(z.read(part)), s)
            with ZipFile(trial, "w") as dest:
                for info in z.infolist():
                    dest.writestr(info, updated[info.filename] if info.filename in updated else z.read(info))
        with ZipFile(trial) as z:
            require(z.testzip() is None, "新文件校验未通过")
            for slide in data["slides"]:
                doc = parse(z.read(files[slide["page"]-1]))
                clicks = doc.findall('.//{*}cTn[@nodeType="clickEffect"]')
                require(len(clicks) == len(slide["steps"]) - 1, "点击组数错误")
        report(trial, data)
        import shutil
        with output.open("xb") as dst, trial.open("rb") as inp:
            shutil.copyfileobj(inp, dst)
    print("已写入", output)
