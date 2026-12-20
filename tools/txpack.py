# -*- coding: utf-8 -*-
r"""글 묶음(map_manager/fdLXXXXX.bin) 풀기·다시 싸기 (12-19)
  .bin = LZO1X 청크(풀린 크기 u32·압축 크기 u32·자료 … 0/0) → 풀린 흐름 = 블록이 차례로:
    · 그룹들: [txg 키 목록] + txg마다 [언어 쌍 목록 블록][u32 항목 수×0x44] + txg마다 [txi 4n][오프셋×n][txs 크기][덩어리] (12-20 확정, parse 참고)
  python tools/txpack.py check  → fd2(영어) 91개 전부 블록 사슬이 끝까지 맞는지 + 다시 싸기 왕복(같은 바이트)"""
import os, re, struct, sys
import lzokay
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); import bigfile


def unlzo(d):
    p = 0; out = bytearray(); chunks = []
    while p + 8 <= len(d):
        us, cs = struct.unpack_from('<II', d, p)
        if us == 0 and cs == 0: break
        if p + 8 + cs > len(d): raise ValueError('청크 넘침 %x' % p)
        out += lzokay.decompress(d[p + 8:p + 8 + cs], us); chunks.append((us, cs)); p += 8 + cs
    return bytes(out), p, chunks


def U(u, p): return struct.unpack_from('<I', u, p)[0]


def parse(u):
    """12-20 확정: 그룹이 이어짐. 그룹 = [txg 키 목록 블록]
       + txg 마다 ([언어 쌍 목록 블록 (txi 키,«.txi»,txs 키,«.txs»)…] [u32 = 항목 수×0x44 (메모리 txi 칸 크기)])
       + txg 마다 ([txi 크기 4n][오프셋 u32 × n][txs 크기][문자열 덩어리]).  정렬 없음.
       돌려줌: [(keys[(키,확장자)], tg[(키, 쌍 목록 bytes, 크기 머리)], prs[[오프셋…], 덩어리])]"""
    p = 0; groups = []; seen = set()                     # 파일 안에서 이미 읽은 txg 키는 자료·쌍을 다시 저장 안 함(12-20 fd202b5b)
    while p < len(u):
        n = U(u, p)
        if n % 8 or (n and u[p + 8:p + 11] not in (b'.tx', b'\0\0\0')): raise ValueError('목록 아님 %x' % p)   # 빈 목록(0) 있음
        keys = [(U(u, p + 4 + 8 * i), u[p + 8 + 8 * i:p + 12 + 8 * i]) for i in range(n // 8)]; p += 4 + n
        tg = []
        for k, e in keys:
            if k == 0 and e == b'\0' * 4: tg.append(None); continue     # 빈 칸(12-20 fd202009)
            if e != b'.txg': raise ValueError('txg 아님 %x' % p)
            if k in seen: tg.append(None); continue
            seen.add(k)
            m = U(u, p); ent = u[p + 4:p + 4 + m]; p += 4 + m
            tg.append((k, ent, U(u, p))); p += 4
        prs = []
        for t in tg:
            if t is None: prs.append(None); continue
            k, ent, sz = t
            ni = U(u, p); offs = list(struct.unpack_from('<%dI' % (ni // 4), u, p + 4)); q = p + 4 + ni
            ns = U(u, q); pool = u[q + 4:q + 4 + ns]
            if sz != (ni // 4) * 0x44: raise ValueError('크기 머리 %x' % p)
            if len(pool) != ns or any(o >= max(ns, 1) for o in offs): raise ValueError('txs 어긋남 %x' % q)
            prs.append([offs, pool]); p = q + 4 + ns
        groups.append((keys, tg, prs))
    if p != len(u): raise ValueError('끝 어긋남 %x/%x' % (p, len(u)))
    return groups


def build(groups):
    b = bytearray()
    for keys, tg, prs in groups:
        b += struct.pack('<I', 8 * len(keys))
        for k, e in keys: b += struct.pack('<I', k) + e
        for t, pr in zip(tg, prs):
            if t is None: continue
            b += struct.pack('<I', len(t[1])) + t[1] + struct.pack('<I', len(pr[0]) * 0x44)
        for pr in prs:
            if pr is None: continue
            offs, pool = pr
            b += struct.pack('<I', 4 * len(offs)) + struct.pack('<%dI' % len(offs), *offs) + struct.pack('<I', len(pool)) + pool
    return bytes(b)


def strings(offs, pool):
    """오프셋마다 NUL 까지"""
    return [pool[o:pool.index(b'\0', o)] for o in offs]


def files(lang='fd2'):
    rows = [l.rstrip('\n').split('\t') for l in list(open(os.path.join(ROOT, 'work', 'bf_files.tsv'), encoding='utf-8'))[1:]]
    return [(int(r[0]), r[4].split('/')[-1]) for r in rows if re.fullmatch(lang + r'[a-f0-9]{5}\.bin', r[4].split('/')[-1])]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1] == 'check':
        B = bigfile.Big(); tot = npair = nstr = 0; bad = []
        for i, nm in files(sys.argv[2] if len(sys.argv) > 2 else 'fd2'):
            d = B.read(i); u, end, ch = unlzo(d)
            try:
                bl = parse(u); assert build(bl) == u
            except Exception as e:
                bad.append((nm, str(e))); continue
            tot += 1; npair += sum(1 for g in bl for pr in g[2] if pr); nstr += sum(len(pr[0]) for g in bl for pr in g[2] if pr)
        print('왕복 통과 %d · 쌍 %d · 문자열 칸 %d · 실패 %d' % (tot, npair, nstr, len(bad)), bad[:5])
