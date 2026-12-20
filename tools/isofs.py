# -*- coding: utf-8 -*-
r"""PS2 DVD ISO(2048 B/섹터, ISO9660 + UDF 1.02 브리지) — 파일 항목 읽기·제자리 수정

  python tools/isofs.py <iso>              # ISO9660·UDF 두 목록을 나란히 (LBA·크기 불일치 검사)

라이브러리:
  fs = IsoFs(fh)             # fh = 'r+b' 로 연 파일
  fs.iso[path] -> (lba, size, 기록 위치)     path 예: 'BIN/GAMEFONT/SMFONT.PTX'
  fs.udf[path] -> (lba, size, FE 섹터)   (UDF 이름은 대문자로 맞춰 둔다)
  fs.set_file(path, lba, size)   # 두 파일시스템을 함께 고친다(UDF 는 태그 CRC 재계산)
  fs.set_volume_size(sectors)    # PVD 볼륨 크기

⚠️ 게임(libcdvd CdSearchFile)은 ISO9660 을 읽는다. UDF 는 에뮬레이터·도구 일관성을 위해 같이 맞춘다.
"""
import struct
import sys

SEC = 2048


def crc16_itu(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def fix_tag(buf, desc_len):
    """UDF 태그(16 B): CRC 는 태그 뒤 desc_len 바이트, 체크섬은 태그 바이트 합(4번 제외)."""
    body = bytes(buf[16:16 + desc_len])
    struct.pack_into('<HH', buf, 8, crc16_itu(body), desc_len)
    s = sum(buf[i] for i in range(16) if i != 4) & 0xFF
    buf[4] = s


class IsoFs:
    def __init__(self, fh):
        self.fh = fh
        self.iso = {}
        self.udf = {}
        pvd = self.read(16)
        assert pvd[1:6] == b'CD001'
        root = pvd[156:156 + 34]
        self._walk_iso(struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0], '')
        self._read_udf()

    def read(self, lba, n=1):
        self.fh.seek(lba * SEC)
        return self.fh.read(n * SEC)

    def write(self, pos, data):
        self.fh.seek(pos)
        self.fh.write(data)

    # ---------------- ISO9660
    def _walk_iso(self, lba, size, base):
        data = self.read(lba, (size + SEC - 1) // SEC)
        p = 0
        while p < len(data):
            ln = data[p]
            if ln == 0:
                p = (p // SEC + 1) * SEC
                continue
            ext, dsz = struct.unpack_from('<I', data, p + 2)[0], struct.unpack_from('<I', data, p + 10)[0]
            flags, nl = data[p + 25], data[p + 32]
            name = data[p + 33:p + 33 + nl]
            if name not in (b'\x00', b'\x01'):
                nm = name.decode('latin1').split(';')[0]
                path = base + nm
                if flags & 2:
                    self._walk_iso(ext, dsz, path + '/')
                else:
                    self.iso[path] = (ext, dsz, lba * SEC + p)
            p += ln

    # ---------------- UDF
    def _read_udf(self):
        avdp = self.read(256)
        assert struct.unpack_from('<H', avdp, 0)[0] == 2, 'AVDP 없음'
        vds_len, vds_loc = struct.unpack_from('<II', avdp, 16)
        self.part_start = None
        fsd_lba = None
        for i in range(vds_len // SEC):
            d = self.read(vds_loc + i)
            tid = struct.unpack_from('<H', d, 0)[0]
            if tid == 5:     # Partition Descriptor
                self.part_start = struct.unpack_from('<I', d, 188)[0]
            elif tid == 6:   # Logical Volume Descriptor: FSD long_ad @248
                fsd_lba = struct.unpack_from('<I', d, 252)[0]
            elif tid == 8:
                break
        fsd = self.read(self.part_start + fsd_lba)
        assert struct.unpack_from('<H', fsd, 0)[0] == 256
        root_icb = struct.unpack_from('<I', fsd, 400 + 4)[0]
        self._walk_udf(root_icb, '')

    def _fe(self, rel):
        lba = self.part_start + rel
        d = bytearray(self.read(lba))
        assert struct.unpack_from('<H', d, 0)[0] == 261, 'File Entry 아님 @%d' % lba
        return lba, d

    def _fe_extents(self, d):
        info_len = struct.unpack_from('<Q', d, 56)[0]
        l_ea, l_ad = struct.unpack_from('<II', d, 168)
        adtype = struct.unpack_from('<H', d, 34)[0] & 7
        assert adtype == 0, 'short_ad 만 지원 (%d)' % adtype
        ads = []
        for k in range(l_ad // 8):
            ln, pos = struct.unpack_from('<II', d, 176 + l_ea + 8 * k)
            ads.append((ln & 0x3FFFFFFF, pos))
        return info_len, ads, 176 + l_ea

    def _walk_udf(self, rel, base):
        lba, d = self._fe(rel)
        info_len, ads, _ = self._fe_extents(d)
        data = b''.join(self.read(self.part_start + pos, (ln + SEC - 1) // SEC)[:ln] for ln, pos in ads)
        p = 0
        while p < len(data):
            assert struct.unpack_from('<H', data, p)[0] == 257, 'FID 아님'
            chars, l_fi = data[p + 18], data[p + 19]
            icb = struct.unpack_from('<I', data, p + 20 + 4)[0]
            l_iu = struct.unpack_from('<H', data, p + 36)[0]
            name = data[p + 38 + l_iu:p + 38 + l_iu + l_fi]
            if not chars & 8:   # parent 아님
                if name[:1] == b'\x08':
                    nm = name[1:].decode('latin1')
                else:
                    nm = name[1:].decode('utf-16-be')
                if chars & 2:
                    self._walk_udf(icb, base + nm.upper() + '/')
                else:
                    flba, fd = self._fe(icb)
                    fl, fads, _ = self._fe_extents(fd)
                    assert len(fads) == 1, nm
                    self.udf[(base + nm).upper()] = (self.part_start + fads[0][1], fl, flba)
            p += (38 + l_iu + l_fi + 3) & ~3

    # ---------------- 수정
    def set_file(self, path, lba, size):
        _, _, rec = self.iso[path]
        self.write(rec + 2, struct.pack('<I', lba) + struct.pack('>I', lba) +
                   struct.pack('<I', size) + struct.pack('>I', size))
        self.iso[path] = (lba, size, rec)
        _, _, fe_lba = self.udf[path]
        d = bytearray(self.read(fe_lba))
        info_len, ads, adoff = self._fe_extents(d)
        struct.pack_into('<Q', d, 56, size)
        struct.pack_into('<Q', d, 64, (size + SEC - 1) // SEC)   # logical blocks recorded
        struct.pack_into('<II', d, adoff, size, lba - self.part_start)
        l_ea, l_ad = struct.unpack_from('<II', d, 168)
        fix_tag(d, 176 + l_ea + l_ad - 16)
        self.write(fe_lba * SEC, bytes(d))
        self.udf[path] = (lba, size, fe_lba)

    def set_volume_size(self, sectors):
        self.write(16 * SEC + 80, struct.pack('<I', sectors) + struct.pack('>I', sectors))

    def grow(self, sectors):
        """이미지를 sectors 섹터로 늘린 뒤 호출: PVD 크기, UDF 파티션 길이(주·예비 VDS),
        끝 섹터 AVDP(태그 위치 갱신) 를 맞춘다. 원래 끝의 AVDP 는 그대로 둔다(파티션 안 데이터로 무해)."""
        self.set_volume_size(sectors)
        avdp = bytearray(self.read(256))
        for off in (16, 24):
            ln, loc = struct.unpack_from('<II', avdp, off)
            for i in range(ln // SEC):
                d = bytearray(self.read(loc + i))
                tid = struct.unpack_from('<H', d, 0)[0]
                if tid == 5:
                    struct.pack_into('<I', d, 192, sectors - 1 - self.part_start)
                    fix_tag(d, struct.unpack_from('<H', d, 10)[0])
                    self.write((loc + i) * SEC, bytes(d))
                elif tid == 8:
                    break
        struct.pack_into('<I', avdp, 12, sectors - 1)
        fix_tag(avdp, struct.unpack_from('<H', avdp, 10)[0])
        self.write((sectors - 1) * SEC, bytes(avdp))


if __name__ == '__main__':
    with open(sys.argv[1], 'rb') as fh:
        fs = IsoFs(fh)
        bad = 0
        for p, (lba, sz, _) in sorted(fs.iso.items()):
            u = fs.udf.get(p)
            ok = u and u[0] == lba and u[1] == sz
            bad += not ok
            print('%8d %11d %s%s' % (lba, sz, p, '' if ok else '  ⚠️ UDF %s' % (u[:2] if u else None)))
        print('ISO9660 %d · UDF %d · 불일치 %d · part_start %d' % (len(fs.iso), len(fs.udf), bad, fs.part_start))
