# -*- coding: utf-8 -*-
r"""SLUS_207.63(PS2 ELF, MIPS R5900 리틀엔디언) 읽기·디스어셈·주소 참조 찾기 (12-19)
  python tools/elf.py str <문자열>        → 문자열 주소와 그 주소를 만드는 코드(lui+addiu/ori)
  python tools/elf.py dis <주소> [개수]   → 디스어셈
  python tools/elf.py ref <주소>          → 주소를 만드는 코드"""
import os, struct, sys
import capstone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = open(os.path.join(ROOT, 'work', 'disc', 'SLUS_207.63'), 'rb').read()
CS = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS64 + capstone.CS_MODE_LITTLE_ENDIAN); CS.skipdata = True
SEGS = []
_ph, _pn, _pe = struct.unpack_from('<I', D, 0x1C)[0], struct.unpack_from('<H', D, 0x2C)[0], struct.unpack_from('<H', D, 0x2A)[0]
for i in range(_pn):
    t, off, va, pa, fs, ms, fl, al = struct.unpack_from('<8I', D, _ph + i * _pe)
    if t == 1: SEGS.append((va, off, fs, ms, fl))
ENTRY = struct.unpack_from('<I', D, 0x18)[0]


def v2f(va):
    for v, off, fs, ms, fl in SEGS:
        if v <= va < v + fs: return off + va - v


def f2v(o):
    for v, off, fs, ms, fl in SEGS:
        if off <= o < off + fs: return v + o - off


def rd(va, n): o = v2f(va); return D[o:o + n]


def dis(va, n=40):
    return [(i.address, i.mnemonic, i.op_str) for i in CS.disasm(rd(va, 4 * n), va)][:n]


def words():
    """(주소, u32) 전체 코드 구역"""
    for v, off, fs, ms, fl in SEGS:
        if fl & 1:
            for k in range(0, fs - 3, 4): yield v + k, struct.unpack_from('<I', D, off + k)[0]


def refs(target):
    """lui rX, hi ; … (16개 안) addiu/ori/lw/sw 등 rX, lo 로 target 을 만드는 곳"""
    hi = (target + 0x8000) >> 16 & 0xFFFF; lo = target & 0xFFFF; hi_ori = target >> 16
    out = []
    W = list(words()); idx = {a: k for k, (a, w) in enumerate(W)}
    for k, (a, w) in enumerate(W):
        if w >> 26 == 0x0F:                                   # lui
            rt = w >> 16 & 31; imm = w & 0xFFFF
            if imm not in (hi, hi_ori): continue
            for j in range(k + 1, min(k + 16, len(W))):
                a2, w2 = W[j]; op = w2 >> 26; rs = w2 >> 21 & 31; im2 = w2 & 0xFFFF
                if rs == rt and ((op in (0x09, 0x23, 0x2B, 0x21, 0x25, 0x20, 0x24, 0x28, 0x29, 0x31, 0x39, 0x37, 0x3F) and imm == hi and im2 == lo) or (op == 0x0D and imm == hi_ori and im2 == lo)):
                    out.append((a, a2)); break
    return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    cmd = sys.argv[1]
    if cmd == 'str':
        s = sys.argv[2].encode(); o = D.find(s)
        while o >= 0:
            va = f2v(o); print('문자열 %08X' % va)
            for a, b in refs(va): print('  참조 lui %08X → %08X' % (a, b))
            o = D.find(s, o + 1)
    elif cmd == 'dis':
        for a, m, op in dis(int(sys.argv[2], 16), int(sys.argv[3]) if len(sys.argv) > 3 else 40): print('%08X  %-8s %s' % (a, m, op))
    elif cmd == 'ref':
        for a, b in refs(int(sys.argv[2], 16)): print('lui %08X → %08X' % (a, b))
