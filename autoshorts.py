#!/usr/bin/env python3
"""
자동 쇼츠 (AutoShorts) v2 - Mac(Apple 칩/인텔) + Windows
영상 여러 개를 넣으면 쇼츠 한 편으로 자동 편집합니다.
  - 말하는 영상: 말 없는 구간 컷 + 자동 자막
  - 화면 녹화(소리 없음, 또는 파일 이름에 scr): 멈춘 화면 컷 + 2배속
  - 전부 9:16(1080x1920)으로 맞추고, 파일 이름 순서대로 이어붙이기
  - 위쪽 제목(title.txt) + 배경음(bgm.mp3)
결과: 첫 번째 영상이 있는 폴더에 '쇼츠_완성_날짜시간.mp4'
"""
import os, re, subprocess, sys, shutil, tempfile, datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HOME = Path(__file__).resolve().parent
MODEL = HOME / "models" / "ggml-large-v3-turbo-q5_0.bin"
TITLE_FILE = HOME / "title.txt"
FIX_FILE = HOME / "fix.txt"
BGM = HOME / "bgm.mp3"

# ---- 조절값 ----
SILENCE_DB = "-35dB"   # 이보다 작은 소리는 '무음'
MIN_SILENCE = 0.4      # 이보다 긴 무음만 자름(초)
PAD_BEFORE = 0.12      # 말 앞 여유(초)
PAD_AFTER = 0.3        # 말 뒤 여유(초)
STILL = 1.0            # 화면 녹화: 이보다 오래 멈춘 화면은 자름(초)
SCREEN_SPEED = 2.0     # 화면 녹화 재생 속도
SUB_MAX = 12           # 자막 한 줄 최대 글자 수
SUB_SIZE = 72          # 자막 글자 크기(픽셀)
SUB_UP = 480           # 자막을 화면 아래에서 올리는 높이(픽셀)
TITLE_SIZE = 54        # 제목 글자 크기(픽셀)
BGM_VOL = 0.12         # 배경음 크기

WIN = os.name == "nt"
MAC = sys.platform == "darwin"


def find_tool(name):
    exe = name + (".exe" if WIN else "")
    local = HOME / "bin"
    if local.exists():
        for p in local.rglob(exe):
            return str(p)
    for d in ("/opt/homebrew/bin", "/usr/local/bin"):
        if Path(d, exe).exists():
            return str(Path(d, exe))
    return shutil.which(name) or name


def find_font():
    cands = (["C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/malgun.ttf"] if WIN else
             ["/System/Library/Fonts/AppleSDGothicNeo.ttc", "/System/Library/Fonts/Supplemental/AppleGothic.ttf"] if MAC else
             ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"])
    for c in cands:
        if Path(c).exists():
            return c
    sys.exit("한글 글꼴을 찾지 못했습니다.")


FFMPEG = find_tool("ffmpeg")
FFPROBE = find_tool("ffprobe")
WHISPER = find_tool("whisper-cli")
FONT = find_font()
FIT = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30"
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
NOWIN = {"creationflags": 0x08000000} if WIN else {}   # Windows: 검은 창 안 띄우기


def ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], check=True, **NOWIN)


def duration(p):
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True, check=True, **NOWIN).stdout
    return float(out.strip())


def has_audio(p):
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                          "-of", "csv=p=0", str(p)], capture_output=True, text=True, **NOWIN).stdout
    return bool(out.strip())


def keep_ranges(dur, starts, ends, before, after):
    ends = ends + [dur] * (len(starts) - len(ends))
    keep, cur = [], 0.0
    for s, e in zip(starts, ends):
        if s > cur:
            keep.append((max(0, cur - before), min(dur, s + after)))
        cur = e
    if cur < dur:
        keep.append((max(0, cur - before), dur))
    merged = []
    for a, b in keep:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return [(a, b) for a, b in merged if b - a > 0.05]


def select_expr(ranges):
    return "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in ranges)


# ---------- 글자 그림 만들기 (자막/제목) ----------
def text_png(text, size, path, box=False):
    font = ImageFont.truetype(FONT, size)
    stroke = 0 if box else max(4, size // 12)
    pad = 18 if box else stroke
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = tmp.textbbox((0, 0), text, font=font, stroke_width=stroke)
    w, h = r - l + pad * 2, b - t + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 140) if box else (0, 0, 0, 0))
    ImageDraw.Draw(img).text((pad - l, pad - t), text, font=font, fill="white",
                             stroke_width=stroke, stroke_fill="black")
    img.save(path)
    return h


# ---------- 말하는 영상 ----------
def cut_talk(src, dst):
    d = duration(src)
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(src), "-map", "0:a:0",
                        "-af", f"silencedetect=noise={SILENCE_DB}:d={MIN_SILENCE}", "-f", "null", "-"],
                       capture_output=True, text=True, **NOWIN)
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    ranges = keep_ranges(d, st, en, PAD_BEFORE, PAD_AFTER) or [(0, d)]
    ex = select_expr(ranges)
    ff("-i", str(src), "-map", "0:v:0", "-map", "0:a:0",
       "-vf", f"select='{ex}',setpts=N/FRAME_RATE/TB", "-af", f"aselect='{ex}',asetpts=N/SR/TB", *ENC, str(dst))
    print(f"  말 없는 구간 컷: {d:.1f}초 → {duration(dst):.1f}초", flush=True)


def load_fix():
    pairs = []
    if FIX_FILE.exists():
        for line in FIX_FILE.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                a, b = line.split("=", 1)
                if a.strip():
                    pairs.append((a.strip(), b.strip()))
    return pairs


