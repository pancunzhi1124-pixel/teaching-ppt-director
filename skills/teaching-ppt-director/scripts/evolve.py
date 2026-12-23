"""Load, queue and publish reviewed teaching rules. No deck or transcript input."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
LEDGER = Path("references/experience.json")
TRACKED = "skills/teaching-ppt-director/" + LEDGER.as_posix()
STATE = Path(os.environ.get("CODEX_HOME") or Path.home()/".codex") / "skill-state" / SKILL.name
PRIVATE = re.compile(
    r"[/\\@<>|\x00-\x1f]|https?:|www\.|(?:\.pptx?|\.pdf|\.docx|\.png|\.mp4|\.jpe?g)\b"
    r"|(?:gh[pousr]_|github_pat_|sk-|Bearer\s)|\d{7}|第\s*\d+\s*页|密码|学号|微信号|手机号|身份证号",
    re.I
)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encode(data))
    os.replace(f.name, path)


def validate(rules):
    check(type(rules) is dict, "规则集必须是对象")
    seen = set()
    for key, item in rules.items():
        check(re.fullmatch(r"[a-z][a-z0-9-]{2,60}", key), "用简短稳定的英文规则名")
        check(type(item) is dict and set(item) == {"when","do","check"}, "只接收适用条件、做法、验收")
        for s in item.values():
            check(isinstance(s, str) and 3 <= len(s.strip()) <= 240 and not PRIVATE.search(s),
                  "检查隐私、路径、页号、格式及长度。只允许匿名教学原则")
        signature = tuple(re.sub(r"\s+", "", item[k]).casefold() for k in ("when","do"))
        check(signature not in seen, "条件和做法重复，请修订原规则")
        seen.add(signature)
    return rules


def plan(current, changes):
    validate(current)
    validate(changes)
    validate({**current, **changes})
    return {k: {"before":current.get(k), "after":v} for k, v in changes.items() if current.get(k) != v}


def merge(current, packet):
    validate(current)
    merged = dict(current)
    for k, change in packet.items():
        check(set(change) == {"before", "after"} and change["after"] is not None, "不接受删除")
        check(current.get(k) in (change["before"], change["after"]), "同名规则已变化，需重新合并：" + k)
        merged[k] = change["after"]
    return validate(merged)


def token(packet):
    return hashlib.sha256(encode(packet)).hexdigest()[:20]


def queue(state, current, changes):
    packet = plan(current, changes)
    if not packet:
        return "unchanged"
    key = token(packet)
    write(state / "pending" / (key + ".json"), packet)
    return key


def git(repo, *args, data=None, env=None):
    p = subprocess.run(["git", "-C", str(repo), *args], input=data, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=90,
                       env={**os.environ, "GIT_TERMINAL_PROMPT":"0", **(env or {})})
    if p.returncode:
        raise ValueError("Git 未完成 " + args[0] + "，保留本机待办，检查权限、网络和分支状态")
    return p.stdout.decode("utf-8").strip()


def binding(state):
    cfg = read(state/"publish.json")
    check(cfg.get("enabled") is True and cfg.get("branch") == "main", "本机未开启 main 同步")
    remote = cfg["origin"]
    check(re.fullmatch(r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+\.git",remote), "需要精确的 GitHub HTTPS 地址")
    repo = Path(cfg["repo"]).resolve(strict=True)
    check(repo != state and not state.resolve().is_relative_to(repo), "授权配置必须在仓库外")
    check(git(repo, "remote", "get-url", "--all", "origin") == remote and
          git(repo, "remote", "get-url", "--push", "--all", "origin") == remote, "目标仓库变化，停止同步")
    return repo


def only_ledger(repo, base, new):
    check(git(repo,"diff","--name-only",base,new,"--") == TRACKED, "发布文件范围不正确")


def commit_rules(repo, base, merged):
    # A private Git index excludes every unrelated staged or untracked file.
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE":str(Path(tmp)/"rules.idx")}
        git(repo,"read-tree",base,env=env)
        blob = git(repo,"hash-object","-w","--stdin",data=encode(validate(merged)))
        git(repo,"update-index","--add","--cacheinfo","100644",blob,TRACKED,env=env)
        tree = git(repo,"write-tree",env=env)
        revision = git(repo,"commit-tree",tree,"-p",base,"-m","Refine reusable presentation rules after lesson review")
        only_ledger(repo,base,revision)
        return revision


def sync(state, skill, key):
    check(re.fullmatch(r"[0-9a-f]{20}",key), "请输入本机待办编号")
    pending = state/"pending"/(key+".json")
    packet = read(pending)
    check(packet and token(packet)==key, "待办内容有变化，请重新核对")
    repo = binding(state)
    check(git(repo,"branch","--show-current")=="main", "请检查本机工作分支")
    check(not git(repo,"status","--porcelain","--",TRACKED),"规则文件有未提交编辑，先合并")
    git(repo,"fetch","--no-tags","origin","refs/heads/main")
    base = git(repo,"rev-parse","FETCH_HEAD")
    original = validate(json.loads(git(repo,"show",base+":"+TRACKED)))
    local = validate(read(skill/LEDGER))
    merged = merge(original,packet)
    check(merge(local,packet)==merged or local==original, "本机和远端规则不一致，先核对版本")
    head = git(repo,"rev-parse","HEAD")
    if head != base:
        git(repo,"merge-base","--is-ancestor",head,base)
        only_ledger(repo,head,base)
    revision = base
    if merged != original:
        revision = commit_rules(repo,base,merged)
        git(repo,"push","--no-follow-tags","origin",revision+":refs/heads/main")
    check(git(repo,"ls-remote","origin","refs/heads/main").split()[0]==revision, "远端提交尚未核实")
    check(git(repo,"rev-parse","HEAD")==head and git(repo,"branch","--show-current")=="main",
          "本机分支有变化，先核对")
    if revision != head:
        git(repo,"merge","--ff-only",revision)
    check(read(repo/TRACKED)==merged, "本地仓库内容不一致")
    if (skill/LEDGER).resolve() != (repo/TRACKED).resolve():
        write(skill/LEDGER,merged)
    check(read(skill/LEDGER)==merged,"安装目录写入失败")
    write(state/"receipts"/(key+".json"),{"commit":revision, "keys":sorted(packet)})
    pending.unlink()
    return revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="cmd", required=True)
    cmd.add_parser("status")
    cmd.add_parser("queue").add_argument("reviewed", type=Path)
    cmd.add_parser("sync").add_argument("ticket")
    args = parser.parse_args()
    try:
        rules = validate(read(SKILL/LEDGER))
        if args.cmd == "status":
            print("规则", len(rules), "本机同步", (STATE/"publish.json").is_file() and
                  read(STATE/"publish.json").get("enabled") is True)
            for p in sorted((STATE/"pending").glob("*.json")):
                print("待核对", p.stem, sorted(read(p)))
        elif args.cmd == "queue":
            print(queue(STATE,rules,read(args.reviewed)))
        else:
            print(sync(STATE, SKILL, args.ticket))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
        print("未完成", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
