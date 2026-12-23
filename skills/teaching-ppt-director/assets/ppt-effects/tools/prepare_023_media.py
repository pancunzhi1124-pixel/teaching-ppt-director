# -*- coding: utf-8 -*-
"""效果23 备料：把 6 张照片做成 12 个媒体（清晰 + 模糊），名字/尺寸/格式照 spec.mediaPlan。

为什么需要：023 的模糊是**烘焙进媒体**的（PowerPoint 里没有可调的模糊半径），所以"模糊多少"只能在备料时定。
本工具把半径固化成可复算的预设，并给每个成品打清晰度指标作诊断。

半径从哪来（2026-12-08 实测反推）：对 6 张成品清晰图做高斯模糊扫描（半径 1–20），
取与成品模糊图清晰度最接近者，六个家族分别是 **12 / 8 / 11 / 7 / 8 / 9**，
与当初手写的参数完全一致——这组数字可复现，不是拍脑袋。

一个反过来的教训（实测）：**别用清晰度指标反选半径**。清晰度会饱和，
按指标自动选会得到 3–7 的半径，比原设计的 12 模糊明显更弱、观感不对。
所以这里只有"固定预设"和"按分辨率等比缩放"两种，指标只打印、只用于发现异常。

清晰度指标 = 灰度相邻差分方差（越大越清晰）。v4 实测：清晰 34–1080，模糊 1.0–10.8。

用法：
  python tools/prepare_023_media.py --lake a.jpg --gate b.jpg --panshan c.jpg \\
         --grass d.jpg --school e.jpg --river f.jpg --out <输出目录>
  python tools/prepare_023_media.py ... --scale 2        # 出 2 倍尺寸图时半径同步 ×2
  python tools/prepare_023_media.py ... --blur 12,8,11,7,8,9   # 自定义六家族半径
退出码 0 = 12 个媒体都写好；1 = 缺参数/图片读不了。
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

# 家族 -> (清晰媒体, 模糊媒体, 宽, 高, 清晰格式, 默认半径)
FAMILIES = {
    'lake':    ('image1.jpg',  'image2.png',  1280, 720, 'JPEG', 12),
    'gate':    ('image3.png',  'image4.png',  1639, 924, 'PNG',  8),
    'panshan': ('image6.jpg',  'image5.png',  1280, 720, 'JPEG', 11),
    'grass':   ('image7.png',  'image8.png',  1639, 920, 'PNG',  7),
    'school':  ('image9.png',  'image10.png', 1639, 923, 'PNG',  8),
    'river':   ('image11.png', 'image12.png', 1639, 923, 'PNG',  9),
}
ORDER = ['lake', 'gate', 'panshan', 'grass', 'school', 'river']
REF_BAND = (0.8, 11.0)     # v4 六家族实测 1.0–10.8，留点余量；越界只提示不改半径


def sharpness(im):
    g = np.asarray(im.convert('L'), dtype=np.float64)
    return float(np.var(np.diff(g, axis=1)) + np.var(np.diff(g, axis=0)))


def main(argv=None):
    ap = argparse.ArgumentParser(description='023 备料：6 张照片 -> 12 个媒体')
    for fam in ORDER:
        ap.add_argument('--' + fam, help='%s 家族的清晰原图' % fam)
    ap.add_argument('--out', required=True, help='输出目录')
    ap.add_argument('--blur', default='', help='六家族半径，逗号分隔，顺序 lake,gate,panshan,grass,school,river')
    ap.add_argument('--scale', type=float, default=1.0, help='半径与尺寸的等比系数（出 2 倍图就填 2）')
    ap.add_argument('--quality', type=int, default=90, help='JPEG 质量（默认 90）')
    args = ap.parse_args(argv)

    photos = {f: getattr(args, f) for f in ORDER}
    missing = [f for f, v in photos.items() if not v]
    if missing:
        print('缺照片: %s' % ', '.join('--' + m for m in missing))
        return 1

    if args.blur:
        vals = [int(x) for x in args.blur.split(',') if x.strip()]
        if len(vals) != 6:
            print('--blur 需要 6 个数字')
            return 1
        radii = dict(zip(ORDER, vals))
    else:
        radii = {f: FAMILIES[f][5] for f in ORDER}
    if args.scale != 1.0:
        radii = {f: max(1, int(round(r * args.scale))) for f, r in radii.items()}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    print('%-9s %-12s %-11s %-6s %s' % ('家族', '清晰媒体', '模糊媒体', '半径', '清晰度(清/糊)'))
    written, offband = 0, []
    for fam in ORDER:
        sharp_name, blur_name, w, h, fmt, _ = FAMILIES[fam]
        try:
            src = Image.open(photos[fam]).convert('RGB')
        except Exception as e:
            print('!! %s 读不了: %s' % (photos[fam], e))
            return 1
        size = (int(round(w * args.scale)), int(round(h * args.scale)))
        img = ImageOps.fit(src, size, Image.LANCZOS, centering=(0.5, 0.5))

        if fmt == 'JPEG':
            img.save(out / sharp_name, 'JPEG', quality=args.quality)
        else:
            img.save(out / sharp_name, 'PNG')
        blur = img.filter(ImageFilter.GaussianBlur(radii[fam]))
        blur.save(out / blur_name, 'PNG')

        written += 2
        s_blur = sharpness(blur)
        print('%-9s %-12s %-11s %-6d %.1f / %.1f' % (fam, sharp_name, blur_name, radii[fam],
                                                     sharpness(img), s_blur))
        if not REF_BAND[0] <= s_blur <= REF_BAND[1]:
            offband.append((fam, s_blur))

    print('\n写好 %d / 12 个媒体 → %s' % (written, out))
    if offband:
        print('提示：%s 的模糊清晰度不在参考带 %.1f–%.1f 内，观感可能偏离（可调 --blur）'
              % ('、'.join('%s(%.1f)' % x for x in offband), REF_BAND[0], REF_BAND[1]))
    print('下一步：python swap\\swap_023_media.py --media "%s" --out <成品.pptx>' % out)
    return 0 if written == 12 else 1


if __name__ == '__main__':
    sys.exit(main())
