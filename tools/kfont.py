# -*- coding: utf-8 -*-
r"""한글 글꼴 장(12-20) — 한글 글자를 512×512 글꼴 텍스처 세 장의 빈자리에 깔고, 훅이 쓸 표(글자 → 장·UV)를 만든다
  장 = 게임이 늘 들고 있는 글꼴 세 개(전역 글꼴 번호 0 본문 · 2 작은 · 1 큰 메뉴)의 텍스처를 512×512 로 키운 것
  · 원래 글자는 왼쪽 위 그대로(UV 비율만) · 한글 칸 = 화면 방향 24줄(영어 본문 칸과 같음, 저장은 위아래 뒤집어)
  · 글자 크기는 글 객체가 정하고(0x16DBE8~) 칸 UV 가 그 네모에 늘어 붙음 → 칸 높이 24 를 모든 장에서 지킴
  python tools/kfont.py preview   → work/font/kpage_<n>.png (4배)"""
import os, sys, collections
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fontpack

TTF = 'C:/Windows/Fonts/NotoSansKR-VF.ttf'
WEIGHT = 500
CELL_H = 24                              # 영어(부호) 칸 높이
# 12-20 B안(하스피 «일단 b»): 한글 작게 — 칸 13줄(잉크 13, 위 여백 0) · 글자 네모 높이 = UV 높이×텍스처 높이(0x16F45C) 가정 시험
KCELL_H, TOP, INK_H = 16, 2, 12          # 잉크 2~14줄(12+넘침 1) · 칸 사이 빈 줄 3(15줄+다음 칸 0~1줄) — 12-20 실기: 빈 줄 2 로는 위 모서리 잡티
PW, PH = 512, 512                       # 12-20: 512×1024 는 VRAM 240 KB 늘어 다른 텍스처가 줄어듦(하스피 «폭탄») → 512×512 한 장
# (텍스처 팔레트 키, 전역 글꼴 번호, 원래 폭, 높이, 바탕 값)
PAGES = [(0xd9009ca9, 0, 256, 128, 7)]
# 12-20: 큰 메뉴 장(8f00659e)도 실기 깨짐(겹그림자·다른 글자) → 본문 장 하나로
TWO = {1}                                # 두 값으로 그릴 장(12-20 실기: 큰 메뉴 장 한글에 어두운 그림자·회색 «국 평 켁»)
# 12-20: 작은 글꼴(620022a7, 전역 2) 장은 실기에서 한글이 몇 줄 위로 밀리고 밑에 찌꺼기(평·컨·셋) → 뺌. 큰 메뉴 장은 시험 7 «표» 정상
PITCH = KCELL_H                          # 칸 세로 간격(위 3줄이 곧 앞 칸과의 틈)
PUNCT_X, PUNCT_Y = 256, 104              # 부호 칸 줄(24줄) = 영어 글자 오른쪽 위 구역 맨 아래


# 전역 규칙(부호 뒤 공백 삭제 + 가변폭 글꼴은 부호 오른쪽 여백을 넓힘 — 하스피 12-17·12-18, 12-20 «알려!방어막은» 갑갑):
# 본문 글꼴 , . ! ? : ; …(0x85) 칸을 장 맨 아래 줄에 «잉크 + 오른쪽 PAD» 로 새로 깔고 FONTDESC 를 그 칸으로
PAD_CODES = []                           # 12-20: 영어 부호 칸은 원래대로(한글 문장은 아래 KPUNCT 를 씀)
ELL = 0xB1
# 12-20 하스피 «원본 문장부호랑 어색» → 한글 문장 부호는 한글과 같은 글꼴·크기로 새로(빈 번호 0xB1~0xBC, 바이트 = 번호)
#   (글자, 번호, 뒤 여백 넓힘) — 뒤 공백을 지운 부호는 오른쪽 PPAD 만큼 더(전역 규칙)
KPUNCT = [('…', 0xB1, True), (',', 0xB2, True), ('.', 0xB3, True), ('!', 0xB4, True), ('?', 0xB5, True), (':', 0xB6, True), (';', 0xB7, True),
          ('(', 0xB8, False), (')', 0xB9, False), ('-', 0xBA, False), ('"', 0xBB, False), ("'", 0xBC, False)]
