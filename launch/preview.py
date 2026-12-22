"""Preview of the live clip without switching anything on.

Opens the real panel (through CloudFront) but answers /api/status, /app/whoami
and /api/attack with made-up data that follows a zone failure. The times are
EXAMPLES, not measurements. Writes the same files as `live_test.py record`.

Usage: python preview.py <url> <out_dir>
"""
import json
import pathlib
import sys
import time

from playwright.sync_api import sync_playwright

from live_test import Camera

A_OLD, B, A_NEW = "i-0a71c3e9d2b4f5a61", "i-0b92d4f1e3c5a6b72", "i-0c13e5a2f4d6b7c83"
FAILOVER, A_STARTS, RECOVERED = 8, 22, 48  # seconds after the click (examples)


def main():
    url, out = sys.argv[1].rstrip("/"), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    clicked = {"t": None}

    def since():
        return None if clicked["t"] is None else time.time() - clicked["t"]

    def status(route):
        s = since()
        inst = [{"id": B, "az": "eu-west-1b", "lifecycle": "InService", "health": "healthy"}]
        if s is None:
            inst.append({"id": A_OLD, "az": "eu-west-1a", "lifecycle": "InService", "health": "healthy"})
        elif s < FAILOVER + 4:
            inst.append({"id": A_OLD, "az": "eu-west-1a", "lifecycle": "Terminating", "health": "draining"})
        elif s >= A_STARTS:
            inst.append({"id": A_NEW, "az": "eu-west-1a", "lifecycle": "InService",
                         "health": "healthy" if s >= RECOVERED else "initial"})
        done = s is not None and s >= RECOVERED
        body = {
            "online": True, "now": int(time.time()), "desired": 2, "instances": inst,
            "recovering_for": int(s) if s is not None and not done else None,
            "last_target": {"az": "eu-west-1a"} if s is not None else None, "last_type": "az",
            "attacks": 1 if s is not None else 0, "last_recovery": RECOVERED if done else None,
            "best_recovery": RECOVERED if done else None, "avg_recovery": RECOVERED if done else None,
            "last_attack_ago": int(s) if s is not None else None, "az_left_today": 19 if s else 20,
            "next_server_attack": max(0, 120 - int(s)) if s is not None else 0,
            "next_az_attack": max(0, 600 - int(s)) if s is not None else 0,
        }
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    turn = {"n": 0}

    def whoami(route):
        s = since()
        turn["n"] += 1
        a_alive = s is None or s < FAILOVER or s >= RECOVERED
        if a_alive and turn["n"] % 2:
            az, iid = "eu-west-1a", (A_NEW if s is not None and s >= RECOVERED else A_OLD)
        else:
            az, iid = "eu-west-1b", B
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"instance": iid, "az": az, "ip": "10.0.1.10", "uptime": 300}))

    def attack(route):
        clicked["t"] = time.time()
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"ok": True, "type": "az", "target": {"az": "eu-west-1a"}}))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 540, "height": 780}, device_scale_factor=2)
        page = ctx.new_page()
        page.route("**/api/status", status)
        page.route("**/app/whoami", whoami)
        page.route("**/api/attack", attack)
        cam = Camera(page, out)
        page.goto(url)
        page.add_style_tag(content="footer, .sub { display: none !important; }")
        page.wait_for_timeout(2500)
        cam.film(6)
        t_click = time.time()
        page.click("#btn-az")
        cam.film(RECOVERED + 6)
        cam.save()
        ctx.close()
        browser.close()

    json.dump({"attack_at": round(t_click - cam.shots[0][0], 1), "failover_s": FAILOVER,
               "recovery_s": RECOVERED, "failed": 0, "zone": "eu-west-1a", "preview": True},
              open(out / "results.json", "w"), indent=2)
    print("Preview recorded (example times, not real).")


if __name__ == "__main__":
    main()
