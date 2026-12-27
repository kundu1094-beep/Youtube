"""Builds the finished video from voice recordings and pictures.

    python3 build_video.py            full video -> lisbon-1755.mp4
    python3 build_video.py --preview  small, fast version

voice/     one recording per script section: 1.m4a ... 8.m4a (any audio format)
pictures/  01 ... 12, numbered as in 2-pictures.md
Needs ffmpeg and Pillow.
"""
import subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = Path(__file__).parent
FPS = 30
GAP = 0.6  # silence after each section, in seconds
FONT = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"

# section: [(picture number or text, share of the section, zoom from, zoom to, focus x, focus y)]
SHOTS = {
    1: [(2, 1, 1.0, 1.25, .5, .5)],
    2: [(1, 1, 1.0, 1.15, .2, .5), (1, 1, 1.3, 1.3, .7, .5)],
    3: [(3, 2, 1.0, 1.4, .55, .35), (4, 3, 1.0, 1.0, .5, .5), (5, 2, 1.0, 1.2, .5, .4),
        (3, 2, 1.5, 1.2, .4, .4), (6, 1, 1.0, 1.15, .5, .5), (7, 1, 1.0, 1.15, .5, .5)],
    4: [(2, 3, 1.2, 1.9, .1, .05), (2, 1, 1.5, 1.3, .7, .7), (8, 2, 1.0, 1.15, .5, .3)],
    5: [(9, 4, 1.0, 1.15, .5, .3), ("What time did it begin?", 1, 1, 1, .5, .5),
        ("How long did it last?", 1, 1, 1, .5, .5),
        ("Did the sea rise or fall first?", 1, 1, 1, .5, .5),
        (6, 3, 1.1, 1.3, .5, .5), (8, 2, 1.15, 1.0, .5, .3)],
    6: [(10, 3, 1.0, 1.15, .5, .3), (11, 1, 1.0, 1.15, .5, .4), (7, 2, 1.3, 1.1, .3, .5),
        (12, 2, 1.0, 1.15, .5, .3)],
    7: [(7, 3, 1.4, 1.0, .5, .5), (6, 2, 1.0, 1.2, .6, .5), (3, 2, 1.0, 1.3, .7, .3)],
    8: [("Earth & Us", 1, 1, 1, .5, .5)],
}


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{cmd[0]} failed:\n{r.stderr[-1500:]}")
    return r.stdout


def find(folder, stem):
    for name in (f"{stem}", f"{stem:02d}"):
        hits = sorted((HERE / folder).glob(f"{name}.*"))
        if hits:
            return hits[0]


def canvas(what, w, h, out):
    """A picture on a blurred copy of itself, or text on a dark card."""
    if isinstance(what, str):
        im = Image.new("RGB", (w, h), (16, 14, 18))
        font = ImageFont.truetype(FONT, h // 11)
        ImageDraw.Draw(im).text((w / 2, h / 2), what, font=font, fill="white", anchor="mm")
    else:
        src = Image.open(find("pictures", what)).convert("RGB")
        fill = max(w / src.width, h / src.height)
        im = src.resize((round(src.width * fill), round(src.height * fill)))
        x, y = (im.width - w) // 2, (im.height - h) // 2
        im = im.crop((x, y, x + w, y + h))
        if src.width / src.height < 1.3:  # upright picture: show all of it
            im = ImageEnhance.Brightness(im.filter(ImageFilter.GaussianBlur(w // 50))).enhance(.4)
            fit = h / src.height
            top = src.resize((round(src.width * fit), h), Image.LANCZOS)
            im.paste(top, ((w - top.width) // 2, 0))
    im.save(out)


def main():
    preview = "--preview" in sys.argv
    W, H = (640, 360) if preview else (1920, 1080)
    used = {s[0] for shots in SHOTS.values() for s in shots if isinstance(s[0], int)}
    missing = [f"voice/{n}" for n in SHOTS if not find("voice", n)]
    missing += [f"pictures/{n:02d}" for n in sorted(used) if not find("pictures", n)]
    if missing:
        sys.exit("Still needed: " + ", ".join(missing))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        jobs, sounds = [], []
        for n, shots in SHOTS.items():
            wav = tmp / f"v{n}.wav"
            # trim silence at both ends, reduce hiss, even out loudness
            trim = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1"
            run("ffmpeg", "-y", "-i", find("voice", n), "-vn", "-af",
                f"highpass=f=80,afftdn=nf=-25,{trim},areverse,{trim},areverse,"
                f"loudnorm=I=-16:TP=-1.5,apad=pad_dur={GAP}", "-ar", 48000, "-ac", 1, wav)
            sounds.append(wav)
            secs = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration",
                             "-of", "csv=p=0", wav))
            total, share, start = round(secs * FPS), sum(s[1] for s in shots), 0
            done = 0
            for shot in shots:
                done += shot[1]
                end = round(total * done / share)
                jobs.append((len(jobs), shot, end - start))
                start = end

        def render(job):
            i, (what, _, z0, z1, fx, fy), frames = job
            out = tmp / f"s{i:03d}.mp4"
            enc = ["-frames:v", frames, "-r", FPS, "-an", "-c:v", "libx264", "-crf", 20,
                   "-preset", "veryfast", "-pix_fmt", "yuv420p", out]
            src = None if isinstance(what, str) else find("pictures", what)
            if src and src.suffix.lower() in (".webm", ".mp4", ".mov"):
                run("ffmpeg", "-y", "-stream_loop", -1, "-i", src, "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                    f"setsar=1,fps={FPS}", *enc)
            else:
                still = tmp / f"s{i:03d}.png"
                canvas(what, W * 2, H * 2, still)
                run("ffmpeg", "-y", "-i", still, "-vf",
                    f"zoompan=z='{z0}+({z1 - z0})*on/{frames}':x='(iw-iw/zoom)*{fx}'"
                    f":y='(ih-ih/zoom)*{fy}':d={frames}:s={W}x{H}:fps={FPS},setsar=1", *enc)
            return out

        with ThreadPoolExecutor(3) as pool:
            clips = list(pool.map(render, jobs))
        for name, files in (("v", clips), ("a", sounds)):
            (tmp / f"{name}.txt").write_text("".join(f"file '{f}'\n" for f in files))
        out = HERE / ("preview.mp4" if preview else "lisbon-1755.mp4")
        run("ffmpeg", "-y", "-f", "concat", "-safe", 0, "-i", tmp / "v.txt",
            "-f", "concat", "-safe", 0, "-i", tmp / "a.txt", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out)
        print("Done:", out)


main()
