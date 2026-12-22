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
HOOK = 2.0  # seconds of real footage before the animation
PANEL_W, PANEL_H, PANEL_X, PANEL_Y = 760, 1098, 160, 250  # where the real panel goes
FPS = 30


def ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def duration(path):
    err = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    h, m, sec = err.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def background(path, failover, recovery, zone, preview=False, hook=False):
    """Full frame in the reel's style: the real panel goes in the window, the caption below it."""
    letter = zone[-1].upper()
    other = "B" if letter == "A" else "A"
    html = f"""<html><body style="margin:0;width:1080px;height:1920px;
      background:radial-gradient(ellipse at 50% 30%, #18202b 0%, #0d1117 70%);
      font-family:'Segoe UI',system-ui,sans-serif;color:#e6edf3">
      <div style="position:absolute;left:{PANEL_X - 4}px;top:{PANEL_Y - 4}px;width:{PANEL_W + 8}px;
        height:{PANEL_H + 8}px;border-radius:22px;background:#30363d"></div>
      <div style="position:absolute;left:70px;right:70px;top:1460px;text-align:center">
        <div style="font-size:34px;letter-spacing:4px;color:#f0883e;font-weight:700;margin-bottom:14px">
          <span style="color:#f85149">●</span> LIVE ON AWS · ZONE {letter} DOWN</div>
        {f'<h1 style="font-size:80px;margin:0 0 20px;line-height:1.1">This is a real attack.</h1>' if hook else
         f'<h1 style="font-size:80px;margin:0 0 20px;line-height:1.1">Back to 100% in {recovery:g} s</h1>'
         f'<p style="font-size:52px;margin:0;line-height:1.35">Traffic moved to zone {other} in {failover:g} s.</p>'}
      </div>
      {'<div style="position:absolute;top:22px;right:26px;font-size:26px;font-weight:700;color:#8b949e;border:2px solid #8b949e;border-radius:8px;padding:2px 12px">PREVIEW · example times</div>' if preview else ''}
      <div style="position:absolute;left:0;right:0;bottom:28px;text-align:center;font-size:28px;
        color:#8b949e">github.com/jmrodriguez-garcia</div>
      </body></html>"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(html)
        pg.screenshot(path=str(path))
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

    png = live / "background.png"
    background(png, f, rec, r["zone"], r.get("preview", False))
    clip = live / "clip.mp4"
    ff("-i", str(real), "-loop", "1", "-i", str(png), "-filter_complex",
       f"[0:v]trim={s1_start}:{s1_end},setpts=(PTS-STARTPTS)/{speed1}[a];"
       f"[0:v]trim={s1_end}:{s2_end},setpts=(PTS-STARTPTS)/{speed2}[b];"
       f"[a][b]concat=n=2:v=1,scale={PANEL_W}:{PANEL_H}[p];"
       f"[1:v][p]overlay={PANEL_X}:{PANEL_Y}:shortest=1,fps={FPS},"
       "fade=t=in:st=0:d=0.4,format=yuv420p[v]",
       "-map", "[v]", "-c:v", "libx264", "-crf", "18", str(clip))

    # 2 s hook before the animation: the real panel right as zone A goes down
    hook_png = live / "hook_background.png"
    background(hook_png, f, rec, r["zone"], r.get("preview", False), hook=True)
    hook = live / "hook.mp4"
    h0 = a + 0.5
    ff("-i", str(real), "-loop", "1", "-i", str(hook_png), "-filter_complex",
       f"[0:v]trim={h0}:{h0 + HOOK},setpts=PTS-STARTPTS,scale={PANEL_W}:{PANEL_H}[p];"
       f"[1:v][p]overlay={PANEL_X}:{PANEL_Y}:shortest=1,fps={FPS},"
       f"fade=t=out:st={HOOK - 0.3}:d=0.3,format=yuv420p[v]",
       "-map", "[v]", "-c:v", "libx264", "-crf", "18", str(hook))

    joined = live / "joined.mp4"
    ff("-i", str(hook), "-i", str(REEL / "out" / "reel_intro_EN.mp4"), "-i", str(clip),
       "-i", str(REEL / "out" / "endcard.mp4"),
       "-filter_complex", f"[0:v]setsar=1[h];[1:v]fps={FPS},setsar=1[x];[2:v]setsar=1[y];[3:v]fps={FPS},setsar=1[z];"
       "[h][x][y][z]concat=n=4:v=1[v]", "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(joined))

    dur = duration(joined)
    wav = live / "music.wav"
    subprocess.run([sys.executable, str(REEL / "music.py"), str(wav), f"{dur + 0.5:.1f}"], check=True)
    ff("-i", str(joined), "-i", str(wav), "-filter:a", "volume=0.4", "-c:v", "copy", "-c:a", "aac",
       "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out))
    print(f"Reel ready: {out} ({dur:.1f} s). Clip speeds: x{speed1:.1f} then x{speed2:.1f}")


if __name__ == "__main__":
    main()
