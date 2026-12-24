"""Offline shot-plan checks and an optional Chinese draft. No generation service."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

EPS = 1e-6
REF = re.compile(r"@(?:图片|视频|音频)[1-9]\d*")
CUTS = ("连续", "切镜", "转场", "跳时", "换场")
CAM = ("intent", "move", "camera", "action", "landing")
HARD = ("切镜", "转场", "跳时", "换场")


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def words(x):
    return isinstance(x, str) and bool(x.strip())


def mapping(x):
    return isinstance(x, dict) and all(words(k) and words(v) for k, v in x.items())


def stamp(t):
    return f"{t:g}"


def span(row):
    return f"{stamp(row['start'])}–{stamp(row['end'])} 秒"


def audit(plan):
    errors, warnings = [], []
    if not isinstance(plan, dict):
        return ["顶层需要一个对象"], []
    duration = plan.get("duration")
    if not number(duration) or duration <= 0:
        return ["duration 应为正秒数"], []
    shots = plan.get("shots")
    lines = plan.get("lines", [])
    if not isinstance(shots, list) or not shots:
        return ["shots 应为非空数组"], []
    if not isinstance(lines, list):
        return ["lines 应为数组"], []
    for key in ("one_take", "silent"):
        if key in plan and type(plan[key]) is not bool:
            errors.append(f"{key} 应为布尔值")
    for field in ("style", "handoff", "sound"):
        if field in plan and not words(plan[field]):
            errors.append(f"{field} 应为非空文字")
    refs, voices = plan.get("refs", {}), plan.get("voices", {})
    if not mapping(refs) or not all(REF.fullmatch(k) for k in refs):
        return ["refs 需按 @图片1、@视频1、@音频1 等编号说明用途"], []
    if not mapping(voices):
        return ["voices 需要说话人与声线说明的对应表"], []
    if plan.get("silent") and (lines or plan.get("sound")):
        errors.append("无声方案不能同时安排台词或声音说明")
    cap = plan.get("image_limit")
    if cap is not None:
        if type(cap) is not int or cap < 0:
            errors.append("image_limit 应为非负整数")
        elif sum(k.startswith("@图片") for k in refs) > cap:
            errors.append("图片数超出本次给定上限")
    if not plan.get("handoff"):
        warnings.append("确认片尾停在何处，以及课堂从哪里接回")

    def valid_time(item, label):
        if not isinstance(item, dict):
            errors.append(f"{label} 应为对象")
            return False
        a, b = item.get("start"), item.get("end")
        if not number(a) or not number(b) or a < 0 or b <= a or b > duration + EPS:
            errors.append(f"{label} 时间须满足 0 ≤ start < end ≤ {duration:g}")
            return False
        return True

    last, state, used = 0, {}, set()
    for n, shot in enumerate(shots, 1):
        label = f"镜段{n}"
        if not valid_time(shot, label):
            continue
        if abs(shot["start"] - last) > EPS:
            kind = "重叠" if shot["start"] < last else "空档"
            errors.append(f"{label} 从 {last:g} 秒起有时间{kind}，重排成片时间")
        last = shot["end"]
        for key in CAM:
            if not words(shot.get(key)):
                errors.append(f"{label} 缺少 {key}")
        join = shot.get("join")
        if n == 1 and join is not None:
            errors.append("首段不设 join，入画写入 camera")
        if n > 1:
            if join not in CUTS or not words(shot.get("bridge")):
                errors.append(f"{label} 标明 join 和衔接依据 bridge")
            if plan.get("one_take") and join in HARD:
                errors.append(f"{label} {join} 与一镜到底冲突，改为连续移动或调整拍法")
        if "bridge" in shot and not words(shot["bridge"]):
            errors.append(f"{label} bridge 需要文字")
        tags = shot.get("refs", [])
        if not isinstance(tags, list) or not all(words(x) for x in tags):
            errors.append(f"{label} refs 应为编号数组")
            tags = []
        mentioned = set(REF.findall(" ".join(str(shot.get(k, "")) for k in CAM + ("bridge",))))
        for tag in sorted(mentioned | set(tags)):
            if tag not in refs:
                errors.append(f"{label} 引用了未登记的 {tag}")
            used.add(tag)
        if join in ("跳时", "换场"):
            state.clear()
        before, after = shot.get("in", {}), shot.get("out", {})
        if not mapping(before) or not mapping(after):
            errors.append(f"{label} in 和 out 需要文字键值对")
            continue
        for key, val in before.items():
            if key in state and state[key] != val:
                warnings.append(f"{label} 复核{key}，上次为“{state[key]}”，当前为“{val}”")
        state.update(before)
        state.update(after)
        movement = str(shot.get("move", ""))
        if re.search("固定机位|锁定机位|固定镜头", movement) and re.search(
                "跟拍|环绕|横移|推轨|后拉|升降|绕行", movement):
            warnings.append(f"{label} 同段有固定与移动机位，若先后发生请按阶段拆开")
    if abs(last - duration) > EPS:
        errors.append(f"末段结束于 {last:g} 秒，目标为 {duration:g} 秒")
    for tag in sorted(set(refs) - used):
        warnings.append(f"{tag} 已登记但未绑定镜段")
    spoken = []
    for n, line in enumerate(lines, 1):
        label = f"台词{n}"
        if not valid_time(line, label):
            continue
        if not all(words(line.get(k)) for k in ("who", "text", "delivery")):
            errors.append(f"{label} 缺少 who、text 或 delivery")
            continue
        if line["who"] not in voices:
            errors.append(f"{label} {line['who']} 未设置声线")
        if "overlap" in line and type(line["overlap"]) is not bool:
            errors.append(f"{label} overlap 应为布尔值")
        available = line["end"] - line["start"]
        if "measured" in line:
            t = line["measured"]
            if not number(t) or t <= 0:
                errors.append(f"{label} measured 需要实测正秒数")
            elif t > available + EPS:
                errors.append(f"{label} 实测 {t:g} 秒超出所留 {available:g} 秒")
        elif len(re.findall(r"[\u3400-\u9fff]", line["text"])) > 4 * available + EPS:
            warnings.append(f"{label} 中文对白偏密，请试读并预留听者反应时间")
        spoken.append((line["start"], line["end"], n, line.get("overlap", False)))
    end, idx = 0, 0
    for a, b, n, allow in sorted(spoken):
        if a < end - EPS and not allow:
            warnings.append(f"台词{n} 与台词{idx} 重叠，核实是否有意抢话或画外音")
        if b > end:
            end, idx = b, n
    return errors, warnings


def draft(plan):
    """Compile only validated inputs. Keep classroom notes outside the generation text."""
    out = [f"总时长 {stamp(plan['duration'])} 秒。" + ("全程一镜到底。" if plan.get("one_take") else "")]
    if plan.get("style"):
        out.append(plan["style"])
    for k, v in plan.get("refs", {}).items():
        out.append(f"{k}　{v}")
    if plan.get("silent"):
        out.append("全程无声。")
    if plan.get("sound"):
        out.append("声音　" + plan["sound"])
    for who, voice in plan.get("voices", {}).items():
        out.append(f"{who}　{voice}")
    for shot in plan["shots"]:
        out.append("\n" + span(shot) + "　" + " ".join(shot.get("refs", [])))
        if shot.get("join"):
            out.append(shot["join"] + "　" + shot["bridge"])
        out.extend([shot["move"] + "　" + shot["camera"],
                    "动作　" + shot["action"], "落幅　" + shot["landing"]])
    if plan.get("lines"):
        out.append("\n对白与画外音")
        for line in sorted(plan["lines"], key=lambda row: row["start"]):
            out.append(f"{span(line)}　{line['who']}（{line['delivery']}）“{line['text']}”")
    return "\n".join(s.rstrip() for s in out)


def main():
    parser = argparse.ArgumentParser(description="离线检查分镜时间、素材、接镜与对白")
    parser.add_argument("plan", type=Path)
    parser.add_argument("--draft", action="store_true", help="结构通过后仅在标准输出整理正文草稿")
    args = parser.parse_args()
    try:
        data = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        errors, warnings = audit(data)
    except (OSError, ValueError, OverflowError) as err:
        print(f"读取失败　{err}", file=sys.stderr)
        return 2
    for m in errors:
        print("错误　" + m, file=sys.stderr)
    for m in warnings:
        print("复核　" + m, file=sys.stderr)
    if errors:
        return 1
    if args.draft:
        print(draft(data))
    else:
        print(f"分镜结构通过　{len(data['shots'])} 段，{len(warnings)} 项待人工复核。未验证成片。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
