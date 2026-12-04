#!/usr/bin/env python3
"""폴더의 txt(소개 글)와 이미지로 세로 릴스(1080x1920 MP4)를 만든다.

필요: 시스템 ffmpeg / ffprobe (sudo apt install ffmpeg fonts-noto-cjk), pip 패키지 edge-tts (--engine gtts 를 쓰면 gTTS)
실행 (Pi):
    .venv/bin/python make_reel.py
실행 (Windows, scoop install ffmpeg / pip install edge-tts 후):
    .venv\\Scripts\\python.exe make_reel.py                              # 전부 일괄 생성
    .venv\\Scripts\\python.exe make_reel.py --text myapp.txt   # 하나만 생성
입력: 이름.txt 와 이름_홍보이미지 폴더가 한 세트
결과: 이 스크립트가 있는 폴더의 reel_이름.mp4 (세트마다 하나씩)

노래 모드: 이미지 폴더에 mp3 가 하나 있으면 음성(TTS) 없이 mp3 전곡을 틀고, txt 를 가사 자막으로 넣는다.
  [Verse] 처럼 대괄호만 있는 줄은 자막에서 뺀다. 자막 시간은 처음에는 글자 수로 어림해 이름.srt 에 저장하며,
  이 파일의 시간을 고치고 다시 실행하면 고친 시간이 쓰인다(가사를 바꿨으면 이름.srt 를 지울 것).
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# 화면 배치(픽셀): 위 제목 / 가운데 이미지 / 아래 자막
TITLE_Y = 70                 # 제목 위쪽 여백
IMG_TOP, IMG_H, IMG_W = 200, 1340, 960   # 이미지가 들어갈 영역
SUB_MARGIN_V = 150           # 자막의 아래쪽 여백


class ReelError(RuntimeError):
    pass


def run(cmd: list[str], cwd: Path) -> str:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise ReelError(f"{cmd[0]} 실패:\n{p.stderr[-2000:]}")
    return p.stdout


def probe(path: Path, entries: str, cwd: Path) -> str:
    return run(["ffprobe", "-v", "error", "-show_entries", entries, "-of", "csv=p=0", str(path)], cwd).strip()


# ── 입력 찾기 ────────────────────────────────────────────────────────────────
def natural_key(p: Path):
    return [int(s) if s.isdigit() else s.lower() for s in re.split(r"(\d+)", p.name)]


def list_images(folder: Path) -> list[Path]:
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS), key=natural_key)


def paired_image_dir(text_file: Path) -> Path:
    """이름.txt 와 같은 폴더에 있는 이름_홍보이미지 폴더."""
    return text_file.parent / f"{text_file.stem}_홍보이미지"


def find_sets(base: Path) -> list[tuple[Path, Path]]:
    """(소개 글, 이미지 폴더) 세트 목록. 짝이 되는 이미지 폴더가 없는 txt 는 건너뛴다."""
    sets = []
    for txt in sorted(base.glob("*.txt"), key=natural_key):
        if txt.name in ("request.txt", "requirements.txt"):
            continue
        image_dir = paired_image_dir(txt)
        if image_dir.is_dir() and list_images(image_dir):
            sets.append((txt, image_dir))
        else:
            print(f"건너뜀: {txt.name} ({image_dir.name} 폴더에 이미지가 없음)")
    if not sets:
        raise ReelError(f"{base} 에 '이름.txt + 이름_홍보이미지' 세트가 없습니다.")
    return sets


# ── 텍스트 ──────────────────────────────────────────────────────────────────
def split_sentences(text: str) -> list[str]:
    text = re.sub(r"https?://\S+|#\S+", "", text)
    parts = re.split(r"(?<=[.?!。…])\s+|\n+", text)
    return [re.sub(r"\s+", " ", s).strip() for s in parts if re.search(r"\w", s)]


def split_chunks(sentence: str, max_chars: int) -> list[str]:
    """자막 한 장면에 들어갈 길이로 나눈다(공백 기준, 쉼표에서 우선 끊음).

    장면 수가 늘지 않는 한도에서 가장 좁은 폭을 써서, 끝에 한 단어만 남는 것을 줄인다.
    """
    best = _wrap(sentence, max_chars)
    for width in range(max_chars - 1, max_chars // 2, -1):
        narrower = _wrap(sentence, width)
        if len(narrower) > len(best):
            break
        best = narrower
    return best


def _wrap(sentence: str, max_chars: int) -> list[str]:
    chunks, cur = [], ""
    for word in sentence.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            chunks.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
        if cur.endswith(",") and len(cur) >= max_chars // 2:
            chunks.append(cur)
            cur = ""
    if cur:
        chunks.append(cur)
    return chunks


def ass_time(sec: float) -> str:
    cs = int(round(sec * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass(timeline: list[tuple[float, float, str]], title: str, total: float, font: str, size: int) -> str:
    clean = lambda s: s.replace("\\", "").replace("{", "(").replace("}", ")")
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,{SUB_MARGIN_V},1
Style: Title,{font},82,&H0000E5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,8,40,40,{TITLE_Y},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if title:
        lines.append(f"Dialogue: 0,{ass_time(0)},{ass_time(total)},Title,,0,0,0,,{clean(title)}")
    lines += [f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Sub,,0,0,0,,{{\\fad(80,0)}}{clean(t).replace(chr(10), chr(92) + 'N')}" for a, b, t in timeline]
    return head + "\n".join(lines) + "\n"


# ── 음성 ────────────────────────────────────────────────────────────────────
def synth_tts(text: str, out: Path, lang: str, engine: str, voice: str) -> None:
    if engine == "edge":  # Microsoft 온라인 음성: 목소리를 고를 수 있음
        try:
            import edge_tts
        except ImportError:
            raise ReelError(f"edge-tts 가 없습니다. 설치: \"{sys.executable}\" -m pip install edge-tts (또는 --engine gtts)")
        try:
            edge_tts.Communicate(text, voice).save_sync(str(out))
        except Exception as e:
            raise ReelError(f"TTS 생성 실패(인터넷 연결/목소리 이름 확인): {e}")
        return
    try:
        from gtts import gTTS
    except ImportError:
        raise ReelError(f"gTTS 가 없습니다. 설치: \"{sys.executable}\" -m pip install gTTS")
    try:
        gTTS(text=text, lang=lang).save(str(out))
    except Exception as e:  # 네트워크/구글 응답 오류
        raise ReelError(f"TTS 생성 실패(인터넷 연결 확인): {e}")


def make_narration(sentences, work: Path, lang: str, engine: str, voice: str,
                   speed: float, gap: float, max_chars: int):
    """문장별로 음성을 만들어 이어 붙이고, 실제 음성 길이에 맞춘 자막 타이밍을 돌려준다."""
    timeline, names, t = [], [], 0.0
    for i, sentence in enumerate(sentences):
        print(f"  음성 {i + 1}/{len(sentences)}: {sentence[:30]}")
        mp3, wav = f"tts_{i}.mp3", f"tts_{i}.wav"
        synth_tts(sentence, work / mp3, lang, engine, voice)
        run(["ffmpeg", "-y", "-i", mp3, "-af", f"atempo={speed},apad=pad_dur={gap}",
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", wav], work)
        dur = float(probe(Path(wav), "format=duration", work))
        chunks = split_chunks(sentence, max_chars)
        total_chars = sum(map(len, chunks))
        start = t
        for c in chunks:
            d = (dur - gap) * len(c) / total_chars
            timeline.append((start, start + d, c))
            start += d
        t += dur
        names.append(wav)
    (work / "audio.txt").write_text("".join(f"file '{n}'\n" for n in names), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "audio.txt", "-c", "copy", "narration.wav"], work)
    return timeline, t


# ── 노래(가사 자막) ─────────────────────────────────────────────────────────
def find_song(image_dir: Path) -> Path | None:
    songs = sorted((p for p in image_dir.iterdir() if p.is_file() and p.suffix.lower() == ".mp3"), key=natural_key)
    if len(songs) > 1:
        raise ReelError(f"{image_dir.name} 에 mp3 가 {len(songs)}개입니다. 하나만 두세요.")
    return songs[0] if songs else None


def estimate_lyrics(text: str, total: float, lead: float, tail: float) -> list[tuple[float, float, str]]:
    """가사 줄마다 글자 수에 비례해 시간을 나눈다. 대괄호 줄(구간 표시)은 잠깐의 간주로 친다."""
    items, pause = [], 0.0  # (앞의 간주 가중치, 줄 가중치, 가사)
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r"\[.*\]", line):
            pause = 6.0 if items else 0.0
            continue
        items.append((pause, len(line.replace(" ", "")) + 4, line))
        pause = 0.0
    if not items:
        raise ReelError("가사가 비어 있습니다.")
    unit = max(total - lead - tail, 1.0) / sum(a + b for a, b, _ in items)
    timeline, t = [], min(lead, total)
    for before, weight, line in items:
        t += before * unit
        timeline.append((t, t + weight * unit, line))
        t += weight * unit
    return timeline


def srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path: Path, timeline: list[tuple[float, float, str]]) -> None:
    path.write_text("".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n"
                            for i, (a, b, t) in enumerate(timeline, 1)), encoding="utf-8")


def read_srt(path: Path) -> list[tuple[float, float, str]]:
    stamp = r"(\d+):(\d+):(\d+)[,.](\d+)"
    timeline = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig")):
        lines = block.strip().splitlines()
        for i, line in enumerate(lines):
            m = re.match(rf"\s*{stamp}\s*-->\s*{stamp}", line)
            if m:
                g = m.groups()
                a, b = (int(h) * 3600 + int(mi) * 60 + int(sec) + float("0." + ms)
                        for h, mi, sec, ms in (g[:4], g[4:]))
                timeline.append((a, b, "\n".join(lines[i + 1:])))
                break
    if not timeline:
        raise ReelError(f"{path.name} 에서 자막을 읽지 못했습니다.")
    return timeline


# ── 영상 ────────────────────────────────────────────────────────────────────
def make_slide(img: Path, out: str, work: Path, crop: bool) -> None:
    """흐린 배경 위에 이미지를 올린 1080x1920 정지 화면 1장."""
    w, h = (int(x) for x in probe(img.resolve(), "stream=width,height", work).split(",")[:2])
    pre = ""
    if crop and h / w > 1.9:  # 휴대폰 스크린샷: 위 상태바와 아래 내비게이션 바 제거
        pre = "crop=iw:trunc(ih*0.887):0:trunc(ih*0.048),"
    fc = (
        f"[0:v]{pre}format=rgb24,split[a][b];"
        f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        f"boxblur=30:3,eq=brightness=-0.35[bg];"
        f"[b]scale={IMG_W}:{IMG_H}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
        f"[bg][fg]overlay=(W-w)/2:{IMG_TOP}+({IMG_H}-h)/2,setsar=1"
    )
    run(["ffmpeg", "-y", "-i", str(img.resolve()), "-filter_complex", fc, "-frames:v", "1", out], work)


def render(slides: list[str], total: float, fade: float, work: Path, out: Path, bgm: Path | None, bgm_volume: float,
           audio_bitrate: str = "128k"):
    n = len(slides)
    seg = total / n
    fade = min(fade, seg / 3) if n > 1 else 0
    cmd = ["ffmpeg", "-y"]
    for i, s in enumerate(slides):
        length = seg + (fade if i < n - 1 else 0)
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{length:.3f}", "-i", s]
    cmd += ["-i", "narration.wav"]
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", str(bgm.resolve())]

    fc = [f"[{i}:v]format=yuv420p,settb=AVTB[v{i}]" for i in range(n)]
    last = "v0"
    for i in range(1, n):
        if fade > 0:
            fc.append(f"[{last}][v{i}]xfade=transition=slideleft:duration={fade:.3f}:offset={i * seg:.3f}[x{i}]")
        else:
            fc.append(f"[{last}][v{i}]concat=n=2:v=1:a=0[x{i}]")
        last = f"x{i}"
    fc.append(f"[{last}]ass=subs.ass,format=yuv420p[vout]")
    if bgm:
        fc.append(f"[{n + 1}:a]volume={bgm_volume},aresample=48000[bg];"
                  f"[{n}:a][bg]amix=inputs=2:duration=first:dropout_transition=0[aout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]" if bgm else f"{n}:a",
            "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "aac", "-b:a", audio_bitrate, "-ar", "48000", "-t", f"{total:.3f}",
            "-movflags", "+faststart", str(out.resolve())]
    run(cmd, work)


def build_reel(text_file: Path, image_dir: Path, out: Path, args: argparse.Namespace) -> None:
    """글 하나와 이미지 폴더 하나로 릴스 하나를 만든다. 폴더에 mp3 가 있으면 노래 모드."""
    images = list_images(image_dir)
    song = find_song(image_dir)
    text = text_file.read_text(encoding="utf-8-sig")
    sentences = split_sentences(text)
    if not sentences or not images:
        raise ReelError("글 또는 이미지가 비어 있습니다.")
    title = args.title
    if title is None:
        if song:
            title = song.stem
        else:
            m = re.search(r"['‘\"“]([^'’\"”\n]{2,20})['’\"”]", text)
            title = m.group(1) if m else ""
    kind = f"노래: {song.name}" if song else f"{len(sentences)}문장"
    print(f"글: {text_file.name} ({kind}), 이미지: {len(images)}장, 제목: {title or '-'}")

    work = Path(tempfile.mkdtemp(prefix="reel_"))
    try:
        if song:  # mp3 전곡이 소리의 전부이고, 영상 길이도 곡 길이를 따른다
            run(["ffmpeg", "-y", "-i", str(song.resolve()), "-vn", "-ar", "48000", "-ac", "2",
                 "-c:a", "pcm_s16le", "narration.wav"], work)
            total = float(probe(Path("narration.wav"), "format=duration", work))
            srt = text_file.with_suffix(".srt")
            if srt.is_file():
                print(f"  자막 시간: {srt.name} 사용")
                timeline = read_srt(srt)
            else:
                timeline = estimate_lyrics(text, total, args.lead, args.tail)
                write_srt(srt, timeline)
                print(f"  자막 시간: 어림값을 {srt.name} 에 저장 (고친 뒤 다시 실행하면 반영)")
            count = max(len(images), round(total / args.slide_sec))
        else:
            max_chars = max(8, int((W - 120) / args.font_size) + 1)
            timeline, total = make_narration(sentences, work, args.lang, args.engine, args.voice, args.speed, args.gap, max_chars)
            total += 0.8  # 끝에 잠깐 여운
            # 오디오가 영상보다 짧지 않도록 무음을 덧붙인다
            run(["ffmpeg", "-y", "-i", "narration.wav", "-af", "apad=pad_dur=0.8", "-c:a", "pcm_s16le", "padded.wav"], work)
            (work / "padded.wav").replace(work / "narration.wav")
            count = len(images)
        (work / "subs.ass").write_text(build_ass(timeline, title, total, args.font, args.font_size), encoding="utf-8")

        slides = []
        for i, img in enumerate(images):
            name = f"slide_{i:03d}.png"
            make_slide(img, name, work, not args.no_crop)
            slides.append(name)
        slides = [slides[i % len(slides)] for i in range(count)]  # 노래는 길어서 이미지를 돌려 가며 보여 준다

        out.parent.mkdir(parents=True, exist_ok=True)
        print(f"영상 인코딩 중... (길이 {total:.1f}초, Pi 에서는 몇 분 걸릴 수 있어요)")
        render(slides, total, args.fade, work, out, None if song else args.bgm, args.bgm_volume,
               "192k" if song else "128k")
        print(f"완성: {out.resolve()}")
        if total > 180:
            print("주의: 3분이 넘어 YouTube Shorts 로는 올라가지 않고, 인스타 릴스는 추천 노출이 제한될 수 있어요.")
        elif total > 90 and not song:
            print("주의: 90초가 넘습니다. --speed 를 올리거나 글을 줄이세요.")
    finally:
        if args.keep:
            print(f"작업 폴더: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    base = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="txt + 이미지 → 릴스 MP4")
    ap.add_argument("--text", type=Path, help="소개 글 txt 하나만 만들기 (기본: 스크립트 폴더의 모든 세트)")
    ap.add_argument("--images", type=Path, help="--text 의 이미지 폴더 (기본: 이름_홍보이미지)")
    ap.add_argument("--out", type=Path, help="--text 의 결과 파일 (기본: reel_이름.mp4)")
    ap.add_argument("--title", help="위쪽 제목 (기본: 글에서 처음 따옴표로 묶은 말, 빈 문자열이면 없음)")
    ap.add_argument("--speed", type=float, default=1.0, help="말 속도 0.5~2.0 (기본 1.0, 작을수록 느림)")
    ap.add_argument("--gap", type=float, default=0.3, help="문장 사이 쉼(초)")
    ap.add_argument("--fade", type=float, default=0.35, help="장면 전환 시간(초), 0 이면 바로 전환")
    ap.add_argument("--font", default="Malgun Gothic" if sys.platform == "win32" else "Noto Sans CJK KR",
                    help="자막 글꼴 (기본: Windows 는 맑은 고딕, 그 외는 Noto Sans CJK KR)")
    ap.add_argument("--font-size", type=int, default=68)
    ap.add_argument("--bgm", type=Path, help="배경음악 파일(선택)")
    ap.add_argument("--bgm-volume", type=float, default=0.12)
    ap.add_argument("--no-crop", action="store_true", help="스크린샷의 상태바/내비게이션 바를 자르지 않음")
    ap.add_argument("--engine", choices=["edge", "gtts"], default="edge", help="음성 엔진 (기본 edge)")
    ap.add_argument("--voice", default="ko-KR-SunHiNeural",
                    help="edge 목소리 (여성: ko-KR-SunHiNeural, 남성: ko-KR-InJoonNeural)")
    ap.add_argument("--lang", default="ko", help="gtts 언어")
    ap.add_argument("--slide-sec", type=float, default=20.0, help="노래 모드: 이미지 한 장을 보여 주는 대략의 시간(초)")
    ap.add_argument("--lead", type=float, default=8.0, help="노래 모드: 자막 어림 시 전주 길이(초)")
    ap.add_argument("--tail", type=float, default=6.0, help="노래 모드: 자막 어림 시 후주 길이(초)")
    ap.add_argument("--keep", action="store_true", help="중간 작업 파일 남기기")
    args = ap.parse_args(argv)

    try:
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                how = "scoop install ffmpeg" if sys.platform == "win32" else "sudo apt install ffmpeg"
                raise ReelError(f"{tool} 이(가) 없습니다. {how}")
        if not 0.5 <= args.speed <= 2.0:
            raise ReelError("--speed 는 0.5~2.0 사이여야 합니다.")
        if args.slide_sec <= 0:
            raise ReelError("--slide-sec 는 0 보다 커야 합니다.")

        if args.bgm and not args.bgm.is_file():
            raise ReelError(f"배경음악 파일이 없습니다: {args.bgm}")

        if args.text:  # 하나만 만들기
            image_dir = args.images or paired_image_dir(args.text.resolve())
            if not image_dir.is_dir() or not list_images(image_dir):
                raise ReelError(f"이미지가 없습니다: {image_dir} (--images 로 지정하세요)")
            sets = [(args.text, image_dir)]
        else:  # 전부 만들기
            if args.images or args.out or args.title is not None:
                raise ReelError("--images, --out, --title 은 --text 와 함께 쓰세요.")
            sets = find_sets(base)
    except (ReelError, OSError) as e:
        print(f"[오류] {e}", file=sys.stderr)
        return 1

    failed = []
    for i, (text_file, image_dir) in enumerate(sets, 1):
        print(f"\n[{i}/{len(sets)}] {text_file.stem}")
        try:  # 하나가 실패해도 나머지는 계속 만든다
            build_reel(text_file, image_dir, args.out or base / f"reel_{text_file.stem}.mp4", args)
        except (ReelError, OSError, UnicodeError) as e:
            print(f"[오류] {text_file.name}: {e}", file=sys.stderr)
            failed.append(text_file.name)

    print(f"\n성공 {len(sets) - len(failed)}개, 실패 {len(failed)}개" + (f": {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
