# -*- coding: utf-8 -*-
r"""한글 두 장 시험(12-20) — 훅 없이 데이터만으로 «글자마다 다른 글꼴 장» 확인
  · 본문 글꼴(d9009ca9) 256×128 → 512×512 + 한글 몇 자(빈 번호 0x98~)
  · 큰 메뉴 글꼴(8f00659e) 256×256 → 512×512 + 한글 몇 자(본문 크기로, 같은 빈 번호)
  · 옵션 화면 문장: Sound FX → 본문 장 한글 · Music → \p1\ 큰 장 한글 · Subtitles → 둘 섞기
  python tools/kopoc.py [preview|build]"""
import os, sys, re, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import bigfile, txpack, fontpack, build

FONT = 'C:/Windows/Fonts/NotoSansKR-VF.ttf'
BODY, BIG = 0xd9009ca9, 0x8f00659e
CELL_H, TOP, INK_H = 24, 2, 16           # 본문: 화면 방향 칸 24줄 · 영어 대문자 3~16줄·기준선 16 → 한글 2~17


def glyph(ch, bg, weight=500, ss=4):
    f = ImageFont.truetype(FONT, 64 * ss)
    try: f.set_variation_by_axes([weight])
    except Exception: pass
    x0, y0, x1, y1 = f.getbbox('한')
    scale = INK_H * ss / (y1 - y0)
    f = ImageFont.truetype(FONT, max(1, round(64 * ss * scale)))
    try: f.set_variation_by_axes([weight])
    except Exception: pass
    bx0, by0, bx1, by1 = f.getbbox('한')
    w = (bx1 - bx0) // ss + 3
    im = Image.new('L', (w * ss, CELL_H * ss), 0)
    ImageDraw.Draw(im).text((ss - bx0 + ((w - 2) * ss - (bx1 - bx0)) // 2, TOP * ss - by0), ch, font=f, fill=255)
    a = np.asarray(im.resize((w, CELL_H), Image.LANCZOS)).astype(float) / 255
    a = np.clip(a * 1.15, 0, 1)
    return (bg - np.round(a * bg)).astype(np.uint8)


BODY_G = [(0x98, '효'), (0x99, '과'), (0x9a, '음'), (0x9b, '자'), (0x9c, '막')]
BIG_G = [(0x98, '음'), (0x99, '악'), (0x9a, '표'), (0x9b, '시')]
TEXT = {(0x4900FDC5, 111): b'\x98\x99\x9a',
        (0x4900FDC5, 112): b'\\p1\\\x98\x99\\p0\\',
        (0x4900FDC5, 113): b'\x9b\x9c\\p1\\\x9a\x9b\\p0\\'}


def fonts_change(B):
    ch = {}
    for i, nm in build.ff8_files(B):
        u, _, _ = txpack.unlzo(B.read(i)); keys = {f['key'] for f in fontpack.find_fonts(u)}
        if not keys & {BODY, BIG}: continue
        if BODY in keys: u = fontpack.add_glyphs(u, BODY, 512, 512, [(c, glyph(k, 7)) for c, k in BODY_G])
        if BIG in keys: u = fontpack.add_glyphs(u, BIG, 512, 512, [(c, glyph(k, 14)) for c, k in BIG_G])
        ch[i] = fontpack.lzo_pack(u); assert txpack.unlzo(ch[i])[0] == u
    return ch


def text_change(B):
    ch = {}; hit = 0
    for i, nm in txpack.files('fd2'):
        u, _, _ = txpack.unlzo(B.read(i)); gs = txpack.parse(u); mod = False
        for keys, tg, prs in gs:
            for t, pr in zip(tg, prs):
                if t is None: continue
                ss = txpack.strings(*pr); new = list(ss)
                for (k, j), b in TEXT.items():
                    if t[0] == k: new[j] = b; mod = True; hit += 1
                if new != ss:
                    pool = bytearray(); offs = []
                    for s in new: offs.append(len(pool)); pool += s + b'\0'
                    pr[0][:] = offs; pr[1] = bytes(pool)
        if mod: ch[i] = fontpack.lzo_pack(txpack.build(gs))
    print('글 바꾼 묶음', len(ch), '칸', hit)
    return ch


def preview():
    p = np.load(os.path.join(ROOT, 'work', 'font', 'body_orig.npy'))
    row = np.hstack([glyph(k, 7) for _, k in BODY_G] + [glyph(k, 14) * 7 // 14 for _, k in BIG_G])
    img = ((7 - row) * 36).astype(np.uint8)
    out = os.path.join(ROOT, 'work', 'font', 'kopoc_glyphs_x6.png')
    Image.fromarray(img).resize((img.shape[1] * 6, img.shape[0] * 6), Image.NEAREST).save(out); print(out)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1] == 'preview': preview()
    elif sys.argv[1] == 'build':
        B = bigfile.Big(); ch = fonts_change(B); print('글꼴 바꾼 묶음', len(ch))
        tc = text_change(B); assert not set(ch) & set(tc); ch.update(tc)
        out = build.build(ch); print(out, hashlib.md5(open(out, 'rb').read()).hexdigest())
