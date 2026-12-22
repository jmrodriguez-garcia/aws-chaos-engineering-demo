"""Builds the final reel: animation + real clip (15 s max) + red end card + music.

Usage: python build_reel.py <live_dir> <out.mp4>
Also writes <out>_HOOK.mp4: the same reel opening with 2 s of the real attack.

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
FAST = 10  # speed of the recovery part of the clip
HOOK = 2.0  # seconds of real footage before the animation (hook version only)
HOOK_SRC = 3.0  # real seconds shown in the hook (from 1.8 s before DOWN), sped up to fit HOOK
# Part of panel.mp4 (1080x1920, stretched from 1080x1560) with the timer, both zones and the buttons
CROP_X, CROP_Y, CROP_W, CROP_H = 20, 234, 1040, 485
HOOK_W, HOOK_H, HOOK_X, HOOK_Y = 1000, 380, 40, 600
PANEL_W, PANEL_H, PANEL_X, PANEL_Y = 760, 1098, 160, 250  # where the real panel goes
FPS = 30


def ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def duration(path):
    err = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    h, m, sec = err.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def shot(html, path):
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(html)
        pg.screenshot(path=str(path))
        b.close()


def hook_background(path, preview=False):
    """Hook frame: zoomed crop of the panel in the middle, one big line under it."""
    shot(f"""<html><body style="margin:0;width:1080px;height:1920px;
      background:radial-gradient(ellipse at 50% 35%, #18202b 0%, #0d1117 70%);
      font-family:'Segoe UI',system-ui,sans-serif;color:#e6edf3">
      <div style="position:absolute;left:{HOOK_X - 4}px;top:{HOOK_Y - 4}px;width:{HOOK_W + 8}px;
        height:{HOOK_H + 8}px;border-radius:18px;background:#30363d"></div>
      <h1 style="position:absolute;left:0;right:0;top:{HOOK_Y + HOOK_H + 90}px;margin:0;text-align:center;
        font-size:120px;line-height:1.1">This is real.</h1>
      {'<div style="position:absolute;top:22px;right:26px;font-size:26px;font-weight:700;color:#8b949e;border:2px solid #8b949e;border-radius:8px;padding:2px 12px">PREVIEW · example times</div>' if preview else ''}
      </body></html>""", path)


def background(path, failover, recovery, zone, preview=False):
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
        <h1 style="font-size:80px;margin:0 0 20px;line-height:1.1">Back to 100% in {recovery:g} s</h1>
        <p style="font-size:52px;margin:0;line-height:1.35">Traffic moved to zone {other} in {failover:g} s.</p>
      </div>
      {'<div style="position:absolute;top:22px;right:26px;font-size:26px;font-weight:700;color:#8b949e;border:2px solid #8b949e;border-radius:8px;padding:2px 12px">PREVIEW · example times</div>' if preview else ''}
      <div style="position:absolute;left:0;right:0;bottom:28px;text-align:center;font-size:28px;
        color:#8b949e">github.com/jmrodriguez-garcia</div>
      </body></html>"""
    shot(html, path)


def zone_down_at(live, after):
    """Time in the recording when zone A first shows DOWN (red) in the panel."""
    from PIL import Image
    t, name = 0.0, None
    for line in (live / "frames.txt").read_text().splitlines():
        if line.startswith("file "):
            name = line[5:]
        elif line.startswith("duration ") and name:
            if t >= after:
                im = Image.open(live / name).convert("RGB").crop((20, 300, 540, 480)).resize((130, 45))
                if sum(1 for r, g, b in im.getdata() if r > 200 and g < 120 and b < 110) > 3:
                    return t
            t += float(line[9:])
    return after + 1.0


def main():
    live, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    r = json.load(open(live / "results.json", encoding="utf-8-sig"))
    real = live / "panel.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(live / "frames.txt"), "-vf", f"fps={FPS},scale=1080:1920", "-c:v", "libx264",
       "-crf", "18", "-pix_fmt", "yuv420p", str(real))

    a, f, rec = r["attack_at"], r["failover_s"], r["recovery_s"]
    # 1) the click and the failover, a bit sped up; 2) the whole recovery at x10 with a badge;
    # 3) the panel back to UP at real speed, held on screen before the end card
    s1_start, s1_end = max(0.0, a - 1.5), a + f + 1.5
    s2_end = a + rec
    s3_end = min(s2_end + 3.0, duration(real) - 0.1)
    speed1 = max(1.0, (s1_end - s1_start) / 6.0)
    len1 = (s1_end - s1_start) / speed1
    len2 = (s2_end - s1_end) / FAST

    png = live / "background.png"
    background(png, f, rec, r["zone"], r.get("preview", False))
    badge = live / "badge.png"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 220, "height": 96})
        pg.set_content("<html><body style='margin:0;background:transparent'><div style='margin:8px;"
                       "padding:6px 0;width:204px;text-align:center;border-radius:14px;background:#d29922;"
                       "color:#0d1117;font:800 52px Segoe UI,system-ui,sans-serif'>"
                       f"x{FAST:g} &#9654;&#9654;</div></body></html>")
        pg.screenshot(path=str(badge), omit_background=True)
        b.close()
    clip = live / "clip.mp4"
    ff("-i", str(real), "-loop", "1", "-i", str(png), "-i", str(badge), "-filter_complex",
       f"[0:v]trim={s1_start}:{s1_end},setpts=(PTS-STARTPTS)/{speed1}[a];"
       f"[0:v]trim={s1_end}:{s2_end},setpts=(PTS-STARTPTS)/{FAST}[b];"
       f"[0:v]trim={s2_end}:{s3_end},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=1.2[c];"
       f"[a][b][c]concat=n=3:v=1,scale={PANEL_W}:{PANEL_H}[p];"
       f"[1:v][p]overlay={PANEL_X}:{PANEL_Y}:shortest=1[m];"
       f"[m][2:v]overlay={PANEL_X + PANEL_W - 250}:{PANEL_Y + PANEL_H - 130}:"
       f"enable='between(t,{len1:.2f},{len1 + len2:.2f})',fps={FPS},"
       "fade=t=in:st=0:d=0.4,format=yuv420p[v]",
       "-map", "[v]", "-c:v", "libx264", "-crf", "18", str(clip))

    hook_png = live / "hook_background.png"
    hook_background(hook_png, r.get("preview", False))
    hook = live / "hook.mp4"
    # The moment zone A turns red (UP -> DOWN), zoomed so it reads on a phone
    h0 = max(0.0, zone_down_at(live, a) - 1.8)
    ff("-i", str(real), "-loop", "1", "-i", str(hook_png), "-filter_complex",
       f"[0:v]trim={h0}:{h0 + HOOK_SRC},setpts=(PTS-STARTPTS)/{HOOK_SRC / HOOK},"
       f"crop={CROP_W}:{CROP_H}:{CROP_X}:{CROP_Y},scale={HOOK_W}:{HOOK_H}[p];"
       f"[1:v][p]overlay={HOOK_X}:{HOOK_Y}:shortest=1,fps={FPS},"
       f"fade=t=out:st={HOOK - 0.25}:d=0.25,format=yuv420p[v]",
       "-map", "[v]", "-c:v", "libx264", "-crf", "18", str(hook))

    intro, end = REEL / "out" / "reel_intro_EN.mp4", REEL / "out" / "endcard.mp4"
    hooked = out.with_name(out.stem + "_HOOK" + out.suffix)
    for target, parts in ((out, [intro, clip, end]), (hooked, [hook, intro, clip, end])):
        finish(live, target, parts)


def finish(live, out, parts):
    """Joins the parts and adds the music."""
    joined = live / ("joined_" + out.stem + ".mp4")
    inputs = [x for part in parts for x in ("-i", str(part))]
    chains = "".join(f"[{i}:v]fps={FPS},scale=1080:1920,setsar=1[v{i}];" for i in range(len(parts)))
    pads = "".join(f"[v{i}]" for i in range(len(parts)))
    ff(*inputs, "-filter_complex", f"{chains}{pads}concat=n={len(parts)}:v=1[v]",
       "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(joined))

    dur = duration(joined)
    wav = live / "music.wav"
    subprocess.run([sys.executable, str(REEL / "music.py"), str(wav), f"{dur + 0.5:.1f}"], check=True)
    ff("-i", str(joined), "-i", str(wav), "-filter:a", "volume=0.4", "-c:v", "copy", "-c:a", "aac",
       "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out))
    print(f"Reel ready: {out} ({dur:.1f} s)")


if __name__ == "__main__":
    main()
