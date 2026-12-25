"""Compact inspection, Chinese font and native timing for an existing PPTX. No model or network calls."""
import argparse
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from lxml import etree as E

from animator import A, P, put, timing
from lesson import ENTER, before, normalize, parse, require, slide_paths

CJK = re.compile(r"[\u2e80-\u303f\u3100-\u312f\u3400-\u9fff\uf900-\ufaff\uff01-\uff60\U00020000-\U000323af]")
TYPES = {"sp": "字", "pic": "图", "grpSp": "组", "graphicFrame": "表", "cxnSp": "线"}
MEDIA = {"videoFile", "audioFile", "media", "wavAudioFile", "snd", "oleObj"}


def runs(page):
    # Includes nested groups, fields and actual table cells, excludes notes, masters and charts.
    for body in page.iter(P+"txBody", A+"txBody"):
        for para in body.findall(A+"p"):
            for r in para.iterchildren(A+"r", A+"fld"):
                if CJK.search(r.findtext(A+"t") or ""):
                    yield r


def set_kai(page):
    count = 0
    for run in runs(page):
        rp = run.find(A+"rPr")
        if rp is None:
            rp = E.Element(A+"rPr")
            run.insert(0, rp)
        ea = rp.find(A+"ea")
        if ea is None:
            ea = E.Element(A+"ea")
            tail = {"cs", "sym", "hlinkClick", "hlinkMouseOver", "rtl", "extLst"}
            rp.insert(next((i for i, n in enumerate(rp) if E.QName(n).localname in tail), len(rp)), ea)
        if ea.get("typeface") != "KaiTi":
            ea.attrib.clear()
            ea.set("typeface", "KaiTi")
            count += 1
    return count


def objects(page):
    for obj in page.find(P+"cSld/"+P+"spTree"):
        meta = obj.find("./*/"+P+"cNvPr")
        if meta is not None and E.QName(obj).localname in TYPES:
            yield meta.get("id"), obj, meta


def hidden(node):
    return node.get("show", "1") in ("false", "0", "off")


def protected(page):
    return "timing" in before(page) or any(E.QName(n).localname in MEDIA for n in page.iter() if isinstance(n.tag, str))


def describe(page, detail):
    flags = []
    if hidden(page):
        flags.append("隐藏")
    if protected(page):
        flags.append("保留时序或媒体")
    if "transition" in before(page):
        flags.append("有切换")
    if next(runs(page), None) is None:
        flags.append("无可改中文")
    cells = []
    for sid, obj, meta in objects(page):
        kind = TYPES[E.QName(obj).localname]
        if kind == "表" and obj.find(".//"+A+"tbl") is None:
            kind = "嵌入"
        txt = " ".join("".join(t.text or "" for t in p.iter(A+"t")) for p in obj.iter(A+"p")).strip()
        if kind == "字" and not txt:
            kind = "形"
        if meta.get("hidden") in ("true", "1", "on"):
            kind += "隐藏"
        label = " ".join((txt or meta.get("descr") or meta.get("name") or "").split())
        if not detail and len(label) > 24:
            label = label[:16] + "…" + label[-6:]
        if detail:
            xf = obj.find("./*/"+A+"xfrm")
            if xf is None:
                xf = obj.find(P+"xfrm")
            if xf is not None and xf.find(A+"off") is not None and xf.find(A+"ext") is not None:
                box = [round(int(xf.find(A+k).get(v))/12700) for k, v in
                       (("off","x"),("off","y"),("ext","cx"),("ext","cy"))]
                label += " @" + ",".join(map(str, box))
        cells.append(sid+kind+":"+label)
    return " ".join(flags + cells)


def decode(raw):
    if isinstance(raw, dict):
        data = dict(raw)
        ids = data.pop("id")
    else:
        ids, _, fx = str(raw).partition(":")
        data = {"fx": fx or "fade"}
    ids = ids if isinstance(ids, list) else [ids]
    require(ids and "name" not in data, "每项需要有效的 id")
    for sid in ids:
        yield normalize(dict(data, name=str(sid)))


