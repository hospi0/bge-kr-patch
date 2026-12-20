# -*- coding: utf-8 -*-
r"""글자 캐시 훅(CG) 흉내 검산(12-20) — 빌드 ELF 의 덩어리 바이트 그대로 unicorn MIPS64 로 실행
  · 램 0~32MB(캐시 주소)와 0x20000000~(비캐시 거울)을 따로 잡고, 새 글꼴 장(kcache.page)을 두 곳 같은 자리에 둠
  · 확인: 칸 배정·그림 복사(비캐시 쪽)·같은 글자 다시 부르면 같은 칸·NS 넘게 부르면 가장 오래된 칸 쫓아냄·v1 말고 레지스터 보존·장 다시 읽힘(세대 값 0) → 비우고 다시 찾음
  python tools/cachesim.py"""
import os, sys, struct
import numpy as np
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN
from unicorn.mips_const import *
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import hook, kcache, kfont, fontpack, txpack

R = {n: getattr(__import__('unicorn.mips_const', fromlist=['x']), 'UC_MIPS_REG_' + n.upper()) for n in
     'a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 v0 v1 s0 s1 s2 s3 s4 s5 s6 s7 ra sp at gp fp'.split()}
MEM = 32 << 20; PAGE_AT = 0x1500010          # 16 정렬 아닌 곳도 시험(+0x10)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    lay = kfont.layout(); B, sites = hook.blob(lay)
    u = open(os.path.join(ROOT, 'work', 'ff807685.dec'), 'rb').read()
    f = [x for x in fontpack.find_fonts(u) if x['key'] == 0xd9009ca9][0]
    pix, _ = kcache.page(u, f); pg = fontpack.pack_pixels(pix)
    mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 + UC_MODE_LITTLE_ENDIAN)
    mu.mem_map(0, MEM); mu.mem_map(0x20000000, MEM)
    mu.mem_write(hook.BASE, B)
    for base in (0, 0x20000000): mu.mem_write(base + PAGE_AT, pg)
    CG = hook.BASE + [i for i in range(0, len(B), 4)][0]
    # CG 주소 = 덩어리 안 «sp −0x60» 첫 자리
    code = B[:hook.O_TAB]; cg = None
    for i in range(0, len(code), 4):
        if struct.unpack_from('<I', code, i)[0] == 0x27BDFFA0: cg = hook.BASE + i; break
    assert cg, 'CG 못 찾음'
    RET = 0x00F00000; mu.mem_write(RET, struct.pack('<I', 0))
    def call(c, t=None):
        vals = {}
        for k, n in enumerate(['a0', 'a1', 'a2', 'a3', 't0', 't1', 't2', 't3', 't4', 't5', 'v0', 's0', 's7']):
            v = 0x1111111100000000 + k * 0x01010101; mu.reg_write(R[n], v); vals[n] = v
        mu.reg_write(R['v1'], c); mu.reg_write(R['sp'], 0x1F00000); mu.reg_write(R['ra'], RET)
        mu.emu_start(cg, RET, count=20_000_000)
        for n, v in vals.items(): assert mu.reg_read(R[n]) == v, ('레지스터 안 지킴', n, hex(mu.reg_read(R[n])))
        assert mu.reg_read(R['sp']) == 0x1F00000
        return mu.reg_read(R['v1'])
    def page_now(): return mu.mem_read(0x20000000 + PAGE_AT, len(pg))
    G = kcache.glyph_blob(lay)
    def check(j, slot):
        p = page_now(); off = kcache.slot_off(slot)
        for r in range(kcache.CH):
            assert p[off + r * kcache.ROWB: off + r * kcache.ROWB + 7] == G[j * 112 + r * 7: j * 112 + r * 7 + 7], ('그림 다름', j, slot, r)
    # 1) 처음: 찾기 → 칸 0
    s = call(hook.code(5)); assert s == 0x100, hex(s); check(5, 0)
    st = struct.unpack_from('<I', page_now(), kcache.SOFF)[0]; assert st >> 16 == 0x4B52, hex(st)
    # 2) 같은 글자 = 같은 칸, 다른 글자 = 다음 칸
    assert call(hook.code(5)) == 0x100
    assert call(hook.code(700)) == 0x101; check(700, 1)
    # 3) NS 칸 채우고 하나 더 → 가장 오래된 칸(시간 순서는 unicorn Count 에 맡기지 않고 ST 를 직접 조작)
    for j in range(2, kcache.NS): call(hook.code(100 + j))
    ST = hook.BASE + hook.O_ST
    for k in range(kcache.NS): mu.mem_write(ST + 4 * k, struct.pack('<I', 1000 + k))
    mu.mem_write(ST + 4 * 37, struct.pack('<I', 5))                     # 37번 칸이 가장 오래됨
    s = call(hook.code(900)); assert s == 0x100 + 37, hex(s); check(900, 37)
    j37 = 100 + 37
    MAP = hook.BASE + hook.O_MAP
    assert struct.unpack('<H', mu.mem_read(MAP + 2 * j37, 2))[0] == 0, '쫓긴 글자 MAP 안 지움'
    # 4) 장이 다시 읽힘(세대 값 0) → 비우고 다시 찾음 · 0.5초 막기는 V_LSET 0 으로 풀어 시험
    pg2 = bytearray(pg)
    mu.mem_write(0x20000000 + PAGE_AT, bytes(pg2)); mu.mem_write(PAGE_AT, bytes(pg2))
    mu.mem_write(hook.BASE + hook.O_VAR + hook.V_LSET, b'\0\0\0\0')
    s = call(hook.code(900)); assert s == 0x100, hex(s); check(900, 0)
    # 4b) 한글 부호(기록 0x680+k) → 고정 칸 NS+1+k
    for k in (0, 4, 11): assert call(hook.PCODE + k) == 0x100 + kcache.NS + 1 + k
    # 5) 범위 밖 번호 → 빈 칸
    assert call(0xFFF) == 0x100 + kcache.NS
    # 6) 램 순서 확인: 칸 그림을 니블 뒤집어 풀면 kfont.glyph 와 같아야(c1 스테이트 판정)
    b = np.frombuffer(G[900 * 112:901 * 112], np.uint8); a = np.stack([b & 15, b >> 4], 1).reshape(kcache.CH, kcache.CW)
    assert (a == kfont.glyph(lay[900][0], kcache.BG)[::-1]).all(), '니블 순서'
    print('CG 흉내 통과 · 칸', kcache.NS, '· 덩어리', len(B), 'B')


if __name__ == '__main__':
    main()
