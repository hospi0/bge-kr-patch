# -*- coding: utf-8 -*-
r"""Jade 엔진 BIG 묶음(BGE/SALLY.BF, 판 0x22) 읽기 — 12-19 초기 조사(역공학으로 확인한 구조)
  머리 0x00: 'BIG\0' · 판 u32(0x22) · 파일 수 u32(8,930) · 폴더 수 u32 · … · 표 최대 길이 u32(11,023) · …
  0x44: (오프셋 u32, 키 u32) × 최대 길이 — 앞 «파일 수» 개가 유효
  파일 자료 = 오프셋에 크기 u32 + 바이트(압축 없음)
  그 뒤 이름표(0x15D3C): 84 B 항목 × 파일 수 = 크기·다음·이전·폴더 번호·시각·이름[64](latin-1)
  이어서 폴더표: 84 B 항목 = 첫 파일·첫 하위 폴더·다음·이전·부모·이름[64]
  python tools/bigfile.py list → work/bf_files.tsv (번호·오프셋·크기·키·경로)"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); from isofs import IsoFs
ISO = r'D:\hospi\My Documents\한글패치\ps2\ps2\Beyond Good & Evil (USA) (En,Fr,Es).iso'
NAMES = 0x15D3C


class Big:
    def __init__(self, iso=ISO):
        self.f = open(iso, 'rb'); fs = IsoFs(self.f); lba, self.size, _ = fs.iso['BGE/SALLY.BF']; self.base = lba * 2048
        self.f.seek(self.base); h = self.f.read(0x44)
        (self.magic, self.ver, self.nfiles, self.ndirs, _a, _b, _c, _d, self.maxlen, _e, self.key0) = struct.unpack_from('<4s10I', h, 0)
        assert self.magic == b'BIG\0' and self.ver == 0x22, h[:8]
        self.f.seek(self.base + 0x44); t = self.f.read(8 * self.maxlen)
        self.fat = [struct.unpack_from('<II', t, 8 * i) for i in range(self.nfiles)]
        self.f.seek(self.base + NAMES); d = self.f.read(84 * (self.nfiles + self.ndirs))
        self.info = []
        for i in range(self.nfiles):
            sz, nx, pv, dr, tm = struct.unpack_from('<5I', d, 84 * i)
            self.info.append((sz, dr, d[84 * i + 20:84 * i + 84].split(b'\0')[0].decode('latin1')))
        self.dirs = []
        o = 84 * self.nfiles
        for i in range(self.ndirs):
            ff, fsd, nx, pv, par = struct.unpack_from('<5I', d, o + 84 * i)
            self.dirs.append((par, d[o + 84 * i + 20:o + 84 * i + 84].split(b'\0')[0].decode('latin1')))

    def dirpath(self, i):
        parts = []
        while i != 0xFFFFFFFF and i < len(self.dirs) and len(parts) < 40:
            par, nm = self.dirs[i]; parts.append(nm); i = par
        return '/'.join(reversed(parts))

    def path(self, i):
        sz, dr, nm = self.info[i]; return self.dirpath(dr) + '/' + nm

    def read(self, i):
        off, key = self.fat[i]; self.f.seek(self.base + off); n = struct.unpack('<I', self.f.read(4))[0]
        return self.f.read(n)

    def size_of(self, i):
        off, key = self.fat[i]; self.f.seek(self.base + off); return struct.unpack('<I', self.f.read(4))[0]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    B = Big()
    if sys.argv[1] == 'list':
        with open(os.path.join(ROOT, 'work', 'bf_files.tsv'), 'w', encoding='utf-8') as o:
            o.write('번호\t오프셋\t크기\t키\t경로\n')
            for i, (off, key) in enumerate(B.fat):
                o.write('%d\t%08x\t%d\t%08x\t%s\n' % (i, off, B.size_of(i), key, B.path(i)))
        print('파일', B.nfiles, '· 폴더', B.ndirs)
