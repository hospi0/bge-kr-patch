# -*- coding: utf-8 -*-
r"""TSV 칸 표기 ↔ 게임 문자열(12-20) — extract.esc 의 반대
  «\n»=CRLF «\N»=LF «\R»=CR · 제어 코드 \<글자><16진>*\ 는 그대로. 겹침 규칙: «\n\…» 처럼 빈 매개변수 코드로도 읽히면 줄바꿈 우선
  (영어 fd2 24만 5천 칸 왕복 0 틀림으로 확정)"""
import re
CODE = re.compile(r'\\[A-Za-z][0-9A-Fa-f]*\\')
NL = {'n': '\r\n', 'N': '\n', 'R': '\r'}


def tokens(s):
    """[(종류, 글)] 종류 = 'code' | 'nl' | 'ch'"""
    out = []; i = 0
    while i < len(s):
        if s[i] == '\\':
            m = CODE.match(s, i)
            if i + 1 < len(s) and s[i + 1] in NL and (not m or m.end() == i + 3):
                out.append(('nl', NL[s[i + 1]])); i += 2; continue
            if m: out.append(('code', m.group())); i = m.end(); continue
        out.append(('ch', s[i])); i += 1
    return out


def dec(s): return ''.join(t for _, t in tokens(s))


def icon_chars(toks):
    r"""아이콘 글꼴로 찍히는 'ch' 토큰 번호 집합(12-20 «\p12\( 먹을거리 아이콘이 한글 부호로» 고침)
       \pN\(N≠0) = 다음 글자 하나(\aNN\ 가 오면 그 코드가 글자 → 소진, \bNN\ 은 안 소진) · \PN\ = N 이 0·1·2 가 아니면 구간 시작, 0·1·2 면 끝"""
    out = set(); one = False; span = False
    for i, (k, t) in enumerate(toks):
        if k == 'code':
            m = re.fullmatch(r'\\([pPa])([0-9A-Fa-f]*)\\', t)
            if not m: continue
            c, n = m.groups()
            if c == 'p': one = n not in ('', '0')
            elif c == 'P': span = n not in ('', '0', '1', '2')
            else: one = False
        elif k == 'ch' and (one or span):
            out.add(i); one = False
        elif k == 'ch' and i and toks[i - 1] == ('ch', '\\'):      # «\-\» 처럼 글자 아닌 제어 코드 안 글자(한글 부호로 바꾸면 코드가 깨짐)
            out.add(i)
    return out
