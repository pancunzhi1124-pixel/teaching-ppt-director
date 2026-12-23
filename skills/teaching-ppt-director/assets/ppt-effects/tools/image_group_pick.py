# -*- coding: utf-8 -*-
"""按成品页数自动挑选 image-groups 版本文件。

用法：
  python image_group_pick.py --pptx 成品.pptx [--root ./effects]

规则：
  1. 候选 = effects/<效果>/image-groups*.json；
  2. 用「组里最大页码」对成品页数，取完全相等的候选；
  3. 多个候选时，再用它与 reference 文件名对应参考件的页数比对；
  4. 唯一命中才返回，否则列出候选让人工选。
"""
import os
import argparse
import json
import sys
from pathlib import Path

from pptx import Presentation

ROOT = Path(os.environ.get('PPT_EFFECTS_LIB') or Path(__file__).resolve().parents[1]) / 'effects'


def deck_pages(pptx) -> int:
    return len(Presentation(str(pptx)).slides)


def candidate_pages(path: Path) -> int:
    data = json.loads(path.read_text(encoding='utf-8'))
    reference = data.get('reference') or ''
    if reference:
        ref = path.parent / 'reference' / reference
        if ref.exists():
            try:
                return deck_pages(ref)
            except Exception:
                pass
    pages = [slot['page'] for group in data.get('groups', []) for slot in group.get('slots', [])]
    return max(pages) if pages else 0


def reference_pages(path: Path, reference: str) -> int:
    effect_dir = path.parent
    ref = effect_dir / 'reference' / reference
    if ref.exists():
        try:
            return deck_pages(ref)
        except Exception:
            return 0
    return 0


def pick(pptx, root: Path = ROOT, effect: str = '') -> Path:
    pages = deck_pages(pptx)
    target_name = Path(pptx).name
    if not effect:
        resolved = Path(pptx).resolve()
        for parent in resolved.parents:
            if parent.parent.name == 'effects':
                effect = parent.name
                break
    exact = []
    candidates = sorted(root.glob('*/image-groups*.json'))
    if effect:
        candidates = [path for path in candidates if path.parent.name == effect]
    for path in candidates:
        if candidate_pages(path) != pages:
            continue
        data = json.loads(path.read_text(encoding='utf-8'))
        reference = data.get('reference') or ''
        ref_pages = reference_pages(path, reference)
        exact.append({
            'path': path,
            'ref_pages': ref_pages,
            'reference': reference,
            'pages_ok': ref_pages == pages,
            'name_ok': Path(reference).name == target_name,
        })
    if not exact:
        raise SystemExit('没有与 %d 页匹配的 image-groups' % pages)
    exact.sort(key=lambda item: (not item['pages_ok'], not item['name_ok'], str(item['path'])))
    # 规则补充（2026-12-18）：页数相同的多版本，先按「reference 文件名 = 目标文件名」对齐；
    # 对齐不上又不止一个候选 → 不猜，列出来要人指定（唯一命中才返回）。
    named = [item for item in exact if item['name_ok']]
    if len(named) == 1:
        return named[0]['path']
    if len(exact) > 1 and not exact[0]['pages_ok']:
        lines = ['%s（参考件 %s，%d 页）' % (item['path'].name, item['reference'], item['ref_pages'])
                 for item in exact[:6]]
        raise SystemExit('多个候选，请用 --groups 指定：\n' + '\n'.join(lines))
    if len(exact) > 1 and len(named) == 0:
        lines = ['%s（参考件 %s，%d 页）' % (item['path'].name, item['reference'], item['ref_pages'])
                 for item in exact[:6]]
        raise SystemExit('多个候选，请用 --groups 指定：\n' + '\n'.join(lines))
    return exact[0]['path']


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--pptx', required=True)
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--effect', default='', help='只在该效果目录内挑（可留空）')
    args = parser.parse_args()
    effect = args.effect
    if not effect:
        resolved = Path(args.pptx).resolve()
        for parent in resolved.parents:
            if parent.parent.name == 'effects':
                effect = parent.name
                break
    chosen = pick(args.pptx, Path(args.root), effect)
    print(chosen)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
