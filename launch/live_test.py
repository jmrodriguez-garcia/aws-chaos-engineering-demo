"""Live test of the demo, through CloudFront, exactly as a visitor sees it.

  python live_test.py wait   <url>                     wait for 2 healthy servers and /app/ answering
  python live_test.py record <url> <out_dir> [zone]    record the panel, press "kill a zone", measure
  python live_test.py dry    <url> <out_dir>           record 5 s of the panel, no attack (pipeline test)

`record` writes <out_dir>/frames/ (timed 1080x1920 screenshots), <out_dir>/frames.txt
(ffmpeg concat list) and <out_dir>/results.json:
  attack_at      seconds into the video when the button was pressed
  failover_s     seconds from the click until every answer comes from the other zone
  recovery_s     seconds until the ASG is full and healthy again (the panel's own timer)
  failed         requests that got no answer during the test
"""
import json
import pathlib
import sys
import threading
import time
import urllib.request

from playwright.sync_api import sync_playwright


def get_json(url, timeout=3):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def healthy_count(status):
    return sum(1 for i in status.get("instances", []) if i.get("health") == "healthy")


def wait(url, limit=900):
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            st = get_json(url + "/api/status")
            app = get_json(url + "/app/whoami")
            if st.get("online") and healthy_count(st) >= 2 and app.get("az"):
                print(f"Ready after {time.time() - t0:.0f} s: 2 healthy, /app/ answers from {app['az']}")
                return
            print(f"  waiting... healthy={healthy_count(st)}", flush=True)
        except Exception as e:
            print(f"  waiting... ({type(e).__name__})", flush=True)
        time.sleep(10)
    sys.exit("Timeout: the servers did not become healthy")


class Probe(threading.Thread):
    """Calls /app/whoami twice a second and writes down which zone answered."""

    def __init__(self, url):
        super().__init__(daemon=True)
        self.url, self.log, self.stop = url, [], False

    def run(self):
        while not self.stop:
            t = time.time()
            try:
                az = get_json(self.url + "/app/whoami", timeout=2).get("az")
            except Exception:
                az = None
            self.log.append((t, az))
            time.sleep(max(0, 0.5 - (time.time() - t)))


def failover_time(log, t_attack, zone):
    """Seconds from the click until every answer comes from the other zone.

    Stops looking once the other zone has answered 10 times in a row: after that,
    answers from the killed zone are its replacement instance, not the old one.
    """
    clean_from, streak = t_attack, 0
    for t, az in log:
        if t < t_attack:
            continue
        if az is None or az == zone:
            streak = 0
        else:
            if streak == 0:
                clean_from = t
            streak += 1
            if streak >= 10:
                break
    return round(clean_from - t_attack, 1)


def record(url, out, zone, dry=False, limit=720):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    probe = Probe(url)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 540, "height": 780}, device_scale_factor=2)
        page = ctx.new_page()
        cam = Camera(page, out)

        # Always kill the chosen zone, so the video matches the animation ("zone A")
        def pick_zone(route):
            body = json.loads(route.request.post_data or "{}")
            body["az"] = zone
            route.continue_(post_data=json.dumps(body))
        page.route("**/api/attack", pick_zone)

        page.goto(url)
        # The footer and subtitle are not needed in the clip; it keeps the buttons on screen
        page.add_style_tag(content="footer, .sub { display: none !important; }")
        page.wait_for_timeout(1500)
        if dry:
            cam.film(5)
            cam.save()
            ctx.close()
            browser.close()
            json.dump({"attack_at": 1.0, "failover_s": 2.0, "recovery_s": 3.0, "failed": 0,
                       "zone": zone, "dry": True}, open(out / "results.json", "w"), indent=2)
            print("Dry run: 5 s recorded, no attack.")
            return

        probe.start()
        cam.film(6)  # a few seconds of the site working normally
        before = get_json(url + "/api/status")
        if not before.get("online") or healthy_count(before) < 2:
            sys.exit("The site is not healthy, not attacking")

        t_attack = time.time()
        page.click("#btn-az")
        print(f"Attack sent to {zone}: {page.inner_text('#msg')!r}", flush=True)

        recovered, seen_broken, st = None, False, before
        while time.time() - t_attack < limit:
            cam.film(2)
            try:
                st = get_json(url + "/api/status")
            except Exception:
                continue
            if st.get("recovering_for") is not None:
                seen_broken = True
            elif seen_broken and st.get("online") and healthy_count(st) >= 2:
                recovered = time.time()
                break
        cam.film(4)  # show the panel back to normal
        probe.stop = True
        cam.save()
        ctx.close()
        browser.close()

    if not recovered:
        sys.exit("Did not recover in time; video saved, check the ASG")
    results = {
        "attack_at": round(t_attack - cam.shots[0][0], 1),
        "failover_s": failover_time(probe.log, t_attack, zone),
        "recovery_s": round(recovered - t_attack),
        "failed": sum(1 for t, az in probe.log if az is None),
        "zone": zone,
        "panel_recovery_s": st.get("last_recovery"),
    }
    json.dump(results, open(out / "results.json", "w"), indent=2)
    json.dump(probe.log, open(out / "probe_log.json", "w"))
    print(json.dumps(results, indent=2))


class Camera:
    """Takes screenshots as fast as it can and remembers when each one was taken."""

    def __init__(self, page, out):
        self.page, self.dir, self.shots = page, out / "frames", []
        self.dir.mkdir(exist_ok=True)

    def film(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            path = self.dir / f"{len(self.shots):05d}.jpg"
            self.page.screenshot(path=str(path), type="jpeg", quality=88)
            self.shots.append((time.time(), path.name))

    def save(self):
        lines = ["ffconcat version 1.0"]
        for (t, name), nxt in zip(self.shots, self.shots[1:] + [(self.shots[-1][0] + 0.1, None)]):
            lines += [f"file frames/{name}", f"duration {nxt[0] - t:.3f}"]
        lines.append(f"file frames/{self.shots[-1][1]}")
        (self.dir.parent / "frames.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        fps = len(self.shots) / (self.shots[-1][0] - self.shots[0][0] + 0.1)
        print(f"{len(self.shots)} frames, ~{fps:.1f} per second")


if __name__ == "__main__":
    cmd, url = sys.argv[1], sys.argv[2].rstrip("/")
    if cmd == "wait":
        wait(url)
    elif cmd == "record":
        record(url, sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "eu-west-1a")
    elif cmd == "dry":
        record(url, sys.argv[3], "eu-west-1a", dry=True)
    else:
        sys.exit(__doc__)
