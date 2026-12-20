# -*- coding: utf-8 -*-
r"""번역 합치기(12-20) — my files/번역/*.tsv(하스피 번역, 손대지 않음) → data/ko.tsv
  ① 용어 통일(한글이 든 줄만, 외계어 구절 속 영문은 그대로 — 영문 낱말 바로 옆이면 안 바꿈):
     IRIS→아이리스 · 페이'지→페이지 · 샤우니→쇼니 · DomZ/DOMZ→돔즈 · Mdisk/MDISK→M디스크 · 마마고 차고→마마고 정비소
     힐리안들/힐리안 모두/힐리스 사람들→힐리스인… · 그 밖 힐리안(형용사)→힐리스
  ② data/ko_fix.tsv(id·한국어) 손 고침이 있으면 그 줄을 통째로 덮음(말투 등)
  python tools/merge_tr.py"""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); import check_tr as C

LAT = r'(?<![A-Za-z\'])'; LATE = r'(?![A-Za-z])'


def alien_near(s, m):
    """외계어 구절 속인지 — 앞뒤 낱말이 영문"""
    pre = s[:m.start()].rstrip(' '); post = s[m.end():].lstrip(' ')
    return bool(re.search(r'[A-Za-z]$', pre)) or bool(re.match(r'[A-Za-z]', post))


def sub_word(s, pat, rep):
    out = []; last = 0
    for m in re.finditer(pat, s):
        if alien_near(s, m): continue
        out.append(s[last:m.start()] + rep); last = m.end()
    return ''.join(out) + s[last:]


def unify(ko):
    if not re.search('[가-힣]', ko): return ko
    ko = ko.replace('\\n', '\x01')                        # 줄바꿈 \n 의 n 을 영문으로 보지 않게
    ko = sub_word(ko, LAT + r'IRIS' + LATE, '아이리스')
    ko = sub_word(ko, LAT + r'(?:DomZ|DOMZ)' + LATE, '돔즈')
    ko = sub_word(ko, LAT + r'(?:Mdisk|MDISK|MDisk)' + LATE, 'M디스크')
    ko = ko.replace("페이'지", '페이지').replace('샤우니', '쇼니').replace('마마고 차고', '마마고 정비소')
    ko = re.sub(r'힐리안(들|\s모두)', r'힐리스인\1', ko).replace('힐리스 사람들', '힐리스인들').replace('힐리안', '힐리스')
    return ko.replace('\x01', '\\n')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    tr = C.load(os.path.join(ROOT, 'my files', '번역'))
    fix = {}
    fp = os.path.join(ROOT, 'data', 'ko_fix.tsv')
    if os.path.exists(fp):
        for l in list(open(fp, encoding='utf-8'))[1:]:
            c = l.rstrip('\n').split('\t')
            if len(c) >= 2 and c[0]: fix[c[0]] = c[1]
    n = 0; rows = []
    for k in sorted(tr):
        en, ko = tr[k][0], tr[k][1]
        new = fix.get(k, unify(ko))
        n += new != ko; rows.append((k, en, new))
    with open(os.path.join(ROOT, 'data', 'ko.tsv'), 'w', encoding='utf-8', newline='\n') as o:
        o.write('id\t영어\t한국어\n')
        for r in rows: o.write('\t'.join(r) + '\n')
    print('줄 %d · 바뀐 줄 %d · 손 고침 %d' % (len(rows), n, len(fix)))


if __name__ == '__main__':
    main()
