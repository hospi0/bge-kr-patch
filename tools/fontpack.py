# -*- coding: utf-8 -*-
r"""글꼴(ff8XXXXX.bin 텍스처 묶음 안 텍스처 + FONTDESC) 찾기·키우기 (12-20)
  묶음 = LZO1X 덩어리(풀린 512,000 B 단위, txpack.unlzo) → 풀린 흐름에 [크기][자료] 자원이 이어짐
  텍스처 자원 = [크기 = 32 + w·h/2][머리 32 B: ffffffff · ? · 형식(+7: 0x50 = 4비트) · 폭 u16(+8) · 높이 u16(+10) · ? · 팔레트 키(+16) · 3412d0ca ff00ff00 dec0dec0][화소]
  바로 뒤 FONTDESC = [크기][«FONTDESC»][판 1][(글자 번호 u32, u0, v0, u1, v1 f32) × n]
  ★v 는 저장된 화소 줄 순서 그대로(글자 그림은 위아래 뒤집혀 저장) · 팔레트 반대(바탕 = 높은 값, 획 = 낮은 값)
  글꼴(팔레트 키 기준): d9009ca9 본문 256×128 · 8f00659e 큰 메뉴 256×256 · 620022a7 작은 128×128 · 8f004b7e 작은 128×128"""
import struct
import numpy as np
import lzokay

TEXT_FONTS = {0xd9009ca9: '본문', 0x8f00659e: '큰메뉴', 0x620022a7: '작은1', 0x8f004b7e: '작은2'}


