"""Builds the final reel: animation + real clip (15 s max) + red end card + music.

Usage: python build_reel.py <live_dir> <out.mp4>

Needs, from docs/reel/out: reel_intro_EN.mp4 (the animation) and endcard.mp4.
The real clip: from 2 s before the click until 3 s after the failover at real speed,
then the wait until full recovery sped up, so the clip stays under 15 s.
"""
import json
import pathlib
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
REEL = ROOT / "docs" / "reel"
FFMPEG = r"C:\Program Files\ZWSOFT\ZWCAD 2026\ffmpeg.exe"
MAX_CLIP = 15.0
FPS = 30


def ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def duration(path):
    err = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    h, m, sec = err.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def banner(path, failover, recovery):
    # Top strip (200 px) above the panel, which is scaled down to fit below it
    html = f"""<html><body style="margin:0;width:1080px;height:1920px;background:transparent;
      font-family:'Segoe UI',sans-serif">
      <div style="position:absolute;top:22px;left:0;right:0;text-align:center">
        <span style="background:#f85149;color:#fff;font-weight:800;font-size:44px;letter-spacing:3px;
          padding:10px 30px;border-radius:14px">● REAL ATTACK · LIVE ON AWS</span></div>
      <div style="position:absolute;top:120px;left:0;right:0;text-align:center;color:#e6edf3;
        font-size:42px;font-weight:700">Failover: {failover:g} s &nbsp;·&nbsp; Back to 100%: {recovery:g} s</div>
      </body></html>"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(html)
        pg.screenshot(path=str(path), omit_background=True)
        b.close()


def main():
    live, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    r = json.load(open(live / "results.json", encoding="utf-8-sig"))
    real = live / "panel.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(live / "frames.txt"), "-vf", f"fps={FPS},scale=1080:1920", "-c:v", "libx264",
       "-crf", "18", "-pix_fmt", "yuv420p", str(real))

    a, f, rec = r["attack_at"], r["failover_s"], r["recovery_s"]
    s1_start = max(0.0, a - 2)
    s1_end = a + f + 3
    s2_end = a + rec + 2
    len1 = s1_end - s1_start
    # If the real-speed part is already too long, speed it up too
    speed1 = max(1.0, len1 / (MAX_CLIP * 0.6))
    room = MAX_CLIP - len1 / speed1
    speed2 = max(1.0, (s2_end - s1_end) / max(room, 1.0))

    png = live / "banner.png"
    banner(png, f, rec)
    clip = live / "clip.mp4"
    ff("-i", str(real), "-i", str(png), "-filter_complex",
       f"[0:v]trim={s1_start}:{s1_end},setpts=(PTS-STARTPTS)/{speed1}[a];"
       f"[0:v]trim={s1_end}:{s2_end},setpts=(PTS-STARTPTS)/{speed2}[b];"
       f"[a][b]concat=n=2:v=1,scale=968:1720,pad=1080:1920:56:200:color=0x0d1117[c];"
       f"[c][1:v]overlay=0:0,fps={FPS}[v]",
       "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(clip))

    joined = live / "joined.mp4"
    ff("-i", str(REEL / "out" / "reel_intro_EN.mp4"), "-i", str(clip), "-i", str(REEL / "out" / "endcard.mp4"),
       "-filter_complex", f"[0:v]fps={FPS},setsar=1[x];[1:v]setsar=1[y];[2:v]fps={FPS},setsar=1[z];"
       "[x][y][z]concat=n=3:v=1[v]", "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(joined))

    dur = duration(joined)
    wav = live / "music.wav"
    subprocess.run([sys.executable, str(REEL / "music.py"), str(wav), f"{dur + 0.5:.1f}"], check=True)
    ff("-i", str(joined), "-i", str(wav), "-filter:a", "volume=0.4", "-c:v", "copy", "-c:a", "aac",
       "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out))
    print(f"Reel ready: {out} ({dur:.1f} s). Clip speeds: x{speed1:.1f} then x{speed2:.1f}")


if __name__ == "__main__":
    main()
