# Make Reels by Python

글(txt)과 이미지로 세로 릴스(1080x1920, 30fps MP4)를 만드는 스크립트 `make_reel.py` 입니다. 입력 파일(글, 이미지, mp3)은 직접 준비합니다.

## 1. 처음 설치

### 필요한 것

| 항목 | 용도 | 설치 (Windows) | 설치 (Raspberry Pi) |
|---|---|---|---|
| Python 3.11 | 스크립트 실행 | Microsoft Store 또는 python.org | `sudo apt install python3-venv` |
| ffmpeg, ffprobe | 영상·소리 처리 | `scoop install ffmpeg` | `sudo apt install ffmpeg` |
| 한글 글꼴 | 제목·자막 | 맑은 고딕 (기본 포함) | `sudo apt install fonts-noto-cjk` |
| Python 패키지 | AI 음성 | `request.txt` | `request.txt` |

AI 음성(TTS)은 온라인 서비스라서 **인터넷 연결**이 필요하고, 소개 글이 Microsoft(edge) 또는 Google(gtts)로 전송됩니다.
노래 모드(mp3)는 TTS 를 쓰지 않습니다.

### Windows (PowerShell, 저장소 폴더에서)

```powershell
scoop install ffmpeg
```

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r request.txt
```

### Raspberry Pi

```bash
sudo apt install ffmpeg fonts-noto-cjk python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install -r request.txt
```

아래 예시의 `.venv\Scripts\python.exe` 는 Pi 에서는 `.venv/bin/python` 입니다.

## 2. 입력 파일 규칙

`이름.txt` 와 `이름_홍보이미지` 폴더가 **한 세트**이고, 결과는 `reel_이름.mp4` 입니다.

```
저장소 폴더/
├─ make_reel.py
├─ myapp.txt            ← 소개 글
├─ myapp_홍보이미지/     ← 이미지 (png, jpg, jpeg, webp, bmp)
└─ reel_myapp.mp4       ← 결과
```

- 이미지는 파일명의 숫자 순서로 나옵니다 (`_1`, `_2`, ... `_10`).
- 짝이 되는 이미지 폴더가 없는 txt 는 건너뜁니다.
- 제목은 글에서 처음 따옴표로 묶은 말(2~20자)입니다. 노래 모드에서는 mp3 파일명입니다.
- URL 과 해시태그는 음성·자막에서 빠집니다.

## 3. 실행

전부 만들기:

```powershell
.venv\Scripts\python.exe make_reel.py
```

하나만 만들기:

```powershell
.venv\Scripts\python.exe make_reel.py --text myapp.txt
```

- 같은 이름의 영상은 덮어씁니다.
- 하나가 실패해도 나머지는 계속 만들고, 마지막에 성공·실패 개수를 보여 줍니다.

## 4. 두 가지 모드

### 음성 모드 (이미지 폴더에 mp3 없음)

글을 문장으로 나눠 AI 음성으로 읽고, 음성 길이에 맞춰 자막을 넣습니다. 이미지는 전체 길이를 똑같이 나눠 보여 줍니다.

### 노래 모드 (이미지 폴더에 mp3 가 1개)

- TTS 없이 **mp3 전곡**이 나오고, 영상 길이는 곡 길이와 같습니다.
- 이미지는 한 장당 약 20초씩 돌려 가며 나옵니다 (`--slide-sec`).
- 자막은 `이름.srt` 가 있으면 그것을 씁니다. 없으면 txt 를 가사로 보고 글자 수에 비례해 시간을 어림해 `이름.srt` 를 새로 만듭니다. `[Verse 1]` 처럼 대괄호만 있는 줄은 빠집니다.
- 어림한 시간은 실제 노래와 어긋날 수 있습니다. `이름.srt` 의 시간을 고치고 다시 실행하면 반영됩니다.
- txt 를 바꿔도 `이름.srt` 가 있으면 반영되지 않습니다. 새로 만들려면 `이름.srt` 를 지우세요.
- `--bgm` 은 노래 모드에서는 쓰이지 않습니다.

곡 전체에 같은 문구를 고정하려면 `이름.srt` 를 아래처럼 한 덩어리로 만듭니다 (끝 시간은 곡 길이).

```
1
00:00:00,000 --> 00:04:17,560
오늘 이 음악을 들어 보세요.
마음에 평온함이 가득할 거예요
```

## 5. 주요 옵션

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--text` | (전부) | 만들 소개 글 하나 |
| `--images` | `이름_홍보이미지` | 이미지 폴더 (`--text` 와 함께) |
| `--out` | `reel_이름.mp4` | 결과 파일 (`--text` 와 함께) |
| `--title` | 자동 | 위쪽 제목, `""` 이면 없음 (`--text` 와 함께) |
| `--voice` | `ko-KR-SunHiNeural` | 남성은 `ko-KR-InJoonNeural` |
| `--engine` | `edge` | `gtts` 선택 가능 |
| `--speed` | 1.0 | 말 속도 0.5~2.0 |
| `--gap` | 0.3 | 문장 사이 쉼(초) |
| `--fade` | 0.35 | 장면 전환 시간(초) |
| `--font`, `--font-size` | 맑은 고딕 / Noto Sans CJK KR, 68 | 글꼴 |
| `--bgm`, `--bgm-volume` | 없음, 0.12 | 음성 모드의 배경음악 |
| `--no-crop` | 꺼짐 | 휴대폰 스크린샷의 상·하단 바를 자르지 않음 |
| `--slide-sec` | 20 | 노래 모드: 이미지 한 장의 대략적인 시간(초) |
| `--lead`, `--tail` | 8, 6 | 노래 모드: 자막 어림 시 전주·후주 길이(초) |
| `--keep` | 꺼짐 | 중간 작업 파일 남기기 |

전체 목록은 `make_reel.py --help` 로 볼 수 있습니다.

## 6. 알아둘 점

- 3분이 넘는 영상은 YouTube Shorts 로 올라가지 않고, 인스타 릴스는 추천 노출이 제한될 수 있습니다.
- 음성 모드의 자막은 약 15자 단위로 끊겨, 말 중간에서 나뉘는 곳이 있습니다.
- 앱 화면 캡처에 팝업이나 로딩 화면이 섞여 있지 않은지 올리기 전에 확인하세요.
