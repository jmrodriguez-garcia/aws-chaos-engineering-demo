"""Render intro.html frame by frame and encode it to MP4 (1080x1920, 30 fps)."""
import subprocess, sys, pathlib
from playwright.sync_api import sync_playwright

FFMPEG = r"C:\Program Files\ZWSOFT\ZWCAD 2026\ffmpeg.exe"
cut, lang, out = sys.argv[1], sys.argv[2], sys.argv[3]
page_url = pathlib.Path(__file__).with_name("intro.html").resolve().as_uri() + f"?cut={cut}&lang={lang}&record=1"
FPS = 30

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1080, "height": 1920})
    page.goto(page_url)
    total = page.evaluate("window.TOTAL")
    frames = int(total / 1000 * FPS) + 1
    ff = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "18",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for f in range(frames):
        page.evaluate(f"window.renderAt({f * 1000 / FPS})")
        ff.stdin.write(page.locator("#stage").screenshot(type="jpeg", quality=95))
        if f % 300 == 0:
            print(f"{cut}: {f}/{frames}", flush=True)
    ff.stdin.close(); ff.wait(); b.close()
print("done", out, round(total / 1000, 1), "s")
