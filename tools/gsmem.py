# -*- coding: utf-8 -*-
r"""PCSX2 GS.bin(VRAM 4 MB) 읽기 — PSMT4/PSMT8/PSMCT32 스위즐 풀기 (2026-10-19)
  python tools/gsmem.py <work/mem/이름> → <이름>/vram4.png (PSMT4, dbw 16 = 1024 폭 통째)"""
import os, sys
import numpy as np
from PIL import Image

B4 = [0, 2, 8, 10, 1, 3, 9, 11, 4, 6, 12, 14, 5, 7, 13, 15, 16, 18, 24, 26, 17, 19, 25, 27, 20, 22, 28, 30, 21, 23, 29, 31]
_r0 = [0, 1, 4, 5, 8, 9, 12, 13] * 4; _r1 = [2, 3, 6, 7, 10, 11, 14, 15] * 4
_s0 = [8, 9, 12, 13, 0, 1, 4, 5] * 4; _s1 = [10, 11, 14, 15, 2, 3, 6, 7] * 4
CW4 = [_r0 + _r1 + _s0 + _s1, _s0 + _s1 + _r0 + _r1]          # 짝 열: 위 두 줄 r·아래 두 줄 s(홀 니블), 홀 열은 반대
_b = [0] * 8 + [2] * 8 + [4] * 8 + [6] * 8; _c = [1] * 8 + [3] * 8 + [5] * 8 + [7] * 8
CB4 = _b + _b + _c + _c


def mem(path):
    d = open(os.path.join(path, 'GS.bin'), 'rb').read()
    h = len(d) - (4 << 20); return d[h:h + (4 << 20)]                # 머리 = 나머지(발더스 425 B, 비욘드 509 B — 크기로 판정)


