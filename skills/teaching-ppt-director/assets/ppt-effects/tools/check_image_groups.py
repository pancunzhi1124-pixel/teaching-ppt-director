# -*- coding: utf-8 -*-
"""校验成品是否符合 image-groups.json：同一组的所有槽位必须是同一张图（哈希一致）。

同组允许「同照片不同处理」的 variants：013 把背景模糊版 + 前景清晰版并成一组，
组内哈希若都落在该组声明的 variants 媒体里（或彼此相等），算通过。

槽位匹配规则（与 refill_by_groups.py 写入时同一套）：
  1. 槽位带 blip_order → 取 IR 里同 blipOrder 的图；
  2. 否则按 carrier 过滤（bg/bgFill → bg，pic → pic，fill → fill），优先按 shape 名匹配；
  3. 仍匹配不到 → 取该页该 carrier 的第 N 个（N 为组内同页同 carrier 的序号）。

用法：
  python check_image_groups.py --pptx 成品.pptx --groups image-groups.json
  python check_image_groups.py --pptx 成品.pptx --groups image-groups.json --ir
退出码 0 = 通过；1 = 有组内不一致。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from pptx import Presentation
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parent))

A = qn('a:blip')


def named_slots(slide):
    root = slide._element
    out = []
    bg = root.find('.//' + qn('p:bg'))
    if bg is not None:
        blip = bg.find('.//' + A)
        if blip is not None:
            out.append(('bg', blip, ''))
    for pic in root.iter(qn('p:pic')):
        blip = pic.find('.//' + A)
        if blip is not None:
            c_nv = pic.find('.//' + qn('p:cNvPr'))
            out.append(('pic', blip, c_nv.get('name', '') if c_nv is not None else ''))
    for shape in root.iter(qn('p:sp')):
        fill = shape.find('.//' + qn('a:blipFill'))
        if fill is None:
            continue
        blip = fill.find('.//' + A)
        if blip is not None:
            c_nv = shape.find('.//' + qn('p:cNvPr'))
            out.append(('fill', blip, c_nv.get('name', '') if c_nv is not None else ''))
    return out


def carrier_kind(carrier):
    return 'bg' if carrier in ('bg', 'bgFill') else carrier


def blip_hash(slide, blip):
    r_id = blip.get(qn('r:embed'))
    if not r_id:
        return ''
    try:
        return hashlib.sha1(slide.part.related_part(r_id).blob).hexdigest()
    except Exception:
        return ''


def media_hashes(deck):
    """包内 ppt/media/* 的「文件名 → sha1」，用于判定 variants 成员。"""
    out = {}
    for part in deck.part.package.iter_parts():
        name = str(part.partname)
        if name.startswith('/ppt/media/'):
            try:
                out[name.rsplit('/', 1)[-1]] = hashlib.sha1(part.blob).hexdigest()
            except Exception:
                pass
    return out


def pick_from_ir(images, slot, ordinal):
    """在 IR 的 images 里找该 slot 对应的那张图；返回 item 或 None。"""
    wanted = carrier_kind(slot.get('carrier'))
    bo = slot.get('blip_order')
    if bo is not None:
        match = next((item for item in images if item.get('blipOrder') == bo), None)
        return match
    cands = [item for item in images if carrier_kind(item.get('carrier')) == wanted]
    shape = slot.get('shape') or ''
    if shape:
        for item in cands:
            if item.get('shape') == shape:
                return item
    if 0 <= ordinal < len(cands):
        return cands[ordinal]
    return None


def pick_from_slide(slide, slot, ordinal):
    """按与 refill_by_groups.py 相同的逻辑找槽位；返回 blip 或 None。"""
    all_slots = named_slots(slide)
    wanted = carrier_kind(slot.get('carrier'))
    bo = slot.get('blip_order')
    if bo is not None:
        if 0 <= bo < len(all_slots):
            return all_slots[bo][1]
        return None
    cands = [(k, b, n) for k, b, n in all_slots if k == wanted]
    shape = slot.get('shape') or ''
    if shape:
        for k, b, n in cands:
            if n == shape:
                return b
    if 0 <= ordinal < len(cands):
        return cands[ordinal][1]
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--pptx', required=True)
    parser.add_argument('--groups', required=True)
    parser.add_argument('--ir', action='store_true', help='用 deck_ir 的图片槽/哈希做校验')
    args = parser.parse_args()
    data = json.loads(Path(args.groups).read_text(encoding='utf-8'))
    ir_pages = None
    if args.ir:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import deck_ir
        ir_pages = {page['page']: page['images'] for page in deck_ir.build_ir(args.pptx)['pages']}
    deck = Presentation(args.pptx)
    slides = list(deck.slides)
    media = media_hashes(deck)

    failures = []
    for group in data.get('groups', []):
        if group.get('replaceable') != 'photo':
            continue
        hashes = []
        used = {}
        variants = group.get('variants') or []
        allowed = {media[v.rsplit('/', 1)[-1]] for v in variants if v.rsplit('/', 1)[-1] in media}

        if ir_pages is not None:
            for slot in group.get('slots') or []:
                page_no = int(slot['page'])
                images = ir_pages.get(page_no) or []
                key = (page_no, carrier_kind(slot.get('carrier')))
                ordinal = used.get(key, 0)
                used[key] = ordinal + 1
                match = pick_from_ir(images, slot, ordinal)
                if match and match.get('hash'):
                    hashes.append(match['hash'])
            unique = set(hashes)
            if len(unique) > 1 and not (allowed and unique <= allowed):
                failures.append({'group': group['id'], 'hashes': len(unique)})
            continue

        for slot in group.get('slots') or []:
            page = int(slot['page'])
            if page < 1 or page > len(slides):
                continue
            slide = slides[page - 1]
            key = (page, carrier_kind(slot.get('carrier')))
            ordinal = used.get(key, 0)
            used[key] = ordinal + 1
            blip = pick_from_slide(slide, slot, ordinal)
            if blip is None:
                continue
            h = blip_hash(slide, blip)
            if h:
                hashes.append(h)
        unique = set(hashes)
        if len(unique) > 1 and not (allowed and unique <= allowed):
            failures.append({'group': group['id'], 'hashes': len(unique)})

    print('同组一致性:', 'OK' if not failures else 'FAIL')
    if failures:
        print(json.dumps(failures, ensure_ascii=False))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
