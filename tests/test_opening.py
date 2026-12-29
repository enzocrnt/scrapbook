"""The desktop icon, and the files a page needs."""

import os
import re
import sys
import unittest
from pathlib import Path

from scrapbook import plan as planning
from scrapbook import shortcut
from scrapbook.server import WEB

from .helpers import TempCase


class Icon(TempCase):
    def test_the_icon(self):
        if sys.platform != "win32":
            with self.assertRaises(planning.Refused):
                shortcut.make([Path(self.root)])
            return
        [made] = shortcut.make([Path(self.root)])
        self.assertIn("start.pyw".encode("utf-16-le"), made.read_bytes())
        self.assertTrue(all(os.path.exists(part) for part in shortcut.way_in()))


class Page(unittest.TestCase):
    def test_every_file_the_page_asks_for_is_there(self):
        page = Path(WEB, "index.html").read_text(encoding="utf-8")
        wanted = re.findall(r'(?:src|href)="/web/([^"]+)"', page)
        self.assertIn("main.js", wanted)
        for name in wanted:
            self.assertTrue(Path(WEB, name).is_file(), name)

    def test_the_page_uses_nothing_from_the_internet(self):
        for path in Path(WEB).rglob("*"):
            if path.suffix in (".html", ".css", ".js"):
                links = set(re.findall(r"https?://[^\s\"'`)]+", path.read_text(encoding="utf-8"))) - {"http://www.w3.org/2000/svg"}
                self.assertEqual(links, set(), path.name)

    def test_every_button_does_something(self):
        code = {p.name: p.read_text(encoding="utf-8") for p in Path(WEB).glob("*.js")}
        clicks = code["main.js"].split("const CLICKS = {")[1].split("\n};")[0]
        known = set(re.findall(r"(?:^|[,\s])(\w+): (?:async )?(?:\(|\w+ =>)", clicks)) | {"more"}
        for name, text in code.items():
            for button in re.findall(r"<button[^`]*?>", text):
                used = [d for d in re.findall(r"data-(\w+)", button)]
                if used and "id=" not in button and "${" not in button.split("data-")[0]:
                    self.assertTrue(known & set(used), f"{name}: {button[:120]}")


if __name__ == "__main__":
    unittest.main()
