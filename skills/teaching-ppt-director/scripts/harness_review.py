"""Compare teaching revisions locally. Only setup may fetch code. Never publish."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import posixpath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

SKILL = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
PIN = "6868817518876de8fd170c6a8354daca273b6191"
SOURCE = "https://github.com/google-research/harness2.git"
RUNTIME = HOME / "skill-state" / SKILL.name / "harness2" / PIN
MODULES = {
    "": "__init__ config",
    "core/": "__init__ tree spec proposer context prompts ledger recursion runmark",
    "substrate/": "__init__ base codex opencode",
}
FILES = {"LICENSE", "pyproject.toml"} | {
    f"harness2/{folder}{name}.py" for folder, names in MODULES.items() for name in names.split()
}
DIGEST = "c606f24c2dd7d38774518351dcf379acc1ad166b9af21a1c698e0951293881dd"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(runtime):
    require((3, 12) <= sys.version_info[:2] < (3, 14), "官方核心需 Python 3.12 或 3.13")
    paths = list(runtime.rglob("*"))
    require(not runtime.is_symlink() and not any(p.is_symlink() for p in paths)
            and {p.relative_to(runtime).as_posix() for p in paths if p.is_file()} == FILES,
            "官方核心文件缺失或多出未核验文件")
    digest = hashlib.sha256()
    for name in sorted(FILES):
        content = (runtime / name).read_bytes().replace(b"\r\n", b"\n")
        digest.update((name + "\0" + hashlib.sha256(content).hexdigest() + "\n").encode())
    require(digest.hexdigest() == DIGEST, "官方核心内容与指定版本不符")


def setup(source=None):
    """Install only pinned source modules, metadata and license outside the skill."""
    if not RUNTIME.exists():
        RUNTIME.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=RUNTIME.parent) as tmp:
            dest = Path(tmp) / "verified"
            if source is None:
                source = Path(tmp) / "source"
                subprocess.run(["git", "init", "--quiet", str(source)], check=True)
                git = ["git", "-C", str(source)]
                subprocess.run(git + ["fetch", "--depth=1", SOURCE, PIN], check=True)
                subprocess.run(git + ["checkout", "--quiet", "--detach", "FETCH_HEAD"], check=True)
            head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True)
            require(head.strip() == PIN, "请使用指定的 Harness² 提交")
            for name in FILES:
                (dest / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(source) / name, dest / name)
            verify(dest)
            dest.rename(RUNTIME)
    verify(RUNTIME)
    return {"verified": True, "commit": PIN}


def string(value):
    require(isinstance(value, str) and value.strip(), "需要非空文本")
    return value.strip()


def mapping(value):
    require(isinstance(value, dict), "需要 JSON 对象")
    return value


def recall(keys):
    ledger = json.loads((SKILL / "references/experience.json").read_text(encoding="utf-8-sig"))
    result = {}
    for key in keys:
        require(isinstance(key, str) and key in ledger, "只接受已验证规则库中的键")
        result[key] = {field: ledger[key][field] for field in ("when", "do", "check")}
    return result


def paragraph_text(paragraph):
    parts = []
    for element in paragraph.iter():
        tag = element.tag.rsplit("}", 1)[-1]
        if tag == "t":
            parts.append(element.text or "")
        elif tag == "br":
            parts.append("\n")
    return "".join(parts)


def slide_texts(root, name, pages):
    """Check editable slide text in presentation order. Never follow external links."""
    relative = Path(string(name))
    require(not relative.anchor and ".." not in relative.parts and relative.suffix.lower() == ".pptx",
            "课件须为记录目录下的相对路径")
    path = (root / relative).resolve()
    require(path.is_relative_to(root), "课件路径越界")
    with ZipFile(path) as deck:
        rels = ET.fromstring(deck.read("ppt/_rels/presentation.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels if r.get("TargetMode") != "External"}
        order = ET.fromstring(deck.read("ppt/presentation.xml")).findall("./{*}sldIdLst/{*}sldId")
        texts = {}
        for page in pages:
            require(page <= len(order), "缺少指定页")
            rid = next((v for k, v in order[page-1].attrib.items() if k.endswith("}id")), None)
            target = posixpath.normpath(posixpath.join("ppt", string(targets.get(rid)))).lstrip("/")
            require(target.startswith("ppt/slides/"), "页面关系无效")
            slide = ET.fromstring(deck.read(target))
            visible = slide.get("show", "1").lower() not in {"0", "false", "off"}
            texts[page] = "\n".join(paragraph_text(t) for t in slide.findall(".//{*}p")) if visible else ""
    return texts


def observe(checks, version, root):
    mapping(version)
    pages = {c["page"] for c in checks.values() if c["kind"] == "pptx_text"}
    slides = slide_texts(root, version.get("deck"), pages) if pages else {}
    result = {}
    for key, item in checks.items():
        page, kind = item["page"], item["kind"]
        if kind == "manual":
            string(item.get("criterion"))
            evidence = mapping(mapping(version.get("evidence")).get(key))
            string(evidence.get("note"))
            passed = evidence.get("pass")
            require(type(passed) is bool, "人工验收需布尔值和观察记录")
        elif kind == "reveal":
            question, answer = string(item.get("question")), string(item.get("answer"))
            require(answer not in question, "请用能独立识别答案的短语")
            frames = mapping(version.get("frames")).get(str(page))
            require(isinstance(frames, list) and frames and all(isinstance(f, str) for f in frames),
                    "请逐步提供同一页的可见文字")
            q = next((i for i, f in enumerate(frames) if question in f), len(frames))
            a = next((i for i, f in enumerate(frames) if answer in f), len(frames))
            passed = q < a < len(frames)
        elif kind == "pptx_text":
            passed = string(item.get("text")) in slides[page]
        else:
            raise ValueError("未知检查类型")
        result[key] = passed
    return result


def choose(results):
    """Require a strict superset of base successes that covers all eligible gains."""
    passed = {v: {k for k, ok in r.items() if ok} for v, r in results.items()}
    base = passed["base"]
    eligible = [v for v in ("A", "B", "merged") if v in passed and passed[v] > base]
    for v in eligible:
        if all(passed[v] >= passed[other] for other in eligible):
            return v
    return "base"


def run_official(probe, compose):
    verify(RUNTIME)
    for name, module in tuple(sys.modules.items()):
        if name == "harness2" or name.startswith("harness2."):
            require(Path(module.__file__).resolve().is_relative_to(RUNTIME.resolve()),
                    "请用新进程运行固定版本的核心")
    import h2_engine
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(RUNTIME))
    try:
        with contextlib.redirect_stdout(sys.stderr):
            return h2_engine.run(probe, compose)
    finally:
        sys.path.pop(0)
        sys.dont_write_bytecode = old


def review(plan, root, engine="builtin"):
    checks = mapping(mapping(plan).get("checks"))
    versions = mapping(plan.get("versions"))
    require(checks and {"base", "A"} <= versions.keys() <= {"base", "A", "B", "merged"},
            "需固定检查项和 base、A 两版，可另附 B 和 merged")
    require("merged" not in versions or "B" in versions, "合并前需提供两个候选")
    require(engine in {"auto", "builtin", "official"}, "未知引擎")
    if engine == "auto":
        engine = "official" if "B" in versions and RUNTIME.exists() else "builtin"
    for key, item in checks.items():
        string(key)
        require(type(mapping(item).get("page")) is int and item["page"] > 0, "页码从一开始")
        string(item.get("kind"))
    rules = recall(c.get("rule") for c in checks.values())
    root = Path(root).resolve()

    # Do not send lesson text, filenames or personal notes to the upstream adapter.
    ids = {k: f"c{i}" for i, k in enumerate(checks)}

    def probe(name):
        return {ids[k]: ok for k, ok in observe(checks, versions[name], root).items()}

    results = {}

    def compose(pool):
        results.update(pool)
        if "merged" in versions:
            results["merged"] = probe("merged")
        return choose(results)

    if engine == "official":
        require("B" in versions, "官方双候选比较需同时提供 A 和 B")
        selected = run_official(probe, compose)
    else:
        selected = compose({v: probe(v) for v in versions if v != "merged"})
    require(probe(selected) == results[selected], "复查结果变化，请重新核对")
    pending = [k for k in checks if not results[selected][ids[k]]]
    changes = {}
    for name, values in results.items():
        changes[name] = {
            "fixed": [k for k, i in ids.items() if values[i] and not results["base"][i]],
            "regressed": [k for k, i in ids.items() if not values[i] and results["base"][i]],
        }
    return {"engine": engine, "selected": selected, "pending": pending, "changes": changes,
            "ready_for_full_check": not pending, "rules": list(rules)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("setup").add_argument("--source", type=Path)
    commands.add_parser("recall").add_argument("keys", nargs="+")
    compare = commands.add_parser("compare")
    compare.add_argument("plan", type=Path)
    compare.add_argument("--engine", choices=("auto", "builtin", "official"), default="auto")
    args = parser.parse_args()
    try:
        if args.action == "setup":
            result = setup(args.source)
        elif args.action == "recall":
            result = recall(args.keys)
        else:
            plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
            result = review(plan, args.plan.resolve().parent, args.engine)
    except (ValueError, KeyError, OSError, RuntimeError, BadZipFile, ET.ParseError,
            subprocess.CalledProcessError, ImportError) as e:
        parser.error(str(e))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
