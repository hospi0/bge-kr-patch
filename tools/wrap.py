# -*- coding: utf-8 -*-
r"""번역 줄 폭 맞추기(12-20) — 상자 폭 = 같은 txg 안 영어 줄의 최대 폭(텍셀, 본문 글꼴 칸 폭 기준)
  · 폭 = 영어 글자 FONTDESC 칸 폭(좌우 1px 포함) · 한글 = kfont.cell_w() · \p16\ 뒤 아이콘 한 글자 = 20
  · 넘치는 줄만 띄어쓰기 자리에서 «\n» 을 넣어 고르게 둘로 나눔(꼬리 한 낱말만 넘기지 않음)(띄어쓰기는 지우지 않고 줄 끝에 남김 — 화면엔 안 보임)
  python tools/wrap.py → 넘친 줄 목록(work/wrap_report.tsv)"""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import tsvesc

_W = None


def widths():
    global _W
    if _W is None:
        import bigfile, txpack, fontpack, kfont
        B = bigfile.Big(); i = [k for k in range(B.nfiles) if B.path(k).endswith('ff807685.bin')][0]
        u, _, _ = txpack.unlzo(B.read(i)); f = [f for f in fontpack.find_fonts(u) if f['key'] == 0xd9009ca9][0]
        _W = ({c: round((u1 - u0) * 256) for c, u0, v0, u1, v1 in f['ents']}, kfont.cell_w())
    return _W


LAT = {0xa1: 0xa8, 0xe0: 0x85, 0xe1: 0xa0, 0xe2: 0x83, 0xe4: 0x84, 0xe7: 0x87, 0xe8: 0x8a, 0xe9: 0x82, 0xea: 0x88, 0xeb: 0x89, 0xec: 0x8d,
       0xed: 0xa1, 0xee: 0x8c, 0xef: 0x8b, 0xf1: 0xa4, 0xf2: 0x95, 0xf3: 0xa2, 0xf4: 0x93, 0xf5: 0xa7, 0xf6: 0x94, 0xf9: 0x97, 0xfa: 0xa3,
       0xfb: 0x96, 0xfc: 0x81}                  # 바이트 → 글자 번호(램 0xA52D40 표, 도스 코드표 자리)


_PW = None


def cw(ch, kp=True):
    """kp = 한글 문장(부호는 KPUNCT 칸 폭)"""
    global _PW
    W, K = widths(); import kfont
    if kp and ch in kfont.KPMAP:
        if _PW is None: _PW = {c: w for c, _, _, _, w in kfont.punct_cells()}
        return _PW[ch]
    o = LAT.get(ord(ch), ord(ch))
    if o in kfont.PAD_CODES: return W.get(o, 8) + kfont.PAD
    return K if o >= 0x3131 else W.get(o, W.get(0x20, 8))


def line_widths(s):
    out = [0]; toks = tsvesc.tokens(s); ic = tsvesc.icon_chars(toks)
    for i, (k, t) in enumerate(toks):
        if k == 'nl': out.append(0)
        elif k == 'code': pass
        elif i in ic: out[-1] += 20
        else: out[-1] += cw(t)
    return out


PUNCT = ',.!?:;)]}\'"~、。，．！？：；）］｝」』】〉》”’…‥・·～〜♪♥'
_NLT = {'\r\n': '\\n', '\n': '\\N', '\r': '\\R'}


def squeeze(s):
    """전 프로젝트 규칙: «...» → «…» · 문장부호 뒤 공백 삭제(가변폭 글꼴이라 이어진 공백 전부, 아이콘 글자 뒤는 둠)"""
    s = s.replace('...', '…')
    toks = tsvesc.tokens(s); out = []; drop = set(); ic = tsvesc.icon_chars(toks)
    for i, (k, t) in enumerate(toks):
        if k != 'ch' or i in ic: continue
        if t in PUNCT:                                     # 부호 뒤 공백은 이어진 만큼 전부(12-20 하스피 «여기 왤케 넓어» — 영어 원문 «.  » 두 칸이 번역에 186줄 남음 · 가변폭이라 칸 맞춤 아님)
            j = i + 1
            while j < len(toks) and toks[j] == ('ch', ' '): drop.add(j); j += 1
    return ''.join(_NLT[t] if k == 'nl' else t for i, (k, t) in enumerate(toks) if i not in drop)


def load(name):
    d = {}
    for l in list(open(os.path.join(ROOT, 'data', name), encoding='utf-8'))[1:]:
        p = l.rstrip('\n').split('\t'); d[p[0]] = p[2] if len(p) > 2 else ''
    return d


def limits(en):
    g = collections.defaultdict(int)
    for k, s in en.items():
        if s: g[k[:9]] = max(g[k[:9]], max(line_widths(s)))
    return g


def wrap(s, lim):
    """넘치는 줄을 띄어쓰기에서 나눈 TSV 문자열(못 나누면 그대로)"""
    toks = tsvesc.tokens(s); out = []; line = []; w = 0; ic = tsvesc.icon_chars(toks)
    raw = []                                   # (종류, TSV 표기, 폭)
    i = 0
    for ti, (k, t) in enumerate(toks):
        if k == 'nl': raw.append(('nl', {'\r\n': '\\n', '\n': '\\N', '\r': '\\R'}[t], 0))
        elif k == 'code': raw.append(('code', t, 0))
        elif ti in ic: raw.append(('ch', t, 20))
        else: raw.append(('ch', t, cw(t)))
    res = []; cur = []; w = 0
    def flush_line(cur):
        """넘치면 띄어쓰기 자리 중 «긴 쪽 폭이 가장 작은» 곳에서 둘로(고르게) — 그래도 넘치는 쪽은 다시 나눔"""
        tot = sum(x[2] for x in cur)
        if tot <= lim: return [cur]
        best = None; acc = 0
        for j, x in enumerate(cur):
            acc += x[2]
            if x[0] == 'ch' and (x[1] == ' ' or x[1] in PUNCT) and 0 < j + 1 < len(cur) and cur[j + 1][1] != ' ':
                m = max(acc, tot - acc)
                if best is None or m < best[0]: best = (m, j + 1)
        if best is None: return [cur]
        return flush_line(cur[:best[1]]) + flush_line(cur[best[1]:])
    for it in raw + [('nl', None, 0)]:
        if it[0] == 'nl':
            segs = flush_line(cur)
            for n, sg in enumerate(segs):
                res.extend(x[1] for x in sg)
                if n < len(segs) - 1: res.append('\\n')
            if it[1] is not None: res.append(it[1])
            cur = []
        else: cur.append(it)
    return ''.join(res)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    en, ko = load('en_strings.tsv'), load('ko.tsv'); g = limits(en); rows = []
    for k, s in ko.items():
        if not s or k.startswith('T3D0051F4'): continue
        s = squeeze(s); lw = line_widths(s); lim = g[k[:9]]
        if max(lw) > lim:
            ns = wrap(s, lim); rows.append((k, lim, max(lw), max(line_widths(ns)), s, ns))
    with open(os.path.join(ROOT, 'work', 'wrap_report.tsv'), 'w', encoding='utf-8') as o:
        o.write('id\t상자폭\t번역폭\t나눈뒤폭\t번역\t나눈뒤\n')
        for r in rows: o.write('\t'.join(map(str, r)) + '\n')
    print('넘침', len(rows), '나눠도 넘침', sum(1 for r in rows if r[3] > r[1]))
    for r in rows: print(r[0], r[1], r[2], '→', r[3], '|', r[5][:90])
