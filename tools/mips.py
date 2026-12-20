# -*- coding: utf-8 -*-
r"""작은 MIPS 어셈블러(12-20) — 훅 스텁용. 레이블·절대 j 만, 자동 nop·매크로 없음(지연 슬롯은 직접 씀)
  a = Asm(시작 주소); a.lw('v1', 0, 's2'); a.label('lo'); a.bnez('v0', 'lo'); a.j(0x14acd8); a.nop(); a.bytes()"""
import struct

R = {n: i for i, n in enumerate('zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra'.split())}


def hi_lo(v):
    lo = v & 0xFFFF; lo = lo - 0x10000 if lo & 0x8000 else lo
    return ((v - lo) >> 16) & 0xFFFF, lo


class Asm:
    def __init__(self, base):
        self.base = base; self.w = []; self.labels = {}; self.fix = []

    @property
    def pc(self): return self.base + 4 * len(self.w)

    def label(self, n): self.labels[n] = self.pc

    def _i(self, op, rs, rt, imm): self.w.append((op << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF))

    def _r(self, rs, rt, rd, sh, fn): self.w.append((R[rs] << 21) | (R[rt] << 16) | (R[rd] << 11) | (sh << 6) | fn)

    # 적재·저장
    def lbu(self, rt, off, rs): self._i(0x24, rs, rt, off)
    def lhu(self, rt, off, rs): self._i(0x25, rs, rt, off)
    def lw(self, rt, off, rs): self._i(0x23, rs, rt, off)
    def sw(self, rt, off, rs): self._i(0x2B, rs, rt, off)
    def sh(self, rt, off, rs): self._i(0x29, rs, rt, off)
    def sb(self, rt, off, rs): self._i(0x28, rs, rt, off)
    def sd(self, rt, off, rs): self._i(0x3F, rs, rt, off)          # 12-20 캐시: 64비트 보존(게임이 64비트 값을 레지스터에 둠)
    def ld(self, rt, off, rs): self._i(0x37, rs, rt, off)
    # 산술
    def addiu(self, rt, rs, imm): assert -0x8000 <= imm < 0x8000; self._i(0x09, rs, rt, imm)
    def sltiu(self, rt, rs, imm): assert -0x8000 <= imm < 0x8000; self._i(0x0B, rs, rt, imm)
    def andi(self, rt, rs, imm): assert 0 <= imm < 0x10000; self._i(0x0C, rs, rt, imm)
    def lui(self, rt, imm): self._i(0x0F, 'zero', rt, imm)
    def sll(self, rd, rt, sa): self._r('zero', rt, rd, sa, 0x00)
    def srl(self, rd, rt, sa): self._r('zero', rt, rd, sa, 0x02)
    def mfc0(self, rt, rd): self.w.append((0x10 << 26) | (R[rt] << 16) | (rd << 11))     # rd 9 = Count
    def jr(self, rs): self._r(rs, 'zero', 'zero', 0, 0x08)
    def addu(self, rd, rs, rt): self._r(rs, rt, rd, 0, 0x21)
    def subu(self, rd, rs, rt): self._r(rs, rt, rd, 0, 0x23)
    def or_(self, rd, rs, rt): self._r(rs, rt, rd, 0, 0x25)
    def and_(self, rd, rs, rt): self._r(rs, rt, rd, 0, 0x24)
    def sltu(self, rd, rs, rt): self._r(rs, rt, rd, 0, 0x2B)
    def slt(self, rd, rs, rt): self._r(rs, rt, rd, 0, 0x2A)
    def move(self, rd, rs): self.addu(rd, rs, 'zero')
    def nop(self): self.w.append(0)
    def li32(self, rt, v):
        h, l = hi_lo(v); self.lui(rt, h); self.addiu(rt, rt, l)

    # 분기(레이블) · 점프(절대 주소)
    def _b(self, op, rs, rt, lab): self.fix.append((len(self.w), lab)); self._i(op, rs, rt, 0)
    def beq(self, rs, rt, lab): self._b(0x04, rs, rt, lab)
    def bne(self, rs, rt, lab): self._b(0x05, rs, rt, lab)
    def beqz(self, rs, lab): self.beq(rs, 'zero', lab)
    def bnez(self, rs, lab): self.bne(rs, 'zero', lab)
    def b(self, lab): self.beq('zero', 'zero', lab)
    def bgez(self, rs, lab): self.fix.append((len(self.w), lab)); self.w.append((0x01 << 26) | (R[rs] << 21) | (1 << 16))
    def bltz(self, rs, lab): self.fix.append((len(self.w), lab)); self.w.append((0x01 << 26) | (R[rs] << 21))
    def bal(self, lab): self.fix.append((len(self.w), lab)); self.w.append((0x01 << 26) | (0x11 << 16))   # bgezal zero (위치 무관 호출)
    def j(self, target):
        assert (target & 0xF0000000) == (self.pc & 0xF0000000) and target % 4 == 0
        self.w.append((0x02 << 26) | ((target >> 2) & 0x3FFFFFF))

    def bytes(self):
        for k, lab in self.fix:
            d = (self.labels[lab] - (self.base + 4 * k + 4)) >> 2
            assert -0x8000 <= d < 0x8000
            self.w[k] = (self.w[k] & 0xFFFF0000) | (d & 0xFFFF)
        return b''.join(struct.pack('<I', x) for x in self.w)


def j_word(src, target):
    assert (target & 0xF0000000) == (src & 0xF0000000)
    return struct.pack('<I', (0x02 << 26) | ((target >> 2) & 0x3FFFFFF))
