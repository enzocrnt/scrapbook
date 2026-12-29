"""Build the website into _site/: the landing page, plus the demo made from the approved mockup.

    python tools/build_site.py
"""

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"
NOTE = """<style>
.demo-note { position: fixed; left: 50%; bottom: 10px; translate: -50% 0; z-index: 30; margin: 0; padding: 8px 14px; background: #fdf8ea; color: #26221f; font: 14px/1.4 system-ui, sans-serif; border-radius: 3px 5px 4px 6px; box-shadow: 0 3px 8px #0008; }
.demo-note a { color: #1f5148; } .demo-note button { margin-left: 8px; border: 0; background: none; color: #1f5148; font: inherit; text-decoration: underline; cursor: pointer; }
</style>
<p class="demo-note">These are painted sample photos. Nothing on your computer is read or changed. <a href="../">Get Scrapbook</a><button onclick="this.parentNode.remove()">Hide</button></p>
"""


def swap(text, old, new):
    if old not in text:
        raise SystemExit(f"The mockup changed: {old!r} isn't in it anymore.")
    return text.replace(old, new)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "site", OUT)
    for source, name in (("scrapbook/web/icon.svg", "icon.svg"), ("docs/album.jpg", "album.jpg"), ("docs/sort.jpg", "sort.jpg")):
        shutil.copy2(ROOT / source, OUT / name)
    page = (ROOT / "mockup" / "scrapbook.html").read_text(encoding="utf-8")
    page = swap(page, "<title>Scrapbook (mockup)</title>", '<title>Scrapbook demo</title>\n<link rel="icon" href="../icon.svg">')
    shutil.copytree(ROOT / "scrapbook" / "web" / "fonts", OUT / "fonts")
    page, links = re.subn(r"<link[^>]*https://fonts\.[^>]*>\n?", "", page)  # the site's own copies are used instead
    if not links or "https://fonts." in page:
        raise SystemExit("The mockup's font links changed.")
    page = swap(page, "</title>", '</title>\n<link rel="stylesheet" href="../fonts/fonts.css">')
    # The same fix as in the app's own turn(): no scrollbar flashes up while a page turns.
    page = swap(page, "book.append(under, leaf);", "document.body.style.overflowY = document.documentElement.scrollHeight > document.documentElement.clientHeight ? 'scroll' : 'hidden'; book.append(under, leaf);")
    page = swap(page, "leaf.remove(); under.remove();", "leaf.remove(); under.remove(); document.body.style.overflowY = '';")
    page = swap(page, "Mockup options</button>", "Demo options</button>")
    page = swap(page, '<b class="mt">mockup options</b>', '<b class="mt">demo options</b>')
    page = swap(page, "This mockup keeps showing sample photos.", "This demo keeps showing sample photos.")
    page = swap(page, "</header>\n", "</header>\n" + NOTE)
    (OUT / "demo").mkdir()
    (OUT / "demo" / "index.html").write_text(page, encoding="utf-8")
    files = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"Built {len(files)} files, {sum(p.stat().st_size for p in files) // 1024} KB, in _site")


if __name__ == "__main__":
    main()
