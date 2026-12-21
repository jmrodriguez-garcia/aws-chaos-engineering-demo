"""Writes the real numbers of the live test into the README and the defence cheat sheet.

Usage: python fill_docs.py <live_dir> [--dry]
With --dry it only prints what it would change.
"""
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
CHEAT = pathlib.Path(r"C:\Users\Juan Miguel\Desktop\CERTS AWS\Chuleta_proyecto_chaos_demo.html")

WIP = ("> Work in progress. Screenshots, the demo video and real recovery times "
       "will come after the first live test.")
CHEAT_GAP = "(rellenar con el dato real del martes)"


def main():
    live = pathlib.Path(sys.argv[1])
    dry = "--dry" in sys.argv
    r = json.load(open(live / "results.json", encoding="utf-8-sig"))
    day = datetime.date.today().strftime("%d %b %Y")
    f, rec, failed = r["failover_s"], r["recovery_s"], r["failed"]

    readme_new = (
        f"## Live test ({day})\n\n"
        f"Whole-zone failure ({r['zone']}), measured from the browser through CloudFront:\n\n"
        f"- **Failover:** {f:g} s until every answer came from the other zone.\n"
        f"- **Back to 100%:** {rec:g} s until the Auto Scaling Group was full and healthy again.\n"
        f"- **Failed requests during the test:** {failed}.\n\n"
        "Video: [docs/media/demo.mp4](docs/media/demo.mp4) · Raw output: [docs/live/](docs/live/)"
    )
    cheat_new = (f"en el directo del {day}: la web cambió a la otra zona en {f:g} s "
                 f"y volvió al 100 % en {rec:g} s.")

    s = README.read_text(encoding="utf-8")
    if WIP not in s:
        sys.exit("README: the work-in-progress line is not there any more (already filled?)")
    c = CHEAT.read_text(encoding="utf-8")
    if CHEAT_GAP not in c:
        sys.exit("Cheat sheet: the gap to fill is not there any more (already filled?)")

    print("README gets:\n" + readme_new + "\n\nCheat sheet gets:\n  " + cheat_new)
    if dry:
        print("\n(dry run, nothing written)")
        return
    README.write_text(s.replace(WIP, readme_new), encoding="utf-8")
    CHEAT.write_text(c.replace(CHEAT_GAP, cheat_new), encoding="utf-8")

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(CHEAT.as_uri())
        pg.pdf(path=str(CHEAT.with_suffix(".pdf")), format="A4", print_background=True, prefer_css_page_size=True)
        b.close()
    print("README and cheat sheet (HTML + PDF) updated.")


if __name__ == "__main__":
    main()
