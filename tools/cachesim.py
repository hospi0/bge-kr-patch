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
        if struct.unpack_from('<I', code, i)[0] == 0x27BDFF80: cg = hook.BASE + i; break
    assert cg, 'CG 못 찾음'
    RET = 0x00F00000; mu.mem_write(RET, struct.pack('<I', 0))
    FONT0, FONTB = 0x00E00000, 0x00E00100
    mu.mem_write(FONT0, struct.pack('<I', 0xd9009ca7)); mu.mem_write(FONTB, struct.pack('<I', kcache.BKEY_RAM))
    def call(c, t=None, font=FONT0):
        vals = {}
        for k, n in enumerate(['a0', 'a1', 'a2', 'a3', 't0', 't1', 't2', 't3', 't4', 't5', 't6', 'v0', 's0', 's7']):
            v = 0x1111111100000000 + k * 0x01010101; mu.reg_write(R[n], v); vals[n] = v
        mu.reg_write(R['v1'], c); mu.reg_write(R['sp'], 0x1F00000); mu.reg_write(R['ra'], RET); mu.reg_write(R['at'], font)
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
    PJS = {[c for c, *_ in lay].index(c) for c in kcache.PIN}
    FILL = [j for j in range(102, 400) if j not in PJS and j not in (5, 700, 900)][:kcache.NS - 2]
    for j in FILL: call(hook.code(j))
    ST = hook.BASE + hook.O_ST
    for k in range(kcache.NS): mu.mem_write(ST + 4 * k, struct.pack('<I', 1000 + k))
    mu.mem_write(ST + 4 * 37, struct.pack('<I', 5))                     # 37번 칸이 가장 오래됨
    s = call(hook.code(900)); assert s == 0x100 + 37, hex(s); check(900, 37)
    j37 = FILL[35]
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
    # 7) 큰 글꼴: 큰 장을 램에 두고 글꼴 키 = 큰 글꼴 → 큰 칸, 큰 그림 있는 글자/없는 글자(본문 2배)
    fb = [x for x in fontpack.find_fonts(u) if x['key'] == kcache.BKEY][0]
    bp = kcache.big_page(u, fb); bb = np.frombuffer(fontpack.pack_pixels(bp), np.uint8); bsw = (((bb & 15) << 4) | (bb >> 4)).astype(np.uint8).tobytes()
    BP = 0x1600000
    for base in (0, 0x20000000): mu.mem_write(base + BP, bsw)
    J = {c: j for j, (c, *_) in enumerate(lay)}; KB0 = kcache.NS + 1 + hook.NP
    lut, bgl = kcache.big_blob(lay); LUT = struct.unpack('<256H', lut)
    jb, jn = J['작'], J['름']
    assert call(hook.code(jb), font=FONTB) == 0x100 + KB0 + 0
    assert call(hook.code(jn), font=FONTB) == 0x100 + KB0 + 1
    assert call(hook.code(jb), font=FONTB) == 0x100 + KB0 + 0
    pb = mu.mem_read(0x20000000 + BP, len(bsw))
    for s_, j in ((0, jb), (1, jn)):
        for r in range(32):
            exp = b''.join(struct.pack('<H', LUT[x]) for x in bgl[j * 256 + r * 8: j * 256 + r * 8 + 8])
            assert pb[r * 128 + 16 * s_: r * 128 + 16 * s_ + 16] == exp, ('큰 그림', j, r)
    # 풀면 big_glyph 4단계와 같아야
    row = np.frombuffer(bytes(pb[5 * 128 + 16: 5 * 128 + 32]), np.uint8); px = np.stack([row & 15, row >> 4], 1).reshape(-1)
    T = np.array(kcache.BQ); assert (px == T[np.abs(kcache.big_glyph('름')[5][:, None].astype(int) - T).argmin(-1)]).all(), '풀기 순서'
    assert struct.unpack_from('<I', pb, kcache.BSOFF)[0] >> 16 == 0x4B42
    assert call(hook.PCODE + 2, font=FONTB) == 0x100 + KB0 + kcache.NS2        # 큰 글꼴 부호 → 큰 빈 칸
    # 8) 미리 그리기(CGP) 뒤 장이 덮여도(로딩) 칸 표에 있는 글자는 같은 칸
    cgs = [hook.BASE + i for i in range(0, hook.O_TAB, 4) if struct.unpack_from('<I', B, i)[0] == 0x27BDFF80]
    assert len(cgs) == 2, cgs
    cgp = cgs[1]
    def callp(c):
        mu.reg_write(R['v1'], c); mu.reg_write(R['sp'], 0x1F00000); mu.reg_write(R['ra'], RET)
        mu.emu_start(cgp, RET, count=20_000_000); return mu.reg_read(R['v1'])
    jt = J['페']
    sp_ = callp(hook.code(jt)); assert sp_ == 0x100 + KB0 + 2, hex(sp_)
    mu.mem_write(0x20000000 + BP, b'\0' * len(bsw)); mu.mem_write(BP, b'\0' * len(bsw))       # 로딩: 장 덮임
    assert call(hook.code(jt), font=FONTB) == sp_                                          # 장 확인 없이 같은 칸
    assert call(hook.code(jb), font=FONTB) == 0x100 + KB0 + 0
    # 8b) 미리 그리기 두 묶음: 메뉴 제목 5자 잠근 뒤(시각 경과) 지역명 7자 → 지역명 7자 모두 큰 칸에(앞 묶음 잠금을 이김)
    mu.mem_write(hook.BASE + hook.O_BSJ, b'\0' * 16)
    for k in range(8): mu.mem_write(hook.BASE + hook.O_BST + 4 * k, b'\0' * 4)
    for base in (0, 0x20000000): mu.mem_write(base + BP, bsw)
    mu.mem_write(hook.BASE + hook.O_VB, b'\0' * 0x24)
    for c in '불러오는중': callp(hook.code(J[c]))
    for k in range(8):                                                               # 앞 묶음 잠금 시각을 1초 앞으로(=예전 묶음)
        t = struct.unpack('<I', mu.mem_read(hook.BASE + hook.O_BST + 4 * k, 4))[0]
        if t: mu.mem_write(hook.BASE + hook.O_BST + 4 * k, struct.pack('<I', (t - 0x11940000) & 0xFFFFFFFF))
    got = [callp(hook.code(J[c])) for c in '페이지의작업장']
    assert all(g != 0x100 + KB0 + kcache.NS2 for g in got) and len(set(got)) == 7, [hex(g) for g in got]
    # 8d) 인게임 지역 이동: 같은 자리에 장이 새로 읽힘(칸 비고 세대 값 0) → 칸 표의 글자를 같은 칸에 다시 그림
    for base in (0, 0x20000000): mu.mem_write(base + BP, bsw)
    mu.mem_write(hook.BASE + hook.O_VB + hook.V_LSET, b'\0\0\0\0')
    sj = got[4] - (0x100 + KB0)
    assert call(hook.code(J['작']), font=FONTB) == got[4]
    pb = mu.mem_read(0x20000000 + BP, len(bsw)); jz = J['작']
    for r in range(32):
        exp = b''.join(struct.pack('<H', LUT[x]) for x in bgl[jz * 256 + r * 8: jz * 256 + r * 8 + 8])
        assert pb[r * 128 + 16 * sj: r * 128 + 16 * sj + 16] == exp, ('동기화', r)
    jp = J['페']; sp2 = got[0] - (0x100 + KB0)
    assert pb[10 * 128 + 16 * sp2: 10 * 128 + 16 * sp2 + 16] == b''.join(struct.pack('<H', LUT[x]) for x in bgl[jp * 256 + 80: jp * 256 + 88]), '다른 칸도 동기화'
    # 8c) 변환 훅 ①: 지역명 바이트(앞 0x90~) + fp=1 → 기록에 글꼴 1·큰 칸 미리 그림 / fp=0 → 글꼴 0·미리 그림 없음 / 보통 한글은 fp 무시
    st1 = [st for site, st in sites if site == 0x16DB88][0]
    def conv(bs, fp):
        mu.mem_write(0x1700000, bs + b'\0'); mu.reg_write(R['s3'], 0x1700000); mu.reg_write(R['s4'], 0x1700100); mu.reg_write(R['s1'], 0)
        mu.reg_write(R['fp'], fp); mu.reg_write(R['sp'], 0x1F00000); mu.reg_write(R['ra'], RET)
        mu.emu_start(st1, 0x16DBE8, count=20_000_000)
        return struct.unpack('<I', mu.mem_read(0x1700100, 4))[0], mu.reg_read(R['s3']) - 0x1700000
    mu.mem_write(hook.BASE + hook.O_BSJ, b'\0' * 16); mu.mem_write(hook.BASE + hook.O_VB, b'\0' * 0x24)
    for base in (0, 0x20000000): mu.mem_write(base + BP, bsw)
    jd = J['등']
    rec, adv = conv(hook.enc(jd, True), 1); assert rec == hook.code(jd) | 0x1000 and adv == 1, (hex(rec), adv)
    bsj = struct.unpack('<8H', mu.mem_read(hook.BASE + hook.O_BSJ, 16)); assert jd + 1 in bsj, bsj
    rec, adv = conv(hook.enc(J['대'], True), 0); assert rec == hook.code(J['대']), hex(rec)
    assert J['대'] + 1 not in struct.unpack('<8H', mu.mem_read(hook.BASE + hook.O_BSJ, 16))
    rec, adv = conv(hook.enc(J['대']), 1); assert rec == hook.code(J['대']), hex(rec)            # 보통 한글(\P1\ 구간)은 글꼴 0 그대로
    # 9) 고정 칸: «불러오는중» 은 캐시 안 쓰고 KT 끝 고정 칸(본문 글꼴), 큰 글꼴이면 큰 캐시
    PIN0 = kcache.NS + 1 + hook.NP + kcache.NS2 + 1
    for i, c in enumerate(kcache.PIN): assert call(hook.code(J[c])) == 0x100 + PIN0 + i, c
    pg0 = kcache.page(u, f)[0]
    for c, px in zip(kcache.PIN, kcache.PIN_X): assert (pg0[kcache.PUNCT_Y:kcache.PUNCT_Y + 16, px:px + 14] == kfont.glyph(c, kcache.BG)[::-1]).all()
    # 본문 쪽은 그대로
    assert call(hook.code(5)) < 0x100 + kcache.NS
    print('CG 흉내 통과 · 칸', kcache.NS, '· 덩어리', len(B), 'B')


if __name__ == '__main__':
    main()
