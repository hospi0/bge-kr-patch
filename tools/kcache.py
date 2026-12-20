# -*- coding: utf-8 -*-
r"""한글 글자 캐시(12-20 하스피 «1» — 512×512 글꼴 장이 VRAM 예산을 넘겨 아이콘이 반 해상도로 줄던 것 고침)
  · 본문 글꼴 장(d9009ca9) = 256×256(원래 256×128, +16 KB): 저장 0~127줄 영어 원본 · 128~143줄 한글 부호 줄 + 표식 · 144~255줄 캐시 칸
  · 한글 941자 그림(저장 방향, 4비트, 왼쪽 화소 = 위 니블)은 훅 덩어리(GLY) 안 → 화면에 찍을 때 빈/가장 오래된 칸에 복사(훅 hook.py CG)
  · 엔진은 매 프레임 램 화소(텍스처 칸 +0x30)를 DMA REF 로 GS 에 올림(12-20 k4 스테이트 0x9742b4·0xa162b4) → 램만 고치면 다음 프레임 반영
  · 램 화소 위치 = 표식 두 줄로 찾음(LZO 압축 사본은 두 표식 간격이 안 맞아 걸러짐) · 세대 값 칸(STAMP)이 0 이면 다시 읽힌 장 → 캐시 비움"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import kfont, fontpack

PW, PH = 256, 256
OW, OH = 256, 128                     # 원래 영어 장
BG = 7
CW, CH = kfont.cell_w(), kfont.KCELL_H          # 14 × 16
ROWB = PW // 2                                   # 한 줄 바이트 128
PUNCT_Y = 128                                    # 부호 칸 줄(저장 좌표)
MARK = bytes([0x11, 0x99, 0x33, 0xEE, 0x55, 0x22, 0x77, 0xBB, 0x44, 0xCC, 0x88, 0x66, 0xDD, 0x11, 0xAA, 0x33])
MARK2 = bytes([0x66, 0xDD, 0x22, 0xAA, 0x99, 0x44, 0xEE, 0x11, 0xBB, 0x33, 0x77, 0xCC, 0x55, 0x88, 0x22, 0xFF])
MX = 224                                         # 표식 열(화소) — 부호 칸(x<130)·빈 칸(BLANK) 과 떨어짐
MROW1, MROW2, SROW = 130, 138, 134               # 표식1·표식2·세대 값 줄
MOFF1, MOFF2, SOFF = MROW1 * ROWB + MX // 2, MROW2 * ROWB + MX // 2, SROW * ROWB + MX // 2
BLANK = (208, PUNCT_Y)                           # 캐시를 못 쓸 때 돌려줄 빈 칸(12-20 고정 칸 때문에 150→208)
# 12-20 고정 칸: 로딩 중엔 글꼴 장을 GS 에 다시 안 올림(VRAM 에 남은 장으로 그림) → 로딩 화면 글자는 캐시가 아니라 장 파일에 박음
PIN = '불러오는중'
PIN_X = [110 + CW * i for i in range(7)]          # 부호 줄 x 110~207 (7칸, 5칸 사용)
SLOTS = [(x, y) for y in range(144, PH - CH + 1, CH) for x in range(0, PW - CW + 1, CW)]
NS = len(SLOTS)
GB = CH * (CW // 2)                              # 글자 하나 바이트 112
assert CW % 2 == 0 and MOFF1 % 16 == 0 and MOFF2 % 16 == 0 and SOFF % 16 == 0


def slot_off(s): x, y = SLOTS[s]; return y * ROWB + x // 2


def uv_table():
    """칸별 UV(u0 u1 v0 v1) — NS 칸 + 마지막 1 = 빈 칸"""
    out = [(x / PW, (x + CW) / PW, y / PH, (y + CH) / PH) for x, y in SLOTS]
    x, y = BLANK; out.append((x / PW, (x + CW) / PW, y / PH, (y + CH) / PH))
    for ch, code, x, w in punct_cells(): out.append((x / PW, (x + w) / PW, PUNCT_Y / PH, (PUNCT_Y + CH) / PH))   # 한글 부호 12칸(0xB1~ 순서)
    return out


def pin_uv_table():
    """고정 칸 UV(PIN 순서) — hook 이 KT 맨 끝에 붙임"""
    return [(x / PW, (x + CW) / PW, PUNCT_Y / PH, (PUNCT_Y + CH) / PH) for x in PIN_X[:len(PIN)]]


def punct_cells():
    """[(글자, 번호, x, 폭)] — 부호 줄(PUNCT_Y) 안, page() 와 같은 배치"""
    out = []; x = 0
    for ch, code, wide in kfont.KPUNCT:
        w = kfont.punct_glyph(ch, BG, kfont.PPAD if wide else 0).shape[1]; out.append((ch, code, x, w)); x += w
    assert [c for _, c, _, _ in out] == list(range(0xB1, 0xB1 + 12))
    return out


def glyph_blob(lay):
    """kfont.layout 순서(j) 글자 그림 — j×GB · ★램 순서(왼쪽 화소 = 아래 니블): 엔진이 읽을 때 파일 니블을 뒤집어 둠
       (12-20 c1 스테이트: 램 장 영어 구역 = 파일 니블 뒤집은 것 100% · 파일 순서로 써서 언어 선택 한글이 가로로 겹쳐 깨짐)"""
    out = bytearray()
    for c, *_ in lay:
        g = kfont.glyph(c, BG)[::-1]
        assert g.shape == (CH, CW), g.shape
        b = np.frombuffer(fontpack.pack_pixels(g), np.uint8)
        out += (((b & 15) << 4) | (b >> 4)).astype(np.uint8).tobytes()
    return bytes(out)


def page(u, f):
    """새 장 화소·FONTDESC 글자 목록"""
    assert (f['w'], f['h']) == (OW, OH), (f['w'], f['h'])
    new = np.full((PH, PW), BG, np.uint8); new[:OH, :OW] = fontpack.pixels(u, f)
    sy = OH / PH
    ents = [(c, u0, v0 * sy, u1, v1 * sy) for c, u0, v0, u1, v1 in f['ents']]
    x = 0; y = PUNCT_Y
    for ch, code, wide in kfont.KPUNCT:
        g = kfont.punct_glyph(ch, BG, kfont.PPAD if wide else 0)[::-1]; w = g.shape[1]
        new[y:y + CH, x:x + w] = g
        ents = [e for e in ents if e[0] != code] + [(code, x / PW, y / PH, (x + w) / PW, (y + CH) / PH)]
        x += w
    assert x <= PIN_X[0] and PIN_X[len(PIN) - 1] + CW <= BLANK[0] and BLANK[0] + CW <= MX, x
    for c, px in zip(PIN, PIN_X): new[y:y + CH, px:px + CW] = kfont.glyph(c, BG)[::-1]
    def put(off, b):
        r, c2 = divmod(off, ROWB); row = np.frombuffer(b, np.uint8)
        new[r, c2 * 2:c2 * 2 + 2 * len(b)] = np.stack([row >> 4, row & 15], 1).reshape(-1)
    put(MOFF1, MARK); put(MOFF2, MARK2); put(SOFF, b'\0' * 16)
    pk = fontpack.pack_pixels(new)
    assert pk[MOFF1:MOFF1 + 16] == MARK and pk[MOFF2:MOFF2 + 16] == MARK2
    return new, ents


def apply(u):
    for f in sorted(fontpack.find_fonts(u), key=lambda x: -x['tex']):
        if f['key'] != 0xd9009ca9 or f['fmt'] != 0x50: continue
        new, ents = page(u, f)
        u = fontpack.rebuild(u, f, new, ents)
    return u


# ── 큰 글꼴 캐시(12-20 로딩 화면 장소 이름 조각) ─────────────────────────────
# 로딩 제목은 글 객체 하나를 큰 글꼴(8f00659e) 텍스처로 통째로 그림 → 한글 칸도 큰 글꼴 장 안에 있어야 함
# 큰 글꼴 장(256×256 4비트, 바탕 14, AA 15단계)의 빈 줄 0~32(저장 좌표) = 32×32 칸 8개 · 표식은 x 0~31 줄 36·44(세대 값 40) · VRAM 증가 없음
# 장소 이름 한 줄에 서로 다른 한글 최대 8자(T2600063E 74줄)
BKEY, BKEY_RAM = 0x8f00659e, 0x8f00659c          # 램 글꼴 객체 +0 = 텍스처 키(파일 키 −2, 12-20 c1·c5 확인)
BBG = 14
BCW = BCH = 32
BSLOTS = [(BCW * i, 0) for i in range(8)]
NS2 = len(BSLOTS)
BMOFF1, BMOFF2, BSOFF = 36 * ROWB, 44 * ROWB, 40 * ROWB
MARKB = bytes([0x22, 0xEE, 0x44, 0x99, 0x11, 0xCC, 0x33, 0x88, 0x55, 0xAA, 0x66, 0xFF, 0x77, 0x00, 0xBB, 0xDD])
MARKB2 = bytes([0xDD, 0x33, 0xBB, 0x66, 0x00, 0x99, 0xCC, 0x22, 0xFF, 0x44, 0x88, 0x11, 0xEE, 0x55, 0xAA, 0x77])
BGB = BCH * (BCW // 2)                           # 큰 글자 하나 512 B
BINK = 26


def bslot_off(s): x, y = BSLOTS[s]; return y * ROWB + x // 2


_BF = {}


def _bfont(size):
    """큰 글꼴 한글 = 굵게(700) — 영어 큰 글꼴 획 굵기에 맞춤"""
    from PIL import ImageFont
    if size not in _BF:
        f = ImageFont.truetype(kfont.TTF, size)
        try: f.set_variation_by_axes([700])
        except Exception: pass
        _BF[size] = f
    return _BF[size]


def big_glyph(ch, ss=4):
    """32×32 저장 방향 값(획 0 ~ 바탕 14)"""
    from PIL import Image, ImageDraw
    f = _bfont(64 * ss); y0, y1 = f.getbbox('한')[1], f.getbbox('한')[3]
    f = _bfont(max(1, round(64 * ss * BINK * ss / (y1 - y0))))
    by0 = f.getbbox('한')[1]; cx0, _, cx1, _ = f.getbbox(ch)
    im = Image.new('L', (BCW * ss, BCH * ss), 0)
    ImageDraw.Draw(im).text(((BCW * ss - (cx1 - cx0)) // 2 - cx0, 3 * ss - by0), ch, font=f, fill=255)
    a = np.asarray(im.resize((BCW, BCH), Image.LANCZOS)).astype(float) / 255
    a = np.clip(a * 1.15, 0, 1); a[:1] = 0; a[-1:] = 0; a[:, :1] = 0; a[:, -1:] = 0
    return (BBG - np.round(a * BBG)).astype(np.uint8)[::-1]


BQ = [0, 5, 9, 14]                                # 큰 한글 4단계 값(2비트) — 16단계와 눈으로 구별 안 됨(12-20 work/font/big_2bit_compare_x4.png)
BGB2 = BCH * BCW // 4                            # 큰 글자 하나 256 B


def big_blob(lay):
    """(풀기 표 256×u16: 2비트 4화소 → 램 순서 4비트 2바이트, 큰 그림 941자 j×256 B)
       12-20 하스피 «름 하나만 이상» — 장소 이름 131자만 그려 두고 나머지를 본문 2배로 늘린 것 → 전부 미리 그림"""
    import struct
    lut = b''.join(struct.pack('<BB', BQ[i & 3] | BQ[(i >> 2) & 3] << 4, BQ[(i >> 4) & 3] | BQ[i >> 6] << 4) for i in range(256))
    T = np.array(BQ); out = bytearray()
    for c, *_ in lay:
        q = np.abs(big_glyph(c)[..., None].astype(int) - T).argmin(-1).astype(np.uint8)   # 32×32 값 0~3
        q4 = q.reshape(BCH, BCW // 4, 4)
        out += (q4[..., 0] | q4[..., 1] << 2 | q4[..., 2] << 4 | q4[..., 3] << 6).astype(np.uint8).tobytes()
    return lut, bytes(out)


def big_uv_table():
    """큰 글꼴 쪽 KT: 칸 8 + 빈 칸 1 + 부호 12(큰 글꼴에 있는 부호는 그 칸, 없으면 빈 칸)"""
    W = H = 256
    out = [(x / W, (x + BCW) / W, y / H, (y + BCH) / H) for x, y in BSLOTS]
    blank = (0, 2 / W, 50 / H, 52 / H)                            # x 0~1·줄 50~52 = 바탕만(빈 구역)
    out.append(blank)
    return out


def big_page(u, f):
    assert (f['w'], f['h']) == (256, 256)
    pix = fontpack.pixels(u, f).copy()
    assert (pix[0:33] == BBG).all() and (pix[33:71, 0:32] == BBG).all(), '큰 글꼴 빈 구역 아님'
    def put(off, b):
        r, c2 = divmod(off, ROWB); row = np.frombuffer(b, np.uint8)
        pix[r, c2 * 2:c2 * 2 + 2 * len(b)] = np.stack([row >> 4, row & 15], 1).reshape(-1)
    put(BMOFF1, MARKB); put(BMOFF2, MARKB2); put(BSOFF, bytes([BBG * 17]) * 16)
    return pix


def apply_big(u):
    for f in sorted(fontpack.find_fonts(u), key=lambda x: -x['tex']):
        if f['key'] != BKEY or f['fmt'] != 0x50: continue
        u = fontpack.rebuild(u, f, big_page(u, f), f['ents'])
    return u
