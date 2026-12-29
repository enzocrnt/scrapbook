"""Deleting, cleaning up, copying out, sorting from the page, and safety rule 11 for the local server."""

import base64
import http.client
import io
import json
import os
import threading
import unittest
from datetime import datetime
from unittest import mock

from PIL import Image

from scrapbook import app as apps
from scrapbook import plan as planning
from scrapbook import server
from scrapbook.layout import Layout
from scrapbook.settings import write_layout

from .helpers import APRIL
from .test_album import AppCase

M = "2026/2026-04 April/Photos"


class Actions(AppCase):
    def setUp(self):
        super().setUp()
        self.put(f"{M}/a.jpg", color=1)
        self.put(f"{M}/b.jpg", color=2)
        self.before = self.tree(self.album)
        self.desk = os.path.join(self.root, "desk")
        os.mkdir(self.desk)
        self.patch(mock.patch("scrapbook.app.desktop", lambda: self.desk))
        self.open()

    def test_delete_and_undo(self):
        done = self.finish(self.app.delete(self.ids("a.jpg")))
        self.assertEqual(self.names(), [f"{M}/b.jpg"])
        self.assertEqual(len(self.app.album.photos), 1)
        self.finish(self.app.undo(done["run"]))
        self.assertEqual(self.tree(self.album), self.before)
        self.assertEqual(len(self.app.album.photos), 2)

    def test_undo_delete_never_replaces_a_new_file(self):
        done = self.finish(self.app.delete(self.ids("a.jpg")))
        self.write(f"{M}/a.jpg", b"new", root=self.album)
        left = self.finish(self.app.undo(done["run"]))["left"]
        self.assertEqual(len(left), 1)
        self.assertEqual(self.tree(self.album)[f"{M}/a.jpg"], b"new")
        self.assertEqual(len(os.listdir(self.trash)), 1)

    def test_without_a_recycle_bin_it_asks_before_deleting_for_good(self):
        with mock.patch("scrapbook.bin.problem", lambda path: "this drive has no Recycle Bin"):
            answer = self.app.delete(self.ids("a.jpg"))
            self.assertEqual(answer["result"], {"forever": "this drive has no Recycle Bin"})
            self.assertEqual(self.tree(self.album), self.before)
        done = self.finish(self.app.delete(self.ids("a.jpg"), forever=True))
        self.assertEqual(self.names(), [f"{M}/b.jpg"])
        self.assertFalse(self.app.run_details(done["run"])["undoable"])

    def test_a_file_changed_since_the_album_opened_is_kept(self):
        self.write(f"{M}/a.jpg", b"edited just now", root=self.album)
        done = self.finish(self.app.delete(self.ids("a.jpg")))
        self.assertEqual(len(done["skipped"]), 1)
        self.assertEqual(self.tree(self.album)[f"{M}/a.jpg"], b"edited just now")

    def test_cleaning_duplicates_always_leaves_one(self):
        self.put("2026/2026-05 May/Photos/again.jpg", color=1)
        self.put("2026/2026-05 May/Photos/once more.jpg", color=1)
        self.open()
        pairs = self.finish(self.app.find_twins())["pairs"]
        self.assertEqual(len(pairs), 2)
        everything = [p.id for p in self.app.album.photos]
        self.finish(self.app.clean(everything, twins=True))
        self.assertEqual(sorted(self.tree(self.album).values()), sorted(self.before.values()))

    def test_a_duplicate_stays_when_its_twin_changed(self):
        self.put("2026/2026-05 May/Photos/again.jpg", color=1)
        self.open()
        [[extra, stays]] = self.finish(self.app.find_twins())["pairs"]
        self.write(self.app.file(stays).rel.replace(os.sep, "/"), b"changed", root=self.album)
        path = self.app.file(extra).path
        self.finish(self.app.clean([extra], twins=True))
        self.assertTrue(os.path.exists(path))

    def test_copy_to_a_folder(self):
        self.finish(self.app.copy_out(self.ids("a.jpg", "b.jpg"), self.desk, "Edit"))
        self.assertEqual(sorted(self.tree(self.desk).values()), sorted(self.before.values()))
        self.finish(self.app.copy_out(self.ids("a.jpg"), self.desk, "Edit"))
        self.assertEqual(sorted(self.tree(self.desk)), ["Edit/a.jpg", "Edit/a_2.jpg", "Edit/b.jpg"])
        self.assertEqual(self.tree(self.album), self.before)
        for place, name in [(self.album, "Inside"), (self.desk, "a/b"), (self.desk, "..")]:
            with self.subTest(name), self.assertRaises(planning.Refused):
                self.app.copy_out(self.ids("a.jpg"), place, name)

    def test_undoing_a_copy_out_recycles_only_the_copies(self):
        done = self.finish(self.app.copy_out(self.ids("a.jpg"), self.desk, "Edit"))
        self.finish(self.app.undo(done["run"]))
        self.assertEqual(self.tree(self.desk), {})
        self.assertEqual(self.tree(self.album), self.before)

    def test_printed_pages_never_replace_a_file(self):
        out = io.BytesIO()
        Image.new("RGB", (60, 80), "white").save(out, "JPEG")
        picture = "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
        names = [self.app.save_page(picture, "april 2026", kind)["name"] for kind in ("pdf", "pdf", "jpg")]
        self.assertEqual(names, ["april 2026.pdf", "april 2026 2.pdf", "april 2026.jpg"])
        self.assertTrue(self.tree(self.desk)["april 2026.pdf"].startswith(b"%PDF"))
        with self.assertRaises(planning.Refused):
            self.app.save_page("nonsense", "x", "pdf")

    def test_newer_changes_are_undone_first(self):
        _, one = self.change(what="day", day="2026-04-04", name="One")
        _, two = self.change(what="day", day="2026-04-04", name="Two")
        with self.assertRaises(planning.Refused):
            self.app.undo(one["run"])
        self.finish(self.app.undo(two["run"]))
        self.finish(self.app.undo(one["run"]))
        self.assertEqual(self.tree(self.album), self.before)

    def test_sorting_shows_the_plan_first_and_does_exactly_that(self):
        self.photo("x.jpg", datetime(2026, 6, 1, 9), color=20)
        self.photo("deep/y.jpg", APRIL, color=21)
        body = {"source": self.pile, "album": self.album, "mode": "copy", "layout": write_layout(Layout())}
        with self.assertRaises(planning.Refused):
            self.app.sort()
        shown = self.finish(self.app.make_plan(body))
        self.assertEqual(shown["files"], 2)
        self.assertEqual(self.tree(self.album), self.before)
        done = self.finish(self.app.sort())
        self.assertEqual((done["count"], done["skipped"]), (2, []))
        self.assertEqual(len(self.app.album.photos), 4)
        with self.assertRaises(planning.Refused):
            self.app.sort()  # one preview, one sort
        details = self.app.run_details(done["run"])
        self.assertTrue(details["removable"])
        self.finish(self.app.remove_old(done["run"]))
        self.assertEqual(self.tree(self.pile), {})

    def test_an_album_that_is_gone_says_so(self):
        os.rename(self.album, self.album + " elsewhere")
        self.finish(self.app.run("open", self.app.open_album))
        self.assertIn("can't be found", self.app.state()["problem"])