KPMAP = {c: n for c, n, _ in KPUNCT}
PPAD = 4
PAD = 5                                  # 띄어쓰기 칸 8 × 0.6
PAD_Y = None                             # 아래 _slots 끝 다음 줄(장 맨 아래)


def chars():
    cnt = collections.Counter()
    for l in list(open(os.path.join(ROOT, 'data', 'ko.tsv'), encoding='utf-8'))[1:]:
        p = l.rstrip('\n').split('\t')
        if len(p) > 2: cnt.update(c for c in p[2] if 0xAC00 <= ord(c) <= 0xD7A3 or 0x3131 <= ord(c) <= 0x318E)
    return [c for c, _ in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))]


_F = {}


def _font(size):
    if size not in _F:
        f = ImageFont.truetype(TTF, size)
        try: f.set_variation_by_axes([WEIGHT])
        except Exception: pass
        _F[size] = f
    return _F[size]


def cell_w(ss=4):
    f = _font(64 * ss); y0, y1 = f.getbbox('한')[1], f.getbbox('한')[3]
    f = _font(max(1, round(64 * ss * INK_H * ss / (y1 - y0))))
    bx0, _, bx1, _ = f.getbbox('한')
    return (bx1 - bx0) // ss + 2                  # 잉크 + 좌우 1px(칸 사이 빈 열 2 — 옆 칸 묻어남 방지)


