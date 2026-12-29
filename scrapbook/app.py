"""Everything the pages can ask for. One slow thing runs at a time, with progress and Stop."""

import base64
import datetime
import hashlib
import io
import itertools
import os
import subprocess
import sys
import threading
import time

from . import album as albums
from . import bin as recycle_bin
from . import layout, media, paths, scan, thumbs, transfer
from . import plan as planning
from .history import History
from .marks import Marks
from .settings import KINDS, Settings, read_layout, write_layout

_PROBLEMS = (planning.Refused, layout.BadLayout)


def many(n, word="file", words=None):
    return f"{n:,} {word if n == 1 else words or word + 's'}"


def pretty(day):
    return f"{layout.MONTHS[day.month - 1][:3]} {day.day}, {day.year}"


def read_day(text):
    try:
        return datetime.date.fromisoformat(str(text))
    except ValueError:
        raise planning.Refused("Choose a date.") from None


class Busy(planning.Refused):
    """Something else is still running."""


class Job:
    _numbers = itertools.count(1)

    def __init__(self, kind):
        self.id, self.kind = next(self._numbers), kind
        self.state, self.done, self.total = "running", 0, 0
        self.result, self.error = None, ""
        self.stopping, self.finished = threading.Event(), threading.Event()
        self.began = time.monotonic()

    def progress(self, done, total=0):
        self.done, self.total = done, total

    def snapshot(self):
        return {
            "id": self.id, "kind": self.kind, "state": self.state, "done": self.done, "total": self.total,
            "seconds": round(time.monotonic() - self.began, 1), "result": self.result, "error": self.error,
        }  # fmt: skip


