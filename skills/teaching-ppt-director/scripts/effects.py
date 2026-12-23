"""自带的课堂动画库。路径以本文件为准。样例、检索与检查只需 Python 3.10+。"""
import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from zipfile import ZipFile, BadZipFile

LIB = Path(__file__).resolve().parents[1] / "assets" / "ppt-effects"
DOCS = LIB / "docs" / "动效扩展"
GALLERY = LIB / "动画效果库.html"
EXPECTED = set(range(1, 24)) | set(range(701, 761))


def read(p):
    return p.read_text(encoding="utf-8-sig")


def load(p):
    return json.loads(read(p))


def catalog():
    rows = load(LIB / "effect-catalog.json")["effects"]
    data = {int(row["id"].removeprefix("效果")): row for row in rows}
    if set(data) != EXPECTED or len(rows) != len(data):
        raise ValueError("索引不完整，需复制整个 teaching-ppt-director 文件夹。")
    return data


def record(number):
    if number not in EXPECTED:
        raise ValueError("请输入编号 1–23 或 701–760。")
    return catalog()[number]


def engine():
    spec = importlib.util.spec_from_file_location("teaching_ppt_fx", LIB / "tools" / "fx.py")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except ModuleNotFoundError as ex:
        if ex.name != "lxml":
            raise
        raise ValueError("写入动画需要 lxml。请在同一 Python 环境运行 python -m pip install lxml") from ex
    return module


def doctor():
    items = catalog()
    hashes = load(LIB / "manifest.json")
    bad = []
    for rel, target in hashes.items():
        f = LIB / rel
        if not f.is_file() or sha256(f.read_bytes()).hexdigest() != target:
            bad.append(rel)
    for n, entry in items.items():
        keys = ["spec", "recipe"] + (["animations", "bindings"] if n >= 701 else [])
        if not entry["samples"]:
            raise ValueError(f"编号 {n} 缺少样例")
        paths = [entry["skill"][k] for k in keys] + entry["samples"]
        bad.extend(f for f in paths if f not in hashes)
    if bad:
        raise ValueError(f"有 {len(set(bad))} 项缺失或变动，请重新获取整包。\n" + "\n".join(bad[:12]))
    counts = Counter(Path(k).suffix for k in hashes)
    print(f"{len(hashes)} 个资源校验通过。23 组上游模板，60 组教学配方。")
    print(f"{counts['.pptx']} 个 PPTX，{counts['.mp4']} 段模板预览，"
          f"{len(load(DOCS / '切换参数.json'))} 组切换参数。")
    print("预览", GALLERY.as_uri())
    print("Python", sys.version.split()[0], sys.executable)
    if sys.platform == "win32":
        import winreg
        try:
            class_id = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, r"PowerPoint.Application\CLSID")
            server = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{class_id}\LocalServer32")
            state = ("找到桌面 PowerPoint 注册项，尚未启动或测试放映"
                     if "powerpnt.exe" in server.lower() else "未检测到 Microsoft PowerPoint 桌面服务")
        except OSError:
            state = "未检测到桌面 PowerPoint 注册项"
    else:
        state = "当前系统不支持 Windows COM"
    print("可选 Office 接口", state)
    try:
        fx = engine()
    except ValueError as exc:
        print("可检索、查看和复制参考件。", exc)
        return 2
    print("文件写入组件可加载。lxml", ".".join(map(str, fx.E.LXML_VERSION)))
    return 0


def write_new(path, content):
    with Path(path).open("xb") as f:
        f.write(content)


