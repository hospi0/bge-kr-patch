# -*- coding: utf-8 -*-
r"""번역 검사(12-20) — my files/번역/*.tsv 를 원본 my files/tsv 와 대조
  · 줄바꿈 \n 은 먼저 떼고(\x01), 제어 코드 = \<글자 1개><16진·숫자>\ (\p14\ \a33\ \cFFFFFFFF\ \m2\ \P16\ \b1315\ 등)
  · \P16\ ~ \P0|1|2\ 사이·\p16\ 뒤 한 글자 = 단추 아이콘 글꼴 글자 → 영어 검사에서 뺌
  python tools/check_tr.py"""
import glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = re.compile(r'\\[A-Za-z][0-9A-Fa-f]*\\')


def load(folder):
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, '*.tsv'))):
        for i, l in enumerate(open(f, encoding='utf-8-sig').read().split('\n')[1:], 2):
            if not l.strip(): continue
            c = l.split('\t'); out[c[0]] = (c[1], c[2] if len(c) > 2 else '', os.path.basename(f), i)
    return out


def toks(s): return CODE.findall(s.replace('\\n', '\x01'))


def plain(s):
    s = s.replace('\\n', '\x01')
    s = re.sub(r'\\P16\\.*?(?=\\P[0-2]\\|$)', '', s)          # 아이콘 글꼴 구간
    s = re.sub(r'\\p16\\.', '', s)
    return CODE.sub('', s)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    src = {k: v[0] for k, v in load(os.path.join(ROOT, 'my files', 'tsv')).items()}
    tr = load(os.path.join(ROOT, 'my files', '번역'))
    probs = {'빈 번역': [], '코드 다름': [], '줄바꿈 수 다름': [], '영어 남음': []}
    for k, (en, ko, f, i) in tr.items():
        if not ko.strip(): probs['빈 번역'].append(k); continue
        if toks(en) != toks(ko): probs['코드 다름'].append(k)
        if en.count('\\n') != ko.count('\\n'): probs['줄바꿈 수 다름'].append(k)
        if re.search(r'[A-Za-z]{2,}', plain(ko)): probs['영어 남음'].append(k)
    for n, ks in probs.items():
        print('%s %d' % (n, len(ks)))
        for k in ks[:int(sys.argv[1]) if len(sys.argv) > 1 else 6]: print('   %s [%s:%d]\n     EN %s\n     KO %s' % (k, tr[k][2], tr[k][3], src[k][:110], tr[k][1][:110]))
    return probs, src, tr


if __name__ == '__main__':
    main()
