# -*- coding: utf-8 -*-
r"""영어 글(fd2 91개) 뽑기(12-20) → data/en_strings.tsv
  id = T<txg 키 8자리>_<칸 번호>  · 같은 txg 키는 레벨 묶음마다 같은 내용인지 검사(다르면 멈춤)
  열: id · 처음 나온 파일 · 영어(\r\n → \n 을 «\\n» 으로, 탭 없음) · 같은 영어 첫 id(중복이면)
  python tools/extract.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); import txpack, bigfile


def esc(b):
    s = b.decode('latin-1')
    assert '\t' not in s
    return s.replace('\r\n', '\\n').replace('\n', '\\N').replace('\r', '\\R')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    B = bigfile.Big(); tab = {}; where = {}
    for i, nm in txpack.files('fd2'):
        u, _, _ = txpack.unlzo(B.read(i))
        for keys, tg, prs in txpack.parse(u):
            for t, pr in zip(tg, prs):
                if t is None: continue
                ss = txpack.strings(*pr)
                if t[0] in tab: assert tab[t[0]] == ss, ('같은 txg 키 내용 다름', hex(t[0]), nm)
                else: tab[t[0]] = ss; where[t[0]] = nm
    first = {}; rows = []
    for k in sorted(tab):
        for j, s in enumerate(tab[k]):
            e = esc(s); tid = 'T%08X_%03d' % (k, j)
            dup = first.get(e, '') if e else ''
            if e and e not in first: first[e] = tid
            rows.append((tid, where[k], e, dup))
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    with open(os.path.join(ROOT, 'data', 'en_strings.tsv'), 'w', encoding='utf-8', newline='\n') as o:
        o.write('id\t파일\t영어\t같은영어\n')
        for r in rows: o.write('\t'.join(r) + '\n')
    uniq = [r for r in rows if r[2] and not r[3]]
    print('txg %d · 칸 %d · 빈 칸 %d · 고유 영어 %d · 글자 %d' % (len(tab), len(rows), sum(1 for r in rows if not r[2]), len(uniq), sum(len(r[2]) for r in uniq)))


if __name__ == '__main__':
    main()
