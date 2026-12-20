# 비욘드 굿 앤 이블 (PS2 북미판) 한글 패치

Beyond Good & Evil (USA) (En,Fr,Es) PS2판의 한글 패치(v0.9)입니다. 배포 묶음(xdelta)은 릴리즈에 있습니다.

## 바뀌는 것

- 대사·자막·메뉴·옵션·인벤토리·조작 안내·지도·장소 이름·로딩 화면 등 게임 안 글 전체(Jade BIG `SALLY.BF` 안 fd2 글 묶음)
- 한글 글자: 실행 파일 훅 — 2바이트 한글 → 글자 기록 번호, 글자 UV 6곳, 글자 수 세기, 제목 대문자 바꾸기 예외
- 글자 캐시: 본문 글꼴 장을 256×256으로 두고 화면에 찍히는 한글만 빈 칸에 그려 넣음(VRAM 예산을 넘기지 않게)

## 폴더

- `tools/` — BIG 파일(`bigfile.py`)·ISO(`isofs.py`)·글 묶음(`txpack.py`·`extract.py`)·글꼴(`fontpack.py`·`kfont.py`·`kcache.py`)·훅(`hook.py`·`mips.py`)·흉내 검산(`cachesim.py`)·빌드(`build.py`)·배포(`make_dist.py`)
- `docs/` — 조사·작업 기록

원본 게임 데이터(ISO·그림·음성·대사 원문)는 들어 있지 않습니다.
