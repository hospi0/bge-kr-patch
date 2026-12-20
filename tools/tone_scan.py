# -*- coding: utf-8 -*-
r"""말투 검사(12-20) — 장면(txg) 안 같은 화자 코드(\aNN\, \m15\ 로 나뉜 조각마다)끼리 말투(합쇼·해요·반말) 다수결 → 소수 말투 조각 목록
  python tools/tone_scan.py → work/tone_flags.tsv"""
import collections, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); import check_tr as C


def segs(s):
    """[(화자코드, 조각글)] — \m15\ 로 나뉜 말 조각마다 앞의 \aNN\ """
    out = []
    for part in s.split('\\m15\\'):
        m = re.search(r'\\a(\d+)\\', part)
        out.append((m.group(1) if m else None, part))
    return out


def tone(t):
    t = re.sub(r'\\[A-Za-z][0-9A-Fa-f]*\\|\\n', ' ', t); c = collections.Counter()
    for sg in re.split(r'[.!?…~]+', t):
        sg = sg.strip(' "\'()')
        if not re.search('[가-힣]{2,}$', sg): continue
        if re.search(r'(습니다|습니까|십시오|입니다|입니까|니다|니까|시오)$', sg): c['합쇼'] += 1
        elif re.search(r'(요|죠|세요)$', sg): c['해요'] += 1
        elif re.search(r'(다|어|아|야|지|냐|라|자|게|군|네|해|니|래|걸|까|마|구나|거든|는데|잖아|던데|가|나)$', sg): c['반말'] += 1
    return c


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    tr = C.load(os.path.join(ROOT, 'my files', '번역')); src = {k: v[0] for k, v in C.load(os.path.join(ROOT, 'my files', 'tsv')).items()}
    grp = collections.defaultdict(list)
    for k, (en, ko, f, i) in tr.items():
        es, ks = segs(en), segs(ko)
        if len(es) != len(ks): continue
        for j, ((a, e), (_, kk)) in enumerate(zip(es, ks)):
            if a: grp[(k[:9], a)].append((k, j, e, kk, tone(kk)))
    flags = []
    for g, items in grp.items():
        tot = collections.Counter()
        for it in items: tot += it[4]
        if sum(tot.values()) < 4: continue
        major, mn = tot.most_common(1)[0]
        if mn < 0.6 * sum(tot.values()): continue
        for k, j, e, kk, t in items:
            if t and t.most_common(1)[0][0] != major: flags.append((k, j, g[1], major, '/'.join('%s%d' % x for x in t.items()), e, kk))
    with open(os.path.join(ROOT, 'work', 'tone_flags.tsv'), 'w', encoding='utf-8', newline='\n') as o:
        o.write('id\t조각\t화자\t장면 다수\t이 조각\t영어\t한국어\n')
        for r in flags: o.write('\t'.join(map(str, r)) + '\n')
    print('장면·화자 묶음 %d · 튀는 조각 %d' % (len(grp), len(flags)))
    for r in flags[:30]: print(r[0], r[2], r[3], r[4], '|', r[5][-60:].replace('\\n', ' '), '||', r[6][-60:].replace('\\n', ' '))


if __name__ == '__main__':
    main()