def split_text(text):
    out, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > SUB_MAX:
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        out.append(cur)
    return out


def srt_time(t):
    h, m, rest = t.strip().replace(".", ",").split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def transcribe(video, work, idx):
    wav = work / f"a{idx:02}.wav"
    ff("-i", str(video), "-map", "0:a:0", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav))
    subprocess.run([WHISPER, "-m", str(MODEL), "-f", str(wav), "-l", "ko", "-osrt"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **NOWIN)
    srt = Path(str(wav) + ".srt")
    fixes = load_fix()
    events = []
    for block in re.split(r"\n\s*\n", srt.read_text(encoding="utf-8").strip()):
        lines = block.strip().splitlines()
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        a, b = [srt_time(x) for x in lines[1].split("-->")]
        text = " ".join(l.strip() for l in lines[2:]).strip()
        for wrong, right in fixes:
            text = text.replace(wrong, right)
        parts = split_text(text) or [text]
        total = sum(len(p) for p in parts) or 1
        cur = a
        for p in parts:
            end = cur + (b - a) * len(p) / total
            events.append((cur, end, p)); cur = end
    return events


def make_talk(src, work, idx):
    cut = work / f"c{idx:02}.mp4"
    cut_talk(src, cut)
    events = transcribe(cut, work, idx)
    print(f"  자동 자막: {len(events)}줄", flush=True)
    out = work / f"p{idx:02}.mp4"
    inputs, chain, last = ["-i", str(cut)], [f"[0:v]{FIT}[v0]"], "v0"
    for k, (a, b, text) in enumerate(events, 1):
        png = work / f"s{idx:02}_{k:03}.png"
        h = text_png(text, SUB_SIZE, png)
        inputs += ["-i", str(png)]
        chain.append(f"[{last}][{k}:v]overlay=x=(W-w)/2:y={1920 - SUB_UP - h}:"
                     f"enable='between(t,{a:.3f},{b:.3f})'[v{k}]")
        last = f"v{k}"
    ff(*inputs, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "0:a:0", *ENC, str(out))
    return out


# ---------- 화면 녹화 ----------
def make_screen(src, work, idx):
    d = duration(src)
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(src), "-map", "0:v:0",
                        "-vf", f"freezedetect=n=0.003:d={STILL}", "-f", "null", "-"],
                       capture_output=True, text=True, **NOWIN)
    st = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", r.stderr)]
    ranges = keep_ranges(d, st, en, 0.3, 0.3) or [(0, d)]
    ex = select_expr(ranges)
    out = work / f"p{idx:02}.mp4"
    ff("-i", str(src), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v:0", "-map", "1:a:0",
       "-vf", f"select='{ex}',setpts=(N/FRAME_RATE/TB)/{SCREEN_SPEED},{FIT}", "-shortest", *ENC, str(out))
    print(f"  멈춘 화면 컷 + {SCREEN_SPEED:g}배속: {d:.1f}초 → {duration(out):.1f}초", flush=True)
    return out


def reveal(path):
    try:
        if WIN:
            subprocess.Popen(["explorer", "/select,", str(path)])
        elif MAC:
            subprocess.Popen(["open", "-R", str(path)])
    except Exception:
        pass


def main():
    files = sorted((Path(f) for f in sys.argv[1:]), key=lambda p: p.name)
    files = [f for f in files if f.suffix.lower() in (".mov", ".mp4", ".m4v")]
    if not files:
        print("영상 파일(.mov .mp4)을 넣어주세요."); sys.exit(1)

    # Windows: 한글 사용자 이름 경로를 피하려고 설치 폴더 안의 tmp를 작업 폴더로 사용
    tmp_root = HOME / "tmp" if WIN else None
    if tmp_root:
        tmp_root.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="autoshorts_", dir=tmp_root))
    try:
        parts = []
        for i, src in enumerate(files, 1):
            screen = "scr" in src.stem.lower() or not has_audio(src)
            print(f"[{i}/{len(files)}] {src.name} ({'화면 녹화' if screen else '말하는 영상'})", flush=True)
            parts.append(make_screen(src, work, i) if screen else make_talk(src, work, i))

        lst = work / "list.txt"
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
        joined = work / "joined.mp4"
        ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined))

        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        final = files[0].parent / f"쇼츠_완성_{stamp}.mp4"
        title = TITLE_FILE.read_text(encoding="utf-8-sig").strip() if TITLE_FILE.exists() else ""
        inputs, vchain, vout = ["-i", str(joined)], [], "0:v"
        if title:
            tpng = work / "title.png"
            text_png(title, TITLE_SIZE, tpng, box=True)
            inputs += ["-i", str(tpng)]
            vchain.append("[0:v][1:v]overlay=x=(W-w)/2:y=170[v]")
            vout = "[v]"
        if BGM.exists():
            n = len(inputs) // 2
            inputs += ["-stream_loop", "-1", "-i", str(BGM)]
            fc = ";".join(vchain + [f"[{n}:a]volume={BGM_VOL}[b]",
                                    "[0:a][b]amix=inputs=2:duration=first:normalize=0[a]"])
            ff(*inputs, "-filter_complex", fc, "-map", vout, "-map", "[a]", *ENC, str(final))
        elif vchain:
            ff(*inputs, "-filter_complex", ";".join(vchain), "-map", vout, "-map", "0:a", *ENC, str(final))
        else:
            ff(*inputs, *ENC, str(final))
        print(f"[완성] {duration(final):.1f}초", flush=True)
        print(final, flush=True)
        if WIN:
            reveal(final)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
