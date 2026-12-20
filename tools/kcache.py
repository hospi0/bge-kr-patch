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
BLANK = (150, PUNCT_Y)                           # 캐시를 못 쓸 때 돌려줄 빈 칸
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
    assert x < BLANK[0] and BLANK[0] + CW < MX, x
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
