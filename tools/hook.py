# -*- coding: utf-8 -*-
r"""SLUS_207.63 한글 훅(12-20)
  글 인코딩: 한글 j번째(kfont.layout 순서) → 바이트 (0x80 + j//96, 0xA0 + j%96)
  글자 기록 번호(12비트, 비트 8~11 은 원래 빈 칸): c(j) = ((j//192)+1)<<8 | (0x40 + j%192) — 낮은 바이트 0x40~0xFF(공백·제어 값과 안 겹침)
  ① 0x16DB88 변환: 앞·뒤 바이트면 기록 = TAB[j](c | 장 글꼴 번호<<12) | s1, s3 한 칸 더, 글꼴 OR(0x16DBDC) 건너뜀
  ② 기록→칸 6곳: c ≥ 0x100 이면 칸 주소 = KT + (c−0x100)×16 (원래 식 «글꼴 + 오프셋 + 0xC» 에 맞춰 오프셋 = KB + c×16 − 글꼴)
  ③ 덩어리(코드·TAB·KT)는 빈 적재 구역(머리표 2번, 0xBE1800)에 · 힙 시작(InitHeap 0x1001BC, _end 함수 0x100014, sbrk 끝 자료 0x70FCE4) 올림
  python tools/hook.py → work/build/SLUS_207.63 + 디스어셈 확인"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import kfont, kcache
from mips import Asm, j_word, hi_lo

SRC = os.path.join(ROOT, 'work', 'disc', 'SLUS_207.63')
OUT = os.path.join(ROOT, 'work', 'build', 'SLUS_207.63')
BASE = 0xC0000            # 12-20 실행 자리(램 0x98000~0x100000 = 모든 스테이트에서 0) — 힙을 밀지 않음
LOAD = 0xBE1800           # 실행 파일 적재 자리(머리표 2번 빈 적재) → 진입점 복사 코드가 BASE 로 옮김
ENTRY0 = 0x100044         # 원래 진입점
# 12-20 로딩 화면 깨짐: 덩어리가 힙 시작을 +127 KB 밀어, 로딩 중 엔진이 계속 올리는 «풀린 옛 글꼴 장»(원래 게임 동작) 자리가 덮임 → 힙은 원본 그대로
O_TAB, O_KT = 0x1000, 0x4000
NTAB = 32 * 96
# 12-20 글자 캐시(kcache): 덩어리 자료 자리
NJ = 1024                                          # 한글 번호 j 상한(941)
O_MAP, O_SJ, O_ST, O_SO, O_VAR, O_GLY = 0x4900, 0x5100, 0x5200, 0x5400, 0x5600, 0x5700
NP = 12                                            # 12-20 한글 부호 0xB1~0xBC → 기록 0x680+k (j = NJ+k) → KT 칸 NS+1+k(글꼴 무관)
PCODE = 0x680
V_NPTR, V_PTR, V_GEN, V_LAST, V_LSET = 0, 4, 0x14, 0x18, 0x1C   # O_VAR 안
SCAN_LO, SCAN_HI = 0x100000, 0x2000000
TH_HI = 0x08C9                                     # 다시 찾기 간격 ≈ 0.5초(EE 294.9 MHz Count, 위 16비트)
USE_1024 = False          # 훅 ⑦(높이 1024 예외) — 12-20 B안에서 끔
USE_REDUCE_SKIP = False   # 훅 ⑧(VRAM 줄이기 예외) — 다른 텍스처를 줄이게 만드는 폭탄(하스피 12-20) → 쓰지 않음
KT_N = 0x600                                      # c − 0x100 < 0x600


def code(j): return (((j // 192) + 1) << 8) | (0x40 + j % 192)


def enc(j): return bytes([0x80 + j // 96, 0xA0 + j % 96])


def stubs():
    a = Asm(BASE); KT = BASE + O_KT; KB = (KT - 0x1000 - 0xC) & 0xFFFFFFFF; TAB = BASE + O_TAB
    sites = []

    def lo_idx(src, dst):
        """원래 식: dst = (src < 0x20 ? 0 : src − 0x20) << 4 — at 사용"""
        assert src != dst, '지연 슬롯 move 가 src 를 지움'; n = 'z%d' % len(a.w)
        a.sltiu('at', src, 0x20); a.bnez('at', n); a.move(dst, 'zero'); a.addiu(dst, src, -0x20); a.label(n); a.sll(dst, dst, 4)

    def hi_off(c, font, dst):
        """dst = KB + c×16 − font (c 레지스터 망가짐) — 12-20: 먼저 CG 가 c(한글 기록 번호)를 캐시 칸(0x100+칸)으로 바꿈"""
        assert c == 'v1'
        a.addiu('sp', 'sp', -16); a.sd('ra', 0, 'sp'); a.bal('CG'); a.nop(); a.ld('ra', 0, 'sp'); a.addiu('sp', 'sp', 16)
        a.sll(c, c, 4); a.subu(c, c, font); h, l = hi_lo(KB); a.lui(dst if dst != c else 'at', h)
        t = dst if dst != c else 'at'; a.addiu(t, t, l); a.addu(dst, c, t)

    # ① 변환 0x16DB88
    sites.append((0x16DB88, a.pc))
    a.lbu('a0', 0, 's3'); a.addiu('v1', 'a0', -0x80); a.sltiu('v1', 'v1', 0x20); a.beqz('v1', 'c_orig'); a.nop()
    a.lbu('v1', 1, 's3'); a.addiu('v1', 'v1', -0xA0); a.sltiu('at', 'v1', 0x60); a.beqz('at', 'c_orig'); a.nop()
    a.addiu('a0', 'a0', -0x80); a.sll('at', 'a0', 6); a.sll('a0', 'a0', 5); a.addu('a0', 'a0', 'at'); a.addu('a0', 'a0', 'v1')
    a.sll('a0', 'a0', 2); h, l = hi_lo(TAB); a.lui('at', h); a.addu('at', 'at', 'a0'); a.lw('v1', l, 'at')
    a.or_('v1', 's1', 'v1'); a.sw('v1', 0, 's4'); a.addiu('s3', 's3', 1); a.j(0x16DBE8); a.nop()
    a.label('c_orig')
    # 한글 문장 부호(0xB1~0xBC, kfont.KPUNCT)는 본문 글꼴(0번)에만 있음 → 글꼴 OR 건너뜀(12-20 «- 필름 롤» 다른 글꼴에서 엉뚱한 글자)
    a.addiu('v1', 'a0', -0xB1); a.sltiu('v1', 'v1', 0x0C); a.beqz('v1', 'c_norm'); a.nop()
    # 12-20 «W4K9»(다른 글꼴 대사에서 부호 칸 UV 를 그 글꼴 표에서 읽음) → 한글처럼 KT 로: 기록 = 0x680 + (바이트−0xB1)
    a.addiu('v1', 'a0', PCODE - 0xB1)
    a.or_('v1', 's1', 'v1'); a.sw('v1', 0, 's4'); a.j(0x16DBE8); a.nop()
    a.label('c_norm')
    a.lui('v1', 0xA5); a.addiu('v1', 'v1', 0x2D40); a.sll('a0', 'a0', 2); a.addu('v1', 'v1', 'a0'); a.lw('v1', 0, 'v1')
    a.or_('v1', 's1', 'v1'); a.j(0x16DBD4); a.sw('v1', 0, 's4')

    # ② S1 렌더러 0x14ACB8: 기록 (s2) · 글꼴 lw (s7) · 결과 a1 → 0x14ACD8
    sites.append((0x14ACB8, a.pc))
    a.lw('v1', 0, 's2'); a.andi('v1', 'v1', 0xFFF); a.sltiu('v0', 'v1', 0x100); a.bnez('v0', 's1_lo'); a.nop()
    a.lw('v0', 0, 's7'); hi_off('v1', 'v0', 'a1'); a.j(0x14ACD8); a.nop()
    a.label('s1_lo'); lo_idx('v1', 'a1'); a.j(0x14ACD8); a.nop()

    # S2 0x1690C0: 기록 0x18(s5) · 글꼴 a0 · 결과 v0(×16) · 0x1690D4·D8 대신 실행 → 0x1690E0
    sites.append((0x1690C0, a.pc))
    a.lhu('v1', 0x18, 's5'); a.andi('v1', 'v1', 0xFFF); a.sltiu('v0', 'v1', 0x100); a.bnez('v0', 's2_lo'); a.nop()
    hi_off('v1', 'a0', 'v0'); a.b('s2_back'); a.nop()
    a.label('s2_lo'); lo_idx('v1', 'v0')
    a.label('s2_back'); a.sw('s2', 0x2C, 's5'); a.addu('v1', 'a1', 'sp'); a.j(0x1690E0); a.nop()

    # S3 0x169258: t0 = 기록 (s3) · 글꼴 a1 · 결과 v1 → 0x169274
    sites.append((0x169258, a.pc))
    a.lw('t0', 0, 's3'); a.andi('v1', 't0', 0xFFF); a.sltiu('v0', 'v1', 0x100); a.bnez('v0', 's3_lo'); a.nop()
    hi_off('v1', 'a1', 'v0'); a.move('v1', 'v0'); a.j(0x169274); a.nop()
    a.label('s3_lo'); lo_idx('v1', 'v0'); a.j(0x169274); a.move('v1', 'v0')

    # S4 0x177200: 기록 (s3) · 글꼴 lw 0x524(s0) · 결과 a1 → 0x177218 (v0 건드리지 않음)
    sites.append((0x177200, a.pc))
    a.lhu('v1', 0, 's3'); a.andi('v1', 'v1', 0xFFF); a.sltiu('at', 'v1', 0x100); a.bnez('at', 's4_lo'); a.nop()
    a.lw('a0', 0x524, 's0'); hi_off('v1', 'a0', 'a1'); a.j(0x177218); a.nop()
    a.label('s4_lo'); lo_idx('v1', 'a1'); a.j(0x177218); a.nop()

    # S5 0x16F380 / S6 0x16F4C4: 기록 (s1) · 글꼴 a2 · 결과 v0 → 0x16F398 / 0x16F4DC
    for n, (site, back) in enumerate(((0x16F380, 0x16F398), (0x16F4C4, 0x16F4DC))):
        sites.append((site, a.pc)); L = 's%d_lo' % (5 + n)
        a.lhu('v1', 0, 's1'); a.andi('v1', 'v1', 0xFFF); a.sltiu('v0', 'v1', 0x100); a.bnez('v0', L); a.nop()
        hi_off('v1', 'a2', 'v0'); a.j(back); a.nop()
        a.label(L); lo_idx('v1', 'v0'); a.j(back); a.nop()
    # ⑤ 글꼴 바꾸기 0x16F890 의 세 고리: 한글 기록(번호 비트 8~11 ≠ 0)은 장 글꼴을 지키려고 건너뜀(12-20 메인 메뉴 글자 바뀜)
    sites.append((0x16F920, a.pc))                          # 전부: (기록 & a3) | a2
    a.label('fa'); a.lw('a1', 0, 'v1'); a.andi('at', 'a1', 0xF00); a.bnez('at', 'fa_n'); a.nop()
    a.andi('at', 'a1', 0xFF); a.addiu('at', 'at', -0xB1); a.sltiu('at', 'at', 0x0C); a.bnez('at', 'fa_n'); a.nop()
    a.and_('a1', 'a1', 'a3'); a.or_('a1', 'a1', 'a2'); a.sw('a1', 0, 'v1')
    a.label('fa_n'); a.addiu('v1', 'v1', 0x10); a.sltu('a1', 'v1', 'a0'); a.bnez('a1', 'fa'); a.nop(); a.j(0x16FA08); a.nop()
    sites.append((0x16F978, a.pc))                          # 글꼴 == s0 인 것만
    a.label('fb'); a.lw('t1', 0, 'v1'); a.andi('at', 't1', 0xF00); a.bnez('at', 'fb_n'); a.and_('a1', 't1', 't0')
    a.andi('at', 't1', 0xFF); a.addiu('at', 'at', -0xB1); a.sltiu('at', 'at', 0x0C); a.bnez('at', 'fb_n'); a.nop()
    a.bne('a1', 's0', 'fb_n'); a.and_('a1', 't1', 'a3'); a.or_('a1', 'a1', 'a2'); a.sw('a1', 0, 'v1')
    a.label('fb_n'); a.addiu('v1', 'v1', 0x10); a.sltu('a1', 'v1', 'a0'); a.bnez('a1', 'fb'); a.nop(); a.j(0x16FA08); a.nop()
    sites.append((0x16F9D8, a.pc))                          # 글꼴 != s0−0x100 인 것만
    a.label('fc'); a.lw('t2', 0, 'v1'); a.andi('at', 't2', 0xF00); a.bnez('at', 'fc_n'); a.and_('a1', 't2', 't1')
    a.andi('at', 't2', 0xFF); a.addiu('at', 'at', -0xB1); a.sltiu('at', 'at', 0x0C); a.bnez('at', 'fc_n'); a.nop()
    a.beq('a1', 't0', 'fc_n'); a.and_('a1', 't2', 'a3'); a.or_('a1', 'a1', 'a2'); a.sw('a1', 0, 'v1')
    a.label('fc_n'); a.addiu('v1', 'v1', 0x10); a.sltu('a1', 'v1', 'a0'); a.bnez('a1', 'fc'); a.nop(); a.j(0x16FA08); a.nop()

    # ⑥ 글자 수 세기 0x16DDB0 의 보통 글자 갈래(0x16DE40 s1+1·s0+1): 한글 2바이트는 한 글자(12-20 마지막 줄 가운데 맞춤 어긋남)
    sites.append((0x16DE40, a.pc))
    a.lbu('at', 0, 's1'); a.addiu('at', 'at', -0x80); a.sltiu('at', 'at', 0x20); a.beqz('at', 'cn1'); a.nop()
    a.lbu('at', 1, 's1'); a.addiu('at', 'at', -0xA0); a.sltiu('at', 'at', 0x60); a.beqz('at', 'cn1'); a.nop()
    a.addiu('s1', 's1', 1)
    a.label('cn1'); a.addiu('s1', 's1', 1); a.addiu('s0', 's0', 1); a.j(0x16DE48); a.nop()
    # ⑦ 텍스처 목표 크기 0x156BC0 의 높이 최대값 자르기(0x156C28~0x156C38): 원래 512×1024·4비트(한글 본문 글꼴)만 1024 그대로
    #    (12-20 t6: 설정 +0x424 최대 512 로 높이를 잘라 줄을 건너뛴 512×512 로 올림 → i 점 사라짐)
    if USE_1024: sites.append((0x156C28, a.pc))
    a.lhu('v0', 6, 's0'); a.slt('at', 's2', 'v0'); a.beqz('at', 'mx_ok'); a.nop()
    a.addiu('at', 'zero', 0x400); a.bne('v0', 'at', 'mx_cut'); a.nop()
    a.lhu('v0', 4, 's4'); a.addiu('at', 'zero', 0x200); a.bne('v0', 'at', 'mx_cut'); a.nop()
    a.lbu('v0', 0x10, 's4'); a.addiu('at', 'zero', 4); a.beq('v0', 'at', 'mx_ok'); a.nop()
    a.label('mx_cut'); a.sh('s2', 6, 's0')
    a.label('mx_ok'); a.j(0x156C3C); a.nop()
    # ⑧ VRAM 모자랄 때 줄이기 고리(0x151E78): 원본 8비트(팔레트) 텍스처와 한글 본문 글꼴(4비트·높이 1024)은 건너뜀
    #    (12-20 t21·t22: 아이콘 8비트 256→128 로 줄며 단추 아이콘이 깨짐 · VRAM 텍스처 칸 0xC4000 중 원본 약 675 KB 사용)
    if USE_REDUCE_SKIP: sites.append((0x151E78, a.pc))
    a.lbu('v1', 0x10, 's6'); a.addiu('at', 'zero', 8); a.beq('v1', 'at', 'rd_skip'); a.nop()
    a.addiu('at', 'zero', 4); a.bne('v1', 'at', 'rd_norm'); a.nop()
    a.lhu('v1', 0xE, 's6'); a.addiu('at', 'zero', 0x400); a.beq('v1', 'at', 'rd_skip'); a.nop()
    a.label('rd_norm'); a.lhu('v1', 0x74, 's6'); a.andi('v1', 'v1', 7); a.bne('v1', 's2', 'rd_skip'); a.nop()
    a.j(0x151E88); a.lui('v1', 0x70)
    a.label('rd_skip'); a.j(0x151F40); a.nop()
    cg(a)
    code_b = a.bytes(); assert len(code_b) <= O_TAB, hex(len(code_b))
    return code_b, sites


def cg(a):
    """CG: v1 = 한글 기록 번호(0x100~) → v1 = 0x100 + 캐시 칸(못 쓰면 0x100+NS 빈 칸) · v1 말고 전부 보존"""
    K = kcache; VAR = BASE + O_VAR; MW = [struct.unpack_from('<I', K.MARK, 0)[0], struct.unpack_from('<I', K.MARK, 4)[0], struct.unpack_from('<I', K.MARK2, 0)[0]]
    regs = ['a0', 'a1', 'a2', 'a3', 't0', 't1', 't2', 't3', 't4', 't5', 'v0', 'ra']
    a.label('CG'); a.addiu('sp', 'sp', -0x60)
    for i, r in enumerate(regs): a.sd(r, 8 * i, 'sp')
    # j = ((c>>8)−1)×192 + (c&0xFF) − 0x40
    a.srl('a0', 'v1', 8); a.addiu('a0', 'a0', -1); a.sll('a1', 'a0', 7); a.sll('a0', 'a0', 6); a.addu('a0', 'a0', 'a1')
    a.andi('a1', 'v1', 0xFF); a.addu('a0', 'a0', 'a1'); a.addiu('a0', 'a0', -0x40)
    a.addiu('a1', 'a0', -NJ); a.sltiu('at', 'a1', NP); a.beqz('at', 'cg_nop'); a.nop()      # 한글 부호 = 고정 칸
    a.addiu('v1', 'a1', 0x100 + K.NS + 1); a.b('cg_ret'); a.nop()
    a.label('cg_nop')
    a.sltiu('at', 'a0', NJ); a.beqz('at', 'cg_blank'); a.nop()
    a.mfc0('t0', 9)                                                   # 지금 시각
    a.li32('t1', VAR)
    # 장 확인: 찾은 장이 있고 그 세대 값 칸 == GEN
    a.lw('a1', V_NPTR, 't1'); a.beqz('a1', 'cg_rescan'); a.nop()
    a.lw('a2', V_PTR, 't1'); a.lw('a3', K.SOFF, 'a2'); a.lw('a1', V_GEN, 't1'); a.bne('a3', 'a1', 'cg_rescan'); a.nop()
    a.lw('a3', K.MOFF1, 'a2'); a.li32('a1', MW[0]); a.bne('a3', 'a1', 'cg_rescan'); a.nop()
    a.label('cg_look')
    a.li32('t2', BASE + O_MAP); a.sll('a1', 'a0', 1); a.addu('t3', 't2', 'a1'); a.lhu('v0', 0, 't3')
    a.beqz('v0', 'cg_miss'); a.nop()
    a.addiu('v0', 'v0', -1)
    a.label('cg_hit')                                                  # v0 = 칸 → 쓴 시각 기록
    a.li32('t2', BASE + O_ST); a.sll('a1', 'v0', 2); a.addu('a1', 't2', 'a1'); a.sw('t0', 0, 'a1')
    a.addiu('v1', 'v0', 0x100); a.b('cg_ret'); a.nop()
    a.label('cg_blank'); a.addiu('v1', 'zero', 0x100 + K.NS)
    a.label('cg_ret')
    for i, r in enumerate(regs): a.ld(r, 8 * i, 'sp')
    a.jr('ra'); a.addiu('sp', 'sp', 0x60)

    # 다시 찾기(0.5초에 한 번까지) — 캐시 비우고 램 전체에서 표식 두 줄 검색
    a.label('cg_rescan')
    a.lw('a3', V_LSET, 't1'); a.beqz('a3', 'cg_scan'); a.nop()
    a.lw('a1', V_LAST, 't1'); a.subu('a1', 't0', 'a1'); a.lui('a2', TH_HI); a.sltu('at', 'a1', 'a2'); a.bnez('at', 'cg_blank'); a.nop()
    a.label('cg_scan')
    a.sw('t0', V_LAST, 't1'); a.addiu('a1', 'zero', 1); a.sw('a1', V_LSET, 't1')
    a.li32('a1', BASE + O_MAP); a.li32('a2', BASE + O_ST)               # MAP·SJ 비움(O_MAP~O_ST)
    a.label('cg_clr'); a.sw('zero', 0, 'a1'); a.addiu('a1', 'a1', 4); a.bne('a1', 'a2', 'cg_clr'); a.nop()
    a.lw('a1', V_GEN, 't1'); a.addiu('a1', 'a1', 1); a.andi('a1', 'a1', 0xFFFF); a.bnez('a1', 'cg_g'); a.nop(); a.addiu('a1', 'zero', 1)
    a.label('cg_g'); a.lui('at', 0x4B52); a.or_('a1', 'a1', 'at')       # 세대 값 = 0x4B52xxxx(재사용된 램의 흔한 값과 안 겹치게)
    a.sw('a1', V_GEN, 't1'); a.sw('zero', V_NPTR, 't1')
    a.li32('t2', MW[0]); a.li32('t3', MW[1]); a.li32('t4', MW[2])
    a.li32('a2', SCAN_LO); a.li32('a3', SCAN_HI)
    a.label('cg_sl'); a.lw('a1', 0, 'a2'); a.bne('a1', 't2', 'cg_sn'); a.nop()
    a.lw('a1', 4, 'a2'); a.bne('a1', 't3', 'cg_sn'); a.nop()
    a.lw('a1', K.MOFF2 - K.MOFF1, 'a2'); a.bne('a1', 't4', 'cg_sn'); a.nop()
    a.lw('a1', V_NPTR, 't1'); a.sltiu('at', 'a1', 4); a.beqz('at', 'cg_sn'); a.nop()
    a.addiu('v0', 'a2', -K.MOFF1); a.lui('at', 0x2000); a.or_('v0', 'v0', 'at')     # 비캐시 주소(DMA 가 읽는 램에 바로)
    a.sll('t5', 'a1', 2); a.addu('t5', 't5', 't1'); a.sw('v0', V_PTR, 't5'); a.addiu('a1', 'a1', 1); a.sw('a1', V_NPTR, 't1')
    a.lw('a1', V_GEN, 't1'); a.sw('a1', K.SOFF, 'v0')
    a.label('cg_sn'); a.addiu('a2', 'a2', 16); a.bne('a2', 'a3', 'cg_sl'); a.nop()
    a.lw('a1', V_NPTR, 't1'); a.beqz('a1', 'cg_blank'); a.nop()
    a.b('cg_look'); a.nop()

    # 없음 → 빈 칸, 없으면 가장 오래 안 쓴 칸
    a.label('cg_miss')
    a.li32('t2', BASE + O_SJ); a.li32('t3', BASE + O_ST); a.move('a1', 'zero'); a.move('a2', 'zero'); a.move('a3', 'zero')
    a.label('cg_vl'); a.sll('at', 'a1', 1); a.addu('at', 't2', 'at'); a.lhu('t4', 0, 'at'); a.beqz('t4', 'cg_vset'); a.nop()
    a.sll('at', 'a1', 2); a.addu('at', 't3', 'at'); a.lw('t4', 0, 'at'); a.subu('t4', 't0', 't4'); a.sltu('at', 'a3', 't4'); a.beqz('at', 'cg_vn'); a.nop()
    a.move('a3', 't4'); a.move('a2', 'a1')
    a.label('cg_vn'); a.addiu('a1', 'a1', 1); a.sltiu('at', 'a1', K.NS); a.bnez('at', 'cg_vl'); a.nop()
    a.move('a1', 'a2')                                                 # 쫓아낼 칸 → 옛 글자 MAP 지움
    a.sll('at', 'a1', 1); a.addu('at', 't2', 'at'); a.lhu('t4', 0, 'at'); a.addiu('t4', 't4', -1)
    a.li32('t5', BASE + O_MAP); a.sll('t4', 't4', 1); a.addu('t4', 't5', 't4'); a.sh('zero', 0, 't4')
    a.label('cg_vset')                                                 # a1 = 칸: MAP[j] = 칸+1 · SJ[칸] = j+1
    a.li32('t5', BASE + O_MAP); a.sll('at', 'a0', 1); a.addu('at', 't5', 'at'); a.addiu('t4', 'a1', 1); a.sh('t4', 0, 'at')
    a.sll('at', 'a1', 1); a.addu('at', 't2', 'at'); a.addiu('t4', 'a0', 1); a.sh('t4', 0, 'at')
    a.move('v0', 'a1')
    a.li32('t5', BASE + O_SO); a.sll('at', 'a1', 2); a.addu('at', 't5', 'at'); a.lw('t5', 0, 'at')      # 칸 바이트 위치
    a.sll('t2', 'a0', 7); a.sll('t3', 'a0', 4); a.subu('t2', 't2', 't3'); a.li32('t3', BASE + O_GLY); a.addu('t2', 't3', 't2')   # 그림 = GLY + j×112
    a.lw('a2', V_NPTR, 't1'); a.move('a3', 'zero')
    a.label('cg_pl'); a.beq('a3', 'a2', 'cg_hit'); a.nop()
    a.sll('at', 'a3', 2); a.addu('at', 't1', 'at'); a.lw('t3', V_PTR, 'at')
    a.lw('t4', K.SOFF, 't3'); a.lw('at', V_GEN, 't1'); a.bne('t4', 'at', 'cg_pn'); a.nop()
    a.lw('t4', K.MOFF1, 't3'); a.li32('at', MW[0]); a.bne('t4', 'at', 'cg_pn'); a.nop()        # 표식도 그대로인지
    a.addu('t3', 't3', 't5'); a.move('t4', 't2'); a.addiu('a1', 'zero', K.CH)
    a.label('cg_rl')
    for k in range(K.CW // 2): a.lbu('at', k, 't4'); a.sb('at', k, 't3')
    a.addiu('t4', 't4', K.CW // 2); a.addiu('t3', 't3', K.ROWB); a.addiu('a1', 'a1', -1); a.bnez('a1', 'cg_rl'); a.nop()
    a.label('cg_pn'); a.addiu('a3', 'a3', 1); a.b('cg_pl'); a.nop()


def blob(lay):
    code_b, sites = stubs()
    tab = bytearray(4 * NTAB)
    for j, (c, pi, x, y, w, h) in enumerate(lay):
        struct.pack_into('<I', tab, 4 * j, code(j) | (kfont.PAGES[pi][1] << 12))
    assert len(lay) <= NJ and kcache.NS + 1 + NP <= (O_MAP - O_KT) // 16 and len(kcache.uv_table()) == kcache.NS + 1 + NP and kcache.NS * 2 <= O_ST - O_SJ and kcache.NS * 4 <= O_SO - O_ST
    b = bytearray(O_GLY); b[:len(code_b)] = code_b; b[O_TAB:O_TAB + len(tab)] = tab
    for s, uv in enumerate(kcache.uv_table()): struct.pack_into('<4f', b, O_KT + 16 * s, *uv)      # 칸 순서 u0 u1 v0 v1(t6 스테이트 확인)
    for s in range(kcache.NS): struct.pack_into('<I', b, O_SO + 4 * s, kcache.slot_off(s))
    b += kcache.glyph_blob(lay)
    return bytes(b), sites


def patch(lay):
    D = bytearray(open(SRC, 'rb').read())
    ph = struct.unpack_from('<I', D, 0x1C)[0]
    segs = [struct.unpack_from('<8I', D, ph + 32 * i) for i in range(struct.unpack_from('<H', D, 0x2C)[0])]
    t, off, va, pa, fs, ms, fl, al = segs[0]
    def v2f(v): assert va <= v < va + fs; return off + v - va
    B, sites = blob(lay)
    for site, stub in sites:
        o = v2f(site); D[o:o + 8] = j_word(site, stub) + b'\0\0\0\0'
    # ⑨ 제목 대문자 바꾸기 0x16EFD8 고리(글자 기록 아래 8비트 0x61~0x7A → −0x20): 한글 기록(비트 8~11)은 건너뛰게 0xFF→0xFFF
    #    (12-20 하스피 인벤토리 제목 «카메라»→«카메니»: 라 기록 0x1?66 아래 바이트가 소문자 범위)
    o = v2f(0x16EFDC); assert struct.unpack_from('<I', D, o)[0] == 0x308800FF; struct.pack_into('<I', D, o, 0x30880FFF)
    assert BASE + len(B) <= 0x100000, hex(BASE + len(B))
    # 진입점 복사 코드(LOAD + len(B)): 덩어리를 BASE 로 옮기고 캐시 비우고 원래 진입점으로(crt0 이 레지스터를 다 지우므로 보존 안 함)
    st = Asm(LOAD + len(B))
    st.li32('t0', LOAD); st.li32('t1', BASE); st.li32('t2', BASE + len(B))
    st.label('cp'); st.lw('t3', 0, 't0'); st.sw('t3', 0, 't1'); st.addiu('t0', 't0', 4); st.addiu('t1', 't1', 4); st.bne('t1', 't2', 'cp'); st.nop()
    st.addiu('v1', 'zero', 0x64); st.move('a0', 'zero'); st.w.append(0x0000000C)       # FlushCache(0) 데이터 캐시 쓰기
    st.addiu('v1', 'zero', 0x64); st.addiu('a0', 'zero', 2); st.w.append(0x0000000C)   # FlushCache(2) 명령 캐시 비움
    st.j(ENTRY0); st.nop()
    SB = st.bytes(); assert len(B) % 4 == 0
    assert struct.unpack_from('<I', D, 0x18)[0] == ENTRY0; struct.pack_into('<I', D, 0x18, LOAD + len(B))
    # 힙(InitHeap·_end·sbrk)은 원본 그대로 — 적재 자리 LOAD 는 복사 뒤 힙이 써도 됨
    for lui_at, reg in ((0x1001BC, 4), (0x100014, 2)):
        o = v2f(lui_at); assert struct.unpack_from('<I', D, o)[0] == (0x0F << 26) | (reg << 16) | 0xBE
    o = v2f(0x70FCE4); assert struct.unpack_from('<I', D, o)[0] == LOAD
    t2 = segs[1]; assert t2[2] == LOAD and t2[4] == 0, t2
    PB = B + SB
    foff = (len(D) + 15) & ~15; D += b'\0' * (foff - len(D)) + PB
    struct.pack_into('<8I', D, ph + 32, 1, foff, LOAD, LOAD, len(PB), len(PB), 7, 16)
    new_end = LOAD
    os.makedirs(os.path.dirname(OUT), exist_ok=True); open(OUT, 'wb').write(D)
    return bytes(D), sites, new_end


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    import capstone
    lay = kfont.layout(); D, sites, ne = patch(lay)
    print('ELF', len(D), '힙 시작', hex(ne), '한글', len(lay))
    cs = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS64 + capstone.CS_MODE_LITTLE_ENDIAN); cs.skipdata = True
    code_b, _ = stubs()
    for i in cs.disasm(code_b, BASE):
        tag = [hex(s) for s, st in sites if st == i.address]
        print(('%s  ' % tag[0] if tag else '            ') + '%08x %s %s' % (i.address, i.mnemonic, i.op_str))