def demo(number, path, variant=1, plain=False):
    rec = record(number)
    if Path(path).suffix.lower() != ".pptx":
        raise ValueError("请指定新的 .pptx 文件名。")
    if not 1 <= variant <= len(rec["samples"]):
        raise ValueError(f"编号 {number} 只有 {len(rec['samples'])} 个版本。")
    src = LIB / rec["samples"][variant-1]
    if not plain:
        write_new(path, src.read_bytes())
        return
    if number < 701:
        raise ValueError("--plain 只适用于 701–760 的教学样例。")
    # 仅对随包的教学参考件去除动作，保留原稿和用户课件。
    fx = engine()
    roles = load(LIB / rec["skill"]["animations"]).get("pairs", [])
    pairs = {f"!!fx{number}_{i}": key for i, key in enumerate(roles)}
    edits = {}
    with ZipFile(src) as z:
        for part in fx.slides(z):
            slide = fx.E.fromstring(z.read(part))
            for element in list(slide):
                if element.tag in (fx.P+"timing", fx.P+"transition") or (
                    element.tag == fx.M+"AlternateContent" and fx.has(element, "transition")
                ):
                    slide.remove(element)
            for node in slide.iter(fx.P+"cNvPr"):
                if node.get("name") in pairs:
                    node.set("name", pairs[node.get("name")])
            edits[part] = fx.xml(slide)
        with ZipFile(path, "x") as output:
            for part in z.infolist():
                raw = z.read(part)
                output.writestr(part, edits.get(part.filename, raw))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="离线检查完整性、运行环境及可选 Office 注册项")
    sub.add_parser("list", help="检索编号、名称和说明").add_argument("query", nargs="?", default="")
    sub.add_parser("gallery", help="取得浏览器可打开的本地地址").add_argument("--effect", type=int)
    sub.add_parser("transitions", help="输出可直接使用的转场参数")
    for name, info in (("info", "查看配方、版本和页内角色"), ("sample", "导出播放参考件"),
                       ("plan", "导出 701–760 的对象绑定示例"), ("apply", "为指定页绑定一组教学动画"),
                       ("run", "按 JSON 批量处理副本"), ("objects", "核对页面上的对象名称和 ID")):
        cmd = sub.add_parser(name, help=info)
        if name in ("objects", "apply", "run"):
            cmd.add_argument("input", type=Path)
        if name in ("info", "sample", "plan", "apply"):
            cmd.add_argument("--effect", type=int, required=True)
        if name in ("plan", "apply", "objects"):
            cmd.add_argument("--page", type=int, default=1, help="从 1 开始。objects 可用 0 列出全稿")
        if name in ("apply", "run", "plan", "sample"):
            cmd.add_argument("--out", type=Path, required=True)
        if name in ("apply", "plan"):
            cmd.add_argument("--click-only", action="store_true", help="把点选触发改成顺序单击")
            cmd.add_argument("--speed", type=float, default=1.0)
        if name == "sample":
            cmd.add_argument("--variant", type=int, default=1, help="按 info 列出的顺序，编号从 1 开始")
            cmd.add_argument("--plain", action="store_true", help="导出可重新绑定的教学样例底稿")
        if name == "run":
            cmd.add_argument("--plan", type=Path, required=True)
        if name == "apply":
            cmd.add_argument("--map", default="{}", help="角色到对象名或 #ID 的 JSON 对照表")
    opt = p.parse_args(argv)
    if opt.cmd == "doctor":
        return doctor()
    if opt.cmd == "list":
        found = False
        for i, item in catalog().items():
            spec = load(LIB / item["skill"]["spec"])
            text = f"{i}  {item['name']}  {spec.get('category') or '上游模板'}  {item['summary']}"
            if opt.query.casefold() in text.casefold():
                print(text)
                found = True
        if not found:
            print("没有匹配项。可搜索编号、动作或任务词。")
        return 0
    if opt.cmd == "gallery":
        if opt.effect is not None:
            record(opt.effect)
        print(GALLERY.as_uri() + (f"#{opt.effect}" if opt.effect else ""))
        return 0
    if opt.cmd == "transitions":
        print("\n".join(load(DOCS / "切换参数.json")))
        return 0
    if opt.cmd == "info":
        rec = record(opt.effect)
        for i, name in enumerate(rec["samples"], 1):
            print(f"--variant {i}", Path(name).name)
        print(read(LIB / rec["skill"]["recipe"]))
        return 0
    if opt.cmd == "sample":
        demo(opt.effect, opt.out, opt.variant, opt.plain)
    elif opt.cmd == "objects":
        fx = engine()
        with ZipFile(opt.input) as deck:
            slides = fx.slides(deck)
            if not 0 <= opt.page <= len(slides):
                raise ValueError("页码超出范围")
            for i, name in enumerate(slides, 1):
                if opt.page in (0, i):
                    print(i, json.dumps(fx.placements(fx.E.fromstring(deck.read(name))), ensure_ascii=False))
        return 0
    else:
        if opt.cmd == "run":
            jobs = load(opt.plan)
            if not isinstance(jobs, list) or not all(isinstance(x, dict) for x in jobs):
                raise ValueError("绑定计划应为任务数组。教学设计的 steps 计划请交给 lesson.py。")
        else:
            rec = record(opt.effect)
            if "bindings" not in rec["skill"]:
                raise ValueError("上游模板通过 sample 复制后按 info 的配方替换素材。")
            if opt.page < 1 or not 0.1 <= opt.speed <= 10:
                raise ValueError("起始页至少为 1，速度范围 0.1–10。")
            jobs = load(LIB / rec["skill"]["bindings"])
            for row in jobs:
                row["page"] += opt.page - 1
                if opt.click_only:
                    row["clickOnly"] = True
                if opt.speed != 1:
                    row["speed"] = opt.speed
                if opt.cmd == "apply":
                    mapping = json.loads(opt.map)
                    if not isinstance(mapping, dict):
                        raise ValueError("请提供对象名映射。")
                    row.setdefault("map", {}).update(mapping)
        if opt.cmd == "plan":
            if opt.out.suffix.lower() != ".json":
                raise ValueError("--out 应为新 .json 文件。")
            write_new(opt.out, (json.dumps(jobs, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        else:
            engine().apply(opt.input, opt.out, jobs)
    print(opt.out.resolve())
    return 0


if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower().replace("-", "") != "utf8" and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, IndexError, BadZipFile) as error:
        print("未完成。", error, file=sys.stderr)
        sys.exit(1)