def animate(page, spec):
    if isinstance(spec, list):
        spec = {"steps": spec}
    require(isinstance(spec, dict) and set(spec) <= {"steps","qa","transition"}, "动作计划字段无效")
    transition = spec.get("transition")
    require(transition in (None,"fade","wipe"), "切换须为 fade 或 wipe")
    require(not protected(page), "已有时序、音视频或嵌入对象，保留该页并单独核对")
    require(not hidden(page), "隐藏页不追加动作")
    raw = spec.get("steps", [])
    require(isinstance(raw, list) and all(isinstance(g, list) for g in raw), "steps 应为分组数组")
    steps = [[a for v in group for a in decode(v)] for group in raw]
    require(any(steps) or transition, "静态页无需写入计划")
    require(all(steps[1:]), "空点击")
    targets = {k:obj for k,obj,nv in objects(page) if nv.get("hidden") not in ("1","true","on")}
    all_ids = [n.get("id") for n in page.iter(P+"cNvPr")]
    start, end, moved = {}, {}, set()
    for i, group in enumerate(steps):
        for item in group:
            k, op = item["name"], item["fx"]
            require(k in targets and all_ids.count(k)==1, "对象不存在、隐藏、非顶层或重号 "+k)
            if op in ENTER:
                require(k not in start, "重复入场 "+k)
                start[k] = (i, item["delay"])
            elif op == "out":
                require(k not in end, "重复退场 "+k)
                end[k] = (i, item["delay"])
            elif op == "color":
                require(targets[k].find(P+"txBody") is not None, "变色需要独立文本 "+k)
            elif op == "move":
                require(k not in moved, "多段运动需单独编排 "+k)
                moved.add(k)
    for i, group in enumerate(steps):
        for item in group:
            k, op = item["name"], item["fx"]
            if op == "out":
                require(k not in start or start[k][0] < i, "同次入退场或过早退场 "+k)
            elif op not in ENTER:
                require(start.get(k,(0,0)) <= (i,item["delay"]) < end.get(k,(len(steps),0)), "动作时对象不可见 "+k)
    for row in spec.get("qa", []):
        require(isinstance(row,list) and len(row)>=2, "qa 每行写题、答、可选底签的编号")
        q, a, *frames = map(str,row)
        require(q in targets and a in start and start[a][0]>start.get(q,(0,0))[0]
                and end.get(q,(len(steps),0))[0]>start[a][0], "题目先展示，另一次点击再揭答")
        for f in frames:
            require(f!=a and start.get(f)==start[a] and end.get(f)==end.get(a), "答案及底签要同步")
    require(any(start.get(k,(0,0))[0]==0 for k in targets), "入页不能空白")
    ext = page.find(P+"extLst")
    pos = len(page) if ext is None else page.index(ext)
    if transition:
        require("transition" not in before(page), "保留已有切换，请移除计划中的 transition")
        tr = E.Element(P+"transition", advClick="1", spd="fast")
        put(tr, transition, **({"dir":"r"} if transition=="wipe" else {}))
        page.insert(pos,tr)
        pos += 1
    if any(steps):
        tree = timing(steps, {k:k for k in targets})
        if not steps[0]:
            main = tree.find('.//'+P+'cTn[@nodeType="mainSeq"]/'+P+'childTnLst')
            main.remove(main[0])
        for motion in tree.iter(P+"animMotion"):
            motion.find(".//"+P+"cTn").attrib.update({"accel":"22000","decel":"31000"})
        page.insert(pos,tree)
    return max(0, len(steps)-1)


def readplan(path):
    def unique(pairs):
        result = {}
        for k,v in pairs:
            require(k not in result, "重复计划键 "+k)
            result[k] = v
        return result
    obj = json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(obj, dict) and obj and all(re.fullmatch(r"[1-9][0-9]*", k) for k in obj), "用实际页号编排")
    return {int(k):v for k,v in obj.items()}


