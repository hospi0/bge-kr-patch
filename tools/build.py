# -*- coding: utf-8 -*-
r"""빌드(12-20) — 원본 ISO 사본(work/build/BGE_KR.iso)에 바뀐 BF 파일을 써 넣음
  · 바뀐 파일: 새 크기 ≤ 원래 자리(다음 파일 시작까지)면 제자리, 아니면 BF 끝에 덧붙임(2048 정렬) — BF 는 2 GB(0x80000000) 안에서만(엔진 부호 있는 오프셋 대비)
  · BF 위치표(0x44 + 8i 오프셋) · 이름표 크기 칸 고침 · BF 가 커지면 ISO 파일 크기·볼륨·UDF 끝 맞춤(isofs.grow)
  python tools/build.py fonttest [W H]   → 시험: 본문 글꼴 텍스처만 W×H(기본 512 512)로 키움(영어 그대로 나오는지)"""
import os, shutil, struct, sys, re, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import bigfile, txpack, fontpack
from isofs import IsoFs
OUT = os.path.join(ROOT, 'work', 'build', 'BGE_KR.iso')
LIMIT = 0x80000000


ELF_LBA = 3890          # 실행 파일 고정 자리(SIO2MAN 끝 3889 ~ SALLY.BF 10000 사이 빈 구역, 12-20 전부 0 확인) — 빌드마다 같은 LBA


def build(changes, elf=None):
    """changes = {BF 파일 번호: 새 바이트(크기 머리 뺀 자료)} · elf = 훅 단 실행 파일 바이트(빈 구역 고정 LBA 로 옮김)"""
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    print('원본 ISO 복사…', flush=True); shutil.copyfile(bigfile.ISO, OUT)
    B = bigfile.Big(OUT); base = B.base; bf_size = B.size
    starts = sorted(set(o for o, k in B.fat)) + [bf_size]
    nxt = {o: starts[starts.index(o) + 1] for o in starts[:-1]}
    f = open(OUT, 'r+b'); end = bf_size; inplace = appended = 0
    for i, data in sorted(changes.items()):
        off, key = B.fat[i]; room = nxt[off] - off
        blob = struct.pack('<I', len(data)) + data
        if len(blob) <= room:
            f.seek(base + off); f.write(blob); inplace += 1                   # 남는 옛 바이트는 크기 칸 밖(무해)
        else:
            end = (end + 2047) & ~2047; assert end + len(blob) <= LIMIT, 'BF 2 GB 넘침'
            f.seek(base + end); f.write(blob); off = end; end += len(blob); appended += 1
            f.seek(base + 0x44 + 8 * i); f.write(struct.pack('<I', off))
        f.seek(base + bigfile.NAMES + 84 * i); f.write(struct.pack('<I', len(data)))
    if end > bf_size:
        end = (end + 2047) & ~2047; f.seek(base + end - 1); f.write(b'\0')
        fs = IsoFs(f); lba, _, _ = fs.iso['BGE/SALLY.BF']; fs.set_file('BGE/SALLY.BF', lba, end)
        total = lba + end // 2048 + 16; f.seek(total * 2048 - 1); f.write(b'\0'); f.flush(); fs.grow(total)
    if elf is not None:
        fs = IsoFs(f); n = (len(elf) + 2047) // 2048
        assert ELF_LBA + n <= 10000 and ELF_LBA >= 3889
        f.seek(ELF_LBA * 2048); f.write(elf + b'\0' * (n * 2048 - len(elf)))
        fs.set_file('SLUS_207.63', ELF_LBA, len(elf)); print('실행 파일 → LBA %d · %d B' % (ELF_LBA, len(elf)))
    f.close()
    print('제자리 %d · 덧붙임 %d · BF %#x → %#x' % (inplace, appended, bf_size, end))
    return OUT


