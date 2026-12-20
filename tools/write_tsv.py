# -*- coding: utf-8 -*-
r"""번역용 TSV(12-20) — data/en_strings.tsv 의 고유 영어만 → my files/tsv/bge_NNN.tsv (UTF-8, 머리줄 포함 18 KB 이하)
  열: id · 영어 · 한국어(빈 칸)   · 줄바꿈 = \n · 게임 제어 코드(\p14\ \a33\ \cFFFFFFFF\ 등)는 그대로 둘 것
  빼는 것: 빈 칸 · 같은 영어(첫 id 번역을 함께 씀) · 제작진 명단 txg T3D0051F4(허락 전)
  python tools/write_tsv.py"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMIT = 18 * 1024
SKIP_TXG = {'T3D0051F4'}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    rows = [l.rstrip('\n').split('\t') for l in list(open(os.path.join(ROOT, 'data', 'en_strings.tsv'), encoding='utf-8'))[1:]]
    rows = [r for r in rows if r[2] and not r[3] and r[0][:9] not in SKIP_TXG]
    out = os.path.join(ROOT, 'my files', 'tsv'); os.makedirs(out, exist_ok=True)
    head = 'id\t영어\t한국어\n'; files = []; cur = head
    for r in rows:
        line = '%s\t%s\t\n' % (r[0], r[2])
        if len((cur + line).encode('utf-8')) > LIMIT and cur != head: files.append(cur); cur = head
        cur += line
    if cur != head:
        if files and len((files[-1] + cur[len(head):]).encode('utf-8')) <= LIMIT: files[-1] += cur[len(head):]
        else: files.append(cur)
    for i, t in enumerate(files, 1):
        open(os.path.join(out, 'bge_%03d.tsv' % i), 'w', encoding='utf-8', newline='\n').write(t)
    print('문장 %d · 파일 %d개 · 가장 큰 %d B' % (len(rows), len(files), max(len(t.encode('utf-8')) for t in files)))


if __name__ == '__main__':
    main()
