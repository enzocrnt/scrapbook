"""Scrapbook in its own window. Opening it twice shows the first one instead. Adapted from offload."""

import json
import os
import sys
import threading

from . import paths, thumbs
from .app import App
from .history import Busy
from .server import WEB, bind

TITLE = "Scrapbook"
APP_ID = "enzocrnt.scrapbook"  # how Windows tells apps apart on the taskbar
ICON = os.path.join(WEB, "icon.ico")
SMALLEST = (420, 560)


class Window:
    def __init__(self, app, webview):
        self.app, self.webview, self.native = app, webview, None
        self._sizes = os.path.join(paths.data_dir(), "window.json")
        self._maximized = False

    def open(self, url):
        try:
            with open(self._sizes, encoding="utf-8") as file:
                saved = json.load(file)
            size = [max(low, min(int(saved[k]), 8000)) for low, k in zip(SMALLEST, ("width", "height"))]
            self._maximized = bool(saved.get("maximized"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            size = [1400, 900]
        self.native = self.webview.create_window(
            TITLE, url, width=size[0], height=size[1], min_size=SMALLEST, background_color="#3a2519",
            text_select=False, maximized=self._maximized,
        )  # fmt: skip
        events = self.native.events
        events.closing += self._closing
        events.maximized += lambda: setattr(self, "_maximized", True)
        events.restored += lambda: setattr(self, "_maximized", False)
        events.loaded += self._listen_for_drops
        self.webview.start(private_mode=True, icon=ICON)

    def _closing(self):
        busy = self.app.job and self.app.job.state == "running" and self.app.job.kind in ("sort", "remove", "undo", "change", "clean", "copyto")
        if busy and not self.native.create_confirmation_dialog(
            "Close Scrapbook?", "It's still working on your files.\n\nFinished files are safe, and you can undo or continue later."
        ):
            return False
        try:
            with open(self._sizes, "w", encoding="utf-8") as file:
                json.dump({"width": self.native.width, "height": self.native.height, "maximized": self._maximized} if not self._maximized
                          else {"width": 1400, "height": 900, "maximized": True}, file)  # fmt: skip
        except OSError:
            pass  # only the window's size
        return None

    def _listen_for_drops(self):
        """A page never learns where a dropped folder is, but the window does. So the window tells it."""
        from webview.dom import DOMEventHandler

        def dropped(event):
            files = (event.get("dataTransfer") or {}).get("files") or []
            found = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
            self.native.evaluate_js(f"window.dropped && window.dropped({json.dumps(found)})")

        events = self.native.dom.document.events
        events.dragover += DOMEventHandler(lambda event: None, prevent_default=True, stop_propagation=False, debounce=500)
        events.drop += DOMEventHandler(dropped, prevent_default=True, stop_propagation=False)

    def pick_folder(self, start=""):
        chosen = self.native.create_file_dialog(self.webview.FileDialog.FOLDER, directory=start)
        return chosen[0] if chosen else ""


def _say(message):
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x40)
    else:
        print(message, file=sys.stderr)


def _show_first_one():
    """Bring the Scrapbook that's already open to the front."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    user.FindWindowW.restype = wintypes.HWND
    for call in (user.IsIconic, user.SetForegroundWindow):
        call.argtypes = [wintypes.HWND]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    found = user.FindWindowW(None, TITLE)
    if found:
        if user.IsIconic(found):
            user.ShowWindow(found, 9)
        user.SetForegroundWindow(found)
    return bool(found)


def run():
    try:
        import webview
    except ImportError:
        _say("Scrapbook's window needs one more package: python -m pip install pywebview")
        return 1
    try:
        app = App()
    except Busy as problem:
        if not _show_first_one():
            _say(str(problem))
        return 0
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    server, url = bind(app)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    threading.Thread(target=thumbs.prune, daemon=True).start()
    app.window = Window(app, webview)
    try:
        app.window.open(url)
    finally:
        server.shutdown()
        server.server_close()
        app.close()
    return 0


def main():
    """For the icon, which has no terminal: when opening fails, say so and keep the details."""
    try:
        return run()
    except Exception:
        import traceback

        log = os.path.join(paths.data_dir(), "error.log")
        with open(log, "w", encoding="utf-8") as file:
            traceback.print_exc(file=file)
        _say(f"Scrapbook couldn't open. The details are in {log}")
        return 1


def serve(port):
    """The same page in a browser, for working on Scrapbook itself."""
    app = App()
    server, url = bind(app, port)
    print(f"Scrapbook is at {url}\nCtrl+C stops it.", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()
    return 0