def ff8_files(B):
    return [(i, B.path(i).split('/')[-1]) for i in range(B.nfiles) if re.fullmatch(r'ff8[0-9a-f]{5}\.bin', B.path(i).split('/')[-1])]


def fonttest(W, H):
    B = bigfile.Big(); ch = {}
    for i, nm in ff8_files(B):
        u, _, _ = txpack.unlzo(B.read(i))
        if not any(f['key'] == 0xd9009ca9 for f in fontpack.find_fonts(u)): continue
        nu = fontpack.enlarge(u, 0xd9009ca9, W, H)
        ch[i] = fontpack.lzo_pack(nu)
        assert txpack.unlzo(ch[i])[0] == nu
    print('바꾼 묶음', len(ch))
    return build(ch)


def enc_text(s, kmap):
    """번역 TSV 칸 → 바이트: 한글 → 훅 2바이트 · 나머지 라틴-1 · «\\n» = CRLF(extract.esc 반대)"""
    s = s.replace('\\n', '\r\n').replace('\\N', '\n').replace('\\R', '\r')
    return b''.join(kmap[c] if c in kmap else c.encode('latin-1') for c in s)


KEEP_EN = set(filter(None, os.environ.get('BGE_KEEP_EN', '').split(',')))   # 시험용: 이 id 들은 영어 원문 그대로(12-20 안내문 가려내기)


def ko_bytes(ids=None):
    """data/ko.tsv → {id: 게임 바이트} — 부호 뒤 공백 삭제(squeeze) → 상자 폭 넘치면 고르게 나눔(wrap) → 한글 2바이트·라틴-1
       엔딩 스태프 롤(T3D0051F4)·빈 번역은 영어 그대로(넣지 않음)"""
    import kfont, hook, wrap, tsvesc
    lay = kfont.layout(); kmap = {c: hook.enc(j) for j, (c, *_) in enumerate(lay)}
    kmap_rg = {c: hook.enc(j, True) for j, (c, *_) in enumerate(lay)}       # 12-21 지역명(T2600063E) 앞바이트 0x90~
    en = wrap.load('en_strings.tsv'); g = wrap.limits(en); out = {}; bad = []; nw = 0
    tr = wrap.load('ko.tsv')
    for l in list(open(os.path.join(ROOT, 'data', 'en_strings.tsv'), encoding='utf-8'))[1:]:   # 같은 영어 칸(322) = 첫 칸 번역
        r = l.rstrip('\n').split('\t')
        if r[3] and r[0] not in tr and tr.get(r[3]): tr[r[0]] = tr[r[3]]
    for k, s in tr.items():
        if not s or k.startswith('T3D0051F4') or (ids is not None and k not in ids) or k in KEEP_EN: continue
        s = wrap.squeeze(s)
        if max(wrap.line_widths(s)) > g[k[:9]]: s = wrap.wrap(s, g[k[:9]]); nw += 1
        b = bytearray(); toks = tsvesc.tokens(s); ic = tsvesc.icon_chars(toks)
        for ti, (kind, t) in enumerate(toks):
            if ti in ic: b += t.encode('latin-1'); continue           # 아이콘 글꼴 글자(\p12\·\p16\·\P16\ 구간 등)는 그대로
            if kind == 'ch' and t in kmap: b += (kmap_rg if k.startswith('T2600063E') else kmap)[t]
            elif kind == 'ch' and t in kfont.KPMAP: b.append(kfont.KPMAP[t])      # 한글 문장 부호(0xB1~0xBC)
            else:
                try: b += t.encode('latin-1')
                except UnicodeEncodeError: bad.append((k, t))
        out[k] = bytes(b)
    assert not bad, ('인코딩 안 되는 글자', bad[:20])
    for k, x in out.items():                                           # 훅처럼 읽어 «앞 바이트 단독 + 뒤 0xA0~» 오독이 없는지(… = 0x85)
        i = 0
        while i < len(x):
            if 0x80 <= x[i] <= 0x9F:
                if not (i + 1 < len(x) and x[i + 1] >= 0xA0): i += 1; continue     # 단독(원문 ’ 0x92 등) — 뒤가 0xA0 미만이면 훅도 한 글자로 읽음
                i += 2; continue
            i += 1
    print('번역 칸', len(out), '· 줄 나눔', nw)
    return out, lay