def find_fonts(u):
    """[{tex: 텍스처 블록 위치(크기 칸), fd: FONTDESC 블록 위치, w, h, fmt, key, ents[(c,u0,v0,u1,v1)]}]"""
    out = []; i = 0
    while True:
        i = u.find(b'FONTDESC', i)
        if i < 0: break
        fd = i - 4; n = struct.unpack_from('<I', u, fd)[0]
        t = None
        for back in range(0x40, 0x400000):
            tt = fd - back
            if tt < 0: break
            if struct.unpack_from('<I', u, tt)[0] == back - 4 and u[tt + 4:tt + 8] == b'\xff\xff\xff\xff': t = tt; break
        assert t is not None, ('텍스처 못 찾음', hex(fd))
        hdr = u[t + 4:t + 36]; w, h = struct.unpack_from('<HH', hdr, 8)
        bpp = {0x50: 4, 0x40: 8}.get(hdr[7])
        assert bpp and struct.unpack_from('<I', u, t)[0] == 32 + w * h * bpp // 8, ('텍스처 크기 안 맞음', hex(t), hex(hdr[7]))
        ents = [struct.unpack_from('<I4f', u, fd + 16 + 20 * k) for k in range((n - 12) // 20)]
        out.append(dict(tex=t, fd=fd, fdn=n, w=w, h=h, fmt=hdr[7], key=struct.unpack_from('<I', hdr, 16)[0], ents=ents))
        i += 8
    return out


def pixels(u, f):
    raw = np.frombuffer(u[f['tex'] + 36:f['tex'] + 36 + f['w'] * f['h'] // 2], np.uint8)
    return np.stack([raw >> 4, raw & 15], 1).reshape(f['h'], f['w'])      # ★한 바이트 = 왼쪽 화소가 위 니블(12-20 확인: 반대로 읽으면 세로 줄무늬)


def pack_pixels(pix):
    p = pix.reshape(-1, 2).astype(np.uint8)
    return ((p[:, 0] << 4) | p[:, 1]).tobytes()


def rebuild(u, f, pix, ents):
    """f 의 텍스처·FONTDESC 를 새 화소(h×w 4비트 값)·글자 목록으로 바꾼 흐름 — 텍스처와 FONTDESC 사이 바이트는 그대로"""
    h, w = pix.shape
    hdr = bytearray(u[f['tex'] + 4:f['tex'] + 36]); struct.pack_into('<HH', hdr, 8, w, h)
    tex = struct.pack('<I', 32 + w * h // 2) + bytes(hdr) + pack_pixels(pix)
    mid = u[f['tex'] + 36 + f['w'] * f['h'] // 2:f['fd']]
    body = b'FONTDESC' + struct.pack('<I', 1) + b''.join(struct.pack('<I4f', *e) for e in ents) + b'\xff\xff\xff\xff'   # 끝 표시(엔진 0x16D450 검사 — 12-20 시험 2 빠뜨려 글꼴 안 읽힘)
    fdb = struct.pack('<I', len(body)) + body
    end = f['fd'] + 4 + f['fdn']
    old_hdr = u[f['tex'] + 4:f['tex'] + 36]
    out = u[:f['tex']] + tex + mid + fdb + u[end:]
    # 12-20 시험 1 실패 원인: 흐름 앞쪽에 «머리만 있는 블록»([크기 0x20][같은 머리 32 B])이 따로 있어 폭·높이를 거기서 읽음 → 같이 고침
    i = 0; n = 0
    while True:
        i = out.find(struct.pack('<I', 0x20) + old_hdr, i)
        if i < 0 or i >= f['tex']: break
        out = out[:i + 4] + bytes(hdr) + out[i + 36:]; i += 36; n += 1
    assert n >= 1, ('머리만 있는 블록 못 찾음', hex(f['tex']))
    return out


def enlarge(u, key, W, H):
    """시험(12-20): 글꼴 텍스처를 W×H 로 키움 — 원래 화소는 왼쪽 위(저장 순서 기준) 그대로, UV 만 비율로"""
    for f in sorted(find_fonts(u), key=lambda x: -x['tex']):          # 뒤부터 바꿔야 앞 위치가 안 밀림
        if f['key'] != key or f['fmt'] != 0x50: continue
        pix = pixels(u, f); bg = np.bincount(pix.ravel(), minlength=16).argmax()
        new = np.full((H, W), bg, np.uint8); new[:f['h'], :f['w']] = pix
        sx, sy = f['w'] / W, f['h'] / H
        ents = [(c, u0 * sx, v0 * sy, u1 * sx, v1 * sy) for c, u0, v0, u1, v1 in f['ents']]
        u = rebuild(u, f, new, ents)
    return u


def add_glyphs(u, key, W, H, glyphs, y_start=None):
    """글꼴(key, 4비트)을 W×H 로 키우고 새 글자 붙임. glyphs = [(글자 번호, 화면 방향 칸 그림 h×w 값)] — 저장은 위아래 뒤집어
       원래 화소는 왼쪽 위 그대로·원래 UV 는 비율 · 새 칸은 원래 높이 아래부터 줄 채움(칸 사이 1px)"""
    for f in sorted(find_fonts(u), key=lambda x: -x['tex']):
        if f['key'] != key or f['fmt'] != 0x50: continue
        pix = pixels(u, f); bg = np.bincount(pix.ravel(), minlength=16).argmax()
        new = np.full((H, W), bg, np.uint8); new[:f['h'], :f['w']] = pix
        sx, sy = f['w'] / W, f['h'] / H
        ents = [(c, u0 * sx, v0 * sy, u1 * sx, v1 * sy) for c, u0, v0, u1, v1 in f['ents']]
        x = 0; y = f['h'] + 2 if y_start is None else y_start; rowh = 0
        for code, img in glyphs:
            gh, gw = img.shape
            if x + gw > W: x = 0; y += rowh + 1; rowh = 0
            assert y + gh <= H, '글꼴 장 넘침'
            new[y:y + gh, x:x + gw] = img[::-1]
            ents.append((code, x / W, y / H, (x + gw) / W, (y + gh) / H))
            x += gw + 1; rowh = max(rowh, gh)
        u = rebuild(u, f, new, ents)
    return u


def lzo_pack(u, chunk=512000):
    out = bytearray()
    for p in range(0, len(u), chunk):
        part = u[p:p + chunk]; c = lzokay.compress(part)
        out += struct.pack('<II', len(part), len(c)) + c
    out += struct.pack('<II', 0, 0)
    return bytes(out)