def glyph(ch, bg, ss=4, two=False):
    """화면 방향 칸(24 × cell_w) 값 배열: 획 0 ~ 바탕 bg"""
    f = _font(64 * ss); y0, y1 = f.getbbox('한')[1], f.getbbox('한')[3]
    f = _font(max(1, round(64 * ss * INK_H * ss / (y1 - y0))))
    bx0, by0, bx1, by1 = f.getbbox('한'); w = cell_w(ss)
    cx0, _, cx1, _ = f.getbbox(ch)
    im = Image.new('L', (w * ss, KCELL_H * ss), 0)
    ImageDraw.Draw(im).text(((w * ss - (cx1 - cx0)) // 2 - cx0, TOP * ss - by0), ch, font=f, fill=255)
    a = np.asarray(im.resize((w, KCELL_H), Image.LANCZOS)).astype(float) / 255
    a = np.clip(a * 1.15, 0, 1)
    a[:2] = 0; a[-1] = 0; a[:, 0] = 0; a[:, -1] = 0                  # 칸 위 2줄·아래 1줄·좌우 1열은 비움(옆 칸 잉크 묻어남 방지)
    if two: return np.where(a >= 0.45, 0, bg).astype(np.uint8)       # 큰 메뉴 팔레트: 중간 값 = 어두운 테두리 → 획 0·바탕만(가장자리는 GS 쌍선형)
    return (bg - np.round(a * bg)).astype(np.uint8)


def punct_glyph(ch, bg, pad, ss=4):
    """부호: 한글과 같은 크기·기준으로 그려 잉크 열만 남기고 [왼 1][잉크][오른 1+pad]"""
    f = _font(64 * ss); y0, y1 = f.getbbox('한')[1], f.getbbox('한')[3]
    f = _font(max(1, round(64 * ss * INK_H * ss / (y1 - y0))))
    by0 = f.getbbox('한')[1]; W = 24
    im = Image.new('L', (W * ss, KCELL_H * ss), 0)
    ImageDraw.Draw(im).text((4 * ss, TOP * ss - by0), ch, font=f, fill=255)
    a = np.asarray(im.resize((W, KCELL_H), Image.LANCZOS)).astype(float) / 255
    a = np.clip(a * 1.15, 0, 1); a[:2] = 0; a[-1] = 0
    cols = np.where((a > 0.02).any(0))[0]; a = a[:, cols[0]:cols[-1] + 1]
    a = np.hstack([np.zeros((KCELL_H, 1)), a, np.zeros((KCELL_H, 1 + pad))])
    return (bg - np.round(a * bg)).astype(np.uint8)


def punct_cells():
    """[(글자, 번호, x, y, w)] — 부호 칸 줄(PUNCT_X, PUNCT_Y) 안"""
    out = []; x = PUNCT_X; y = PUNCT_Y + 2
    for ch, code, wide in KPUNCT:
        w = punct_glyph(ch, 7, PPAD if wide else 0).shape[1]; out.append((ch, code, x, y, w)); x += w
    assert x <= PUNCT_X + 120, x
    return out


def _slots(ow, oh, w):
    """한 장의 빈 칸 자리(저장 좌표 x, y) — 영어 글자 오른쪽(부호 칸 줄 피함), 그 아래 전체"""
    out = []; y = 0
    while y + KCELL_H <= oh:
        x = ow
        if y + KCELL_H > PUNCT_Y: x = PUNCT_X + 120
        while x + w <= PW: out.append((x, y)); x += w
        y += PITCH
    y = oh
    while y + KCELL_H <= PH:
        x = 0
        while x + w <= PW: out.append((x, y)); x += w
        y += PITCH
    return out


def layout(cs=None):
    """[(글자, 장 번호, x, y, w, h)] — 자주 쓰는 글자부터 본문 장"""
    cs = chars() if cs is None else cs; w = cell_w(); out = []; it = iter(cs)
    for pi, (key, gi, ow, oh, bg) in enumerate(PAGES):
        for x, y in _slots(ow, oh, w):
            c = next(it, None)
            if c is None: return out
            out.append((c, pi, x, y, w, KCELL_H))
    assert next(it, None) is None, '한글 장 모자람'
    return out


def page_layers(lay):
    """장마다 512×512 덮어쓸 값(−1 = 원래 그대로)"""
    L = [np.full((PH, PW), -1, np.int16) for _ in PAGES]
    for c, pi, x, y, w, h in lay:
        g = glyph(c, PAGES[pi][4], two=pi in TWO)[::-1]; bg = PAGES[pi][4]
        sub = L[pi][y:y + h, x:x + w]; m = g != bg
        assert not ((sub >= 0) & (sub != bg) & m).any(), ('칸 겹침 충돌', c)
        sub[sub < 0] = g[sub < 0]; sub[m] = g[m]
    return L


def apply(u, layers):
    """풀린 ff8 흐름에서 세 장을 512×512 로 키우고 한글 덮기(FONTDESC 는 원래 글자만, UV 비율)"""
    for f in sorted(fontpack.find_fonts(u), key=lambda x: -x['tex']):
        pis = [i for i, p in enumerate(PAGES) if p[0] == f['key']]
        if not pis or f['fmt'] != 0x50: continue
        pi = pis[0]; key, gi, ow, oh, bg = PAGES[pi]
        if not (layers[pi] >= 0).any(): continue          # 한글 없는 장은 원래 크기 그대로(12-20 큰 메뉴 글꼴 키우면 언어 선택 화면 글자 밑 찌꺼기·Ñ 빠짐)
        assert (f['w'], f['h']) == (ow, oh), ('원래 크기 다름', hex(key), f['w'], f['h'])
        pix = fontpack.pixels(u, f)
        new = np.full((PH, PW), bg, np.uint8); new[:oh, :ow] = pix
        m = layers[pi] >= 0; new[m] = layers[pi][m]
        sx, sy = ow / PW, oh / PH
        ents = [(c, u0 * sx, v0 * sy, u1 * sx, v1 * sy) for c, u0, v0, u1, v1 in f['ents']]
        if pi == 0:                                   # 한글 문장 부호 칸(KPUNCT)
            for ch, code, x, y, w in punct_cells():
                g = punct_glyph(ch, bg, PPAD if dict((c, wd) for c, _, wd in KPUNCT)[ch] else 0)[::-1]
                new[y:y + KCELL_H, x:x + w] = g
                ents = [e for e in ents if e[0] != code] + [(code, x / PW, y / PH, (x + w) / PW, (y + KCELL_H) / PH)]
        u = fontpack.rebuild(u, f, new, ents)
    return u


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    lay = layout(); n = collections.Counter(p for _, p, *_ in lay)
    print('한글', len(lay), '장별', dict(n), '칸 폭', cell_w())
    if sys.argv[1:] == ['preview']:
        for pi, Lr in enumerate(page_layers(lay)):
            bg = PAGES[pi][4]; img = np.where(Lr >= 0, Lr, bg)[::-1]
            img = ((bg - img) * 255 // bg).astype(np.uint8)
            out = os.path.join(ROOT, 'work', 'font', 'kpage_%d.png' % pi)
            Image.fromarray(img).resize((PW * 2, PH * 2), Image.NEAREST).save(out); print(out)