class App:
    def __init__(self):
        self.history = History()  # first: only one Scrapbook can run
        self.settings, self.index, self.marks = Settings(), scan.Index(), Marks()
        self.album, self.album_problem = None, ""
        self.look = self.plan = None
        self._look_for = None
        self._plan_ids = {}
        self._twins = None
        self.fresh = set()  # months that got photos since the app opened
        self.job = None
        self._starting = threading.Lock()
        self._data = ("", b"")
        self.window = None  # set by window.py: folder pickers belong to the window

    def close(self):
        if self.job and self.job.state == "running":
            self.job.stopping.set()
            self.job.finished.wait(30)
        for part in (self.index, self.marks, self.history):
            part.close()

    # ----- jobs ------------------------------------------------------------------------------
    def run(self, kind, work, wait=0.35):
        """Start `work(job)` in the background. Quick ones are finished by the time this returns."""
        with self._starting:
            if self.job and self.job.state == "running":
                if self.job.kind in ("plan", "twins"):  # these only read files, so the newer request wins
                    self.job.stopping.set()
                if self.job.kind in ("plan", "twins") or (self.job.kind == "open" and kind != "open"):
                    self.job.finished.wait(60)
                if self.job.state == "running":
                    raise Busy("Scrapbook is still working on something. Wait for it to finish, or stop it first.")
            job = self.job = Job(kind)

        def run():
            try:
                job.result = work(job)
                job.state = "done"
            except scan.Stopped:
                job.state = "stopped"
            except _PROBLEMS as problem:
                job.state, job.error = "failed", str(problem)
            except scan.FolderMissing as folder:
                job.state, job.error = "failed", f"{folder} can't be reached. Check that its drive is plugged in."
            except Exception as error:  # the page has to hear about it, whatever it was
                job.state, job.error = "failed", f"Something went wrong: {error}"
                if sys.stderr:
                    sys.excepthook(*sys.exc_info())
            finally:
                job.finished.set()

        threading.Thread(target=run, daemon=True, name=kind).start()
        job.finished.wait(wait)
        return job.snapshot()

    def stop(self, job_id):
        if self.job and self.job.id == job_id:
            self.job.stopping.set()
        return {}

    # ----- what the page shows ------------------------------------------------------------------
    def state(self):
        return {
            "settings": self.settings.data, "today": datetime.date.today().isoformat(),
            "version": self._data[0], "problem": self.album_problem, "job": self.job.snapshot() if self.job else None,
            "picker": bool(self.window), "windows": sys.platform == "win32", "desktop": desktop(),
        }  # fmt: skip

    def open_album(self, job, folder=None):
        """Read the album again. The page is only redrawn when something is different."""
        root = folder or self.settings["album"]
        if folder:
            planning._allowed(root, "album")
        if not root:
            self.album, self._data = None, ("", b"")
            return {"version": ""}
        if not os.path.isdir(root):
            self.album, self._data = None, ("", b"")
            self.album_problem = f"{root} can't be found. If it's on another drive, plug it in and try again."
            return {"version": ""}
        choices = self.settings.layout("album_layout") if not folder else None
        fresh = albums.read(root, self.index, self.marks, choices, job.progress, job.stopping.is_set)
        if folder:
            self.settings.set(album=os.path.abspath(root), album_layout=None)
        self.album, self.album_problem, self._twins = fresh, "", None
        self._pack()
        return {"version": self._data[0]}

    def _pack(self):
        import json

        a = self.album
        cams, dirs = {"": 0}, {}
        kinds = {"photo": "p", "video": "v", "shot": "s", "saved": "c"}
        rows = []
        for p in a.photos:
            others = [media.extension(f.rel).upper() for f in p.files if f is not p.main and f.kind != "companion"]
            rows.append([
                p.id, p.day.isoformat(), p.minute, kinds[p.kind], cams.setdefault(p.camera, len(cams)), p.size,
                os.path.basename(p.main.rel), dirs.setdefault(p.folder, len(dirs)), p.seconds, int(p.fav),
                int(p.main.kind == "video"), " + ".join([media.extension(p.main.rel).upper(), *others]) if others else "",
            ])  # fmt: skip
        by_path = {os.path.normcase(p.main.path): p.id for p in a.photos}
        data = {
            "root": a.root, "files": rows, "cams": list(cams), "dirs": list(dirs),
            "names": {d.isoformat(): n for d, n in a.names.items()},
            "trips": [{"a": t.a.isoformat(), "b": t.b.isoformat(), "name": t.name} for t in a.trips],
            "covers": {what: by_path[path] for what, path in self.marks.covers().items() if path in by_path},
            "fresh": sorted(self.fresh), "left": len(a.left),
        }  # fmt: skip
        body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8", "replace")
        self._data = (hashlib.blake2b(body, digest_size=8).hexdigest(), body)

    def album_data(self):
        return self._data[1] or b"null"

    def _need_album(self):
        if not self.album:
            raise planning.Refused("Open an album first.")
        return self.album

    def _photos(self, ids):
        a = self._need_album()
        found = [a.by_id[i] for i in dict.fromkeys(ids) if i in a.by_id]
        if not found:
            raise planning.Refused("Those photos aren't in the album anymore.")
        return found

    def file(self, item):
        """The file behind an id the page was given. Nothing else can be opened."""
        if self.album and item in self.album.by_id:
            return self.album.by_id[item].main
        return self._plan_ids.get(item)

    # ----- names, trips and dates ---------------------------------------------------------------
    def _wanted(self, body):
        """The Change behind a form, and what to call it in History."""
        a, what = self._need_album(), body.get("what")
        if what == "day":
            day, name = read_day(body.get("day")), str(body.get("name") or "").strip()
            title = f"Named {pretty(day)} {name}" if name else f"Removed the name from {pretty(day)}"
            return "name", a.name_day(day, name), title
        if what == "trip":
            old = body.get("old")
            old = old and next((t for t in a.trips if [t.a.isoformat(), t.b.isoformat(), t.name] == list(old)), None)
            if body.get("old") and not old:
                raise planning.Refused("That trip isn't in the album anymore.")
            new = body.get("new")
            if not new and not old:
                raise planning.Refused("Give the trip a name.")
            new = new and albums.Trip(read_day(new.get("a")), read_day(new.get("b")), str(new.get("name") or "").strip())
            title = f"{'Changed' if old else 'Named'} {new.name}" if new else f"Removed the name {old.name}"
            return "name", a.set_trip(old, new), title
        if what == "date":
            day = read_day(body.get("day"))
            change = a.fix_date(body.get("ids") or [], day)
            count = sum(1 for i in body["ids"] if i in a.by_id and a.by_id[i].day != day)
            return "date", change, f"Moved {many(count)} to {pretty(day)}"
        raise planning.Refused("That isn't something Scrapbook can change.")

    def preview(self, body):
        _, change, _ = self._wanted(body)
        return {"folders": [f for f in change.folders if f[0] != f[1]], "seal": change.seal, "files": len(change.moves)}

    def change(self, body):
        def work(job):
            kind, change, title = self._wanted(body)
            if body.get("seal") != change.seal:
                raise albums.Changed("The files changed since the preview. Look at it again, then save.")
            if not change.moves:
                return {"run": None, "skipped": []}
            a = self.album
            files = {}
            if kind == "date":
                chosen = [f for p in self._photos(body["ids"]) for f in p.files]
                files = {os.path.normcase(f.path): f for f in chosen}
            run = transfer.rearrange(
                kind, title, a.root, [(m.old, m.new, m.size, m.mtime_ns) for m in change.moves],
                self.history, job.progress, job.stopping.is_set,
            )  # fmt: skip
            done = self.history.files(run, "done")
            if kind == "date":
                fixed = [files[os.path.normcase(f["old"])] for f in done if os.path.normcase(f["old"]) in files]
                self.marks.set_days(run, fixed, read_day(body["day"]).isoformat())
            self._follow([(f["old"], f["new"]) for f in done])
            if body.get("what") == "trip" and body.get("old") and body.get("new"):
                self.marks.rename_cover(f"t:{body['old'][2]}", f"t:{body['new']['name'].strip()}")
            self.open_album(job)
            return {"run": run, "count": len(done), "skipped": self._skipped(run)}

        return self.run("change", work)

    def _follow(self, pairs):
        pairs = [(old, new) for old, new in pairs if old != new]
        self.marks.moved(pairs)
        self.index.moved(pairs)

    def _skipped(self, run):
        return [[os.path.basename(f["old"]), f["note"]] for f in self.history.files(run, "skipped", "failed", "not reached")][:200]

    # ----- hearts and covers ----------------------------------------------------------------------
    def favorite(self, item, on):
        for photo in self._photos([item]):
            photo.fav = bool(on)
            self.marks.favorite(photo.main, on)
        self._pack()
        return {"version": self._data[0]}

    def cover(self, what, item):
        if not str(what).startswith(("m:", "t:")):
            raise planning.Refused("That can't have a cover.")
        self.marks.set_cover(str(what), self._photos([item])[0].main.path)
        self._pack()
        return {"version": self._data[0]}

    # ----- deleting and cleaning up -----------------------------------------------------------------
    def delete(self, ids, forever=False):
        """Recycle photos chosen in the viewer. When the drive has no Recycle Bin, say so instead."""
        photos = self._photos(ids)
        if not forever:
            for photo in photos:
                for file in photo.files:
                    if problem := recycle_bin.problem(file.path):
                        return {"state": "done", "result": {"forever": problem}, "error": ""}

        def work(job):
            files = [(f.path, "", f.size, f.mtime_ns) for p in photos for f in p.files]
            title = f"Deleted {many(len(photos))}" if forever else f"Moved {many(len(photos))} to the Recycle Bin"
            run = transfer.discard("delete", title, self.album.root, files, self.history, forever, job.progress, job.stopping.is_set)
            self._forget(photos)
            return {"run": run, "skipped": self._skipped(run), "version": self._data[0]}

        return self.run("delete", work, wait=2)

    def _forget(self, photos):
        """Take deleted photos out of the open album without reading every folder again."""
        gone = {p.id for p in photos if not os.path.lexists(p.main.path)}
        a = self.album
        self.album = albums.Album(a.root, [p for p in a.photos if p.id not in gone], a.choices, a.left)
        self._twins = [(x, y) for x, y in self._twins if x.id not in gone and y.id not in gone] if self._twins else None
        self._pack()

    def find_twins(self):
        def work(job):
            a = self._need_album()
            if self._twins is None:
                self._twins = albums.twins(a, self.index, job.progress, job.stopping.is_set)
            return {"pairs": [[extra.id, stays.id] for extra, stays in self._twins]}

        return self.run("twins", work)

    def clean(self, ids, twins=False):
        photos = self._photos(ids)

        def work(job):
            stays = {extra.id: keep for extra, keep in self._twins or []}
            files, blocked = [], []
            for photo in photos:
                if twins and photo.id not in stays:
                    continue
                if problem := next(filter(None, (recycle_bin.problem(f.path) for f in photo.files)), None):
                    blocked.append([os.path.basename(photo.main.rel), problem])
                    continue
                keep = list(stays[photo.id].files) if twins else []
                for f in photo.files:
                    twin = next((k for k in keep if k.size == f.size and media.extension(k.rel) == media.extension(f.rel)), None)
                    if twins and not twin:
                        continue
                    if twin:
                        keep.remove(twin)
                    files.append((f.path, twin.path if twin else "", f.size, f.mtime_ns))
            if not files:
                raise planning.Refused(f"Nothing was removed: {blocked[0][1]}." if blocked else "There is nothing to remove.")
            title = f"Moved {many(len(photos) - len(blocked))} to the Recycle Bin"
            run = transfer.discard("clean", title, self.album.root, files, self.history, False, job.progress, job.stopping.is_set)
            self._forget(photos)
            return {"run": run, "skipped": blocked + self._skipped(run)}

        return self.run("clean", work)

    # ----- copies for elsewhere ---------------------------------------------------------------------
    def copy_out(self, ids, parent, name):
        photos, name = self._photos(ids), str(name or "").strip()
        if problem := layout.name_problem(name):
            raise planning.Refused(problem)
        parent = os.path.abspath(parent or desktop())
        if not os.path.isdir(parent):
            raise planning.Refused("That place can't be found. Choose another one.")
        folder = os.path.join(parent, name)
        if paths.is_inside(folder, self.album.root):
            raise planning.Refused("That's inside your album. Choose a place outside it.")
        planning._allowed(folder, "new")

        def work(job):
            files, used = [], set()
            for photo in photos:
                n = 1
                while True:
                    spots = [os.path.join(folder, media.numbered(os.path.basename(f.rel), n)) for f in photo.files]
                    if not any(s.lower() in used or os.path.lexists(s) for s in spots):
                        break
                    n += 1
                used.update(s.lower() for s in spots)
                files += [(f.path, s, f.size, f.mtime_ns) for f, s in zip(photo.files, spots)]
            planning.same_drive(self.album.root, folder)
            need = sum(f[2] for f in files)
            import shutil

            if need > shutil.disk_usage(planning.nearest(folder)).free:
                raise planning.Refused("There isn't enough free space there.")
            title = f"Copied {many(len(photos))} to {name}"
            run = transfer.copy_out(self.album.root, folder, files, title, self.history, job.progress, job.stopping.is_set)
            return {"run": run, "folder": folder, "skipped": self._skipped(run)}

        return self.run("copyto", work)

    def save_page(self, picture, name, kind):
        """Keep a printed page as a picture or a PDF on the desktop, never over another file."""
        from PIL import Image

        try:
            data = base64.b64decode(str(picture).split(",", 1)[1], validate=True)
            image = Image.open(io.BytesIO(data))
            image.load()
        except Exception:
            raise planning.Refused("That page couldn't be made.") from None
        name = layout._safe(str(name) or "Scrapbook page")[:80]
        ending = "pdf" if kind == "pdf" else "jpg"
        n = 1
        while True:
            path = os.path.join(desktop(), f"{name}{'' if n == 1 else f' {n}'}.{ending}")
            try:
                file = open(path, "xb")
                break
            except FileExistsError:
                n += 1
        with file:
            image.convert("RGB").save(file, "PDF" if ending == "pdf" else "JPEG", resolution=200.0, quality=93)
        return {"path": path, "name": os.path.basename(path)}

    # ----- sorting ------------------------------------------------------------------------------------
    def make_plan(self, body):
        source, album = str(body.get("source") or ""), str(body.get("album") or "")
        mode = "move" if body.get("mode") == "move" else "copy"
        choices = read_layout(body.get("layout") or {})
        planning.check_folders(source, album)

        def work(job):
            key = (paths.key(source), paths.key(album))
            if self._look_for != key or body.get("again"):
                self._look_for = self.look = None
                self.look = planning.look(source, album, self.index, (), job.progress, job.stopping.is_set)
                self._look_for = key
            self.plan = None
            made = planning.arrange(self.look, choices, mode, self.index, job.stopping.is_set, job.progress)
            self.plan = (made, choices)
            return self._show_plan(made, choices)

        return self.run("plan", work)

    def _show_plan(self, made, choices):
        self._plan_ids = {}

        def number(file):
            item = "s" + albums.photo_id(file.path)
            self._plan_ids[item] = file
            return item

        rows = {}
        for item in made.going:
            f = item.file
            folder = os.path.dirname(os.path.relpath(item.to, made.album)).split(os.sep)
            shelf = folder.pop() if choices.apart and len(folder) > 1 else ""
            row = rows.setdefault(os.sep.join(folder), {"p": 0, "v": 0, "n": 0, "subs": {}})
            row["n"] += 1
            if f.kind == "companion":
                continue
            row["v" if f.kind == "video" else "p"] += 1
            row["subs"].setdefault(shelf, []).append(f)
        out = []
        for folder, row in rows.items():
            files = [f for sub in row["subs"].values() for f in sub]
            step = max(1, len(files) // 9)
            out.append({
                "folder": folder, "p": row["p"], "v": row["v"], "n": row["n"],
                "loose": [number(f) for f in files[::step][:9]],
                "subs": [{"name": s, "n": len(fs), "show": [[number(f), f.kind == "video"] for f in fs[:6]]} for s, fs in row["subs"].items()],
            })  # fmt: skip

        def listed(items, note):
            return [[number(i.file) if i.file.kind != "companion" else "", i.file.rel, note(i)] for i in items[:500]]

        where = lambda i: i.same_as if not paths.is_inside(i.same_as, made.album) else os.path.relpath(i.same_as, made.album)  # noqa: E731
        return {
            "rows": out, "files": len(made.going), "bytes": sum(i.file.size for i in made.going), "needs": made.needs,
            "free": made.free, "found": len(made.items), "example": os.path.relpath(made.going[0].to, made.album) if made.going else "",
            "same": {"n": len(made.duplicates), "list": listed(made.duplicates, where)},
            "guess": {"n": len(made.guesses), "list": listed(made.guesses, lambda i: f"{i.file.taken:%Y-%m-%d}" if i.file.taken else "")},
            "left": {"n": len(made.left), "list": [["", name, why] for name, why in made.left[:500]]},
        }  # fmt: skip

    def sort(self):
        if not self.plan:
            raise planning.Refused("Look at the preview first.")
        made, choices = self.plan

        def work(job):
            self.plan = self._look_for = self.look = None  # both folders are about to change
            same_album = self.settings["album"] and paths.key(self.settings["album"]) == paths.key(made.album)
            run = transfer.sort(made, self.history, job.progress, job.stopping.is_set)
            self.settings.set(album=made.album, album_layout=write_layout(choices), layout=write_layout(choices), source=made.source)
            details, done = self.history.run(run), self.history.files(run, "done")
            if not same_album:
                self.fresh = set()
            new = {os.path.normcase(f["new"]) for f in done}
            self.open_album(job)
            if self.album:
                self.fresh |= {f"{p.day:%Y-%m}" for p in self.album.photos if os.path.normcase(p.main.path) in new}
                self._pack()
            return {
                "run": run, "state": details["state"], "note": details["note"], "count": len(done),
                "bytes": sum(f["size"] for f in done), "skipped": self._skipped(run),
            }  # fmt: skip

        return self.run("sort", work)

    # ----- history ------------------------------------------------------------------------------------
    def runs(self):
        out = []
        for run in self.history.runs():
            counts = self.history.counts(run["id"])
            done = counts.get("done", 0) + counts.get("undone", 0)
            if not done:
                continue
            source = os.path.basename(run["source"].rstrip("\\/")) or run["source"]
            title = run["title"] or {"remove": f"Removed files from {source}"}.get(run["kind"], f"Sorted {source}")
            out.append({"id": run["id"], "kind": run["kind"], "title": title, "when": run["started"], "state": run["state"], "n": done})
        return out

    def run_details(self, number):
        run = self.history.run(number)
        files = self.history.files(number)
        done = [f for f in files if f["state"] in ("done", "undone")]
        album, groups = run["album"], {}
        tails = {n.lower() for n in ("Photos", "Videos", "Screenshots", "Saved", "Pics", "Vids")}

        def folder(path, root):
            if not path:
                return "Recycle Bin"
            parts = os.path.dirname(os.path.relpath(path, root) if paths.is_inside(path, root) else path).split(os.sep)
            return os.sep.join(parts[:-1] if len(parts) > 1 and parts[-1].lower() in tails else parts) or os.path.basename(root)

        if run["kind"] in ("name", "date", "delete", "clean", "copyto"):
            for f in done:
                new = {"recycle": "", "gone": ""}.get(f["how"], f["new"])
                key = (folder(f["old"], run["source"]), "Recycle Bin" if not new else run["album"] if run["kind"] == "copyto" else folder(new, album))
                groups[key] = groups.get(key, 0) + 1
        still = [f for f in done if f["state"] == "done"]
        removable = run["kind"] == "copy" and any(f["how"] == "copy" and os.path.lexists(f["old"]) for f in still)
        blocker = self.history.newer(number) if still else None
        shown = []
        for f in still:
            if media.kind_of(f["new"]) in ("photo", "video") and self.album and (item := albums.photo_id(f["new"])) in self.album.by_id:
                shown.append(item)
        return {
            "id": number, "kind": run["kind"], "from": run["source"], "to": album, "state": run["state"], "note": run["note"],
            "groups": [[a, b, n] for (a, b), n in groups.items()], "n": len(done), "show": shown[:: max(1, len(shown) // 5)][:5],
            "bytes": sum(f["size"] for f in still if f["how"] == "copy" and os.path.lexists(f["old"])) if removable else 0,
            "removable": removable, "blocked": blocker, "undoable": bool(still) and not all(f["how"] == "gone" for f in still),
            "skipped": self._skipped(number),
        }  # fmt: skip

    def undo(self, number):
        blocker = self.history.newer(number)
        if blocker:
            raise planning.Refused("A newer change touched the same files. Undo that one first.")

        def work(job):
            self.plan = self._look_for = self.look = None
            details = self.history.run(number)
            before = {f["id"] for f in self.history.files(number, "done")}
            left = transfer.undo(number, self.history, job.progress, job.stopping.is_set)
            back = [f for f in self.history.files(number, "undone") if f["id"] in before]
            self._follow([(f["new"], f["old"]) for f in back if f["how"] == "move"])
            if details["kind"] == "date":
                self.marks.restore_days(number, [_Stub(f) for f in back])
            self.open_album(job)
            return {"count": len(back), "left": [[os.path.basename(p), why] for p, why in left][:200], "note": self.history.run(number)["note"]}

        return self.run("undo", work)

    def remove_old(self, number):
        def work(job):
            self.plan = self._look_for = self.look = None
            run = transfer.remove_old(number, self.history, job.progress, job.stopping.is_set)
            done = self.history.files(run, "done")
            return {"run": run, "count": len(done), "bytes": sum(f["size"] for f in done), "skipped": self._skipped(run), "note": self.history.run(run)["note"]}

        return self.run("remove", work)

    # ----- folders on this computer ---------------------------------------------------------------------
    def pick(self, title, start=""):
        """Ask for a folder with the computer's own window. Returns "" when it was cancelled."""
        start = start if start and os.path.isdir(start) else ""
        if self.window:
            return {"path": self.window.pick_folder(start) or ""}
        code = (
            "import sys,tkinter as t;from tkinter import filedialog as f;r=t.Tk();r.withdraw();r.attributes('-topmost',1);"
            "sys.stdout.reconfigure(encoding='utf-8');print(f.askdirectory(title=sys.argv[1],initialdir=sys.argv[2] or None,mustexist=False),end='')"
        )
        done = subprocess.run([sys.executable, "-c", code, title, start], capture_output=True, text=True, encoding="utf-8")
        return {"path": os.path.normpath(done.stdout) if done.stdout else ""}

    def check_folder(self, path):
        """A dropped folder. Says so when it's a file."""
        path = str(path or "")
        if not os.path.isabs(path) or not os.path.exists(path):
            raise planning.Refused("That folder can't be found.")
        if not os.path.isdir(path):
            raise planning.Refused("That's a file. Drop the folder it's in.")
        return {"path": os.path.abspath(path)}

    def reveal(self, body):
        """Open one of the album's own folders, or show a photo in it."""
        if body.get("run"):
            run = self.history.run(int(body["run"]))
            return open_path(run["album"])
        photo = self._photos([body.get("id")])[0]
        if body.get("play"):
            return open_path(photo.main.path)
        folder = os.path.join(self.album.root, *photo.folder.split(os.sep)[: len(photo.folder.split(os.sep)) - len(photo.where.tail)])
        if body.get("month"):
            folder = os.path.join(self.album.root, *photo.where.base)
        return open_path(photo.main.path if body.get("select") else folder, select=bool(body.get("select")))

    def set(self, body):
        changes = {k: v for k, v in body.items() if isinstance(v, KINDS.get(k, ())) and k != "album"}
        if "source" in changes:
            changes.pop("source")
        self.settings.set(**changes)
        return {}


class _Stub:
    """A history row, as the marks need it."""

    def __init__(self, row):
        self.path, self.size, self.mtime_ns = row["old"], row["size"], row["mtime_ns"]


def desktop():
    if sys.platform == "win32":
        import ctypes

        spot = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, spot) == 0 and os.path.isdir(spot.value):
            return spot.value  # it may be inside OneDrive
    folder = os.path.join(os.path.expanduser("~"), "Desktop")
    return folder if os.path.isdir(folder) else os.path.expanduser("~")


def open_path(path, select=False):
    if not os.path.exists(path):
        raise planning.Refused("That isn't there right now.")
    if sys.platform == "win32":
        if select:
            subprocess.Popen(f'explorer /select,"{path}"')
        else:
            os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", *(["-R"] if select else []), path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) if select else path])
    return {}