def psmt4(m, dbp, dbw, w, h):
    """dbp(블록 단위 256 B) · dbw(64 px 단위) → 색인 배열"""
    m = np.frombuffer(m, np.uint8); out = np.zeros((h, w), np.uint8); dbw2 = max(1, dbw >> 1)
    ys, xs = np.mgrid[0:h, 0:w]
    page = (xs // 128) + (ys // 128) * dbw2
    px, py = xs % 128, ys % 128
    block = np.array(B4)[(px // 32) + (py // 16) * 4]
    bx, by = px % 32, py % 16
    col = by // 4; cy = by % 4; idx = bx + cy * 32
    cw = np.where(col & 1, np.array(CW4[1])[idx], np.array(CW4[0])[idx])
    cb = np.array(CB4)[idx]
    word = dbp * 64 + page * 2048 + block * 64 + col * 16 + cw
    addr = (word * 4 + (cb >> 1)) % len(m)
    v = m[addr]
    return np.where(cb & 1, v >> 4, v & 15).astype(np.uint8)


B8 = [0, 1, 4, 5, 16, 17, 20, 21, 2, 3, 6, 7, 18, 19, 22, 23, 8, 9, 12, 13, 24, 25, 28, 29, 10, 11, 14, 15, 26, 27, 30, 31]
_e0 = [0, 1, 4, 5, 8, 9, 12, 13] * 2; _e1 = [2, 3, 6, 7, 10, 11, 14, 15] * 2
_f0 = [8, 9, 12, 13, 0, 1, 4, 5] * 2; _f1 = [10, 11, 14, 15, 2, 3, 6, 7] * 2
CW8 = [_e0 + _e1 + _f0 + _f1, _f0 + _f1 + _e0 + _e1]
CB8 = [0] * 8 + [2] * 8 + [0] * 8 + [2] * 8 + [1] * 8 + [3] * 8 + [1] * 8 + [3] * 8


def psmt8(m, dbp, dbw, w, h):
    m = np.frombuffer(m, np.uint8); dbw2 = max(1, dbw >> 1)
    ys, xs = np.mgrid[0:h, 0:w]
    page = (xs // 128) + (ys // 64) * dbw2
    px, py = xs % 128, ys % 64
    block = np.array(B8)[(px // 16) + (py // 16) * 8]
    bx, by = px % 16, py % 16
    col = by // 4; cy = by % 4; idx = bx + cy * 16
    cw = np.where(col & 1, np.array(CW8[1])[idx], np.array(CW8[0])[idx])
    cb = np.array(CB8)[idx]
    word = dbp * 64 + page * 2048 + block * 64 + col * 16 + cw
    return m[(word * 4 + cb) % len(m)]


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[2] == '8':
        Image.fromarray(psmt8(mem(sys.argv[1]), 0, 16, 1024, 4096)).save(os.path.join(sys.argv[1], 'vram8.png')); sys.exit()
    p = sys.argv[1]; m = mem(p)
    a = psmt4(m, 0, 16, 1024, 8192)
    Image.fromarray(a * 17).save(os.path.join(p, 'vram4.png'))


# ---- 소울 리버 2 (2026-12-13): 파일의 선형 자료를 PSMCT32 로 GS 메모리에 쓴 뒤 다른 형식으로 읽기
BT32 = [[0, 1, 4, 5, 16, 17, 20, 21], [2, 3, 6, 7, 18, 19, 22, 23], [8, 9, 12, 13, 24, 25, 28, 29], [10, 11, 14, 15, 26, 27, 30, 31]]
CT32 = [[0, 1, 4, 5, 8, 9, 12, 13], [2, 3, 6, 7, 10, 11, 14, 15], [16, 17, 20, 21, 24, 25, 28, 29], [18, 19, 22, 23, 26, 27, 30, 31],
        [32, 33, 36, 37, 40, 41, 44, 45], [34, 35, 38, 39, 42, 43, 46, 47], [48, 49, 52, 53, 56, 57, 60, 61], [50, 51, 54, 55, 58, 59, 62, 63]]


def ct32_write(data, dbp, dbw, w, h, size=4 << 20):
    """선형 32비트 화소(w×h) → GS 메모리 바이트열"""
    m = np.zeros(size, np.uint8); src = np.frombuffer(data[:w * h * 4], np.uint32).reshape(h, w)
    ys, xs = np.mgrid[0:h, 0:w]
    page = (xs // 64) + (ys // 32) * dbw
    blk = np.array(BT32)[(ys % 32) // 8, (xs % 64) // 8]
    col = np.array(CT32)[ys % 8, xs % 8]
    word = dbp * 64 + page * 2048 + blk * 64 + col
    m.view(np.uint32)[word] = src
    return m.tobytes()


# ---- 발더스 게이트 DA (2026-12-18): 역방향 — PSMT4 색인 → GS 메모리 → 선형 CT32 (글꼴 장 다시 쓰기)
def _psmt4_addr(dbp, dbw, w, h):
    dbw2 = max(1, dbw >> 1); ys, xs = np.mgrid[0:h, 0:w]
    page = (xs // 128) + (ys // 128) * dbw2; px, py = xs % 128, ys % 128
    block = np.array(B4)[(px // 32) + (py // 16) * 4]; bx, by = px % 32, py % 16
    col = by // 4; cy = by % 4; idx = bx + cy * 32
    cw = np.where(col & 1, np.array(CW4[1])[idx], np.array(CW4[0])[idx]); cb = np.array(CB4)[idx]
    word = dbp * 64 + page * 2048 + block * 64 + col * 16 + cw
    return word * 4 + (cb >> 1), cb & 1


def psmt4_write(mem, img, dbp, dbw):
    """mem(bytearray/np.uint8) 에 4비트 색인 그림을 씀"""
    m = np.frombuffer(mem, np.uint8).copy() if not isinstance(mem, np.ndarray) else mem
    h, w = img.shape; addr, hi = _psmt4_addr(dbp, dbw, w, h); v = img.astype(np.uint8) & 15
    lo_mask = hi == 0
    m[addr[lo_mask]] = (m[addr[lo_mask]] & 0xF0) | v[lo_mask]
    m[addr[~lo_mask]] = (m[addr[~lo_mask]] & 0x0F) | (v[~lo_mask] << 4)
    return m


def ct32_read(mem, dbp, dbw, w, h):
    """GS 메모리 → 선형 32비트 화소 바이트열(ct32_write 의 역)"""
    m = np.frombuffer(mem, np.uint32) if not isinstance(mem, np.ndarray) else mem.view(np.uint32)
    ys, xs = np.mgrid[0:h, 0:w]
    page = (xs // 64) + (ys // 32) * dbw
    blk = np.array(BT32)[(ys % 32) // 8, (xs % 64) // 8]; col = np.array(CT32)[ys % 8, xs % 8]
    return m[dbp * 64 + page * 2048 + blk * 64 + col].astype(np.uint32).tobytes()


# ── PSMCT16 / PSMCT16S 읽기(12-18 발더스: 프레임 버퍼 원래 해상도 확인용) ──
BT16 = [[0, 2, 8, 10], [1, 3, 9, 11], [4, 6, 12, 14], [5, 7, 13, 15], [16, 18, 24, 26], [17, 19, 25, 27], [20, 22, 28, 30], [21, 23, 29, 31]]
BT16S = [[0, 2, 16, 18], [1, 3, 17, 19], [8, 10, 24, 26], [9, 11, 25, 27], [4, 6, 20, 22], [5, 7, 21, 23], [12, 14, 28, 30], [13, 15, 29, 31]]
_C16 = [[0, 2, 8, 10, 16, 18, 24, 26, 1, 3, 9, 11, 17, 19, 25, 27], [4, 6, 12, 14, 20, 22, 28, 30, 5, 7, 13, 15, 21, 23, 29, 31],
        [32, 34, 40, 42, 48, 50, 56, 58, 33, 35, 41, 43, 49, 51, 57, 59], [36, 38, 44, 46, 52, 54, 60, 62, 37, 39, 45, 47, 53, 55, 61, 63]]
CT16 = _C16 + [[v + 64 for v in r] for r in _C16]


def ct16_read(mem, fbp_blocks, fbw, w, h, s=False):
    """16비트 화면 → (h, w, 3) RGB(5비트를 8비트로). fbp_blocks = 블록 단위(페이지×32), fbw = 64화소 단위 폭"""
    m = np.frombuffer(mem, np.uint8) if not isinstance(mem, np.ndarray) else mem
    ys, xs = np.mgrid[0:h, 0:w]
    page = (xs // 64) + (ys // 64) * fbw; bt = np.array(BT16S if s else BT16)
    blk = bt[(ys % 64) // 8, (xs % 64) // 16]; col = np.array(CT16)[ys % 8, xs % 16]
    addr = fbp_blocks * 256 + page * 8192 + blk * 256 + col * 2
    v = m[addr].astype(np.uint16) | (m[addr + 1].astype(np.uint16) << 8)
    return np.stack([(v & 31) << 3, ((v >> 5) & 31) << 3, ((v >> 10) & 31) << 3], -1).astype(np.uint8)