def process(src, out, plan, font=True, pages=None):
    src, out = Path(src),Path(out)
    require(src.suffix.lower()==out.suffix.lower()==".pptx" and not out.exists(), "请使用 PPTX，输出另存为新文件")
    require(font or plan, "只加动画需要动作计划")
    changes, stats = {}, {"字体改动段数":0, "动画或切换页":[], "点击":0, "无可改中文":[], "已保留交互":[], "隐藏":[], "需留意嵌入文字":[]}
    with ZipFile(src) as zin:
        names = zin.namelist()
        require(len(names)==len(set(names)), "文件有重复部件")
        require(not any(n.startswith("_xmlsignatures/") for n in names), "请用未签名工作副本")
        order = list(slide_paths(zin))
        selected = set(range(1,len(order)+1)) if pages is None else set(pages)
        require(selected and set(plan)<=selected<=set(range(1,len(order)+1)), "计划或指定页超出范围")
        require(len(order)==len(set(order)), "页引用重复，请先核实")
        for i, name in enumerate(order,1):
            if i not in selected:
                continue
            page = parse(zin.read(name))
            require(page.tag==P+"sld", "需要常用的 PowerPoint PPTX 格式")
            if hidden(page):
                stats["隐藏"].append(i)
                require(i not in plan, f"第 {i} 页隐藏")
                continue
            if protected(page):
                stats["已保留交互"].append(i)
            if font and next(runs(page),None) is None:
                stats["无可改中文"].append(i)
            if any(obj.tag==P+"graphicFrame" and obj.find(".//"+A+"tbl") is None for _,obj,_ in objects(page)):
                stats["需留意嵌入文字"].append(i)
            count = set_kai(page) if font else 0
            stats["字体改动段数"] += count
            if i in plan:
                try:
                    stats["点击"] += animate(page, plan[i])
                except (TypeError, ValueError, KeyError) as exc:
                    raise ValueError(f"第 {i} 页：{exc}") from exc
                stats["动画或切换页"].append(i)
            if count or i in plan:
                changes[name] = E.tostring(page, encoding="UTF-8", xml_declaration=True, standalone=True)
        require(changes, "无改动。检查是否已为楷体、文字已转图片或没有可用动作。")
        with TemporaryDirectory(dir=out.parent) as folder:
            temp = Path(folder)/"ready.pptx"
            with ZipFile(temp,"w") as dest:
                for info in zin.infolist():
                    part = info.filename
                    dest.writestr(info, changes[part] if part in changes else zin.read(part))
            with ZipFile(temp) as result:
                require(result.namelist()==names and result.testzip() is None, "写入校验失败")
                for part in changes:
                    slide = parse(result.read(part))
                    if font:
                        require(all(r.find(A+"rPr/"+A+"ea").get("typeface")=="KaiTi" for r in runs(slide)), "字体校验失败")
                    if order.index(part)+1 in plan:
                        ids = {k for k,_,_ in objects(slide)}
                        require(all(n.get("spid") in ids for n in slide.iter(P+"spTgt")), "动作指向错误")
            import shutil
            with out.open("xb") as sink, temp.open("rb") as source:
                shutil.copyfileobj(source,sink)
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for mode in ("scan","apply"):
        parser = sub.add_parser(mode)
        parser.add_argument("src",type=Path)
        parser.add_argument("--pages",nargs="+",type=int)
        if mode=="apply":
            parser.add_argument("out",type=Path)
            action = parser.add_mutually_exclusive_group(required=True)
            action.add_argument("--plan",type=Path)
            action.add_argument("--font-only",action="store_true")
            parser.add_argument("--motion-only",action="store_true")
    args = ap.parse_args()
    if args.cmd=="scan":
        with ZipFile(args.src) as z:
            pages = list(slide_paths(z))
            for i in args.pages or range(1,len(pages)+1):
                require(0<i<=len(pages), "页号超出范围")
                print(i,describe(parse(z.read(pages[i-1])),bool(args.pages)))
    else:
        plan = readplan(args.plan) if args.plan else {}
        print(json.dumps(process(args.src,args.out,plan,not args.motion_only,args.pages),ensure_ascii=False))


if __name__=="__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, E.XMLSyntaxError, BadZipFile) as exc:
        sys.exit(str(exc))