def hooktest(ids):
    """훅 시험: 한글 장 + 훅 ELF + 지정 id(None = 전부) 번역"""
    import kfont, hook, kcache
    ko, lay = ko_bytes(ids)
    B = bigfile.Big(); ch = {}
    for i, nm in ff8_files(B):
        u, _, _ = txpack.unlzo(B.read(i))
        nu = kcache.apply_big(kcache.apply(u))                # 12-20 글자 캐시: 본문 장 256×256 + 큰 글꼴 장 표식(빈 줄 0~32 = 큰 칸 8)
        if nu != u: ch[i] = fontpack.lzo_pack(nu); assert txpack.unlzo(ch[i])[0] == nu
    print('글꼴 묶음', len(ch))
    want = {}
    for t in ko:
        k, j = t[1:].split('_'); want[(int(k, 16), int(j))] = ko[t]
    hit = 0
    for i, nm in txpack.files('fd2'):
        u, _, _ = txpack.unlzo(B.read(i)); gs = txpack.parse(u); mod = False
        for keys, tg, prs in gs:
            for t, pr in zip(tg, prs):
                if t is None: continue
                ss = txpack.strings(*pr); new = list(ss)
                for (k, j), b in want.items():
                    if t[0] == k: new[j] = b; hit += 1
                if new != ss:
                    mod = True; pool = bytearray(); offs = []
                    for x in new: offs.append(len(pool)); pool += x + b'\0'
                    pr[0][:] = offs; pr[1] = bytes(pool)
        if mod: assert i not in ch; ch[i] = fontpack.lzo_pack(txpack.build(gs))
    print('글 칸', hit)
    # 언어 선택 화면(언어 고르기 전)은 다른 언어 묶음에서 읽음 → 언어 이름 줄(T4902763C_000~009)만 모든 언어 묶음에 한글
    LN = {j: ko['T4902763C_%03d' % j] for j in range(10) if 'T4902763C_%03d' % j in ko}; lk = (0x4902763C, 0); hit2 = 0
    if LN:
        for lang in ('fd1', 'fd3', 'fd4', 'fd5', 'fd6'):
            for i, nm in txpack.files(lang):
                u, _, _ = txpack.unlzo(B.read(i)); gs = txpack.parse(u); mod = False
                for keys, tg, prs in gs:
                    for t, pr in zip(tg, prs):
                        if t is None or t[0] != lk[0]: continue
                        new = txpack.strings(*pr); mod = True; hit2 += 1
                        for j, b in LN.items(): new[j] = b
                        pool = bytearray(); offs = []
                        for x in new: offs.append(len(pool)); pool += x + b'\0'
                        pr[0][:] = offs; pr[1] = bytes(pool)
                if mod: assert i not in ch; ch[i] = fontpack.lzo_pack(txpack.build(gs))
        print('언어 선택 줄(다른 언어 묶음)', hit2)
    D, sites, ne = hook.patch(lay)
    return build(ch, D)


OPT_IDS = ['T4900FDC5_%03d' % n for n in (60, 61, 62, 63, 69, 110, 113, 117, 118, 119, 122)]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1] == 'fonttest':
        W, H = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (512, 512)
        out = fonttest(W, H)
        print(out, hashlib.md5(open(out, 'rb').read()).hexdigest())
    elif sys.argv[1] in ('hooktest', 'full'):
        out = hooktest(OPT_IDS if sys.argv[1] == 'hooktest' else None)
        print(out, hashlib.md5(open(out, 'rb').read()).hexdigest())
