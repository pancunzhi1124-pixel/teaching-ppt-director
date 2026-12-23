# -*- coding: utf-8 -*-
"""按 image-groups.json 分组换图：一组只用同一张图，组内所有槽位（背景/图片/填充）统一替换。

用法：
  python refill_by_groups.py --pptx 参考件.pptx --groups image-groups.json --images a.jpg,b.jpg,c.jpg --out out.pptx
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from pptx import Presentation
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refill_images  # noqa: E402

A = qn('a:blip')


def named_slots(slide):
    """返回 [(kind, container, blip, name)]，含组合内部。"""
    root = slide._element
    out = []
    bg = root.find('.//' + qn('p:bg'))
    if bg is not None:
        blip = bg.find('.//' + A)
        if blip is not None:
            out.append(('bg', bg, blip, ''))
    for pic in root.iter(qn('p:pic')):
        blip = pic.find('.//' + A)
        if blip is not None:
            c_nv = pic.find('.//' + qn('p:cNvPr'))
            out.append(('pic', pic, blip, c_nv.get('name', '') if c_nv is not None else ''))
    for shape in root.iter(qn('p:sp')):
        fill = shape.find('.//' + qn('a:blipFill'))
        if fill is None:
            continue
        blip = fill.find('.//' + A)
        if blip is not None:
            c_nv = shape.find('.//' + qn('p:cNvPr'))
            out.append(('fill', shape, blip, c_nv.get('name', '') if c_nv is not None else ''))
    return out


def hash_slot(slide, blip):
    r_id = blip.get(qn('r:embed'))
    if not r_id:
        return ''
    try:
        part = slide.part.related_part(r_id)
        return hashlib.sha1(part.blob).hexdigest()
    except Exception:
        return ''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--pptx', required=True)
    parser.add_argument('--groups', default='', help='留空则按成品页数自动挑选 image-groups 版本')
    parser.add_argument('--images', required=True)
    parser.add_argument('--allow-reuse', action='store_true', help='图片少于组数时允许循环复用（默认报错）')
    parser.add_argument('--out', required=True)
    parser.add_argument('--use-ir', action='store_true', help='用 deck_ir 的图片顺序定位槽位')
    parser.add_argument('--effect', default='', help='自动挑分组时限定效果目录名')
    args = parser.parse_args()

    if not args.groups:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from image_group_pick import pick
        args.groups = str(pick(args.pptx, effect=args.effect))
        print('自动选择分组:', args.groups)
    groups_data = json.loads(Path(args.groups).read_text(encoding='utf-8'))
    groups = [group for group in groups_data.get('groups', []) if group.get('replaceable') == 'photo']
    images = [Path(part.strip()) for part in args.images.split(',') if part.strip()]
    if not groups or not images:
        raise SystemExit('没有 photo 组或没有图片')
    if len(images) < len(groups) and not args.allow_reuse:
        raise SystemExit('图片只有 %d 张，分组需要 %d 张：请补图，或加 --allow-reuse 明确表示循环复用' % (len(images), len(groups)))
    if len(images) < len(groups):
        print('警告：图片 %d 张 < 分组 %d 组，按顺序循环复用' % (len(images), len(groups)))
    elif len(images) > len(groups):
        print('警告：图片 %d 张 > 分组 %d 组，多余 %d 张不会使用' % (len(images), len(groups), len(images) - len(groups)))

    source = Path(args.pptx)
    target = Path(args.out)
    if source.resolve() != target.resolve():
        shutil.copy2(source, target)
    deck = Presentation(str(target))
    slides = list(deck.slides)
    ir_pages = None
    if args.use_ir:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import deck_ir
        ir_pages = {page['page']: page['images'] for page in deck_ir.build_ir(str(target))['pages']}

    replaced = 0
    report = []
    for number, group in enumerate(groups):
        image_path = images[number % len(images)]
        slots = group.get('slots') or []
        hashes = []
        # 同页同承载的序号（用于生成件对象名与参考件不一致时按顺序匹配）
        ordinal = {}
        for slot in slots:
            page = int(slot['page'])
            if page < 1 or page > len(slides):
                continue
            slide = slides[page - 1]
            carrier = slot.get('carrier')
            name = slot.get('shape') or ''
            key = (page, 'bg' if carrier in ('bg', 'bgFill') else carrier)
            order = ordinal.get(key, 0)
            ordinal[key] = order + 1
            candidates = named_slots(slide)
            if ir_pages is not None and slot.get('blip_order') is not None:
                ir_images = ir_pages.get(page) or []
                match = next((item for item in ir_images if item.get('blipOrder') == slot['blip_order']), None)
                if match is not None:
                    ordered = [(kind, container, blip) for kind, container, blip, _name in candidates]
                    position = match.get('blipOrder')
                    if position is not None and position < len(ordered):
                        kind, container, blip = ordered[position]
                        refill_images.replace_slot(slide, kind, container, blip, image_path)
                        replaced += 1
                        hashes.append(hash_slot(slide, blip))
                        continue
            by_carrier = [(kind, container, blip, slot_name) for kind, container, blip, slot_name in candidates
                          if (carrier in ('bg', 'bgFill') and kind == 'bg') or
                             (carrier == 'pic' and kind == 'pic') or
                             (carrier == 'fill' and kind == 'fill')]
            chosen = None
            for kind, container, blip, slot_name in by_carrier:
                if name and slot_name == name:
                    chosen = (kind, container, blip)
                    break
            if chosen is None and order < len(by_carrier):
                kind, container, blip, _slot_name = by_carrier[order]
                chosen = (kind, container, blip)
            if chosen is None:
                continue
            kind, container, blip = chosen
            refill_images.replace_slot(slide, kind, container, blip, image_path)
            replaced += 1
            hashes.append(hash_slot(slide, blip))
        report.append({'group': group['id'], 'image': image_path.name, 'slots': len(slots), 'uniqueHashes': len(set(hashes))})

    deck.save(str(target))
    # 把分组文件写到成品旁，交付检查卡会自动校验同组同图
    sibling = target.with_name(target.stem + '.image-groups.json')
    shutil.copy2(args.groups, sibling)
    print('输出:', target)
    print('分组文件:', sibling)
    print('替换槽位:', replaced, '组数:', len(groups))
    bad = [item for item in report if item['uniqueHashes'] > 1]
    print('同组哈希一致:', 'OK' if not bad else 'FAIL ' + json.dumps(bad, ensure_ascii=False))
    for item in report:
        print(' %s <- %s  slots=%d unique=%d' % (item['group'], item['image'], item['slots'], item['uniqueHashes']))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