class Rule11(AppCase):
    """Only Scrapbook's own page gets answers."""

    def setUp(self):
        super().setUp()
        self.put(f"{M}/a.jpg", color=1)
        self.open()
        self.server, url = server.bind(self.app)
        self.port, self.secret = self.server.server_port, url.split("k=")[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.cookie = {"Cookie": f"scrapbook{self.port}={self.secret}"}

    def ask(self, path, method="GET", body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            link.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
            answer = link.getresponse()
            return answer.status, answer.read(), answer.headers
        finally:
            link.close()

    def test_the_address_opens_the_page_once_it_has_the_secret(self):
        code, _, headers = self.ask(f"/?k={self.secret}")
        self.assertEqual((code, headers["Location"]), (303, "/"))
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        code, page, headers = self.ask("/", **self.cookie)
        self.assertEqual(code, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])

    def test_no_secret_no_answer(self):
        [photo] = self.app.album.photos
        for path in ("/", "/?k=wrong", "/api/state", "/api/album", "/web/main.js", f"/file/{photo.id}", f"/small/{photo.id}"):
            with self.subTest(path):
                self.assertEqual(self.ask(path)[0], 403)
                self.assertEqual(self.ask(path, Cookie=f"scrapbook{self.port}=wrong")[0], 403)

    def test_other_sites_are_refused(self):
        change = json.dumps({"ids": [self.app.album.photos[0].id]})
        good = {**self.cookie, "Content_Type": "application/json"}
        for more in ({"Origin": "https://example.com"}, {"Origin": "null"}, {"Host": "example.com"}, {"Host": f"evil.test:{self.port}"}, {"Content_Type": "text/plain"}):
            with self.subTest(more):
                self.assertEqual(self.ask("/api/delete", "POST", change, **{**good, **more})[0], 403)
        self.assertEqual(self.ask("/api/delete", "POST", change, Content_Type="application/json")[0], 403)
        self.assertEqual(len(self.names()), 1)
        self.assertEqual(self.ask("/api/delete", "POST", change, **good)[0], 200)

    def test_a_get_never_changes_anything(self):
        for path in ("/api/delete", "/api/undo", "/api/sort", "/api/change"):
            self.assertEqual(self.ask(path, **self.cookie)[0], 404)

    def test_only_files_in_the_album_can_be_read(self):
        secret = self.write("secret.txt", b"private")
        for path in ("/web/../app.py", "/web/..%2fapp.py", "/web/..\\app.py", f"/file/{secret}", "/file/0123456789abcdef", "/web/C:/Windows/win.ini"):
            with self.subTest(path):
                self.assertEqual(self.ask(path.replace(" ", "%20"), **self.cookie)[0], 404)

    def test_parts_of_a_file_for_video_players(self):
        [photo] = self.app.album.photos
        whole = self.tree(self.album)[f"{M}/a.jpg"]
        self.assertEqual(self.ask(f"/file/{photo.id}", **self.cookie)[1], whole)
        for want, part in [("bytes=5-9", whole[5:10]), ("bytes=10-", whole[10:]), ("bytes=-4", whole[-4:])]:
            code, body, _ = self.ask(f"/file/{photo.id}", Range=want, **self.cookie)
            self.assertEqual((code, body), (206, part))
        self.assertEqual(self.ask(f"/file/{photo.id}", Range="bytes=999999-", **self.cookie)[0], 416)
        code, small, _ = self.ask(f"/small/{photo.id}", **self.cookie)
        self.assertEqual((code, small[:2]), (200, b"\xff\xd8"))

    def test_bad_requests_get_a_plain_answer(self):
        good = {**self.cookie, "Content_Type": "application/json"}
        for path, body, code in [("/api/undo", "{}", 404), ("/api/undo", '{"run": "x"}', 400), ("/api/change", "[]", 400), ("/api/nope", "{}", 404), ("/api/plan", "not json", 400)]:
            with self.subTest(path + body):
                got, answer, _ = self.ask(path, "POST", body, **good)
                self.assertEqual(got, code)
                self.assertIn("error", json.loads(answer))

    def test_a_new_preview_replaces_one_still_running(self):
        self.app.run("plan", lambda job: job.stopping.wait(10), wait=0)
        old = self.app.job
        self.app.run("plan", lambda job: "new", wait=5)
        self.assertTrue(old.finished.is_set())
        self.assertEqual(self.app.job.result, "new")

    def test_one_thing_at_a_time(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.app.run("sort", lambda job: gate.wait(10), wait=0)
        with self.assertRaises(apps.Busy):
            self.app.delete([p.id for p in self.app.album.photos])


if __name__ == "__main__":
    unittest.main()
