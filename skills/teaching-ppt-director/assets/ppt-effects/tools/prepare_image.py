# -*- coding: utf-8 -*-
"""图片预检与规范化：调用方不需要事先懂格式。

能力：
  - 读图失败 → 明确报错（不是 "cannot identify image file"）
  - HEIC/HEIF（需 pillow-heif）→ 转 JPG
  - BMP/TIFF → 转 PNG/JPG
  - EXIF 旋转 → 转正
  - 超大图 → 长边缩到 --max-edge（默认 2560）
  - 透明 PNG → 保留 alpha，并标记 hasAlpha

用法：
  python prepare_image.py --image a.heic --out 缓存目录 [--max-edge 2560] [--json]
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIF = True
except Exception:
    HEIF = False

SUPPORTED = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tif', '.tiff', '.heic', '.heif'}


def inspect(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        return {'ok': False, 'error': '不支持的格式 %s：请先转成 JPG/PNG' % suffix}
    if suffix in ('.heic', '.heif') and not HEIF:
        return {'ok': False, 'error': 'HEIC/HEIF 需要先转成 JPG/PNG（或安装 pillow-heif）'}
    try:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            alpha = image.mode in ('RGBA', 'LA') or (image.mode == 'P' and 'transparency' in image.info)
            return {
                'ok': True,
                'format': image.format or suffix.lstrip('.').upper(),
                'width': image.width,
                'height': image.height,
                'aspect': round(image.width / image.height, 3) if image.height else 0,
                'hasAlpha': alpha,
                'frames': getattr(image, 'n_frames', 1),
            }
    except Exception as error:
        return {'ok': False, 'error': '图片打不开：%s' % error}


def prepare(path: Path, outdir: Path, max_edge: int = 2560) -> dict:
    info = inspect(path)
    if not info.get('ok'):
        return info
    suffix = path.suffix.lower()
    notes = []
    try:
        with Image.open(path) as raw:
            image = ImageOps.exif_transpose(raw)
            if getattr(raw, 'n_frames', 1) > 1:
                notes.append('动图只取第一帧')
            alpha = image.mode in ('RGBA', 'LA') or (image.mode == 'P' and 'transparency' in image.info)
            if max(image.size) > max_edge:
                image = image.copy()
                image.thumbnail((max_edge, max_edge), Image.LANCZOS)
                notes.append('已缩到长边 %d' % max_edge)
                info['width'], info['height'] = image.size
            target_suffix = '.png' if alpha else '.jpg'
            target = outdir / (path.stem + target_suffix)
            if alpha:
                image.convert('RGBA').save(target, 'PNG', optimize=True)
            else:
                image.convert('RGB').save(target, 'JPEG', quality=92, optimize=True)
            if suffix in ('.heic', '.heif') or target_suffix != suffix:
                notes.append('格式转为 %s' % target_suffix.lstrip('.').upper())
            info.update({'ok': True, 'output': str(target), 'notes': notes, 'converted': True})
            return info
    except Exception as error:
        return {'ok': False, 'error': '图片处理失败：%s' % error}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', required=True)
    parser.add_argument('--out', default='')
    parser.add_argument('--max-edge', type=int, default=2560)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    source = Path(args.image)
    if not source.is_file():
        print(json.dumps({'ok': False, 'error': '文件不存在：%s' % source}, ensure_ascii=False))
        return 1
    if args.out:
        outdir = Path(args.out)
        outdir.mkdir(parents=True, exist_ok=True)
        result = prepare(source, outdir, args.max_edge)
    else:
        result = inspect(source)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
