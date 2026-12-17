"""The Browser's core (core.py): which Chrome it runs, what its agent is told of what the user did and picked, the
snapshot's outline, the keys and addresses it takes -- and, where a Chrome is installed, the whole of it against a real
one: the agent's tools, the user's input and picks (also on a page asking for a passkey), the screen streamed, its tabs
opened again after the Chrome stopped. Run in the app's folder: python -m unittest discover -s tests."""
import base64
import functools
import http.server
import json
import os
import queue
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.error
import urllib.request
from typing import List
from unittest import mock

from lighthouse_browser import core as browser

#: A check that holds on any page: for the tests of other things than checks, which an acting tool needs (ExpectTest).
HOLDS = [{"js": "document.documentElement !== null"}]


def checked(name: str, args: dict) -> dict:
    """`args`, with HOLDS as their `expect` if the tool needs one and they have none -- and a script, what it does."""
    if name == "evaluate" and "says" not in args:
        args = {**args, "says": "reading the page for a test"}
    lists = name == "tabs" and (args.get("action") or "list") == "list"
    return args if name not in browser.ACTS or lists or "expect" in args else {**args, "expect": HOLDS}

PAGE = """<!doctype html><title>Shop checkout</title>
<div class="card"><h1>Checkout</h1>
<label>Email <input id="email" type="email"></label>
<label>Password <input id="pw" type="password" value="hunter2"></label>
<label>Size <select id="size"><option value="s">Small</option><option value="l">Large</option></select></label>
<button data-testid="pay" onclick="document.getElementById('out').textContent = 'paid ' + email.value + ' ' + size.value">Pay $42.00</button>
<button onclick="alert('Are you sure?')">Warn me</button>
<a href="two.html">Next page</a> <a href="two.html" target="_blank">New tab</a>
<p id="out">not paid</p></div>"""


PASSKEY = """<!doctype html><title>Use Touch ID</title>
<button onclick="out.textContent = 'other options'">Other options</button> <p id="out">waiting</p>
<script>
const key = {challenge: new Uint8Array(32), timeout: 60000};
window.asked = window.made = 'waiting';
if (!location.search) navigator.credentials.get({publicKey: {...key, userVerification: 'required',
    allowCredentials: [{type: 'public-key', id: new Uint8Array(16), transports: ['internal']}]}})
  .then(() => asked = 'given', (e) => asked = e.name);
</script>"""
# A text box, and a frame like Google Docs': the focus in it, no selection a script can read, its app filling the
# clipboard itself on a copy and taking what is pasted from the paste's own data.
CLIP = """<!doctype html><title>Clipboard</title><textarea id="t">plain text here</textarea>
<iframe id="f" src="clip-frame.html"></iframe><script>window.log = [];</script>"""
CLIP_FRAME = """<!doctype html><div id="e" contenteditable></div><script>
document.addEventListener('copy', (ev) => { ev.clipboardData.setData('text/plain', "the app's words");
  ev.clipboardData.setData('text/html', "<b>the app's</b> words"); ev.preventDefault(); });
document.addEventListener('paste', (ev) => { parent.log.push(ev.clipboardData.getData('text/plain') + ' | ' +
  ev.clipboardData.getData('text/html')); ev.preventDefault(); });
</script>"""


WIDGETS = """<!doctype html><title>Widgets</title>
<style>body{margin:0;font:16px sans-serif} .r{position:absolute;left:20px;margin:0}</style>
<select class=r id=size aria-label=Size style="top:20px;width:160px"><optgroup label=Small><option>Tiny</option>
<option>Small</option></optgroup><option disabled>Medium</option><option>Large</option></select>
<input class=r id=day type=date style="top:70px;width:180px">
<input class=r id=hue type=color style="top:120px">
<button class=r id=tip title="Saves the draft" style="top:170px">Save</button>
<input class=r id=up type=file style="top:220px">
<a class=r id=go href="two.html" style="top:270px">A link</a>
<p class=r id=words style="top:300px">Some words to point at</p>
<div class=r id=grab style="top:340px;width:100px;height:30px;cursor:grab">grab</div>
<div class=r id=own style="top:380px;width:100px;height:30px" oncontextmenu="event.preventDefault()">its own menu</div>
<div class=r id=drop style="top:420px;width:200px;height:60px;border:1px dashed">drop here</div>
<a class=r id=dl download="hello.txt" href="data:text/plain,hi" style="top:490px">Download</a>
<p class=r id=out style="top:520px"></p>
<p class=r style="top:560px">apple, Apple and apples</p>
<input class=r id=fruit list=fruits aria-label=Fruit style="top:600px">
<datalist id=fruits><option value=apple><option value=apricot><option value=banana label=Yellow></datalist>
<script>
const log = (s) => document.getElementById('out').textContent += s + ' ';
for (const id of ['size', 'day', 'hue', 'up', 'fruit']) document.getElementById(id).addEventListener('change',
  (e) => log(id + '=' + (e.target.files ? [...e.target.files].map((f) => f.name).join() : e.target.value)));
drop.addEventListener('dragover', (e) => e.preventDefault());
drop.addEventListener('drop', (e) => { e.preventDefault(); log('dropped=' + [...e.dataTransfer.files].map((f) => f.name).join()); });
</script>"""


class Home(unittest.TestCase):
    """A home of its own -- the app's folder in it, its settings the defaults (core.use) -- and a folder with a page in
    it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        saved = browser.DATA, dict(browser.SETTINGS)
        self.addCleanup(browser.use, *saved)
        self.home = os.path.join(self.tmp.name, "home")
        browser.use(os.path.join(self.home, "apps", "browser", "data"), {})
        os.makedirs(browser.DATA)
        self.told_to = []                                 # what each Browser told its agent: (key, text)
        self.noted = []                                   # ... a watch's notes to the agent that set it: (key, text,
                                                          # channel, kind, fields)
        self.root = os.path.join(os.path.realpath(self.tmp.name), "site")
        os.makedirs(self.root)
        self.write("index.html", PAGE)
        self.write("two.html", "<!doctype html><title>Second page</title><h1>Page two</h1>")

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.root, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def browsers(self) -> "browser.Browsers":
        """The app's Browsers, what they tell their agents kept (`told`)."""
        return browser.Browsers(lambda key, text, *said: (self.noted.append((key, text, *said)) if said
                                                          else self.told_to.append((key, text))))

    def told(self, b: "browser.Browser") -> str:
        """Everything Browser `b` told its agent, what it was about to tell told now."""
        b._tell()
        return "\n".join(t for k, t in self.told_to if k == b.key)

    def settings(self, **values) -> None:
        """The app's settings, as the user set them on the Apps page (its backend gives core each change)."""
        browser.use(settings=values)


class ExecutableTest(Home):
    def test_the_setting_names_the_chrome_else_one_installed_is_found(self):
        exe = self.write("chrome", "#!/bin/sh\n")
        os.chmod(exe, 0o755)
        self.settings(chrome=exe)
        self.assertEqual(browser.executable(), exe)
        self.settings(chrome="/no/such/chrome")
        self.assertIsNone(browser.executable())
        self.assertFalse(browser.available())
        self.settings()
        with mock.patch.object(browser, "APPS", []), mock.patch.object(browser, "COMMANDS", []):
            self.assertIsNone(browser.executable())


class OrdinaryUaTest(Home):
    """The user agent the platform's own Chrome is started with: ordinary Chrome's, of the version installed."""

    def chrome(self, says: str) -> str:
        exe = self.write(f"chrome{len(os.listdir(self.root))}", f"#!/bin/sh\necho '{says}'\n")
        os.chmod(exe, 0o755)
        return exe

    def test_the_version_installed_named_as_ordinary_chrome(self):
        with mock.patch.object(browser.sys, "platform", "darwin"):
            self.assertEqual(browser.ordinary_ua(self.chrome("Google Chrome 156.0.8078.80 ")),
                             "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                             "Chrome/156.0.0.0 Safari/537.36")
        with mock.patch.object(browser.sys, "platform", "linux"):
            self.assertEqual(browser.ordinary_ua(self.chrome("Microsoft Edge 157.0.3400.12")),
                             "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                             "Chrome/157.0.0.0 Safari/537.36 Edg/157.0.0.0")

    def test_none_when_the_chrome_names_no_version_of_chrome_s(self):
        self.assertIsNone(browser.ordinary_ua(self.chrome("")))
        self.assertIsNone(browser.ordinary_ua(self.chrome("Brave Browser 1.71.118")))   # not Chrome's numbering
        self.assertIsNone(browser.ordinary_ua("/no/such/chrome"))


class PipesTest(unittest.TestCase):
    """Chrome is handed its DevTools pipe as fds 3 and 4 (PLACE_PIPES), whatever numbers the pipes have here: past 9,
    as a server's mostly are (where Linux's /bin/sh, dash, refused them), or one of them on 3 already."""

    def handed(self, opened):
        keep = [os.open(os.devnull, os.O_RDONLY) for _ in range(opened)]
        try:
            r3, w3 = os.pipe()
            r4, w4 = os.pipe()
            probe = "import os; os.write(4, os.read(3, 5).upper())"         # reads 3, writes 4, as Chrome does
            p = subprocess.Popen([sys.executable, "-c", browser.PLACE_PIPES, str(r3), str(w4), sys.executable, "-c",
                                  probe], pass_fds=(r3, w4))
            os.close(r3)
            os.close(w4)
            os.write(w3, b"hello")
            self.assertEqual(p.wait(timeout=30), 0)
            self.assertEqual(os.read(r4, 5), b"HELLO")
            os.close(w3)
            os.close(r4)
        finally:
            for f in keep:
                os.close(f)

    def test_pipes_past_nine(self):
        self.handed(12)

    def test_a_pipe_on_three_already(self):
        self.handed(0)


class GroupEndedTest(unittest.TestCase):
    """A Chrome stopped: its helpers, which outlive its browser process a moment, waited for -- else killed."""

    def started(self, linger: float) -> int:
        """A process in a session of its own, ended, its child left running `linger` seconds."""
        p = subprocess.Popen([sys.executable, "-c", "import subprocess, sys; subprocess.Popen([sys.executable, '-c', "
                              f"'import time; time.sleep({linger})'])"], start_new_session=True)
        p.wait(10)
        os.killpg(p.pid, 0)                                         # its child still there
        return p.pid

    def gone(self, pgid: int) -> bool:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:          # the group's id taken since by another user's process: ours is gone
            return True
        return False

    def test_a_helper_ending_by_itself_waited_for(self):
        pgid = self.started(0.5)
        start = time.time()
        browser.group_ended(pgid)
        self.assertTrue(self.gone(pgid))
        self.assertLess(time.time() - start, 4)

    def test_one_left_running_killed(self):
        pgid = self.started(60)
        start = time.time()
        browser.group_ended(pgid, wait=0.5)
        self.assertTrue(self.gone(pgid))
        self.assertLess(time.time() - start, 4)


class ShortcutKeyTest(unittest.TestCase):
    """Chrome's shortcut key -- a link opened in a tab behind, Find, copy and paste -- is Cmd on macOS and Ctrl elsewhere:
    Cmd from a user on a Mac, or from the agent ("Meta"), goes to a Chrome on Linux as Ctrl."""

    def test_cmd_is_ctrl_where_chrome_is_not_on_a_mac(self):
        with mock.patch.object(browser, "CHROME_ON_MAC", False):
            self.assertEqual(browser._for_chrome(4), 2)              # Cmd
            self.assertEqual(browser._for_chrome(4 | 8), 2 | 8)      # Cmd+Shift
            self.assertEqual(browser._for_chrome(2 | 4), 2 | 4)      # Ctrl held too: as it is
            self.assertEqual(browser._for_chrome(1 | 8), 1 | 8)      # no Cmd: as it is

    def test_on_a_mac_cmd_is_cmd(self):
        with mock.patch.object(browser, "CHROME_ON_MAC", True):
            self.assertEqual(browser._for_chrome(4), 4)
            self.assertEqual(browser._for_chrome(2), 2)


class DownloadsTest(Home):
    """A Browser's downloads as Chrome (or the desktop app, as Chrome would) tells them, no Chrome running: listed with
    their progress, whose they are, kept in the app's database (the latest DOWNLOADS_KEPT), and their ends told its
    agent."""

    def setUp(self):
        super().setUp()
        self.bs = self.browsers()
        self.addCleanup(self.bs.close)
        self.key = self.bs.keep(secrets.token_hex(8), self.root, "g")["key"]
        self.b = self.bs.get(self.key)

    def begin(self, guid: str, name: str, url: str = "https://www.example.org/files/x") -> None:
        self.bs.event("Browser.downloadWillBegin", {"guid": guid, "suggestedFilename": name, "url": url,
                                                    "frameId": "no tab's"}, None)

    def moved(self, guid: str, state: str, **more) -> None:
        self.bs.event("Browser.downloadProgress", {"guid": guid, "state": state, **more}, None)

    def shown(self) -> list:
        return self.b.state()["downloads"]

    def test_progress_its_end_and_what_its_agent_is_told(self):
        self.begin("g1", "report.pdf")
        [d] = self.shown()
        self.assertEqual({k: d[k] for k in ("name", "site", "by", "state", "received", "total", "gone")},
                         {"name": "report.pdf", "site": "example.org", "by": "user", "state": "running", "received": 0,
                          "total": 0, "gone": False})
        self.moved("g1", "inProgress", receivedBytes=300, totalBytes=1200)
        self.assertEqual((self.shown()[0]["received"], self.shown()[0]["total"]), (300, 1200))
        path = os.path.join(browser.downloads_dir(), "report.pdf")
        os.makedirs(browser.downloads_dir(), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(b"x" * 1200)
        self.moved("g1", "completed", filePath=path)
        d = self.shown()[0]
        self.assertEqual((d["state"], d["path"], d["received"], d["total"]), ("done", path, 1200, 1200))
        self.assertIsNotNone(d["ended"])
        self.moved("g1", "inProgress", receivedBytes=5, totalBytes=9)   # late word of one over: nothing
        self.assertEqual(self.shown()[0]["received"], 1200)
        self.begin("g2", "data.zip", "blob:https://app.example.com/1f2e")
        self.moved("g2", "canceled")
        self.begin("g3", "video.mp4", "data:video/mp4,xx")
        self.moved("g3", "canceled", interrupted=True)
        self.assertEqual([(d["name"], d["state"], d["site"]) for d in self.shown()],
                         [("report.pdf", "done", "example.org"), ("data.zip", "canceled", "app.example.com"),
                          ("video.mp4", "failed", "")])
        told = self.told(self.b)
        self.assertIn(f"downloads: report.pdf finished, saved to {path}; data.zip was canceled; "
                      "video.mp4 failed before it finished", told)
        self.assertNotIn("\nthe user:", told)                            # (not said to be the user's doing)

    def test_the_agent_s_download_is_said_to_be_its(self):
        with mock.patch.object(self.b, "_acting_now", return_value=True):
            self.begin("g1", "a.csv")
        self.assertEqual(self.shown()[0]["by"], "agent")

    def test_one_whose_beginning_was_not_seen_is_listed_as_it_ends(self):
        self.moved("g9", "completed", filePath="/nowhere/old.txt")
        d = self.shown()[0]
        self.assertEqual((d["name"], d["state"], d["gone"]), ("old.txt", "done", True))   # (its file not there)

    def test_kept_the_latest_and_one_left_running_failed_after(self):
        with mock.patch.object(browser, "DOWNLOADS_KEPT", 3):
            for i in range(5):
                self.begin(f"g{i}", f"f{i}.txt")
            self.moved("g4", "completed", filePath="/nowhere/f4.txt")
            self.assertEqual([d["name"] for d in self.shown()], ["f2.txt", "f3.txt", "f4.txt"])
            kept = browser._downloads_of(self.key, {"g3"})       # (g3 still under way; g2's process gone)
        self.assertEqual([(d["name"], d["state"]) for d in kept],
                         [("f2.txt", "failed"), ("f3.txt", "running"), ("f4.txt", "done")])
        self.assertEqual([d["n"] for d in kept], sorted(d["n"] for d in kept))

    def test_seen_cleared_and_a_chrome_gone(self):
        self.begin("g1", "one.txt")
        self.moved("g1", "completed", filePath="/nowhere/one.txt")
        self.begin("g2", "two.txt")
        self.assertEqual([d["seen"] for d in self.shown()], [0, 0])
        self.b.downloads_seen()
        self.assertEqual([d["seen"] for d in self.shown()], [1, 0])         # (the one running: not over yet)
        self.assertEqual(self.b.downloads_cleared(), 1)
        self.assertEqual([d["name"] for d in self.shown()], ["two.txt"])
        self.bs.chrome_gone()
        self.assertEqual(self.shown()[0]["state"], "failed")

    def test_cancel_asks_chrome(self):
        self.begin("g1", "big.iso")
        n = self.shown()[0]["n"]
        with mock.patch.object(self.bs.chrome, "conn", None), self.assertRaises(browser.BrowserError):
            self.b.cancel_download(n)
        conn = mock.Mock()
        with mock.patch.object(self.bs.chrome, "conn", conn):
            self.b.cancel_download(n)
        conn.call.assert_called_once_with("Browser.cancelDownload", {"guid": "g1"})
        with self.assertRaises(browser.BrowserError):
            self.b.cancel_download(n + 1)

    def test_its_progress_given_its_view_at_most_every_so_often(self):
        self.begin("g1", "big.iso")
        with mock.patch.object(self.b, "_publish") as published:
            for i in range(20):
                self.moved("g1", "inProgress", receivedBytes=i, totalBytes=100)
            self.assertLessEqual(published.call_count, 2)
            time.sleep(browser.DOWNLOAD_SAID + 0.15)
            self.assertLessEqual(published.call_count, 3)
        self.assertEqual(self.shown()[0]["received"], 19)


class MineTest(Home):
    """Which Chrome: the platform's own, or the user's ("mine"), found by the port its DevToolsActivePort names."""

    def test_the_setting_says_which(self):
        self.assertEqual(browser.mode(), "own")
        self.settings(profile="mine")
        self.assertEqual(browser.mode(), "mine")
        with mock.patch.object(browser, "executable", lambda: None):
            self.assertTrue(browser.available())          # the user's Chrome: none of the platform's needed

    def test_the_user_s_chrome_is_found_by_its_devtools_active_port(self):
        d = os.path.join(self.tmp.name, "Chrome")
        os.makedirs(d)
        with mock.patch.dict(browser.USER_DIRS, {sys.platform: [os.path.join(self.tmp.name, "none"), d]}):
            self.assertIsNone(browser.devtools_port())
            with open(os.path.join(d, "DevToolsActivePort"), "w") as fh:
                fh.write("9222\n/devtools/browser/abc\n")
            self.assertEqual(browser.devtools_port(), (9222, "/devtools/browser/abc"))

    def test_with_its_debugging_off_the_user_is_told_how_to_turn_it_on(self):
        self.settings(profile="mine")
        bs = self.browsers()
        self.addCleanup(bs.close)
        with mock.patch.dict(browser.USER_DIRS, {sys.platform: [os.path.join(self.tmp.name, "none")]}):
            with self.assertRaisesRegex(browser.BrowserError, "chrome://inspect/#remote-debugging"):
                bs.chrome.cdp()


class WordsTest(unittest.TestCase):
    """What the user and the agent type: addresses, keys."""

    def test_an_address_gets_its_scheme(self):
        self.assertEqual(browser._url("example.com/a"), "https://example.com/a")
        self.assertEqual(browser._url("localhost:3000"), "http://localhost:3000")
        self.assertEqual(browser._url("127.0.0.1:8080/x"), "http://127.0.0.1:8080/x")
        self.assertEqual(browser._url("http://a.b"), "http://a.b")
        self.assertEqual(browser._url("/tmp/x.html"), "file:///tmp/x.html")
        with self.assertRaises(browser.BrowserError):
            browser._url("javascript:alert(1)")
        with self.assertRaises(browser.BrowserError):
            browser._url("  ")
        self.assertEqual(browser._url("example.com:8080/x"), "https://example.com:8080/x")   # a port, not a scheme
        self.assertEqual(browser._url("10.0.0.2/x"), "https://10.0.0.2/x")
        self.assertEqual(browser._url("Numpy.org."), "https://Numpy.org.")
        self.assertEqual(browser._url("пример.рф"), "https://пример.рф")

    def test_words_are_searched_for_as_chrome_does(self):
        google = "https://www.google.com/search?q="
        self.assertEqual(browser._typed("tau-bench: evaluating agents"),
                         (google + "tau-bench%3A+evaluating+agents", "tau-bench: evaluating agents"))
        self.assertEqual(browser._typed("Attention: is all you need")[1], "Attention: is all you need")   # no scheme
        for words in ("numpy", "numpy.array", "README.txt", "me@example.com", "3+4", "what's c++?", "C:/x y"):
            self.assertEqual(browser._typed(words)[1], words, words)
        self.assertEqual(browser._typed("? example.com"), (google + "example.com", "example.com"))   # ? first: words
        for address in ("numpy.org", "localhost", "en.wikipedia.org/wiki/A_B?x=1#y", "a.io"):
            self.assertIsNone(browser._typed(address)[1], address)
        with self.assertRaises(browser.BrowserError):
            browser._typed("?")
        self.assertEqual(browser._phrases(None, "navigate", {"url": "numpy array"}, None, {})[0],
                         'Searching Google for "numpy array"')
        self.assertEqual(browser._phrases(None, "navigate", {"url": "numpy.org"}, None, {})[0], "Opening numpy.org")

    def test_keys_as_chrome_takes_them(self):
        down = browser._key_event({"key": "a", "code": "KeyA", "keyCode": 65}, True, 0)
        self.assertEqual((down["type"], down["text"]), ("keyDown", "a"))
        enter = browser._key_event({"key": "Enter", "code": "Enter", "keyCode": 13}, True, 0)
        self.assertEqual((enter["type"], enter["text"]), ("keyDown", "\r"))
        back = browser._key_event({"key": "Backspace", "code": "Backspace"}, True, 0)
        self.assertEqual((back["type"], back["windowsVirtualKeyCode"]), ("rawKeyDown", 8))
        self.assertNotIn("text", back)
        select_all = browser._key_event({"key": "a", "code": "KeyA", "keyCode": 65}, True, 4)
        self.assertEqual((select_all["type"], select_all["commands"]), ("rawKeyDown", ["selectAll"]))
        redo = browser._key_event({"key": "z", "code": "KeyZ"}, True, 4 | 8)
        self.assertEqual(redo["commands"], ["redo"])
        self.assertEqual(browser._key_event({"key": "a"}, False, 0)["type"], "keyUp")
        self.assertIsNone(browser._key_event({"key": ""}, True, 0))
        alt = browser._key_event({"key": "Alt", "code": "AltLeft", "keyCode": 18, "location": 1}, True, 1)
        self.assertNotIn("nativeVirtualKeyCode", alt)       # one would make macOS beep for a key the page leaves unused


def ax(nid, role, name="", kids=(), parent=None, node=None, value=None, ignored=False, props=None):
    n = {"nodeId": nid, "role": {"value": role}, "name": {"value": name}, "childIds": list(kids), "ignored": ignored}
    if parent:
        n["parentId"] = parent
    if node:
        n["backendDOMNodeId"] = node
    if value is not None:
        n["value"] = {"value": value}
    if props:
        n["properties"] = [{"name": k, "value": {"value": v}} for k, v in props.items()]
    return n


class TitledTest(Home):
    """What a Browser shows said to Lighthouse (instances.retitle, 1.28: the Dock's menu and the list name it so): its
    shown tab's title, and its address under it; only as they change; off the thread that publishes. No Chrome."""

    def setUp(self):
        super().setUp()
        self.said = queue.Queue()
        self.bs = browser.Browsers(lambda *a: None, titled=lambda *said: self.said.put(said))
        self.addCleanup(self.bs.close)
        with mock.patch.object(browser, "available", lambda: True):
            self.key = self.bs.keep(secrets.token_hex(8), self.root, "g")["key"]
        self.b = self.bs.get(self.key)

    def next_said(self):
        return self.said.get(timeout=5)

    def test_the_shown_tab_s_title_and_address_said_as_they_change(self):
        cart = browser.Tab("T1", "S1", "https://www.example.com/cart/?id=7#top", "Cart")
        blank = browser.Tab("T2", "S2", "about:blank", "")
        self.b.tabs, self.b.active = [cart, blank], 0
        self.b._say_title()
        self.assertEqual(self.next_said(), (self.key, "Cart", "example.com/cart"))
        self.b._say_title()                                           # no change: not said again
        cart.title = "https://www.example.com/cart/?id=7#top"         # no title of its own: Chrome's is its URL
        self.b._say_title()
        self.assertEqual(self.next_said(), (self.key, "example.com/cart", ""))   # its address alone, not twice
        self.b.active = 1                                             # a blank tab shown: nothing (its folder then)
        self.b._say_title()
        self.assertEqual(self.next_said(), (self.key, "", ""))
        self.b.tabs, self.b.active = [], 0
        self.b._say_title()
        self.assertTrue(self.said.empty())                            # (nothing again: not said)
        self.b.saved, self.b.saved_active = [{"url": "https://a.test/"}, {"url": "https://b.test/x", "title": "B"}], 1
        self.b._say_title()                                           # asleep: the page it keeps as shown
        self.assertEqual(self.next_said(), (self.key, "B", "b.test/x"))
        self.b.tabs = [browser.Tab("T3", "S3", "http://localhost:3000/", "  Shop  ")]
        self.b._publish()                                             # every publish looks
        self.assertEqual(self.next_said(), (self.key, "Shop", "localhost:3000"))


class ShownTest(unittest.TestCase):
    """What UI_JS reports, from a page the platform doesn't control, as the view is told it: checked, cut to size."""

    def test_the_pointer_s_shape_is_css_s_its_images_from_the_web_or_data_only(self):
        for ok in ("pointer", "text", "grab", 'url("data:image/png;base64,AAAA") 4 4, pointer',
                   'url("https://x.org/c.svg"), url("https://x.org/c.png") 2 2, default'):
            self.assertEqual(browser._cursor(ok), ok)
        for bad in ('url("javascript:alert(1)"), pointer', 'url("https://x.org/a.png"); color: red', "pointer;", 42, None,
                    'url("data:x,' + "a" * 30_000 + '"), pointer'):
            self.assertEqual(browser._cursor(bad), "default")

    def test_a_list_picker_or_menu_is_cut_to_size_and_its_links_web_ones(self):
        got = browser._popup("select", {"i": 1, "name": "Size" * 50, "box": [1, 2, 3, 4], "options": [
            {"t": "x" * 400, "d": 1, "g": "G"}, "junk", {"t": "y"}] + [{"t": "z"}] * 3000})
        self.assertEqual((len(got["options"]), len(got["options"][0]["t"]), len(got["name"])), (1999, 300, 80))   # 2000 taken, one junk
        self.assertEqual(got["options"][:2], [{"t": "x" * 300, "d": True, "g": "G"}, {"t": "y", "d": False, "g": None}])
        self.assertEqual(browser._popup("select", {"i": "1", "box": [1, 2]})["i"], -1)
        self.assertIsNone(browser._popup("select", {"box": [1, 2]})["box"])
        self.assertEqual(browser._popup("picker", {"type": "evil"})["type"], "date")
        got = browser._popup("suggest", {"options": [{"t": "a" * 400, "l": 5}, {"t": ""}, "junk"] + [{"t": "b"}] * 300})
        self.assertEqual((len(got["options"]), got["options"][0]), (198, {"t": "a" * 300, "l": "5"}))   # 200 taken
        menu = browser._popup("menu", {"link": "javascript:alert(1)", "img": "https://x.org/a.png", "at": [1, 2]})
        self.assertEqual((menu["link"], menu["img"], menu["at"]), ("", "https://x.org/a.png", [1.0, 2.0]))


class OutlineTest(unittest.TestCase):
    """The snapshot's outline of Chrome's accessibility tree."""

    def test_wrappers_go_their_insides_stay_and_each_element_has_a_ref(self):
        nodes = [ax("1", "RootWebArea", "Shop", ["2", "3", "9"], node=1),
                 ax("2", "heading", "Checkout", ["21"], "1", 2, props={"level": 1}),
                 ax("21", "StaticText", "Checkout", [], "2"),
                 ax("3", "generic", "", ["4"], "1", 3),
                 ax("4", "LabelText", "", ["41", "5"], "3", 4),
                 ax("41", "StaticText", "Email", [], "4"),
                 ax("5", "textbox", "Email", ["51"], "4", 5, value="me@x"),
                 ax("51", "StaticText", "me@x", [], "5"),
                 ax("9", "button", "Pay", ["91"], "1", 9, props={"focused": True, "disabled": False}),
                 ax("91", "StaticText", "Pay", [], "9")]
        refs = {}
        lines = browser._outline(nodes, lambda n: refs.setdefault(n, f"e{len(refs) + 1}"))
        self.assertEqual(lines, ['- heading "Checkout" [e1] (level=1)',
                                 '- textbox "Email" [e2]: "me@x"',
                                 '- button "Pay" [e3] (focused)'])

    def test_a_part_of_the_page(self):
        nodes = [ax("1", "RootWebArea", "", ["2"], node=1), ax("2", "list", "", ["3"], "1", 2),
                 ax("3", "listitem", "", ["31"], "2", 3), ax("31", "StaticText", "one", [], "3")]
        self.assertEqual(browser._outline(nodes, lambda n: f"e{n}", start=2),
                         ["- list [e2]", "  - listitem [e3]", '    - text: "one"'])


class Picked(Home):
    """A Browser with no Chrome running: its notes and picks, and the message they make."""

    def setUp(self):
        super().setUp()
        self.bs = self.browsers()
        self.addCleanup(self.bs.close)
        with mock.patch.object(browser, "available", lambda: True):
            self.cfg = self.bs.keep(secrets.token_hex(8), self.root, "g")
        self.b = self.bs.get(self.cfg["key"])

    def test_the_agent_is_told_the_page_what_the_user_did_and_picked(self):
        tab = browser.Tab("T1", "S1", "http://localhost:3000/cart", "Cart")
        self.b.tabs = [tab]
        with mock.patch.object(browser, "TELL_AFTER", 30):                # told when the test says
            self.b.note("opened http://localhost:3000/cart")
            self.b.note("the page went to http://localhost:3000/cart")   # the same move, told once
            self.b.note("clicked button \"Checkout\"")
            self.b.note("clicked button \"Checkout\"")
        pick = {"kind": "element", "id": "p1", "label": 'button "Pay"', "selector": "form > button", "tag": "button",
                "html": '<button class="pay">Pay</button>', "styles": {"color": "red"}, "image": "/up/p1.png",
                "target": "T1", "node": 7}
        area = {"kind": "area", "id": "p2", "label": "an area 30×20", "box": [1, 2, 30, 20], "text": "Total $42",
                "image": "/up/p2.png"}
        self.b.picks, self.b.kept_picks = [pick, area], {"p1": pick, "p2": area}
        state = self.told(self.b)
        self.assertEqual(state.splitlines()[0], "The browser you share with the user:")
        self.assertIn("page: Cart — http://localhost:3000/cart", state)
        self.assertIn('the user: opened http://localhost:3000/cart; clicked button "Checkout"\n', state)
        self.assertIn("they picked (use these refs in the browser_* tools, as e-refs):", state)
        self.assertIn('[p1] button "Pay"\n  where: form > button\n  html: <button class="pay">Pay</button>\n'
                      '  styles: color red\n  image: /up/p1.png', state)
        self.assertIn('[p2] an area 30×20 at (1, 2) of the page\n  text in it: "Total $42"\n  image: /up/p2.png', state)
        self.assertEqual(self.b.log, [])                                   # told: not again
        n = len(self.told_to)
        self.b._tell()
        self.assertEqual(len(self.told_to), n)                             # nothing new: nothing told
        self.b.sent()                                                      # their next message seen
        self.assertEqual(self.b.picks, [])
        self.assertEqual(set(self.b.kept_picks), {"p1", "p2"})              # their refs work on

    def test_a_pick_is_told_at_once_and_the_rest_after_a_while(self):
        with mock.patch.object(browser, "TELL_AFTER", 0.2):
            self.b.note('clicked button "Next"')
            time.sleep(0.05)
            self.assertEqual(self.told_to, [])                             # a run of clicks and typing: one message
            end = time.time() + 5
            while not self.told_to and time.time() < end:
                time.sleep(0.02)
        self.assertIn('the user: clicked button "Next"', self.told_to[-1][1])

    def test_refs_say_why_they_do_not_work(self):
        self.b.ref_n = 5
        with self.assertRaisesRegex(browser.BrowserError, "e3 is gone"):
            self.b.resolve("e3")
        with self.assertRaisesRegex(browser.BrowserError, "no element e9"):
            self.b.resolve("e9")
        self.b.kept_picks["p2"] = {"kind": "area"}
        with self.assertRaisesRegex(browser.BrowserError, "an area"):
            self.b.resolve("p2")

    def test_a_browser_is_found_by_its_key_only(self):
        with self.assertRaises(browser.BrowserError):
            self.bs.get("0" * 16)
        with self.assertRaises(browser.BrowserError):
            self.bs.get("../x")


class ChromeBase(Home):
    """A Browser in a real Chrome, headless, and the tests' ways to use it."""

    def setUp(self):
        super().setUp()
        self.bs = self.browsers()
        self.addCleanup(self.bs.close)
        self.cfg = self.bs.keep(secrets.token_hex(8), self.root, "g")
        self.key = self.cfg["key"]
        self.b = self.bs.get(self.key)

    def call(self, name: str, **args) -> dict:
        return self.bs.call(self.key, name, checked(name, args))

    def text(self, name: str, **args) -> str:
        got = self.call(name, **args)
        self.assertFalse(got.get("isError"), got)
        return got["content"][0]["text"]

    def ref(self, outline: str, starts: str) -> str:
        line = next(x for x in outline.splitlines() if x.strip().startswith("- " + starts))
        return line.split("[", 1)[1].split("]", 1)[0]

    def middle(self, ref: str):
        tab, node, _ = self.b.resolve(ref)
        q = self.bs.chrome.cdp().call("DOM.getContentQuads", {"backendNodeId": node}, tab.session)["quads"][0]
        return sum(q[0::2]) / 4, sum(q[1::2]) / 4

    def page_says(self) -> str:
        return self.text("evaluate", expression="document.getElementById('out').textContent")

    def serve(self, name: str, text: str) -> str:
        """The page `name`, served from the test's folder over http://localhost (a file: page can't do everything)."""
        self.write(name, text)

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=self.root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://localhost:{server.server_address[1]}/{name}"

    def until(self, check, wait: float = 3.0):
        end = time.time() + wait
        while time.time() < end and not check():
            time.sleep(0.05)
        return check()

    def chores_done(self) -> None:
        """What the Browser's Chrome was given to do later so far (`later`: what the user's input noted, a tab taken
        in), done: its chores run one at a time, in order, so a chore given now runs after them."""
        done = threading.Event()
        self.b.chrome.later(done.set)
        self.assertTrue(done.wait(30), "Chrome's chores not done")

    def js(self, expression: str):
        """`expression`'s value in the shown page, run as the page's own script would be: no tool, so no check."""
        tab = self.b.tab()
        return self.bs.chrome.cdp().call("Runtime.evaluate", {"expression": expression, "returnByValue": True},
                                         tab.session)["result"].get("value")

    def click_as_user(self, ref: str) -> None:
        """A click of the user's, in the view, on the element `ref` names."""
        x, y = self.middle(ref)
        self.b.input([{"type": "mouse", "kind": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1},
                      {"type": "mouse", "kind": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}])


@unittest.skipUnless(browser.available(), "no Chrome here")
class TitledChromeTest(ChromeBase):
    """In a real Chrome: the page a Browser goes to said as what it shows (`Browsers.titled`), and the page of the tab
    switched to."""

    def browsers(self) -> "browser.Browsers":
        self.titles: List[str] = []
        return browser.Browsers(lambda *a: None, titled=lambda key, title, address: self.titles.append(title))

    def test_the_page_gone_to_and_the_tab_shown_are_said(self):
        first = self.serve("first.html", "<title>First page</title><p>one</p>")
        self.text("navigate", url=first)
        self.assertTrue(self.until(lambda: self.titles[-1:] == ["First page"], 10), self.titles)
        self.write("second.html", "<title>Second page</title><p>two</p>")
        self.b.open_link(first.replace("first.html", "second.html"))   # a new tab, shown
        self.assertTrue(self.until(lambda: self.titles[-1:] == ["Second page"], 10), self.titles)
        self.text("tabs", action="switch", index=1)
        self.assertTrue(self.until(lambda: self.titles[-1:] == ["First page"], 10), self.titles)


@unittest.skipUnless(browser.available(), "no Chrome here")
class ChromeTest(ChromeBase):
    """The whole of it against a real Chrome, headless: the agent's tools, the user's input and picks, the screen."""

    def test_a_link_clicked_in_the_platform_opens_in_its_blank_tab_then_in_new_ones(self):
        first = self.serve("first.html", "<title>First</title><p>one</p>")
        second = first.replace("first.html", "second.html")
        self.write("second.html", "<title>Second</title><p>two</p>")
        for url in ("file:///etc/hosts", "javascript:alert(1)", "example.com"):
            with self.assertRaises(browser.BrowserError):
                self.b.open_link(url)
        self.assertEqual(self.b.open_link(first), first)     # a Browser just opened for it: its one tab, blank, used
        self.assertTrue(self.until(lambda: [t.url for t in self.b.tabs] == [first]), [t.url for t in self.b.tabs])
        self.b.open_link(second)                              # one with a page: a new tab
        self.assertTrue(self.until(lambda: [t.url for t in self.b.tabs] == [first, second]), [t.url for t in self.b.tabs])
        self.assertEqual(self.b.active, 1)
        told = [what for _, what in self.b.lately]            # what its agent is told the user did
        self.assertIn("opened " + first, told)
        self.assertIn("opened a new tab: " + second, told)

    def test_a_new_tab_is_told_at_the_page_asked_for_whatever_chrome_says_first(self):
        first = self.serve("first.html", "<title>First</title><p>one</p>")
        second = first.replace("first.html", "second.html")
        self.write("second.html", "<title>Second</title><p>two</p>")
        self.b.open_link(first)
        self.assertTrue(self.until(lambda: [t.url for t in self.b.tabs] == [first]), [t.url for t in self.b.tabs])
        made = self.b._open

        def blank_first(cdp, url, *a, **k):              # Chrome's first word on the new tab, "about:blank", handled
            tab = made(cdp, url, *a, **k)                 # after the tab is made (as a slower machine has it)
            self.b._target_event("Target.targetInfoChanged",
                                 {"targetInfo": {"targetId": tab.target, "url": "about:blank", "title": "about:blank"}})
            return tab
        with mock.patch.object(self.b, "_open", blank_first):
            self.b.open_link(second)
        urls = lambda: [t.url for t in self.b.tabs]          # noqa: E731
        self.assertTrue(self.until(lambda: urls() == [first, second]), urls())
        told = [what for _, what in self.b.lately]
        self.assertIn("opened a new tab: " + second, told)
        self.assertNotIn("opened a new tab: about:blank", told)
        self.assertNotIn("the page went to " + second, told)   # (the same thing, told once)

    def test_the_tab_strip_shows_each_tabs_icon_its_history_and_who_opened_it(self):
        icon = "data:image/png;base64,iVBORw0KGgo="
        first = self.serve("first.html", f'<title>First</title><link rel="icon" href="{icon}"><a href="second.html">on</a>')
        second = first.replace("first.html", "second.html")
        self.write("second.html", "<title>Second</title><p>two</p>")
        self.b.open_link(first)
        tab = lambda: self.b.state()["tabs"][self.b.active]   # noqa: E731
        self.assertTrue(self.until(lambda: tab()["icon"] == icon), tab())     # the page's own <link rel=icon>
        self.assertEqual((tab()["fwd"], tab()["agent"]), (False, False))   # (back: to the blank page it opened on)
        self.b.navigate(second)
        self.assertTrue(self.until(lambda: tab()["url"] == second and tab()["back"]), tab())
        self.assertTrue(self.until(lambda: tab()["icon"] == second.rsplit("/", 1)[0] + "/favicon.ico"), tab())   # its site's
        self.b.navigate(action="back")
        self.assertTrue(self.until(lambda: tab()["url"] == first and tab()["fwd"]), tab())
        self.call("tabs", action="new", url=second)            # the agent's: marked so
        self.assertTrue(self.until(lambda: [t["agent"] for t in self.b.state()["tabs"]] == [False, True]), self.b.state()["tabs"])

    def test_each_tab_has_its_own_id_kept_across_the_chrome_s_stop_and_linked(self):
        """A tab's id (Tab.id: a link's, TAB_FORM) is its own: none of its Browser's other tabs has it, the view's state
        says it, it is kept with the Browser's pages and given the tab again once the Chrome stopped -- while Chrome's
        target id changes -- and the tabs tool hands each tab's link ready."""
        pages = [self.serve(f"p{i}.html", f"<title>P{i}</title>") for i in range(2)]
        self.b.open_link(pages[0])
        self.b.new_tab(pages[1])
        self.assertTrue(self.until(lambda: [t.title for t in self.b.tabs] == ["P0", "P1"]))
        ids = [t.id for t in self.b.tabs]
        self.assertEqual(len(set(ids)), 2)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{6}", i) for i in ids), ids)
        self.assertEqual([t["id"] for t in self.b.state()["tabs"]], ids)
        self.assertEqual(self.b.tab_index(ids[1]), 1)
        with self.assertRaises(browser.BrowserError) as ctx:
            self.b.tab_index("ffffff" if "ffffff" not in ids else "eeeeee")
        self.assertIn("closed", str(ctx.exception))
        listed = self.text("tabs")
        for t in self.b.tabs:
            self.assertIn(f"link ag://browser/tab/{t.id}?instance={self.key}", listed)
        self.assertIn("To point the user to a tab, link it in your reply", listed)
        targets = [t.target for t in self.b.tabs]
        self.b.chrome_gone()                             # (as when the Chrome stops: its tabs gone, their pages kept)
        self.assertEqual([t.get("id") for t in self.b.saved], ids)
        self.b.sleep()                                   # (kept in the app's database too)
        self.b.live(loaded=True)
        self.assertEqual([t.id for t in self.b.tabs], ids, "opened again with their own ids")
        self.assertNotEqual([t.target for t in self.b.tabs], targets)

    def test_tabs_moved_closed_and_reopened_where_they_were(self):
        pages = [self.serve(f"p{i}.html", f"<title>P{i}</title>") for i in range(3)]
        self.b.open_link(pages[0])
        for u in pages[1:]:
            self.b.new_tab(u)
        urls = lambda: [t.url for t in self.b.tabs]          # noqa: E731
        # each page's own <title>: till it is read, Chrome names a tab by its address ("localhost:<port>/p2.html")
        titles = lambda: [t.title for t in self.b.tabs]      # noqa: E731
        self.assertTrue(self.until(lambda: urls() == pages and titles() == ["P0", "P1", "P2"]), (urls(), titles()))
        self.assertEqual(self.b.active, 2)
        self.b.move_tab(2, 0)                                 # dragged to the front: still the one shown
        self.assertEqual(urls(), [pages[2], pages[0], pages[1]])
        self.assertEqual(self.b.active, 0)
        self.assertIn("moved tab 3 to 1: P2", [w for _, w in self.b.lately])
        self.b.close_tab(1)
        self.assertTrue(self.until(lambda: urls() == [pages[2], pages[1]]), urls())
        self.assertEqual(self.b.state()["closed"], 1)
        self.b.reopen_tab()                                   # back where it was, shown
        self.assertTrue(self.until(lambda: urls() == pages[2:] + pages[:2] and self.b.active == 1), (urls(), self.b.active))
        self.assertEqual(self.b.state()["closed"], 0)
        with self.assertRaises(browser.BrowserError):
            self.b.reopen_tab()
        self.b.browser_key("tab:1")                                   # a browser's keys, from the ag app's page
        self.assertEqual(self.b.active, 0)
        self.b.browser_key("tab:last")
        self.assertEqual(self.b.active, 2)
        self.b.browser_key("nextTab")
        self.assertEqual(self.b.active, 0)
        self.b.browser_key("closeTab")
        self.assertTrue(self.until(lambda: urls() == pages[:2]), urls())
        self.b.browser_key("reopenTab")
        self.assertTrue(self.until(lambda: urls() == pages[2:] + pages[:2]), urls())
        asked = self.b.state()["address"]
        self.b.browser_key("address")                         # Cmd+L: the view's address bar asked for
        self.assertEqual(self.b.state()["address"], asked + 1)

    def test_a_page_loading_is_stopped_and_reloaded_hard(self):
        page = self.serve("p.html", "<title>P</title><p id='out'>0</p><script>document.getElementById('out').textContent = String(Date.now())</script>")
        self.b.open_link(page)
        self.assertTrue(self.until(lambda: self.b.tabs and self.b.tabs[0].loads > 0), [t.url for t in self.b.tabs])
        self.b.navigate(action="stop")
        self.assertFalse(self.b.state()["tabs"][0]["loading"])
        before = self.page_says()
        loads = self.b.tabs[0].loads
        self.b.navigate(action="hard-reload")
        self.assertTrue(self.until(lambda: self.b.tabs[0].loads > loads and self.page_says() != before), self.page_says())
        with self.assertRaises(browser.BrowserError):
            self.b.navigate(action="sideways")

    def test_zoom_and_mute_are_the_ag_apps_only(self):
        self.b.open_link(self.serve("p.html", "<title>P</title>"))
        for do in (lambda: self.b.zoom(None, 1), lambda: self.b.mute(None, True)):
            with self.assertRaises(browser.BrowserError) as e:
                do()
            self.assertIn("ag app", str(e.exception))

    def test_the_agent_and_the_user_use_one_tab(self):
        self.assertIn('"Shop checkout"', self.text("navigate", url=os.path.join(self.root, "index.html")))
        outline = self.text("snapshot")
        self.assertIn("page: Shop checkout — file://", outline)
        self.assertIn('- textbox "Password"', outline)
        self.assertNotIn("hunter2", outline)                                # a password's value never
        email, size, pay = (self.ref(outline, w) for w in ('textbox "Email"', 'combobox "Size"', 'button "Pay'))

        # the agent's tools
        self.assertIn("Typed 8 characters", self.text("type", ref=email, text="me@x.org"))
        self.assertIn('Chose "Large"', self.text("select", ref=size, values=["Large"]))
        self.assertIn("Clicked button", self.text("click", ref=pay))
        self.assertEqual(self.page_says(), "paid me@x.org l")
        warned = self.text("click", ref=self.ref(outline, 'button "Warn'))   # its alert: told, not waited on
        self.assertIn("alert dialog opened", warned)
        self.assertTrue(self.call("snapshot").get("isError"))
        self.assertIn("accepted", self.text("dialog", accept=True))
        shot = self.call("screenshot", ref=pay)["content"][1]
        self.assertEqual(shot["type"], "image")
        self.assertTrue(base64.b64decode(shot["data"]).startswith(b"\x89PNG"))
        self.text("console")
        self.assertEqual(self.text("evaluate", expression="new Promise((r) => setTimeout(() => r(42), 20))"), "42")
        self.assertEqual(self.text("evaluate", expression="await new Promise((r) => setTimeout(() => r('a'), 20))"), "a")

        # the user's: a pick of an element and of an area, typing, a click -- the next message tells them
        x, y = self.middle(pay)
        self.assertEqual(self.b.pick(x, y)["label"], 'button "Pay $42.00"')
        self.assertTrue(self.b.pick(box=[0, 0, 200, 120])["label"].startswith("an area"))
        ex, ey = self.middle(email)
        self.b.input([{"type": "mouse", "kind": "mousePressed", "x": ex, "y": ey, "button": "left", "buttons": 1, "clickCount": 1},
                      {"type": "mouse", "kind": "mouseReleased", "x": ex, "y": ey, "button": "left", "clickCount": 1},
                      {"type": "key", "down": True, "key": "Backspace", "code": "Backspace", "keyCode": 8},
                      {"type": "key", "down": False, "key": "Backspace", "code": "Backspace", "keyCode": 8},
                      {"type": "text", "text": "!"}])
        self.assertEqual(self.text("evaluate", expression="email.value"), "me@x.or!")
        self.chores_done()                                                  # (what it noted of them)
        message = self.told(self.b)
        self.assertIn('typed into textbox "Email"', message)
        self.assertIn('clicked textbox "Email"', message)
        self.assertIn("[p1] button", message)
        self.assertIn('[p2] an area', message)
        for p in self.b.picks:
            self.assertTrue(os.path.isfile(p["image"]))
        shot = self.b.pick(screenshot=True)
        with open(self.b.kept_picks[shot["id"]]["image"], "rb") as f:
            self.assertTrue(f.read().startswith(b"\x89PNG"))
        self.b.sent()
        self.assertEqual([p["id"] for p in self.b.picks], [shot["id"]])
        sent = []
        self.b.send_picks([shot["id"]], sent.append)
        self.assertIn("Screenshot", sent[0])
        self.assertEqual(self.b.picks, [])
        self.assertIn("Clicked button", self.text("click", ref="p1"))        # a pick's ref, after its message

        # a page the user opened, then one the agent's click opened in a tab of its own
        self.assertIn("Opened a new tab", self.text("tabs", action="new"))
        self.text("tabs", action="close", index=2)
        self.assertIn("It opened a new tab", self.text("click", ref=self.ref(outline, 'link "New tab')))
        listed = lambda: self.text("tabs")                                  # noqa: E731
        self.assertTrue(self.until(lambda: "2 (shown): Second page" in listed()), listed())   # (its page's title, loaded)
        self.assertIn('"Second page"', self.text("click", ref=self.ref(outline, 'link "Next page')))
        self.assertIn("is gone", self.call("click", ref=email)["content"][0]["text"])

        # the screen, to a page watching
        self.b.resize(640, 480, 1)
        v = self.b.join()
        self.addCleanup(self.b.leave, v)
        seen, end = {}, time.time() + 10
        while time.time() < end and "frame" not in seen:
            for name, value in v.take(1) or []:
                seen[name] = value
        self.assertEqual(seen["state"]["tabs"][seen["state"]["active"]]["title"], "Second page")
        self.assertEqual((seen["frame"]["w"], seen["frame"]["h"]), (640, 480))
        self.assertTrue(seen["frame"]["data"].startswith(b"\xff\xd8"))   # a JPEG, as bytes (the stream carries them so)

    def test_a_tab_the_agent_s_click_opened_is_told_it_however_late_chrome_s_chores(self):
        """A click that opens a tab waits for it among the Browser's tabs (`asked`), which a chore of Chrome's takes it
        into: held here, as a busy machine holds them, past the time the page's ask is waited on (OPENED_WAIT)."""
        self.text("navigate", url=os.path.join(self.root, "index.html"))
        outline = self.text("snapshot")
        go = threading.Event()
        self.addCleanup(go.set)
        self.b.chrome.later(go.wait)                                       # Chrome's chores held
        got: dict = {}
        clicking = threading.Thread(target=lambda: got.update(r=self.call("click", ref=self.ref(outline, 'link "New tab'))))
        clicking.start()
        # the page's ask seen through (`_asked_for`): Chrome opened the tab, the platform opens none instead
        asks: list = []
        self.assertTrue(self.until(lambda: asks.extend(t for t in threading.enumerate() if t.name == "ag-browser-open")
                                   or asks), "no tab asked for")
        asks[0].join(10)
        self.assertEqual(self.b.asked, 1)                                  # not among its tabs yet: still waited for
        go.set()
        clicking.join(30)
        self.assertIn("It opened a new tab (2), shown now", got["r"]["content"][0]["text"])
        self.assertEqual([t.agent for t in self.b.tabs], [False, True])    # the agent's: its click opened it
        self.assertNotIn("a new tab opened", self.told(self.b))            # (not told it as the user's)

    def test_a_site_is_told_it_is_ordinary_chrome_not_driven(self):
        """Some sites refuse headless Chrome by its user agent (Figma's CloudFront: a 403 "Request blocked"), Google's
        sign-in a Chrome that says it is driven: pages, their workers and requests see ordinary Chrome's user agent, its
        client hints in full, and navigator.webdriver false (AUTOMATION_HIDDEN)."""
        url = self.serve("ua.html", "<!doctype html><title>UA</title>")
        self.text("navigate", url=url)
        seen = json.loads(self.text("evaluate", expression="""(async () => ({ua: navigator.userAgent,
            driven: navigator.webdriver, hints: await navigator.userAgentData.getHighEntropyValues(
              ['fullVersionList', 'platformVersion', 'architecture', 'bitness']),
            worker: await new Promise((r) => { const w = new Worker(URL.createObjectURL(new Blob(
              ['postMessage(navigator.userAgent)']))); w.onmessage = (e) => r(e.data); })}))()"""))
        self.assertNotIn("Headless", seen["ua"])
        self.assertRegex(seen["ua"], r" Chrome/\d+\.0\.0\.0 ")
        self.assertEqual(seen["worker"], seen["ua"])
        self.assertIs(seen["driven"], False)
        hints = seen["hints"]
        self.assertTrue(any(len(b["version"].split(".")) == 4 and b["version"].split(".")[0] in seen["ua"]
                            for b in hints["fullVersionList"]), hints)
        self.assertRegex(hints["platformVersion"], r"^\d+\.\d+\.\d+$")
        self.assertIn(hints["architecture"], ("arm", "x86"))
        self.assertEqual(hints["bitness"], "64")

    def test_its_pages_are_shown_in_the_platform_s_theme(self):
        """The platform's page tells its theme (set_scheme): a page open then is shown in it at once, and one opened
        later is opened in it -- as a site with a dark look shows it in one's own Chrome in a dark system."""
        dark = "matchMedia('(prefers-color-scheme: dark)').matches"
        url = self.serve("scheme.html", "<!doctype html><title>Scheme</title>")
        self.text("navigate", url=url)
        self.assertEqual(self.text("evaluate", expression=dark), "false")     # headless Chrome's own: light
        self.assertEqual(self.bs.set_scheme("dark"), {"scheme": "dark"})
        self.assertEqual(self.text("evaluate", expression=dark), "true")
        self.text("tabs", action="new", url=url)
        self.assertIn("2 (shown)", self.text("tabs"))
        self.assertEqual(self.text("evaluate", expression=dark), "true")
        self.bs.set_scheme("light")
        self.assertEqual(self.text("evaluate", expression=dark), "false")
        self.text("tabs", action="switch", index=1)
        self.assertEqual(self.text("evaluate", expression="matchMedia('(prefers-color-scheme: light)').matches"), "true")
        with self.assertRaises(browser.BrowserError):
            self.bs.set_scheme("sepia")

    def test_the_screen_comes_quicker_while_the_user_scrolls_or_drags_then_sharp_again(self):
        def cast(want):
            end = time.time() + 5
            while time.time() < end and self.b.tab().cast != want:
                time.sleep(0.05)
            return self.b.tab().cast
        mouse = lambda kind, x, y, **more: {"type": "mouse", "kind": kind, "x": x, "y": y, "button": "left", **more}
        self.text("navigate", url=os.path.join(self.root, "index.html"))
        with mock.patch.object(browser, "QUICK_FOR", 0.3):
            v = self.b.join()
            self.addCleanup(self.b.leave, v)
            self.b.resize(800, 600, 2.0)
            sharp, quick = (1600, 1200), (1200, 900)
            self.assertEqual(cast(sharp), sharp)
            self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": 5, "y": 5}])
            self.b.input([mouse("mousePressed", 300, 300, buttons=1, clickCount=1), mouse("mouseMoved", 302, 301, buttons=1),
                          mouse("mouseReleased", 302, 301, clickCount=1)])
            self.b.input([{"type": "key", "down": True, "key": "a", "code": "KeyA"}])
            self.assertEqual(self.b.tab().cast, sharp)          # a move, a (shaky) click, a key: still sharp
            self.b.input([{"type": "mouse", "kind": "mouseWheel", "x": 5, "y": 5, "deltaY": 40}])
            self.assertEqual(self.b.tab().cast, quick)          # scrolled: quicker, before Chrome's frame
            self.assertEqual(cast(sharp), sharp)                # then sharp again
            self.b.input([mouse("mousePressed", 300, 300, buttons=1, clickCount=1), mouse("mouseMoved", 340, 300, buttons=1)])
            self.assertEqual(self.b.tab().cast, quick)          # dragged
            self.b.input([mouse("mouseReleased", 340, 300, clickCount=1)])
            self.assertEqual(cast(sharp), sharp)

    def test_a_link_cmd_clicked_or_middle_clicked_opens_in_a_tab_behind(self):
        self.text("navigate", url=os.path.join(self.root, "index.html"))
        x, y = self.middle(self.ref(self.text("snapshot"), 'link "Next page'))
        for button, mods in (("left", 4), ("middle", 0)):
            self.b.input([{"type": "mouse", "kind": "mousePressed", "x": x, "y": y, "button": button, "buttons": 1,
                           "clickCount": 1, "modifiers": mods},
                          {"type": "mouse", "kind": "mouseReleased", "x": x, "y": y, "button": button, "clickCount": 1,
                           "modifiers": mods}])
        end = time.time() + 10
        while time.time() < end and (len(self.b.tabs) < 3 or not all(t.url for t in self.b.tabs)):
            time.sleep(0.1)
        self.assertEqual([t.url.rsplit("/", 1)[-1] for t in self.b.tabs], ["index.html", "two.html", "two.html"])
        self.assertEqual(self.b.active, 0)                                # behind, as Chrome opens them
        self.assertIn("a new tab opened behind", self.told(self.b))

    def test_a_page_asking_for_a_passkey_still_takes_the_user_s_clicks(self):
        """No passkey can be given here (PASSKEYS in browser.py): the request waits on the page, and the user can
        still click its other way -- Chrome's own prompt, unseen, would drop their input -- and no passkey is made."""
        page = self.serve("passkey.html", PASSKEY)               # served: a file:// page can't ask for a passkey
        self.text("navigate", url=page)
        time.sleep(0.5)
        x, y = self.middle(self.ref(self.text("snapshot"), 'button "Other options'))
        self.b.input([{"type": "mouse", "kind": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1},
                      {"type": "mouse", "kind": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}])
        end = time.time() + 3
        while time.time() < end and self.page_says() != "other options":
            time.sleep(0.1)
        self.assertEqual(self.page_says(), "other options")
        self.assertEqual(self.text("evaluate", expression="asked"), "waiting")
        self.text("navigate", url=page + "?make")                # its request gone (one at a time), one to make a passkey
        self.text("evaluate", expression="""navigator.credentials.create({publicKey: {...key,
            rp: {name: 'x'}, user: {id: new Uint8Array(8), name: 'me', displayName: 'me'},
            pubKeyCredParams: [{type: 'public-key', alg: -7}]}}).then(() => made = 'made', (e) => made = e.name); 0""")
        time.sleep(1)
        self.assertEqual(self.text("evaluate", expression="made"), "waiting")

    # -- what Chrome would show itself (UI_JS), the view draws

    def widgets(self) -> None:
        self.text("navigate", url=self.serve("w.html", WIDGETS))
        self.assertTrue(self.until(lambda: self.b.tab().ui_ctx is not None))

    def at(self, el: str, across: float = 0.5):
        r = json.loads(self.text("evaluate", expression=f"JSON.stringify(document.getElementById('{el}').getBoundingClientRect())"))
        return r["x"] + r["width"] * across, r["y"] + r["height"] / 2

    def mouse(self, *kinds: str, at, button: str = "left") -> None:
        x, y = at
        self.b.input([{"type": "mouse", "kind": k, "x": x, "y": y, "button": "none" if k == "mouseMoved" else button,
                       "buttons": {"left": 1, "right": 2}[button] if k == "mousePressed" else 0, "clickCount": 1}
                      for k in kinds])

    def click_at(self, at, button: str = "left") -> None:
        self.mouse("mouseMoved", "mousePressed", "mouseReleased", at=at, button=button)

    def popup(self, k: str):
        self.assertTrue(self.until(lambda: (self.b.state()["popup"] or {}).get("k") == k), self.b.state()["popup"])
        return self.b.state()["popup"]

    def test_the_pointer_takes_the_page_s_shape(self):
        self.widgets()
        for el, shape in (("go", "pointer"), ("words", "text"), ("grab", "grab"), ("size", "default"), ("tip", "default")):
            self.mouse("mouseMoved", at=self.at(el))
            self.assertTrue(self.until(lambda: self.b.tab().cursor == shape), (el, self.b.tab().cursor))
        self.mouse("mouseMoved", at=(700, 300))                     # nothing there
        self.assertTrue(self.until(lambda: self.b.state()["cursor"] == "default"))

    def test_a_drop_down_s_list_is_the_view_s_and_what_the_user_chose_is_set(self):
        self.widgets()
        self.click_at(self.at("size"))
        p = self.popup("select")
        self.assertEqual([o["t"] for o in p["options"]], ["Tiny", "Small", "Medium", "Large"])
        self.assertEqual([o["g"] for o in p["options"]], ["Small", "Small", None, None])
        self.assertEqual([o["d"] for o in p["options"]], [False, False, True, False])
        self.assertEqual((p["name"], p["i"], len(p["box"])), ("Size", 0, 4))
        self.assertNotIn("ctx", p)
        self.assertEqual(self.text("evaluate", expression="document.activeElement.id"), "size")   # keys go to it next
        self.b.choose(p["n"], index=3)
        self.assertIn("size=Large", self.page_says())               # as if chosen there: its change sent
        self.assertIn('chose "Large" in drop-down "Size"', self.b.log)
        with self.assertRaises(browser.BrowserError):
            self.b.choose(p["n"] + 100, index=1)
        # the agent's click on it: told to choose with the select tool
        said = self.text("click", ref=self.ref(self.text("snapshot"), 'combobox "Size"'))
        self.assertIn("select tool", said)

    def test_a_date_s_or_a_color_s_picker_is_the_view_s(self):
        self.widgets()
        self.click_at(self.at("day", 0.2))                          # its digits: typed into, no picker
        time.sleep(0.4)
        self.assertIsNone(self.b.state()["popup"])
        self.click_at(self.at("day", 0.95))                         # its icon, at its end
        p = self.popup("picker")
        self.assertEqual((p["type"], p["value"]), ("date", ""))
        self.b.choose(p["n"], value="2026-11-01")
        self.assertIn("day=2026-11-01", self.page_says())
        self.click_at(self.at("hue"))
        p = self.popup("picker")
        self.assertEqual((p["type"], p["value"]), ("color", "#000000"))
        self.b.choose(p["n"], value="#ff0000")
        self.assertIn("hue=#ff0000", self.page_says())

    def test_a_field_s_suggestions_are_the_view_s_and_the_one_chosen_fills_it(self):
        self.widgets()
        self.click_at(self.at("fruit"))
        p = self.popup("suggest")
        self.assertEqual([(o["t"], o["l"]) for o in p["options"]], [("apple", ""), ("apricot", ""), ("banana", "Yellow")])
        self.assertEqual((p["name"], len(p["box"])), ("Fruit", 4))
        self.b.input([{"type": "text", "text": "ap"}])               # typed: those matching, each keystroke
        self.assertTrue(self.until(lambda: [o["t"] for o in self.b.state()["popup"]["options"]] == ["apple", "apricot"]))
        p = self.b.state()["popup"]
        self.b.choose(p["n"], index=1)
        self.assertIn("fruit=apricot", self.page_says())
        self.assertIn('chose the suggestion "apricot" for field "Fruit"', self.b.log)
        self.assertTrue(self.until(lambda: self.b.state()["popup"]["options"] == []))   # none left: gone
        with self.assertRaises(browser.BrowserError):
            self.b.choose(self.b.state()["popup"]["n"], index=0)

    def test_a_tooltip_shows_after_a_hover_and_goes_with_a_click(self):
        self.widgets()
        x, y = self.at("tip")
        self.mouse("mouseMoved", at=(x, y))
        self.assertTrue(self.until(lambda: self.b.state()["tip"] is not None))
        tip = self.b.state()["tip"]
        self.assertEqual(tip["text"], "Saves the draft")
        self.assertTrue(abs(tip["at"][0] - x) <= 1 and abs(tip["at"][1] - y) <= 1, (tip["at"], x, y))   # (whole pixels)
        self.click_at((x, y))
        self.assertTrue(self.until(lambda: self.b.state()["tip"] is None))

    def test_the_right_click_menu_where_the_page_shows_none_of_its_own(self):
        self.widgets()
        self.click_at(self.at("go"), button="right")
        p = self.popup("menu")
        self.assertTrue(p["link"].startswith("http://localhost:") and p["link"].endswith("/two.html"), p["link"])
        self.assertEqual((p["linkText"], p["editable"]), ("A link", False))
        self.click_at(self.at("own"), button="right")               # the page's own menu: none of the platform's
        time.sleep(0.5)
        self.assertEqual(self.b.state()["popup"]["n"], p["n"])

    def test_text_is_found_as_chrome_s_find_bar_finds_it(self):
        self.widgets()
        self.assertEqual(self.b.find("apple"), {"count": 3, "index": 0})
        self.assertEqual(self.text("evaluate", expression="String(getSelection())"), "apple")
        self.assertEqual(self.b.find("apple", again=True), {"count": 3, "index": 1})
        self.assertEqual(self.text("evaluate", expression="String(getSelection())"), "Apple")
        self.assertEqual(self.b.find("apple", back=True, again=True), {"count": 3, "index": 0})
        self.assertEqual(self.b.find("nowhere at all"), {"count": 0, "index": -1})
        self.text("evaluate", expression="document.getElementById('fruit').value = 'apple pie', 0")   # in a field too
        self.assertEqual(self.b.find("apple"), {"count": 4, "index": 0})
        for i in (1, 2, 3):
            self.assertEqual(self.b.find("apple", again=True), {"count": 4, "index": i})
        self.assertEqual(self.text("evaluate", expression="document.activeElement.id"), "fruit")
        cmd_f = [{"type": "key", "down": d, "key": "f", "code": "KeyF", "keyCode": 70, "modifiers": 4} for d in (True, False)]
        self.b.input(cmd_f)
        n = self.popup("find")["n"]
        self.text("evaluate", expression="addEventListener('keydown', (e) => e.preventDefault()), 0")   # its own Cmd+F
        self.b.input(cmd_f)
        time.sleep(0.5)
        self.assertEqual(self.b.state()["popup"]["n"], n)

    def test_the_page_s_file_chooser_is_the_user_s_and_files_dropped_on_it_land(self):
        self.widgets()
        self.click_at(self.at("up"))
        self.assertTrue(self.until(lambda: self.b.state()["chooser"] is not None))
        c = self.b.state()["chooser"]
        self.assertEqual(c["mode"], "single")
        self.assertNotIn("node", c)
        fid = self.b.upload("../../notes.txt", base64.b64encode(b"hi").decode())
        self.assertEqual(os.path.dirname(os.path.dirname(self.b.uploads[fid])), browser.uploads_dir())   # kept there only
        self.assertEqual(self.b.chosen(c["n"], [fid]), 1)
        self.assertTrue(self.until(lambda: "up=notes.txt" in self.page_says()))
        self.assertIsNone(self.b.state()["chooser"])
        self.assertIn('gave the page the file "notes.txt"', self.b.log)
        self.click_at(self.at("up"))                                # again, closed unanswered
        self.assertTrue(self.until(lambda: self.b.state()["chooser"] is not None))
        self.assertEqual(self.b.chosen(self.b.state()["chooser"]["n"], []), 0)
        self.assertIsNone(self.b.state()["chooser"])
        self.assertEqual(self.b.drop(*self.at("drop"), [fid]), 1)
        self.assertTrue(self.until(lambda: "dropped=notes.txt" in self.page_says()))
        with mock.patch.object(browser, "MAX_UPLOAD", 1), self.assertRaises(browser.BrowserError):
            self.b.upload("big.bin", base64.b64encode(b"too big").decode())

    def test_a_download_done_is_listed_kept_and_told(self):
        self.widgets()
        self.click_at(self.at("dl"))
        self.assertTrue(self.until(lambda: [d for d in self.b.state()["downloads"] if d["state"] == "done"], 5))
        shown = self.b.state()["downloads"][-1]
        self.assertEqual({k: shown[k] for k in ("name", "state", "by", "received", "total", "seen", "gone")},
                         {"name": "hello.txt", "state": "done", "by": "user", "received": 2, "total": 2, "seen": 0,
                          "gone": False})
        with open(shown["path"]) as fh:
            self.assertEqual(fh.read(), "hi")
        self.assertIn(f"downloads: hello.txt finished, saved to {shown['path']}", self.told(self.b))
        self.assertNotIn("a download finished", " ".join(self.b.log))       # (not the user's doing, said as theirs)
        self.assertEqual([d["name"] for d in browser._downloads_of(self.key, set())], ["hello.txt"])   # kept
        with self.assertRaises(browser.BrowserError):
            self.b.reveal(shown["n"] + 100)
        with self.assertRaises(browser.BrowserError):                       # over already
            self.b.cancel_download(shown["n"])
        self.b.downloads_seen()
        self.assertEqual(self.b.state()["downloads"][-1]["seen"], 1)
        os.remove(shown["path"])
        self.assertTrue(self.b.state()["downloads"][-1]["gone"])
        self.assertEqual(self.b.downloads_cleared(), 1)
        self.assertEqual(self.b.state()["downloads"], [])
        self.assertEqual(browser._downloads_of(self.key, set()), [])

    def test_a_running_download_is_canceled(self):
        """A download whose site sends it slowly: its progress listed, and Cancel stops it -- Chrome says so."""
        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", 'attachment; filename="big.bin"')
                self.send_header("Content-Length", str(10_000_000))
                self.end_headers()
                try:
                    for _ in range(200):
                        self.wfile.write(b"x" * 10_000)
                        self.wfile.flush()
                        time.sleep(0.05)
                except OSError:
                    pass

            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        said = self.text("navigate", url=f"http://127.0.0.1:{server.server_port}/big.bin")
        self.assertIn("is a file to download, not a page", said)            # (not "did not open: net::ERR_ABORTED")
        running = lambda: [d for d in self.b.state()["downloads"] if d["state"] == "running" and d["received"] > 0]
        self.assertTrue(self.until(running, 10))
        d = running()[0]
        self.assertEqual((d["name"], d["total"], d["site"], d["by"]), ("big.bin", 10_000_000, "127.0.0.1", "agent"))
        self.b.cancel_download(d["n"])
        self.assertTrue(self.until(lambda: self.b.state()["downloads"][-1]["state"] == "canceled", 5))
        self.assertIn("downloads: big.bin was canceled", self.told(self.b))
    def test_copy_cut_and_paste_are_the_page_s_own_through_its_clipboard(self):
        """Cmd+C, X and V as the page would have them: its copy and paste handlers run (Google Docs has no selection
        to read); what a copy put on Chrome's clipboard comes back for the user's, and a paste is put there first."""
        self.write("clip.html", CLIP)
        self.write("clip-frame.html", CLIP_FRAME)

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=self.root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.text("navigate", url=f"http://localhost:{server.server_address[1]}/clip.html")   # a secure page
        time.sleep(0.5)
        js = lambda expression: self.text("evaluate", expression=expression)
        copy = lambda cut=False: self.b.input([{"type": "copy", "cut": cut, "modifiers": 4}]).get("clipboard")

        js("t.focus(); t.setSelectionRange(0, 5)")
        self.assertEqual(copy(), {"text": "plain"})
        self.assertEqual(copy(cut=True), {"text": "plain"})
        self.assertEqual(js("t.value"), " text here")
        self.assertEqual(copy(), {})                              # nothing selected: the user's clipboard stays
        js("f.contentDocument.getElementById('e').focus()")
        self.assertEqual(js("String(getSelection())"), "")
        self.assertEqual(copy(), {"text": "the app's words", "html": "<b>the app's</b> words"})
        self.b.input([{"type": "paste", "text": "from the Mac", "html": "<i>from</i> the Mac"}])
        self.assertEqual(js("log[0]").split(" | ")[0], "from the Mac")
        self.assertIn("<i>from</i> the Mac", js("log[0]"))
        js("t.focus(); t.setSelectionRange(0, 0)")
        self.b.input([{"type": "paste", "text": "Pasted", "html": ""}])
        self.assertEqual(js("t.value"), "Pasted text here")
        self.assertEqual(js("navigator.permissions.query({name: 'clipboard-read'}).then((p) => p.state)"), "prompt")

        self.text("navigate", url=os.path.join(self.root, "clip.html"))    # file://: no clipboard, what is selected
        time.sleep(0.3)
        js("t.focus(); t.setSelectionRange(0, 5)")
        self.assertEqual(copy(), {"text": "plain"})
        js("t.setSelectionRange(5, 5)")
        self.b.input([{"type": "paste", "text": "!", "html": ""}])
        self.assertEqual(js("t.value"), "plain! text here")

    def test_its_tabs_open_again_after_the_chrome_stopped(self):
        self.text("navigate", url=os.path.join(self.root, "two.html"))
        time.sleep(1.5)                                  # its pages kept (at most every second)
        self.bs.chrome.conn.stop()
        end = time.time() + 5
        while time.time() < end and self.b.tabs:
            time.sleep(0.1)
        self.assertEqual(self.b.tabs, [])
        self.assertIn("Page two", self.text("snapshot"))

    def test_put_to_sleep_its_tabs_close_and_open_again_as_they_were_on_its_next_use(self):
        self.text("navigate", url=os.path.join(self.root, "two.html"))
        self.text("tabs", action="new", url=os.path.join(self.root, "index.html"))
        targets = [t.target for t in self.b.tabs]
        self.bs.sleep(self.key)                          # its task closed: at once, no wait for its pages to be kept
        self.assertEqual(self.b.tabs, [])
        self.assertTrue(self.until(lambda: not any(t["targetId"] in targets for t in
                                                   self.bs.chrome.cdp().call("Target.getTargets")["targetInfos"])))
        self.bs.sleep("0" * 16)                          # one not open: asleep already
        listed = self.text("tabs")                       # used again: its tabs back, the one shown as it was
        self.assertIn("Second page", listed)
        self.assertIn("Shop checkout", listed)
        self.assertEqual(len(self.b.tabs), 2)
        self.assertEqual(self.b.active, 1)

    def test_a_page_opened_again_is_read_once_it_has_loaded(self):
        class Slow(http.server.BaseHTTPRequestHandler):                 # its title at once, its body 1.5 s later
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<!doctype html><title>Slow page</title>" + b" " * 2048)
                self.wfile.flush()
                time.sleep(1.5)
                self.wfile.write(b"<h1>Slow page body</h1>")

            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.text("navigate", url=f"http://localhost:{server.server_address[1]}/slow.html")
        time.sleep(1.5)                                  # its pages kept (at most every second)
        self.bs.chrome.conn.stop()
        end = time.time() + 5
        while time.time() < end and self.b.tabs:
            time.sleep(0.1)
        self.assertEqual(self.b.tabs, [])
        got = self.text("snapshot")
        self.assertIn("Slow page body", got)
        self.assertNotIn("(loading)", got)


INVOICES = """<!doctype html><title>Invoices</title>
<button id="move" onclick="move()">Sort by date</button> <button id="swap" onclick="swap()">Sort in place</button>
<button onclick="this.textContent = this.textContent === 'Show more' ? 'Show less' : 'Show more'">Show more</button>
<button id="a" onclick="order.textContent += 'A'">Agent's</button> <button id="b" onclick="order.textContent += 'B'">User's</button>
<ul id="rows">
  <li><span>Invoice #4411</span> <button onclick="del(this)">Delete</button> <button onclick="del(this)">Remove #4411</button></li>
  <li><span>Invoice #4412</span> <button onclick="del(this)">Delete</button> <button onclick="del(this)">Remove #4412</button></li>
</ul>
<input id="note" aria-label="Note"> <input id="pw" type="password" aria-label="Password" value="hunter2">
<p id="out"></p><p id="order"></p>
<script>
var pageVar = 1;
function move() { const ul = document.getElementById('rows'); ul.prepend(ul.lastElementChild); }   // the rows move
function swap() {                                    // the rows stay, what they show swapped: a list redrawn in place
  const lis = [...document.querySelectorAll('#rows li')];
  const ids = lis.map((li) => li.querySelector('span').textContent.slice(9)).reverse();
  lis.forEach((li, i) => { li.querySelector('span').textContent = 'Invoice #' + ids[i];
                           li.querySelectorAll('button')[1].textContent = 'Remove #' + ids[i]; });
}
function del(b) { out.textContent = 'deleted ' + b.closest('li').querySelector('span').textContent; }
</script>"""


class Counting:
    """A lock that counts how often it is taken: a Browser's `acts`, watched."""

    def __init__(self):
        self.lock, self.taken = threading.Lock(), 0

    def acquire(self, *args, **kw):
        got = self.lock.acquire(*args, **kw)
        self.taken += bool(got)
        return got

    def release(self):
        self.lock.release()

    def locked(self):
        return self.lock.locked()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


@unittest.skipUnless(browser.available(), "no Chrome here")
class ExpectTest(ChromeBase):
    """An action's checks (`expect`), against a real Chrome: the user changes the page between the agent's snapshot and
    its action, as they may while it thinks."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("invoices.html", INVOICES))
        self.outline = self.text("snapshot")

    def row(self, n: int) -> str:
        """The ref of row n's list item, from 1, as the page has it now."""
        tab, _, _ = self.b.resolve(self.ref(self.outline, 'button "Sort by date'))
        cdp = self.bs.chrome.cdp()
        root = cdp.call("DOM.getDocument", {"depth": 0}, tab.session)["root"]["nodeId"]
        node = cdp.call("DOM.querySelector", {"nodeId": root, "selector": f"#rows li:nth-child({n})"}, tab.session)["nodeId"]
        backend = cdp.call("DOM.describeNode", {"nodeId": node}, tab.session)["node"]["backendNodeId"]
        return self.b._ref(tab.target, backend)

    def delete_in_row_1(self) -> str:
        return next(x for x in self.outline.splitlines() if x.strip().startswith('- button "Delete"')).split("[")[1].split("]")[0]

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def test_an_action_needs_its_checks_and_one_must_check_something(self):
        sort = self.ref(self.outline, 'button "Sort by date')
        for expect, says in ((None, "needs `expect`"), ([], "needs `expect`"), ([{"ref": sort}], "has no `js`"),
                             ([{"js": "true"}], "the same whatever the page shows"),
                             (["  'yes' "], "the same whatever the page shows")):
            got = self.bs.call(self.key, "click", {"ref": sort} if expect is None else {"ref": sort, "expect": expect})
            self.assertTrue(got.get("isError"))
            self.assertIn(says, self.said(got))
        self.assertEqual(self.page_says(), "")
        self.assertIn("1 (shown): Invoices", self.text("tabs"))            # listing the tabs acts on nothing
        self.assertNotIn("expect", self.bs.call(self.key, "dialog", {"accept": True})["content"][0]["text"])
        listed = {t["name"]: t["inputSchema"] for t in browser.TOOLS}
        for name in browser.ACTS - {"tabs"}:
            self.assertIn("expect", listed[name]["required"], name)
        self.assertNotIn("expect", listed["snapshot"].get("properties", {}))
        self.assertIn("expect", listed["tabs"]["properties"])
        self.assertIn("Assume the user is using the page while you think", browser.instructions())

    def test_rows_the_user_sorted_the_check_follows_the_row_and_the_right_one_is_deleted(self):
        delete = self.delete_in_row_1()
        self.click_as_user(self.ref(self.outline, 'button "Sort by date'))
        self.assertTrue(self.until(lambda: "4412" in self.js("rows.firstElementChild.innerText")))
        self.until(lambda: any("Sort by date" in w for _, w in self.b.lately))
        got = self.call("click", ref=delete, expect=[{"ref": self.row(2), "js": "el.innerText.includes('#4411')"}])
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(self.page_says(), "deleted Invoice #4411")         # its row moved with it: still #4411's
        self.assertIn('Meanwhile, the user: clicked button "Sort by date"', self.said(got))
        self.assertNotIn("Meanwhile", self.said(self.call("click", ref=delete)))   # told once

    def test_a_row_redrawn_in_place_with_another_invoice_is_not_acted_on(self):
        delete, row = self.delete_in_row_1(), self.row(1)
        self.click_as_user(self.ref(self.outline, 'button "Sort in place'))
        self.assertTrue(self.until(lambda: "4412" in self.js("rows.firstElementChild.innerText")))
        self.until(lambda: any("Sort in place" in w for _, w in self.b.lately))
        got = self.call("click", ref=delete, expect=[{"js": "document.title === 'Invoices'"},
                                                     {"ref": row, "js": "el.innerText.includes('#4411')"}])
        self.assertTrue(got.get("isError"))
        said = self.said(got)
        self.assertIn("Not done: expect 2 is false: el.innerText.includes('#4411')", said)
        self.assertIn('reading "Invoice #4412 Delete Remove #4412"', said)  # what is there now
        self.assertIn('Since you last saw the page', said)
        self.assertIn('the user: clicked button "Sort in place"', said)
        self.assertEqual(self.page_says(), "")                              # not clicked

    def test_an_element_that_is_no_longer_what_the_snapshot_showed_is_not_acted_on(self):
        remove = self.ref(self.outline, 'button "Remove #4411')
        self.js("swap()")                                                   # the page itself, this time
        got = self.call("click", ref=remove)
        self.assertTrue(got.get("isError"))
        said = self.said(got)
        self.assertIn(f'{remove} was button "Remove #4411" in your snapshot; it is button "Remove #4412" now', said)
        self.assertIn("clicked, typed and navigated nothing since you last saw the page", said)
        self.assertEqual(self.page_says(), "")
        self.text("snapshot")                                               # seen again: it is what it is now
        self.call("click", ref=remove)
        self.assertEqual(self.page_says(), "deleted Invoice #4412")

    def test_what_the_agent_s_own_action_changed_is_not_taken_for_a_change(self):
        toggle = self.ref(self.outline, 'button "Show more')
        self.assertIn('Clicked button "Show more"', self.text("click", ref=toggle))
        self.assertIn('Clicked button "Show less"', self.text("click", ref=toggle))

    def test_a_check_runs_apart_from_the_page_s_scripts_and_may_neither_run_long_nor_wait(self):
        note, pw = self.ref(self.outline, 'textbox "Note'), self.ref(self.outline, 'textbox "Password')
        self.text("type", ref=note, text="hi", expect=[{"ref": note, "js": "el.value === '' && typeof pageVar === 'undefined'"}])
        self.assertEqual(self.text("evaluate", expression="typeof __agExpectEl + ' ' + note.value"), "undefined hi")
        said = self.said(self.call("type", ref=pw, text="x", expect=[{"ref": pw, "js": "el.value === ''"}]))
        self.assertIn("is false", said)
        self.assertNotIn("hunter2", said)                                   # a password's value never
        start = time.time()
        said = self.said(self.call("click", ref=note, expect=[{"js": "(() => { while (true) {} })()"}]))
        self.assertLess(time.time() - start, 3)
        self.assertIn("Not done: expect 1 failed: it ran longer than 200 ms", said)
        self.assertIn("may not wait", self.said(self.call("click", ref=note, expect=[{"js": "Promise.resolve(true)"}])))
        self.assertIn("failed: ReferenceError", self.said(self.call("click", ref=note, expect=[{"js": "nothing.here"}])))
        self.assertIn("could not be checked", self.said(self.call("click", ref=note, expect=[{"ref": "e999", "js": "!!el"}])))

    def test_the_user_s_click_waits_until_the_agent_s_checked_action_is_done(self):
        a, b = self.ref(self.outline, "button \"Agent's"), self.ref(self.outline, "button \"User's")
        x, y = self.middle(b)
        slow_again = ("(globalThis.__agRuns = (globalThis.__agRuns || 0) + 1) < 2 || "   # the second time: holding `acts`
                      "(() => { const t = Date.now(); while (Date.now() - t < 150) {} return !!document.body; })()")
        checks, again, check = [], threading.Event(), self.bs._check

        def checking(*args):
            checks.append(args)
            if len(checks) == 2:                                            # checked again: `acts` held
                again.set()
            return check(*args)
        done = []
        # the check's 150 ms well within its limit, on a slow machine too (CI's ran past 200 ms); and the user's click
        # sent once it is checked again, not after a time it might not be by
        with mock.patch.object(self.bs, "_check", side_effect=checking), mock.patch.object(browser, "EXPECT_TIME", 5000):
            agent = threading.Thread(target=lambda: done.append(self.call("click", ref=a, expect=[{"js": slow_again}])))
            agent.start()
            self.assertTrue(again.wait(10))                                 # the user clicks while it checks again
            self.b.input([{"type": "mouse", "kind": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1},
                          {"type": "mouse", "kind": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}])
            agent.join(10)
        self.assertFalse(done[0].get("isError"), done[0])
        self.assertEqual(self.text("evaluate", expression="order.textContent"), "AB")

    def test_a_false_check_is_refused_holding_nothing_and_a_true_one_is_run_again_holding_the_lock(self):
        acts = self.b.acts = Counting()
        row, delete = self.row(1), self.delete_in_row_1()
        with mock.patch.object(self.bs, "_check", wraps=self.bs._check) as checked_:
            got = self.call("click", ref=delete, expect=[{"ref": row, "js": "el.innerText.includes('#9999')"}])
            self.assertTrue(got.get("isError"))
            self.assertEqual((acts.taken, checked_.call_count), (0, 1))     # refused at the first: the lock untaken
            got = self.call("click", ref=delete, expect=[{"ref": row, "js": "el.innerText.includes('#4411')"}])
            self.assertFalse(got.get("isError"), got)
            self.assertEqual((acts.taken, checked_.call_count), (1, 3))     # true: again, holding it, then done
        self.assertFalse(acts.locked())
        self.assertEqual(self.page_says(), "deleted Invoice #4411")

    def test_a_false_check_slow_to_answer_holds_up_not_the_user_s_click(self):
        a, b = self.ref(self.outline, "button \"Agent's"), self.ref(self.outline, "button \"User's")
        x, y = self.middle(b)
        real = self.bs._check

        def slow(*args):                       # Chrome slow to answer it (a busy page, say), the page itself not held
            time.sleep(0.2)
            return real(*args)
        done = []
        with mock.patch.object(self.bs, "_check", side_effect=slow):
            agent = threading.Thread(target=lambda: done.append(
                self.call("click", ref=a, expect=[{"js": "document.title === 'Not this page'"}])))
            agent.start()
            time.sleep(0.05)                                                # the user clicks while it checks
            t0 = time.time()
            self.b.input([{"type": "mouse", "kind": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1,
                           "clickCount": 1},
                          {"type": "mouse", "kind": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}])
            took = time.time() - t0
            agent.join(10)
        self.assertLess(took, 0.1)                                          # not waiting out the check (~0.15 s left)
        self.assertIn("is false", self.said(done[0]))
        self.assertEqual(self.text("evaluate", expression="order.textContent"), "B")   # theirs; the agent's, not done

    def test_a_check_true_then_false_as_the_action_comes_is_refused_the_lock_let_go_before_it_is_said(self):
        row, delete = self.row(1), self.delete_in_row_1()
        real, runs, held = self.bs._check, [], []

        def check(*args):
            got = real(*args)
            runs.append(got)
            if len(runs) == 1:
                self.js("swap()")                                           # between the two: the page changes
            return got
        real_ax = self.b._ax
        with mock.patch.object(self.bs, "_check", side_effect=check), \
                mock.patch.object(self.b, "_ax", side_effect=lambda *a: held.append(self.b.acts.locked()) or real_ax(*a)):
            got = self.call("click", ref=delete, expect=[{"ref": row, "js": "el.innerText.includes('#4411')"}])
        self.assertEqual([ok for ok, _ in runs], [True, False])
        self.assertIn("Not done: expect 1 is false: el.innerText.includes('#4411')", self.said(got))
        self.assertIn('reading "Invoice #4412', self.said(got))
        self.assertEqual(held, [False])                                     # what is there now: read, the lock let go
        self.assertFalse(self.b.acts.locked())
        self.assertEqual(self.page_says(), "")

    def page(self, name: str, title: str, body: str = "") -> str:
        return self.write(name, f"<!doctype html><title>{title}</title><h1>{title}</h1>{body}")

    def silent(self) -> str:
        """A site that takes the connection and never answers (the user's mielections.us)."""
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(8)
        held = []

        def hold():
            while True:
                try:
                    held.append(s.accept()[0])
                except OSError:
                    return
        threading.Thread(target=hold, daemon=True).start()
        self.addCleanup(lambda: [c.close() for c in held + [s]])
        return f"http://127.0.0.1:{s.getsockname()[1]}/results"

    def test_a_check_of_another_tab_runs_in_its_page_and_the_tab_shown_stays(self):
        self.text("tabs", action="new", url=self.page("two.html", "Two"))
        self.text("tabs", action="switch", index=1)
        got = self.bs.call(self.key, "tabs", {"action": "switch", "index": 2,
                                              "expect": [{"tab": 2, "js": "document.title === 'Two'"}]})
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(self.b.active, 1)
        self.text("tabs", action="switch", index=1)
        cdp = self.bs.chrome.cdp()                                          # tab 2 goes elsewhere, behind
        cdp.call("Page.navigate", {"url": "file://" + self.page("three.html", "Three")}, self.b.tabs[1].session)
        self.assertTrue(self.until(lambda: self.b._retitle(self.b.tabs[1]) or self.b.tabs[1].title == "Three"))
        got = self.bs.call(self.key, "tabs", {"action": "switch", "index": 2,
                                              "expect": [{"tab": 2, "js": "document.title === 'Two'"}]})
        self.assertTrue(got.get("isError"))
        self.assertIn("Not done: expect 1 is false: document.title === 'Two'\nTab 2 is \"Three\"", self.said(got))
        self.assertEqual(self.b.active, 0)                                  # not switched
        self.b.close_tab(1)                                                 # the user closes it
        got = self.bs.call(self.key, "tabs", {"action": "close", "index": 2,
                                              "expect": [{"tab": 2, "js": "document.title === 'Three'"}]})
        self.assertIn("Not done: expect 1 could not be checked: no tab 2: there are 1", self.said(got))
        self.assertEqual(len(self.b.tabs), 1)
        got = self.bs.call(self.key, "tabs", {"action": "switch", "index": 1, "expect": [{"tab": 0, "js": "1 < 2 && !!document"}]})
        self.assertIn("is not a tab's number", self.said(got))

    def test_a_check_of_an_element_in_another_tab_does_not_show_that_tab(self):
        row = self.row(1)                                                   # in tab 1
        self.text("tabs", action="new", url=self.page("two.html", "Two"))  # tab 2, shown
        for expect, says in (([{"ref": row, "js": "el.innerText.includes('#9999')"}], "is false"),
                             ([{"ref": row, "tab": 2, "js": "el.innerText.includes('#4411')"}],
                              f"is false: {row} is in tab 1 now, not tab 2")):
            got = self.bs.call(self.key, "scroll", {"direction": "down", "expect": expect})
            self.assertTrue(got.get("isError"))
            self.assertIn(says, self.said(got))
            self.assertEqual(self.b.active, 1)                              # still the tab the user sees
        got = self.bs.call(self.key, "scroll", {"direction": "down",
                                                "expect": [{"ref": row, "tab": 1, "js": "el.innerText.includes('#4411')"}]})
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(self.b.active, 1)

    def test_the_agent_s_navigation_to_a_site_that_never_answers_is_stopped(self):
        url = self.silent()
        with mock.patch.object(browser, "NAV_WAIT", 2.0):
            t0 = time.time()
            got = self.call("navigate", url=url)
            self.assertLess(time.time() - t0, 5)
            said = self.said(got)
            self.assertTrue(got.get("isError"))
            self.assertIn(f"Not opened: {url} did not answer in 2 s, so its loading was stopped", said)
            self.assertIn('The tab shows "Invoices" — file://', said)
            t0 = time.time()                                                # its page answers again at once
            self.assertIn("Invoices", self.text("snapshot"))
            self.assertLess(time.time() - t0, 2)
            got = self.call("tabs", action="new", url=url)                 # a new tab's, the same
            self.assertIn(f"Opened a new tab (2), shown now, but {url} did not answer in 2 s", self.said(got))
            self.assertIn("about:blank", self.text("snapshot"))
        time.sleep(1)
        self.assertEqual(self.b.tabs[0].url, "file://" + os.path.join(self.root, "invoices.html"))   # gone nowhere

    def test_a_navigation_the_user_cuts_short_says_what_they_did_and_holds_them_up_not(self):
        url = self.silent()
        self.page("two.html", "Two")
        self.text("navigate", url=self.page("go.html", "Go", '<a href="two.html" style="display:block;font-size:40px">'
                                                           "to Two</a>"))
        x, y = self.middle(self.ref(self.text("snapshot"), 'link "to Two"'))
        done = []
        with mock.patch.object(browser, "NAV_WAIT", 10.0):
            agent = threading.Thread(target=lambda: done.append(self.call("navigate", url=url)))
            agent.start()
            time.sleep(1.0)                                                 # its site is not answering
            t0 = time.time()
            self.b.input([{"type": "mouse", "kind": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1,
                           "clickCount": 1},
                          {"type": "mouse", "kind": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}])
            self.assertLess(time.time() - t0, 1)                            # the user's click waits on no site
            agent.join(10)
        said = self.said(done[0])
        self.assertTrue(done[0].get("isError"))
        self.assertIn(f"Not opened: {url} did not open: the page went elsewhere before it answered", said)
        self.assertIn("the user: clicked", said)
        self.assertIn('The tab shows "Two"', said)

    def test_the_user_s_navigation_to_a_slow_site_holds_up_neither_them_nor_the_agent_s_checks(self):
        url, b_ = self.silent(), self.ref(self.outline, "button \"User's")
        x, y = self.middle(b_)
        going = threading.Thread(target=lambda: self.assertRaises(browser.BrowserError, self.b.navigate, url))
        going.start()                                                       # the user's: up to CALL_WAIT
        self.addCleanup(going.join, 25)
        self.addCleanup(lambda: self.bs.chrome.cdp().call("Page.stopLoading", {}, self.b.tab().session))
        time.sleep(0.5)
        t0 = time.time()
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": x, "y": y}])
        self.assertLess(time.time() - t0, 1)                                # the lock is not held for the site
        with mock.patch.object(browser, "EXPECT_WAIT", 1.0):
            t0 = time.time()
            got = self.call("click", ref=self.ref(self.outline, "button \"Agent's"), expect=[{"js": "!!document.body"}])
            self.assertLess(time.time() - t0, 4)                            # its page answers nothing meanwhile
        self.assertTrue(got.get("isError"))
        self.assertIn("could not be checked: its page answered nothing in 1 s -- it is busy, or still opening another "
                      "page", self.said(got))


#: A page whose Enable button turns the API on after a request of `ms` milliseconds (the site's /slow), and whose
#: "I agree" box only the user ticks.
ENABLE = """<!doctype html><title>Gmail API</title><h1>Gmail API</h1>
<button id="go" onclick="go()">Enable</button> <p id="out">off</p>
<label><input type="checkbox" id="agree"> I agree</label>
<script>
function go() {
  out.textContent = 'turning on';
  fetch('/slow?ms=' + (window.ms || 1500)).then((r) => r.text()).then(() => { out.textContent = 'API enabled'; });
}
setTimeout(() => { document.title = 'Gmail API ready'; document.body.insertAdjacentHTML('beforeend', '<p>ready</p>'); },
           window.later || 800);
</script>"""


class EnableBase(ChromeBase):
    """A page whose API a click turns on (ENABLE), served over http://localhost -- its /slow answered after ?ms=
    milliseconds -- and looked at: `enable`, its button's ref."""

    def setUp(self):
        super().setUp()
        root = self.root
        self.write("enable.html", ENABLE)

        class Site(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/slow"):
                    time.sleep(int(self.path.split("ms=", 1)[1]) / 1000)
                    self.send_response(200)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"ok")
                    return
                super().do_GET()

            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.text("navigate", url=f"http://localhost:{server.server_address[1]}/enable.html")
        self.outline = self.text("snapshot")
        self.enable = self.ref(self.outline, 'button "Enable')

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")


@unittest.skipUnless(browser.available(), "no Chrome here")
class WaitTest(EnableBase):
    """Waiting for the page, against a real Chrome: the wait tool, and an action's `wait` -- going on the moment what
    it waits for holds, saying what is not so yet when it doesn't, failing at once once it went wrong (`fail_if`) or
    nothing changes (`stalled`), never holding up the user's input."""

    def test_an_action_s_wait_goes_on_the_moment_the_page_shows_it_took_effect(self):
        begun = time.time()
        got = self.call("click", ref=self.enable, wait={"until": [{"js": "out.textContent === 'API enabled'"}],
                                                        "seconds": 10, "says": "the API to be enabled"})
        took = time.time() - begun
        said = self.said(got)
        self.assertFalse(got.get("isError"), said)
        self.assertIn('Clicked button "Enable"', said)
        self.assertRegex(said, r"Then met after \d+\.\d s: the API to be enabled\. The page is \"Gmail API")
        self.assertGreater(took, 1.4)                    # (its request takes 1.5 s)
        self.assertLess(took, 4)                         # not the 10 s it could have waited
        self.assertEqual(self.js("out.textContent"), "API enabled")

    def test_the_wait_tool_until_its_checks_text_and_idle(self):
        got = self.call("wait", text="ready", seconds=10)
        self.assertRegex(self.said(got), r"^Met after \d+\.\d s: \"ready\" to show\. The page is \"Gmail API ready\"")
        with mock.patch.object(browser, "SETTLE_MOST", 0.5):   # (an action waits for its page's requests, a while)
            self.text("click", ref=self.enable)          # its request runs 1.5 s
        self.assertEqual(self.b.tab().running(time.time())[0].split("?")[0][-5:], "/slow")
        begun = time.time()
        said = self.text("wait", idle=True, seconds=10)
        self.assertGreater(time.time() - begun, 1.0, said)
        self.assertTrue(said.startswith("Met after") and "the page to be idle" in said, said)
        self.assertEqual(self.js("out.textContent"), "API enabled")   # idle: its request done
        self.assertTrue(self.text("wait", loaded=True).startswith("Met after 0.0 s: the page to load."))

    def test_not_met_in_time_says_what_is_not_so_yet_and_an_action_s_is_still_done(self):
        got = self.call("wait", until=[{"js": "out.textContent === 'never'"}, {"js": "document.title !== ''"}],
                        seconds=0.5)
        said = self.said(got)
        self.assertTrue(got.get("isError"))
        self.assertTrue(said.startswith("Not met in 0.5 s (its 2 checks): until 1 is still false: "
                                        "out.textContent === 'never'.\nThe page is"), said)
        self.assertNotIn("until 2", said)                # the one that holds: not said
        self.call("evaluate", expression="window.ms = 60000", says="slowing the site")
        got = self.call("click", ref=self.enable, wait={"idle": True, "seconds": 0.5})
        said = self.said(got)
        self.assertTrue(got.get("isError"), said)
        self.assertIn('Clicked button "Enable"', said)
        self.assertIn("It was done, but then not met in 0.5 s (the page to be idle): 1 of its requests still running "
                      "(http://localhost:", said)
        self.assertEqual(self.js("out.textContent"), "turning on")   # the click: done
        got = self.call("steps", steps=[{"tool": "wait", "until": [{"js": "out.textContent === 'never'"}], "seconds": 0.3},
                                        {"tool": "click", "ref": self.enable, "expect": HOLDS}])
        self.assertTrue(got.get("isError"))
        self.assertIn("Stopped there: step 2 not run.", self.said(got))

    def test_the_user_s_input_never_waits_on_a_wait_and_what_they_did_meanwhile_is_told(self):
        """The agent waits for the box only the user ticks; the user ticks it in the view meanwhile, at once."""
        agree = self.ref(self.outline, 'checkbox "I agree')
        out: dict = {}
        waiting = threading.Thread(target=lambda: out.update(got=self.call(
            "wait", until=[{"js": "document.getElementById('agree').checked"}], seconds=20, says="you to tick I agree")))
        waiting.start()
        time.sleep(0.6)
        begun = time.time()
        self.click_as_user(agree)
        self.assertLess(time.time() - begun, 1.0, "the user's click held up by the wait")
        waiting.join(10)
        said = self.said(out["got"])
        self.assertTrue(said.startswith("Met after"), said)
        self.assertIn("you to tick I agree.", said)
        self.assertRegex(said, r"Meanwhile, the user: [^.]*checkbox \"I agree\"")

    def test_the_user_s_esc_ends_a_wait_at_once(self):
        out: dict = {}
        waiting = threading.Thread(target=lambda: out.update(got=self.call(
            "wait", until=[{"js": "out.textContent === 'never'"}], seconds=20)))
        begun = time.time()
        waiting.start()
        time.sleep(0.4)
        self.b.stop()
        waiting.join(5)
        self.assertLess(time.time() - begun, 3)
        self.assertEqual(self.said(out["got"]), browser.HALTED)

    def test_what_a_wait_takes(self):
        for args, says in (({"until": [{"js": "true"}]}, "until 1 (true) is the same whatever the page shows"),
                           ({"until": []}, "`until` needs checks of what you wait for"),
                           ({"seconds": "soon", "text": "x"}, "`seconds` (\"soon\") is not a number")):
            got = self.call("wait", **args)
            self.assertTrue(got.get("isError"), args)
            self.assertIn(says, self.said(got))
        got = self.call("click", ref=self.enable, wait={"seconds": 3})
        self.assertIn("`wait` names nothing to wait for", self.said(got))
        self.assertEqual(self.js("out.textContent"), "off", "refused before the click")
        self.assertTrue(self.text("wait", seconds=0.1).startswith("Waited 0.1 s (a fixed pause: wait for what the page"))
        self.assertIn("wait=", browser.instructions())

    def test_fail_if_ends_a_wait_the_moment_the_page_shows_it_went_wrong(self):
        self.js("setTimeout(() => { out.textContent = 'Error: quota exceeded'; }, 400)")
        begun = time.time()
        got = self.call("wait", until=[{"js": "out.textContent === 'API enabled'"}], seconds=10,
                        fail_if=[{"js": "out.textContent.startsWith('Error')"}])
        said = self.said(got)
        self.assertTrue(got.get("isError"), said)
        self.assertLess(time.time() - begun, 3, "not the 10 s it could have waited")
        self.assertRegex(said, r"^Failed after \d+\.\d s \(its check\): fail_if 1 holds: "
                               r"out\.textContent\.startsWith\('Error'\)\.\nThe page is \"Gmail API")

    def test_stalled_ends_a_wait_on_a_page_that_does_not_change_by_itself(self):
        never = [{"js": "out.textContent === 'never'"}]
        with mock.patch.object(browser, "STALLED_LEAST", 0.5):
            begun = time.time()
            got = self.call("wait", until=never, seconds=20, stalled=1.5)
            took = time.time() - begun
            said = self.said(got)
            self.assertTrue(got.get("isError"), said)
            self.assertTrue(said.startswith("Not met: nothing changed on the page for 1.5 s (its check): until 1 is still "
                                            "false: out.textContent === 'never'.\nThe page is \"Gmail API"), said)
            self.assertGreater(took, 1.4)
            self.assertLess(took, 6, "not the 20 s it could have waited")
            # a page that keeps changing never stalls -- unless what is waited on is one element of it, given as `ref`
            self.js("window.tick = setInterval(() => { document.title = 'Gmail API ' + Date.now(); }, 200)")
            said = self.said(self.call("wait", until=never, seconds=2.5, stalled=1))
            self.assertTrue(said.startswith("Not met in 2.5 s (its check)"), said)
            got = self.call("wait", until=never, seconds=10, stalled={"seconds": 1, "ref": self.enable})
            self.assertTrue(self.said(got).startswith(f"Not met: nothing changed in {self.enable} for 1 s (its check)"),
                            self.said(got))

    def test_stalled_counts_what_changes_in_the_page_s_frames(self):
        """(2026-12-10) A course player: its slide plays in a frame -- its own site's, or another's -- while the page
        around it stays still. Not stalled while the frame changes; stalled once it stops, `stalled` seconds after."""
        port = urllib.parse.urlparse(self.b.tab().url).port
        self.write("slide.html", "<p id=t>0</p><script>addEventListener('message', () => { let n = 0; const k = "
                                 "setInterval(() => { t.textContent = ++n; if (n >= 15) clearInterval(k); }, 150); });"
                                 "</script>")                      # (it plays 2.25 s, once the page around it says go)
        never = [{"js": "document.title === 'never'"}]
        for frame in ("slide.html", f"http://127.0.0.1:{port}/slide.html"):
            with self.subTest(frame=frame):
                self.write("player.html", f"<title>Course</title><h1>Course</h1><iframe src=\"{frame}\"></iframe>")
                self.text("navigate", url=f"http://localhost:{port}/player.html?{len(frame)}")
                with mock.patch.object(browser, "STALLED_LEAST", 0.5):
                    self.js("document.querySelector('iframe').contentWindow.postMessage('go', '*')")
                    begun = time.time()
                    got = self.call("wait", until=never, seconds=12, stalled=1)
                took = time.time() - begun
                said = self.said(got)
                self.assertTrue(said.startswith("Not met: nothing changed on the page for 1 s"), said)
                self.assertGreater(took, 2.3, "stalled while the frame still changed")   # (2.25 s of it, then 1 s)
                self.assertLess(took, 7)

    def test_notify_needs_a_background_wait(self):
        got = self.call("wait", until=[{"js": "out.textContent === 'never'"}], notify={"every": 60})
        self.assertTrue(got.get("isError"))
        self.assertIn("`notify` needs `background: true`", self.said(got))

    def test_a_call_its_asker_cancelled_stops_waiting_at_once(self):
        """The harness gave up the call (its Esc, a task stopped): the wait goes, and the bar's "waiting for" with it --
        not run on to its limit."""
        cancelled, out = threading.Event(), {}
        waiting = threading.Thread(target=lambda: out.update(got=self.bs.call(
            self.key, "wait", {"until": [{"js": "out.textContent === 'never'"}], "seconds": 20}, "c1",
            cancelled=cancelled)))
        begun = time.time()
        waiting.start()
        self.assertTrue(self.until(lambda: "waiting for" in ((self.b.acting or {}).get("label") or "")))
        cancelled.set()
        waiting.join(5)
        self.assertLess(time.time() - begun, 3)
        self.assertEqual(self.said(out["got"]), browser.CANCELLED)
        self.assertTrue(self.until(lambda: self.b.state()["acting"] is None))


@unittest.skipUnless(browser.available(), "no Chrome here")
class AwayTest(EnableBase):
    """A background wait (`wait`'s `background`), against a real Chrome: set at once, its agent woken once it is met --
    or fails, stalls, runs out, or the user's x drops it (WAIT_UNMET, which wakes it too; their Esc does not) -- and,
    with `notify`, while it runs (WAIT_NOTE); an action's `wait` in the background; a watch's `fail_if`."""

    def away(self, **args) -> dict:
        return self.bs.call(self.key, "wait", {"background": True, **args}, "c1")

    def test_it_returns_at_once_and_wakes_its_agent_once_met(self):
        self.js("setTimeout(() => { out.textContent = 'API enabled'; }, 1500)")
        begun = time.time()
        got = self.away(until=[{"js": "out.textContent === 'API enabled'"}], says="the API to be enabled")
        self.assertLess(time.time() - begun, 1.0)
        said = self.said(got)
        self.assertFalse(got.get("isError"), said)
        self.assertTrue(said.startswith("Wait w1 set, on tab 1: the API to be enabled. A message from the Browser starts "
                                        "your next turn once it is met, fails or runs out (10 min)"), said)
        self.assertEqual(self.b.state()["watches"], [{"id": "w1", "kind": "wait", "says": "the API to be enabled", "tab": 1}])
        self.assertTrue(self.bs.waits())
        self.assertIn("w1 (wait, tab 1): the API to be enabled", self.said(self.bs.call(self.key, "watch", {}, "c1")))
        self.assertTrue(self.until(lambda: self.noted, 6), "not told once it was met")
        key, text, channel, kind, fields = self.noted[0]
        self.assertEqual((key, channel, kind), (self.key, "c1", browser.WATCH_MET))
        self.assertRegex(text, r"^\(From the Browser: wait met\) Your wait w1 is met after \d+ s: the API to be enabled\. "
                               r"The page is \"Gmail API")
        self.assertEqual(self.b.state()["watches"], [])
        said = self.said(self.away(until=[{"js": "out.textContent === 'API enabled'"}]))
        self.assertTrue(said.startswith("Met already: its check. No wait set: go on. The page is \"Gmail API"), said)
        self.assertEqual(self.b.state()["watches"], [])

    def test_failing_stalling_or_running_out_wakes_its_agent_saying_why(self):
        never = [{"js": "out.textContent === 'never'"}]
        with mock.patch.object(browser, "STALLED_LEAST", 0.5):
            cases = (({"fail_if": [{"js": "out.textContent === 'Error'"}]}, lambda: self.js("out.textContent = 'Error'"),
                      "(From the Browser: wait failed) Your wait w1 (its check) failed: fail_if 1 holds: "
                      "out.textContent === 'Error'. The page is \"Gmail API"),
                     ({"stalled": 1}, lambda: None,
                      "(From the Browser: wait ended) Your wait w1 (its check) ended unmet: nothing changed on the page "
                      "for 1 s. Still not so: until 1 is still false: out.textContent === 'never'. The page is \"Gmail"),
                     ({"seconds": 1}, lambda: None,
                      "(From the Browser: wait ended) Your wait w1 (its check) ended unmet: it lasted its 1 s and the "
                      "page never showed it."))
            for extra, do, says in cases:
                with self.subTest(says=says):
                    self.noted.clear()
                    self.js("out.textContent = 'off'")
                    got = self.away(until=never, **extra)
                    self.assertFalse(got.get("isError"), self.said(got))
                    do()
                    self.assertTrue(self.until(lambda: self.noted, 6), says)
                    key, text, channel, kind, fields = self.noted[0]
                    self.assertEqual((channel, kind), ("c1", browser.WAIT_UNMET))
                    self.assertTrue(text.startswith(says), text)
                    self.assertEqual(self.b.state()["watches"], [])
        self.js("out.textContent = 'Error'")             # failing already: none set
        got = self.away(until=never, fail_if=[{"js": "out.textContent === 'Error'"}])
        self.assertTrue(got.get("isError"))
        self.assertTrue(self.said(got).startswith("Failed already: fail_if 1 holds: out.textContent === 'Error' -- no "
                                                  "wait set."), self.said(got))
        self.assertEqual(self.b.state()["watches"], [])

    def test_the_user_s_x_wakes_its_agent_their_esc_does_not(self):
        never = [{"js": "out.textContent === 'never'"}]
        self.away(until=never, says="the report")
        self.bs.unwatch(self.key, "w1", "the user canceled it")
        self.assertTrue(self.until(lambda: self.noted, 3))
        self.assertEqual(self.noted[0][1:4], ("(From the Browser: wait ended) Your wait w1 (the report) ended unmet: the "
                                              "user canceled it.", "c1", browser.WAIT_UNMET))
        self.noted.clear()
        self.away(until=never, says="the report")
        self.b.stop()
        self.assertTrue(self.until(lambda: self.noted, 3))
        self.assertEqual(self.noted[0][3], browser.WATCH_ENDED)
        self.assertEqual(self.said(self.away(until=never)), browser.HALTED, "stopped: none set until their next message")
        self.b.sent()
        self.noted.clear()
        self.away(until=never)
        self.assertEqual(self.said(self.bs.call(self.key, "wait", {"cancel": "w1"}, "c1")), "Wait w1 dropped.")
        time.sleep(0.8)
        self.assertEqual(self.noted, [], "dropped by the agent itself: nothing told it")

    def test_notify_wakes_its_agent_while_it_runs(self):
        with mock.patch.object(browser, "NOTIFY_LEAST", 0.5), mock.patch.object(browser, "NOTE_GAP", 0.8):
            got = self.away(until=[{"js": "out.textContent === 'never'"}], says="the report",
                            notify={"every": 1.5, "on": ["navigated"], "milestones": [{"js": "out.textContent === 'half'"}]})
            self.assertFalse(got.get("isError"), self.said(got))
            self.js("out.textContent = 'half'")
            self.assertTrue(self.until(lambda: self.noted, 3))
            key, text, channel, kind, fields = self.noted[0]
            self.assertEqual((channel, kind), ("c1", browser.WAIT_NOTE))
            self.assertRegex(text, r"^\(From the Browser: wait w1, \d+ s in\) Milestone 1 holds: out\.textContent === "
                                   r"'half'\. Still waiting for the report: until 1 is still false: .*The page is \"Gmail")
            self.assertEqual(fields["what"], "w1: milestone 1 holds: out.textContent === 'half'")
            self.assertTrue(self.until(lambda: len(self.noted) >= 2, 4), "no note every 1.5 s")
            self.assertRegex(self.noted[1][1], r"Still waiting for the report: .* since the last note, (nothing on it "
                                               r"changed|its elements changed \d+ times?)\.")
            self.js("location.hash = '#step2'")
            self.assertTrue(self.until(lambda: any("tab went to http" in n[1] and "#step2" in n[1]
                                                   for n in self.noted), 4))
        self.assertEqual(sum("Milestone 1" in n[1] for n in self.noted), 1, "a milestone told once")
        self.bs.call(self.key, "wait", {"cancel": "w1"}, "c1")

    def test_an_action_s_wait_in_the_background(self):
        self.js("window.ms = 3000")
        begun = time.time()
        with mock.patch.object(browser, "SETTLE_MOST", 0.5):
            got = self.bs.call(self.key, "click", {"ref": self.enable, "expect": HOLDS, "wait": {
                "until": [{"js": "out.textContent === 'API enabled'"}], "background": True,
                "says": "the API to be enabled"}}, "c1")
        said = self.said(got)
        self.assertFalse(got.get("isError"), said)
        self.assertLess(time.time() - begun, 2.5, "not waited for")
        self.assertIn('Clicked button "Enable"', said)
        self.assertIn("Then: Wait w1 set, on tab 1: the API to be enabled.", said)
        self.assertTrue(self.until(lambda: self.noted, 8))
        self.assertEqual(self.noted[0][3], browser.WATCH_MET)

    def test_a_watch_takes_fail_if_too(self):
        got = self.bs.call(self.key, "watch", {"until": [{"js": "document.getElementById('agree').checked"}],
                                               "says": "you tick I agree",
                                               "fail_if": [{"js": "out.textContent === 'Error'"}]}, "c1")
        self.assertFalse(got.get("isError"), self.said(got))
        self.js("out.textContent = 'Error'")
        self.assertTrue(self.until(lambda: self.noted, 3))
        self.assertEqual(self.noted[0][3], browser.WAIT_UNMET)
        self.assertTrue(self.noted[0][1].startswith("(From the Browser: watch failed) Your watch w1 (you tick I agree) "
                                                    "failed: fail_if 1 holds"), self.noted[0][1])

    def test_kept_across_the_app_s_restart(self):
        self.away(until=[{"js": "out.textContent === 'never'"}], says="the report",
                  fail_if=[{"js": "out.textContent === 'Error'"}], stalled=60)
        again = self.browsers()
        self.addCleanup(again.close)
        self.assertEqual(again.watches_of(self.key), [{"id": "w1", "kind": "wait", "says": "the report", "tab": 1}])
        spec = again.watches[self.key]["w1"]["spec"]
        self.assertEqual((spec["until"], spec["fail_if"], spec["stalled"], spec["background"]),
                         ([{"js": "out.textContent === 'never'"}], [{"js": "out.textContent === 'Error'"}],
                          {"seconds": 60.0}, True))


@unittest.skipUnless(browser.available(), "no Chrome here")
class WatchTest(ChromeBase):
    """A watch for what only the user can do, against a real Chrome: set, the agent that set it told once the page
    shows it (WATCH_MET, which wakes it) -- or that it ended unmet -- kept across the app's restart, shown in the view."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.serve("enable.html", ENABLE))
        self.outline = self.text("snapshot")
        self.agree = self.ref(self.outline, 'checkbox "I agree')
        self.ticked = [{"js": "document.getElementById('agree').checked"}]

    def watch(self, **args) -> dict:
        return self.bs.call(self.key, "watch", args, "c1")

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def test_the_agent_that_set_it_is_told_once_the_user_did_it_and_it_is_gone(self):
        pending = []
        self.bs.notification = lambda watch, active: pending.append((watch["channel"], watch["id"], active))
        got = self.watch(until=self.ticked, says="you tick I agree")
        self.assertFalse(got.get("isError"), got)
        self.assertTrue(self.said(got).startswith("Watch w1 set, on tab 1: once every check holds, a message from the "
                                                  "Browser starts your next turn."), self.said(got))
        self.assertEqual(self.b.state()["watches"], [{"id": "w1", "kind": "watch", "says": "you tick I agree", "tab": 1}])
        self.assertTrue(self.bs.waits())
        self.assertIn("w1 (tab 1): you tick I agree", self.said(self.bs.call(self.key, "watch", {}, "c1")))
        time.sleep(1.2)
        self.assertEqual(self.noted, [], "not met: nothing told")
        self.click_as_user(self.agree)
        self.assertTrue(self.until(lambda: self.noted, 5), "not told once the box was ticked")
        key, text, channel, kind, fields = self.noted[0]
        self.assertEqual((key, channel, kind), (self.key, "c1", browser.WATCH_MET))
        self.assertTrue(text.startswith("(From the Browser: watch met) Your watch w1 is met: you tick I agree. The page "
                                        "is \"Gmail API"), text)
        self.assertRegex(text, r"Since you set it, the user: [^.]*checkbox \"I agree\"")
        self.assertEqual((fields["id"], fields["says"]), ("w1", "you tick I agree"))
        self.assertEqual(self.b.state()["watches"], [])
        self.assertFalse(self.bs.waits())
        time.sleep(1.2)
        self.assertEqual(len(self.noted), 1, "told once")
        self.assertEqual(pending, [("c1", "w1", True), ("c1", "w1", False)])

    def test_one_already_met_is_not_set_and_what_a_watch_takes(self):
        self.click_as_user(self.agree)
        self.assertTrue(self.until(lambda: self.js("document.getElementById('agree').checked")))
        self.assertEqual(self.said(self.watch(until=self.ticked, says="you tick I agree")),
                         "Met already: every check is true now -- no watch set. Go on.")
        self.assertEqual(self.b.state()["watches"], [])
        for args, says in (({"until": [{"js": "true"}], "says": "x"}, "the same whatever the page shows"),
                           ({"until": self.ticked}, "`says`"), ({"until": self.ticked, "says": "x", "minutes": "a"},
                                                               "`minutes`")):
            got = self.watch(**args)
            self.assertTrue(got.get("isError"), args)
            self.assertIn(says, self.said(got))
        got = self.bs.call(self.key, "watch", {"until": self.ticked, "says": "x"}, None)
        self.assertIn("only an agent sets one", self.said(got))

    def test_it_ends_unmet_telling_why_waking_its_agent_but_on_the_user_s_esc(self):
        cases = (("the user stopped you (Esc)", lambda: self.b.stop(), browser.WATCH_ENDED),
                 ("the user canceled it", lambda: self.bs.unwatch(self.key, "w1", "the user canceled it"),
                  browser.WAIT_UNMET),
                 ("it lasted its 1 min and the page never showed it",
                  lambda: self.bs.watches[self.key]["w1"].update(until=time.time()), browser.WAIT_UNMET))
        for why, end, ends in cases:
            with self.subTest(why=why):
                self.noted.clear()
                self.b.sent()                            # (a stop lifted, as the user's next message lifts it)
                self.assertFalse(self.watch(until=[{"js": "location.hash === '#never'"}], says="you sign in",
                                            minutes=1).get("isError"))
                end()
                self.assertTrue(self.until(lambda: self.noted, 3), why)
                key, text, channel, kind, fields = self.noted[0]
                self.assertEqual((channel, kind), ("c1", ends))
                self.assertEqual(text, f"(From the Browser: watch ended) Your watch w1 (you sign in) ended unmet: {why}.")
                self.assertEqual(self.b.state()["watches"], [])
        self.noted.clear()
        self.watch(until=[{"js": "location.hash === '#never'"}], says="you sign in")
        self.assertEqual(self.said(self.watch(cancel="w1")), "Watch w1 dropped.")
        time.sleep(0.8)
        self.assertEqual(self.noted, [], "dropped by the agent itself: nothing told it")

    def test_the_user_is_notified_of_it_its_tab_linked_and_the_notification_settled_once_it_ends(self):
        """A watch is for the user: a notification (Lighthouse's notices.send) saying who asks and what, its `where` the
        tab's own id -- the same tab its answer links -- settled (notices.clear, by its key) however it ends. A
        background wait notifies no one."""
        sent: list = []
        self.bs.notice_fn = lambda key, which, *rest: sent.append((key, which, *rest))
        self.bs.agent_name = lambda key, channel: "Parser fixes" if channel == "c1" else ""
        tab = self.b.tab()
        got = self.said(self.watch(until=self.ticked, says="you tick I agree"))
        link = f"ag://browser/tab/{tab.id}?instance={self.key}"
        self.assertIn(f"The user is notified (you tick I agree); now tell them what to do, linking the tab -- [this "
                      f"Browser's tab]({link})", got)
        self.assertEqual(len(sent), 1, sent)
        key, which, title, text, where = sent[0]
        self.assertEqual((key, title, where), (self.key, "Parser fixes needs you in the Browser",
                                               {"tab": tab.id, "watch": "w1"}))
        self.assertTrue(text.startswith("you tick I agree -- tab 1, Gmail API"), text)
        self.assertEqual(which, browser.Browsers.notice_key(self.bs.watches[self.key]["w1"]))
        self.click_as_user(self.agree)                   # met: settled
        self.assertTrue(self.until(lambda: len(sent) == 2, 5), sent)
        self.assertEqual(sent[1], (self.key, which))
        # cancelled by the user's x, run out, the user's Esc: each settled, by its own key
        for end in (lambda: self.bs.unwatch(self.key, "w1", "the user canceled it"),
                    lambda: self.bs.watches[self.key]["w1"].update(until=time.time()), lambda: self.b.stop()):
            self.b.sent()
            sent.clear()
            self.assertFalse(self.watch(until=[{"js": "location.hash === '#never'"}], says="you sign in",
                                        minutes=1).get("isError"))
            which = sent[0][1]
            end()
            self.assertTrue(self.until(lambda: len(sent) == 2, 3), sent)
            self.assertEqual(sent[1], (self.key, which))
        # a background wait: the agent's, never the user's
        self.b.sent()
        sent.clear()
        got = self.bs.call(self.key, "wait", {"until": [{"js": "location.hash === '#never'"}], "background": True}, "c1")
        self.assertFalse(got.get("isError"), got)
        self.bs.unwatch(self.key, "w1", "the user canceled it")
        time.sleep(0.6)
        self.assertEqual(sent, [], "a background wait notifies no one")

    def test_an_agent_the_user_closed_is_never_woken_its_watch_ended(self):
        """Its agent closed: met or not, the watch ends as WATCH_ENDED -- a note that never wakes it -- and WATCH_MET,
        which would, is never told."""
        closed: set = set()
        self.bs.open_agent = lambda key, channel: channel not in closed
        self.watch(until=self.ticked, says="you tick I agree")
        closed.add("c1")
        self.click_as_user(self.agree)                   # met: its agent closed meanwhile, looked at before telling it
        self.assertTrue(self.until(lambda: self.noted, 5))
        self.assertEqual([n[3] for n in self.noted], [browser.WATCH_ENDED])
        self.assertTrue(self.noted[0][1].endswith("ended unmet: its agent was closed."), self.noted[0][1])
        self.noted.clear()
        with mock.patch.object(browser, "WATCH_AGENT_EVERY", 0.3):   # not met: ended as soon as it is seen closed
            self.watch(until=[{"js": "location.hash === '#never'"}], says="you sign in")
            self.assertTrue(self.until(lambda: self.noted, 5))
        self.assertEqual([(n[3], n[1].rsplit(": ", 1)[1]) for n in self.noted],
                         [(browser.WATCH_ENDED, "its agent was closed.")])
        self.assertEqual(self.b.state()["watches"], [])

    def test_its_tab_closed_ends_it(self):
        self.text("tabs", action="new", url=self.serve("two.html", "<!doctype html><title>Two</title>"))
        self.watch(until=[{"js": "location.hash === '#never'"}], says="you sign in")
        self.assertEqual(self.b.state()["watches"][0]["tab"], 2)
        self.b.close_tab(1)
        self.assertTrue(self.until(lambda: self.noted, 3))
        self.assertTrue(self.noted[0][1].endswith("ended unmet: its tab was closed."), self.noted[0][1])

    def test_kept_across_the_app_s_restart_and_its_tab_found_again(self):
        self.watch(until=self.ticked, says="you tick I agree")
        again = self.browsers()                          # the app's process started again: the same folder, its table
        self.addCleanup(again.close)
        self.assertEqual(again.watches_of(self.key), [{"id": "w1", "kind": "watch", "says": "you tick I agree",
                                                     "tab": 1}])
        self.assertTrue(again.waits())
        self.assertIsNone(again.watches[self.key]["w1"]["target"])   # (bound by its place once its tabs are open)


class AwaySpecTest(unittest.TestCase):
    """What a wait takes beyond what it waits for (`_wait_spec`): `background`, `fail_if`, `stalled`, `notify`."""

    def test_a_background_wait_s_time_and_what_it_needs(self):
        s = browser._wait_spec({"until": [{"js": "x.done"}], "background": True}, alone=True)
        self.assertEqual((s["background"], s["seconds"]), (True, browser.WAIT_AWAY))
        s = browser._wait_spec({"text": "ok", "background": True, "seconds": 10 ** 6}, alone=True)
        self.assertEqual(s["seconds"], browser.WAIT_AWAY_MOST)
        self.assertEqual(browser._wait_spec({"text": "ok", "seconds": 10 ** 6}, alone=True)["seconds"], browser.WAIT_MOST)
        self.assertTrue(browser._wait_spec({"text": "ok", "background": "true"}, alone=False)["background"])
        for raw in ({"background": True, "seconds": 5}, {"stalled": 30}, {"fail_if": [{"js": "a.b"}]}):
            with self.subTest(raw=raw), self.assertRaisesRegex(browser.BrowserError, "names nothing to wait for"):
                browser._wait_spec(raw, alone=True)

    def test_fail_if_stalled_and_notify(self):
        s = browser._wait_spec({"until": [{"js": "a.b"}], "fail_if": [{"js": "document.body.innerText.includes('Error')"}],
                                "stalled": 40}, alone=True)
        self.assertEqual((s["fail_if"], s["stalled"], s["notify"]),
                         ([{"js": "document.body.innerText.includes('Error')"}], {"seconds": 40.0}, None))
        s = browser._wait_spec({"until": [{"js": "a.b"}], "stalled": {"seconds": 1, "ref": "[e7]"}}, alone=True)
        self.assertEqual(s["stalled"], {"seconds": browser.STALLED_LEAST, "ref": "e7"})
        s = browser._wait_spec({"until": [{"js": "a.b"}], "background": True, "notify": json.dumps(
            {"every": 5, "on": ["navigated", "user"], "milestones": [{"js": "c.d"}]})}, alone=True)
        self.assertEqual(s["notify"], {"every": browser.NOTIFY_LEAST, "on": ["navigated", "user"],
                                       "milestones": [{"js": "c.d"}]})
        for raw, says in (({"fail_if": [{"js": "true"}]}, "fail_if 1 (true) is the same whatever the page shows"),
                          ({"fail_if": [{"js": "el.hidden"}]}, "fail_if 1 uses `el` but gives no `ref`"),
                          ({"stalled": "soon"}, "`stalled` is the seconds"),
                          ({"notify": {"every": 60}}, "`notify` needs `background: true`"),
                          ({"background": True, "notify": {"on": ["scrolled"]}}, '"scrolled" is not one of'),
                          ({"background": True, "notify": {"on": []}}, "`notify` names nothing to tell")):
            with self.subTest(raw=raw), self.assertRaisesRegex(browser.BrowserError, re.escape(says)):
                browser._wait_spec({"until": [{"js": "a.b"}], **raw}, alone=True)


class WatchesTableTest(Home):
    """The watches' table, from before background waits: given their columns as it is opened, its watches kept."""

    def test_a_table_from_before_gets_the_new_columns_and_its_watches_load(self):
        key = "0123456789abcdef"
        conn = sqlite3.connect(browser.db_path())
        conn.execute("CREATE TABLE watches (key TEXT NOT NULL, id TEXT NOT NULL, channel TEXT NOT NULL, checks TEXT NOT "
                     "NULL, says TEXT NOT NULL, tab INTEGER NOT NULL DEFAULT 0, set_at REAL NOT NULL, until REAL NOT NULL, "
                     "PRIMARY KEY (key, id))")
        conn.execute("INSERT INTO watches VALUES (?, 'w1', 'c1', ?, 'you tick it', 0, ?, ?)",
                     (key, json.dumps([{"js": "x.checked"}]), time.time(), time.time() + 600))
        conn.commit()
        conn.close()
        bs = self.browsers()
        self.addCleanup(bs.close)
        self.assertEqual(bs.watches_of(key), [{"id": "w1", "kind": "watch", "says": "you tick it", "tab": 1}])
        self.assertEqual(bs.watches[key]["w1"]["spec"],
                         {"until": [{"js": "x.checked"}], "text": "", "loaded": False, "idle": False})


@unittest.skipUnless(browser.available(), "no Chrome here")
class ToldTest(ChromeBase):
    """What the agent did, as the user is shown it (`Browser.show`, the state's `actions`): in the past tense, naming
    what it acted on and the row it is in; what it didn't do and why, the element whose check failed outlined."""
    row, delete_in_row_1 = ExpectTest.row, ExpectTest.delete_in_row_1

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("invoices.html", INVOICES))
        self.outline = self.text("snapshot")

    def told(self) -> dict:
        return self.b.state()["actions"][-1]

    def test_a_click_is_told_done_naming_the_row_its_check_was_of_else_the_nearest(self):
        delete = self.delete_in_row_1()
        self.call("click", ref=delete, expect=[{"ref": self.row(1), "js": "el.innerText.includes('#4411')"}])
        a = self.told()
        self.assertEqual(a["text"], 'Clicked "Delete" in "Invoice #4411"')
        self.assertTrue(a["ok"])
        x, y = self.middle(delete)
        self.assertTrue(a["box"][0] <= x <= a["box"][0] + a["box"][2] and a["box"][1] <= y <= a["box"][1] + a["box"][3])
        self.assertIsNone(self.b.state()["acting"])                        # done: no more "Clicking ..."
        self.call("click", ref=delete)                                      # no check of its row: the row it is in
        self.assertEqual(self.told()["text"], 'Clicked "Delete" in "Invoice #4411"')
        self.call("click", ref=self.ref(self.outline, 'button "Show more'))
        self.assertEqual(self.told()["text"], 'Clicked "Show more"')         # in no row
        self.js("document.getElementById('a').onclick = function () { this.remove(); }")
        self.call("click", ref=self.ref(self.outline, "button \"Agent's"))
        self.assertEqual(self.told()["text"], 'Clicked "Agent\'s"')
        self.assertIsNone(self.told()["box"])                               # gone with its click: nothing to outline

    def test_while_it_acts_what_it_does_is_said(self):
        seen = []
        slow = threading.Thread(target=lambda: self.call("evaluate", expression="new Promise((r) => setTimeout(r, 600))",
                                                         says="reading the result links"))
        slow.start()
        self.until(lambda: (seen.append(self.b.state()["acting"]) or seen[-1]) is not None)
        slow.join()
        self.assertEqual(seen[-1]["label"], "Reading the result links")       # what it is for, in the agent's words
        self.assertEqual(self.told()["text"], "Ran a script reading the result links")
        self.assertIsNone(self.b.state()["acting"])
        n = len(self.b.state()["actions"])
        got = self.bs.call(self.key, "evaluate", {"expression": "1", "expect": HOLDS})   # without: refused, not shown
        self.assertIn("evaluate needs `says`", got["content"][0]["text"])
        self.assertEqual(len(self.b.state()["actions"]), n)
        real = browser.Browsers._t_snapshot
        with mock.patch.object(browser.Browsers, "_t_snapshot", lambda *a: (time.sleep(0.4), real(*a))[1]):
            looking = threading.Thread(target=lambda: self.call("snapshot"))
            looking.start()
            self.assertTrue(self.until(lambda: self.b.state()["reading"] == "Looking at the page"))   # as it looks
            looking.join()
        self.assertEqual(self.b.state()["reading"], "")

    def test_a_check_that_failed_says_what_its_row_reads_now_and_what_the_user_did(self):
        delete, row = self.delete_in_row_1(), self.row(1)
        self.click_as_user(self.ref(self.outline, 'button "Sort in place'))
        self.assertTrue(self.until(lambda: "4412" in self.js("rows.firstElementChild.innerText")))
        self.until(lambda: any("Sort in place" in w for _, w in self.b.lately))
        got = self.call("click", ref=delete, expect=[{"ref": row, "js": "el.innerText.includes('#4411')"}])
        self.assertTrue(got.get("isError"))
        a = self.told()
        self.assertFalse(a["ok"])
        self.assertEqual(a["text"], """Didn't click "Delete": its row now reads "Invoice #4412" (you clicked button "Sort in place")""")
        self.assertIn("Not done: expect 1 is false", a["detail"])            # what the agent was told
        x, y = self.middle(row)                                             # the row outlined, not the button: what
        width = self.js("rows.firstElementChild.getBoundingClientRect().width")     # it holds, not its whole width
        self.assertTrue(a["box"][1] <= y <= a["box"][1] + a["box"][3])
        self.assertTrue(self.middle(delete)[0] < a["box"][0] + a["box"][2] < width / 2, (a["box"], width))
        self.assertEqual(self.b.where(a["i"]), a["box"])                    # where it is now: the same
        self.call("click", ref=delete, expect=[{"js": "document.title === 'Elsewhere'"}])
        self.assertEqual(self.told()["text"], """Didn't click "Delete": the page is not as it expected (the page changed by itself)""")
        # (the sort was told the agent with its first refusal, with the page as it is now: no news since)
        self.assertIsNone(self.told()["box"])

    def test_an_element_the_page_renamed_is_said_and_outlined(self):
        remove = self.ref(self.outline, 'button "Remove #4411')
        self.js("swap()")
        self.call("click", ref=remove)
        a = self.told()
        self.assertEqual(a["text"], """Didn't click "Remove #4411": it reads "Remove #4412" now (the page changed by itself)""")
        self.assertIsNotNone(a["box"])

    def test_what_was_typed_is_said_but_never_into_a_password(self):
        note, pw = self.ref(self.outline, 'textbox "Note'), self.ref(self.outline, 'textbox "Password')
        self.call("type", ref=note, text="hello", submit=True)
        self.assertEqual(self.told()["text"], 'Typed "hello" into "Note", then pressed Enter')
        self.call("type", ref=pw, text="s3cret")
        self.assertEqual(self.told()["text"], 'Typed into "Password"')
        self.assertNotIn("s3cret", json.dumps(self.b.state()))
        self.call("type", ref=note, text="")
        self.assertEqual(self.told()["text"], 'Cleared "Note"')

    def test_pages_and_tabs_are_told_as_the_user_would_say_them(self):
        page = self.serve("other.html", "<title>Other</title><p>hi")
        self.call("navigate", url=page)
        self.assertEqual(self.told()["text"], f"Opened {page[len('http://'):]}")
        self.call("back")
        self.assertEqual(self.told()["text"], "Went back")
        self.call("tabs", action="new")
        self.call("tabs", action="switch", index=1)
        self.assertEqual(self.told()["text"], 'Switched to tab 1 "Invoices"')
        self.call("tabs", action="close", index=2)
        self.assertEqual(self.told()["text"], 'Closed tab 2 "about:blank"')
        n = len(self.b.state()["actions"])
        self.text("tabs")                                                   # listing them does nothing to the page
        self.text("snapshot")
        self.assertEqual(len(self.b.state()["actions"]), n)

    def test_a_call_missing_its_checks_is_not_listed_the_latest_ten_are_and_where_they_are_now(self):
        more = self.ref(self.outline, 'button "Show more')
        self.assertEqual([a["text"] for a in self.b.state()["actions"]], ['Opened "invoices.html"'])
        self.bs.call(self.key, "click", {"ref": more})                       # the agent's slip, told it alone
        self.assertEqual(len(self.b.state()["actions"]), 1)
        for _ in range(12):
            self.call("click", ref=more)
        listed = self.b.state()["actions"]
        self.assertEqual(len(listed), browser.SHOWN_KEEP)
        self.assertEqual([a["i"] for a in listed], list(range(4, 14)))
        self.assertTrue(self.b.where(13))                                    # still there
        self.js("document.querySelectorAll('button')[2].remove()")
        self.assertIsNone(self.b.where(13))                                  # gone
        self.assertIsNone(self.b.where(99))


@unittest.skipUnless(browser.available(), "no Chrome here")
class StepsTest(ChromeBase):
    """`steps`: several actions in one call, in order, each with its own checks; stopped at the first not done."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("invoices.html", INVOICES))
        self.outline = self.text("snapshot")
        self.note, self.a, self.b_ = (self.ref(self.outline, 'textbox "Note'), self.ref(self.outline, "button \"Agent's"),
                                      self.ref(self.outline, "button \"User's"))

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def test_each_runs_in_order_its_checks_of_what_the_steps_before_did_and_the_rest_stop_at_one_not_done(self):
        typed = {"ref": self.note, "js": "el.value === 'hello'"}
        got = self.bs.call(self.key, "steps", {"steps": [
            {"tool": "type", "ref": self.note, "text": "hello", "expect": [{"ref": self.note, "js": "el.value === ''"}]},
            {"tool": "click", "ref": self.a, "expect": [typed]},
            {"tool": "click", "ref": self.b_, "expect": [typed]}]})
        self.assertFalse(got.get("isError"), got)
        said = self.said(got)
        self.assertIn('Step 1 of 3, type: Typed 5 characters into textbox "Note"', said)
        self.assertIn("Step 3 of 3, click: Clicked button \"User's\"", said)
        self.assertEqual(self.js("order.textContent"), "AB")
        self.assertEqual([a["text"] for a in self.b.state()["actions"]][-3:],
                         ['Typed "hello" into "Note"', "Clicked \"Agent's\"", "Clicked \"User's\""])   # each shown
        got = self.bs.call(self.key, "steps", {"steps": [
            {"tool": "click", "ref": self.a, "expect": [typed]},
            {"tool": "click", "ref": self.b_, "expect": [{"ref": self.note, "js": "el.value === 'bye'"}]},
            {"tool": "click", "ref": self.a, "expect": [typed]},
            {"tool": "click", "ref": self.a, "expect": [typed]}]})
        self.assertTrue(got.get("isError"))
        said = self.said(got)
        self.assertIn("Step 2 of 4, click: Not done: expect 1 is false: el.value === 'bye'", said)
        self.assertIn("Stopped there: steps 3-4 not run.", said)
        self.assertEqual(self.js("order.textContent"), "ABA")            # the first only
        self.assertFalse(self.b.state()["actions"][-1]["ok"])

    def test_text_appended_goes_at_the_end_of_what_the_field_holds(self):
        self.js("note.value = 'michigan primary results'")
        self.text("type", ref=self.note, text=" 2026", append=True)
        self.assertEqual(self.js("note.value"), "michigan primary results 2026")   # not at its start, where focus put it
        self.js("note.setSelectionRange(0, 8)")                              # some of it selected: still at the end
        self.text("type", ref=self.note, text="!", append=True)
        self.assertEqual(self.js("note.value"), "michigan primary results 2026!")
        self.text("type", ref=self.note, text="new")                         # not appended: what it holds replaced
        self.assertEqual(self.js("note.value"), "new")

    def test_the_page_after_them_with_snapshot(self):
        more = self.ref(self.outline, 'button "Show more')
        got = self.bs.call(self.key, "steps", {"steps": [{"tool": "click", "ref": more, "expect": [
            {"ref": more, "js": "el.innerText === 'Show more'"}]}], "snapshot": True})
        said = self.said(got)
        self.assertIn('Step 1 of 1, click: Clicked button "Show more"', said)
        self.assertIn("The page after them:\npage: Invoices", said)
        self.assertIn('button "Show less"', said)

    def test_a_step_is_one_of_the_tools_that_act_given_as_its_own_call_or_as_json(self):
        got = self.bs.call(self.key, "steps", {"steps": [{"tool": "snapshot"}, {"tool": "click", "ref": self.a,
                                                                                 "expect": HOLDS}]})
        self.assertTrue(got.get("isError"))
        self.assertIn('a step is a call of one of', self.said(got))
        self.assertIn("Stopped there: step 2 not run.", self.said(got))
        self.assertEqual(self.js("order.textContent"), "")
        n = len(self.b.state()["actions"])
        got = self.bs.call(self.key, "steps", {"steps": [{"tool": "click", "ref": self.a}]})   # no checks: its slip
        self.assertIn("needs `expect`", self.said(got))
        self.assertEqual(len(self.b.state()["actions"]), n)               # not shown the user
        got = self.bs.call(self.key, "steps", {"steps": json.dumps([{"tool": "click", "args": {"ref": self.a},
                                                                      "expect": HOLDS}])})
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(self.js("order.textContent"), "A")
        self.assertIn("needs a list of steps", self.said(self.bs.call(self.key, "steps", {"steps": []})))
        listed = {t["name"]: t for t in browser.TOOLS}
        self.assertEqual(listed["steps"]["inputSchema"]["required"], ["steps"])
        self.assertIn("## Several actions in one call", browser.instructions())


ORDERS = """<!doctype html><title>Orders</title><h1>Orders</h1>
<label>Email <input id=email></label>
<ul id=list><li>Order #1 <button onclick="this.parentElement.remove()">Remove</button></li>
<li>Order #2 <button onclick="this.parentElement.remove()">Remove</button></li></ul>
<button onclick="add('Order #3')">Add</button>
<button onclick="let i = 0; const t = setInterval(() => { add('Batch ' + (++i)); if (i === 6) clearInterval(t); }, 150)">Add six</button>
<button onclick="setTimeout(() => add('Order #4'), 700)">Add later</button>
<button onclick="setInterval(() => out.textContent = Date.now(), 100)">Tick</button>
<button>Nothing</button> <a href="two.html">Next page</a> <p id=out></p>
<script>function add(t) { const li = document.createElement('li'); li.textContent = t; list.append(li); }</script>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class ChangesTest(ChromeBase):
    """An action's result tells what it changed on the page once it settled, against what the agent last saw: its
    snapshot, and what it was told since (`_changes`) -- so it takes no snapshot after each action."""

    def setUp(self):
        super().setUp()
        self.write("two.html", "<!doctype html><title>Two</title><h1>Page two</h1>"
                   + "".join(f"<p>Paragraph {i}</p>" for i in range(200)))
        self.text("navigate", url=self.write("orders.html", ORDERS))
        self.outline = self.text("snapshot")

    def said(self, name: str, **args) -> str:
        got = self.call(name, **args)
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def button(self, name: str) -> str:
        return self.ref(self.outline, f'button "{name}"')

    def test_what_is_new_or_changed_under_where_it_is_what_went_and_nothing(self):
        said = self.said("click", ref=self.button("Add"))
        self.assertIn("What changed on the page since you last saw it", said)
        self.assertIn('  - list [', said)                                 # where: unmarked
        self.assertIn('+   - listitem [', said)
        self.assertIn('+     - text: "Order #3"', said)
        told = said.split("What changed", 1)[1]
        self.assertNotIn("Order #1", told)                                # the rest as it was: not told again
        self.assertNotIn('button "Add"', told)                            # its focus moved, nothing more
        said = self.said("click", ref=self.button("Remove"))
        self.assertIn('Gone: listitem [', said)
        self.assertIn('"Order #1" (and ', said)                          # which: by its text
        self.assertIn("The page shows no change.", self.said("click", ref=self.button("Nothing")))
        said = self.said("type", ref=self.ref(self.outline, 'textbox "Email'), text="a@b.c")
        self.assertIn('~ - textbox "Email" [', said)
        self.assertIn(': "a@b.c"', said)

    def test_what_the_user_or_the_page_changed_meanwhile_is_told_too(self):
        self.js("document.getElementById('email').value = 'theirs@x.org'; document.querySelector('h1').textContent = 'My orders'")
        said = self.said("click", ref=self.button("Nothing"))
        self.assertIn('~ - textbox "Email" [', said)
        self.assertIn('"theirs@x.org"', said)
        self.assertIn('~ - heading "My orders"', said)

    def test_it_waits_for_the_page_to_settle_and_says_so_when_it_does_not(self):
        said = self.said("click", ref=self.button("Add six"))             # one every 0.15 s: all of them
        self.assertTrue(all(f'"Batch {i}"' in said for i in range(1, 7)), said)
        said = self.said("click", ref=self.button("Add later"))          # a timer, no request: not waited for...
        self.assertNotIn("Order #4", said)
        self.assertTrue(self.until(lambda: self.js("list.innerText.includes('Order #4')")))
        self.assertIn('"Order #4"', self.said("click", ref=self.button("Nothing")))   # ... told with the next
        with mock.patch.object(browser, "SETTLE_MOST", 1.0):
            begun = time.time()
            said = self.said("click", ref=self.button("Tick"))            # it never settles
        self.assertIn("(The page was still changing 1 s after it.)", said)
        self.assertLess(time.time() - begun, 2.5)

    def test_another_page_is_told_whole_cut_to_size(self):
        with mock.patch.object(browser, "MAX_REPORT", 600):
            said = self.said("click", ref=self.ref(self.outline, 'link "Next page'))
        self.assertIn('The page is now "Two"', said)
        self.assertIn("The page now:\npage: Two", said)
        self.assertIn('- heading "Page two"', said)
        self.assertIn("more lines: snapshot for the rest, or a part (`ref`)", said)
        self.assertLess(len(said.split("The page now:", 1)[1]), 700)
        self.assertIn("What changed", self.said("evaluate", expression="document.querySelector('h1').textContent = 'Two!'",
                                                 says="renaming the heading"))   # seen whole: changes from then on

    def test_a_script_tells_only_what_it_changed(self):
        self.assertEqual(self.said("evaluate", expression="document.title", says="reading the title"), "Orders")
        said = self.said("evaluate", expression="document.querySelector('h1').textContent = 'All orders'",
                         says="renaming the heading")
        self.assertIn('~ - heading "All orders"', said)

    def test_steps_tell_it_once_after_them(self):
        got = self.bs.call(self.key, "steps", {"steps": [
            {"tool": "click", "ref": self.button("Add"), "expect": HOLDS},
            {"tool": "click", "ref": self.button("Remove"), "expect": HOLDS}]})
        texts = [c["text"] for c in got["content"] if c.get("type") == "text"]
        self.assertFalse(any("What changed" in t for t in texts[:-1]), texts)
        self.assertIn('"Order #3"', texts[-1])
        self.assertIn("Gone: listitem", texts[-1])

    def test_a_refusal_tells_the_page_as_it_is_now(self):
        row = self.ref(self.outline, "listitem")
        self.js("list.firstElementChild.firstChild.textContent = 'Order #9 '")   # the row changed under the agent
        got = self.call("click", ref=self.button("Remove"), expect=[{"ref": row, "js": "el.innerText.includes('Order #1')"}])
        self.assertTrue(got.get("isError"))
        said = "\n".join(c["text"] for c in got["content"])
        self.assertIn("Decide again from the page as it is now, below.", said)
        self.assertNotIn("Take a new snapshot", said)
        self.assertIn('    - listitem [', said)
        self.assertIn('~     - text: "Order #9"', said)
        self.assertEqual(self.js("list.children.length"), 2)

    def test_a_part_of_the_page_gone_tells_what_changed(self):
        row = self.ref(self.outline, "listitem")
        self.text("click", ref=self.button("Remove"))
        got = self.call("snapshot", ref=row)
        self.assertFalse(got.get("isError"), got)
        said = got["content"][0]["text"]
        self.assertIn(f"{row} is not on the page now (taken away, or hidden).", said)
        self.assertIn("The page shows no other change.", said)          # (its going told already, with the click)
        self.text("click", ref=self.ref(self.outline, 'link "Next page'))
        said = self.call("snapshot", ref=self.button("Nothing"))["content"][0]["text"]   # its page left: refs gone
        self.assertIn("is gone: the page changed since you saw it.", said)

    def test_a_wait_met_tells_what_changed(self):
        self.text("click", ref=self.button("Add later"))
        said = self.said("wait", text="Order #4")
        self.assertIn("Met after", said)
        self.assertIn('+     - text: "Order #4"', said)


FORM = """<!doctype html><title>Sign up</title><h1>Sign up</h1>
<label>Name <input id=person></label> <label>Email <input id=email value="old@x.org"></label>
<label>Size <select id=size><option>Small</option><option>Large</option></select></label>
<label><input type=checkbox id=news> Newsletter</label>
<div role=radiogroup aria-label=Plan><label><input type=radio name=plan value=free checked> Free</label>
<label><input type=radio name=plan value=pro> Pro</label></div>
<div id=country role=combobox aria-label=Country aria-expanded=false aria-controls=countries tabindex=0
     onclick="setTimeout(toggle, 300)">Choose a country</div>
<div id=countries role=listbox hidden><div role=option onclick="pick(this)">United States</div>
<div role=option onclick="pick(this)">United Kingdom</div><div role=option onclick="pick(this)">Canada</div></div>
<input id=city role=combobox aria-label=City aria-controls=cities oninput="setTimeout(suggest, 200)">
<div id=cities role=listbox></div>
<button id=sort aria-haspopup=menu onclick="menu.hidden = false">Sort</button>
<div id=menu role=menu hidden><div role=menuitem onclick="sorted(this)">Date</div><div role=menuitem onclick="sorted(this)">Name</div></div>
<button>Delete</button> <button>Delete</button> <p id=out></p>
<script>
function toggle() { countries.hidden = !countries.hidden; country.setAttribute('aria-expanded', !countries.hidden); }
function pick(o) { country.textContent = o.textContent; countries.hidden = true; country.setAttribute('aria-expanded', false); }
function suggest() { const v = city.value.toLowerCase();
  cities.innerHTML = ['Berkeley', 'Boston', 'Berlin'].filter((c) => c.toLowerCase().startsWith(v))
    .map((c) => `<div role=option onclick="city.value = '${c}'; cities.innerHTML = ''">${c}</div>`).join(''); }
function sorted(o) { out.textContent = 'sorted by ' + o.textContent; menu.hidden = true; }
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !countries.hidden) toggle(); });
</script>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class FillSelectTest(ChromeBase):
    """`fill`, `select` in a drop-down a page made itself, and an element given by its role and name: what agents did
    with scripts (`evaluate`) before, done as the user would, each shown and checked."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("form.html", FORM))
        self.outline = self.text("snapshot")

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def test_select_opens_a_drop_down_a_page_made_and_clicks_its_option(self):
        country = self.ref(self.outline, 'combobox "Country')
        said = self.text("select", ref=country, values=["canada"])
        self.assertIn('Chose "Canada" in combobox "Country"', said)
        self.assertEqual(self.js("country.textContent"), "Canada")
        got = self.call("select", ref=country, values=["United"])          # two match: which?
        self.assertTrue(got.get("isError"))
        self.assertIn('2 options match "United": "United States", "United Kingdom"', self.said(got))
        self.assertIn("no option \"Mexico\": it shows", self.said(self.call("select", ref=country, values=["Mexico"])))
        self.assertEqual(self.js("country.textContent"), "Canada")
        self.assertTrue(self.js("countries.hidden"))                       # its list closed again, as it was
        city = self.ref(self.outline, 'combobox "City')
        self.assertIn('Chose "Berlin"', self.text("select", ref=city, values=["Berlin"]))   # typed, then its option
        self.assertEqual(self.js("city.value"), "Berlin")
        self.assertIn('Chose "Name"', self.text("select", ref=self.ref(self.outline, 'button "Sort'), values=["Name"]))
        self.assertEqual(self.js("out.textContent"), "sorted by Name")
        self.assertIn('Chose "Large"', self.text("select", ref=self.ref(self.outline, 'combobox "Size'), values=["Large"]))

    def test_fill_fills_each_field_as_the_user_would_and_tells_what_changed_once(self):
        r = lambda starts: self.ref(self.outline, starts)                 # noqa: E731
        got = self.call("fill", fields=[
            {"ref": r('textbox "Name'), "value": "Ana"}, {"ref": r('textbox "Email'), "value": "ana@x.org"},
            {"ref": r('combobox "Size'), "value": "Large"}, {"ref": r('checkbox "Newsletter'), "value": True},
            {"ref": r('radio "Pro'), "value": "true"}, {"ref": r('combobox "Country'), "value": "Canada"}],
            expect=[{"ref": r('textbox "Name'), "js": "el.value === ''"}])
        said = self.said(got)
        self.assertFalse(got.get("isError"), said)
        self.assertIn('Field 1 of 6, type: Typed 3 characters into textbox "Name"', said)
        self.assertIn("Field 6 of 6, select:", said)
        self.assertEqual(said.count("What changed on the page"), 1)
        self.assertEqual(self.js("[person.value, email.value, size.value, news.checked, "
                                 "document.querySelector('[value=pro]').checked, country.textContent].join()"),
                         "Ana,ana@x.org,Large,true,true,Canada")
        texts = [a["text"] for a in self.b.state()["actions"]]
        self.assertIn('Typed "Ana" into "Name"', texts)                    # each shown the user
        got = self.call("fill", fields=[{"ref": r('checkbox "Newsletter'), "value": True}], expect=HOLDS)
        self.assertIn("is already on", self.said(got))
        got = self.call("fill", fields=[{"ref": r('heading "Sign up'), "value": "x"}], expect=HOLDS)
        self.assertIn("not a field", self.said(got))
        self.assertIn("needs `expect`", self.said(self.bs.call(self.key, "fill", {"fields": [{"ref": r('textbox "Name'),
                                                                                                   "value": "x"}]})))

    def test_fill_never_writes_over_what_the_user_typed_unseen(self):
        name = self.ref(self.outline, 'textbox "Name')
        self.js("person.value = 'Jane D'")                                  # typed by the user while the agent thought
        got = self.call("fill", fields=[{"ref": name, "value": "Ana"}], expect=HOLDS)
        said = self.said(got)
        self.assertTrue(got.get("isError"))
        self.assertIn(f'Not done: {name} (textbox) is "Jane D" now; you last saw it empty', said)
        self.assertIn("to fill it anyway, fill it again", said)
        self.assertIn('~ - textbox "Name"', said)                          # the page as it is now: seen
        self.assertEqual(self.js("person.value"), "Jane D")
        self.assertFalse(self.call("fill", fields=[{"ref": name, "value": "Ana"}], expect=HOLDS).get("isError"))
        self.assertEqual(self.js("person.value"), "Ana")

    def test_fill_s_checks_run_before_its_first_field(self):
        name, email = self.ref(self.outline, 'textbox "Name'), self.ref(self.outline, 'textbox "Email')
        got = self.call("fill", fields=[{"ref": name, "value": "Ana"}, {"ref": email, "value": "a@x.org"}],
                        expect=[{"ref": name, "js": "el.value === 'someone'"}])
        self.assertTrue(got.get("isError"))
        self.assertIn("Field 1 of 2, type: Not done: expect 1 is false", self.said(got))
        self.assertEqual(self.js("person.value + '|' + email.value"), "|old@x.org")   # neither filled

    def test_an_element_given_by_its_role_and_name(self):
        self.text("click", ref='button "Sort"')
        self.assertTrue(self.until(lambda: self.js("!menu.hidden")))
        self.text("click", ref='menuitem "Date"', expect=[{"ref": 'menuitem "Date"', "js": "el.innerText === 'Date'"}])
        self.assertEqual(self.js("out.textContent"), "sorted by Date")
        got = self.call("click", ref='button "Nope"')
        self.assertIn('no button "Nope" on the page shown', got["content"][0]["text"])
        got = self.call("click", ref='button "Delete"')
        self.assertRegex(got["content"][0]["text"], r'2 elements are button "Delete": e\d+, e\d+ -- give the ref')


@unittest.skipUnless(browser.available(), "no Chrome here")
class FramesTest(ChromeBase):
    """A frame of the page's own site (a sign-in box, an editor's text frame, PeopleSoft's popups): its elements in
    the snapshot under its Iframe line, acted on and checked by their refs as any other."""

    def test_a_frame_of_the_same_site_is_outlined_and_acted_in(self):
        self.write("inner.html", "<!doctype html><title>Inner</title><label>Code <input id=code></label>"
                                 "<button onclick=\"out.textContent = 'sent ' + code.value\">Send</button><p id=out></p>")
        url = self.serve("outer.html", "<!doctype html><title>Outer</title><h1>Outer</h1><iframe src=inner.html "
                                       "title=Verify style=\"width:400px;height:200px\"></iframe>")
        other = url.replace("localhost", "127.0.0.1").replace("outer.html", "inner.html")
        self.write("both.html", f"<!doctype html><title>Both</title><iframe src={other} title=Elsewhere></iframe>")
        self.text("navigate", url=url)
        self.assertTrue(self.until(lambda: "Send" in self.text("snapshot")))
        outline = self.text("snapshot")
        self.assertRegex(outline, r'- Iframe "Verify" \[e\d+\]\n  .*\n?.*textbox "Code" \[e\d+\]')
        code, send = self.ref(outline, 'textbox "Code'), self.ref(outline, 'button "Send')
        said = self.text("type", ref=code, text="4411", expect=[{"ref": code, "js": "el.value === '' && document.title === 'Inner'"}])
        self.assertIn('Typed 4 characters into textbox "Code"', said)
        self.text("click", ref=send, expect=[{"ref": code, "js": "el.value === '4411'"}])
        frame = "document.querySelector('iframe').contentDocument"
        self.assertTrue(self.until(lambda: self.js(f"{frame}.getElementById('out').textContent") == "sent 4411"))
        got = self.call("click", ref=send, expect=[{"ref": code, "js": "el.value === ''"}])   # checked in its frame
        self.assertTrue(got.get("isError"))
        self.text("navigate", url=url.replace("outer.html", "both.html"))     # another site's frame: outlined too
        self.assertTrue(self.until(lambda: "Send" in self.text("snapshot")))
        self.assertRegex(self.text("snapshot"), r'- Iframe "Elsewhere" \[e\d+\]\n  .*\n?.*textbox "Code" \[e\d+\]')

    def test_a_frame_of_another_site_is_outlined_checked_and_acted_in_through_its_own_process(self):
        self.write("pay.html", "<!doctype html><title>Pay box</title><label>Card <input id=card></label>"
                               "<button onclick=\"out.textContent = 'paid ' + card.value\">Pay now</button><p id=out>unpaid</p>")
        url = self.serve("shop.html", "<!doctype html><title>Shop</title><h1>Shop</h1><div style=height:150px></div>"
                                      "<iframe title=Payment style=\"width:400px;height:200px;margin-left:60px\"></iframe>")
        other = url.replace("localhost", "127.0.0.1").replace("shop.html", "pay.html")
        self.write("shop.html", "<!doctype html><title>Shop</title><h1>Shop</h1><div style=height:150px></div>"
                                f"<iframe src={other} title=Payment style=\"width:400px;height:200px;margin-left:60px\"></iframe>")
        self.text("navigate", url=url)
        self.assertTrue(self.until(lambda: "Pay now" in self.text("snapshot")))
        outline = self.text("snapshot")
        self.assertRegex(outline, r'- Iframe "Payment" \[e\d+\]\n  .*\n?.*textbox "Card" \[e\d+\]')
        card, pay = self.ref(outline, 'textbox "Card'), self.ref(outline, 'button "Pay now')
        said = self.text("type", ref=card, text="4242", expect=[{"ref": card, "js": "el.value === '' && document.title === 'Pay box'"}])
        self.assertIn('Typed 4 characters into textbox "Card"', said)
        said = self.text("click", ref=pay, expect=[{"ref": card, "js": "el.value === '4242'"}])
        self.assertIn('Clicked button "Pay now"', said)
        frame = self.b.frame_tab(self.b.located(pay)[0])
        paid = lambda: self.bs.chrome.cdp().call("Runtime.evaluate", {"expression": "out.textContent", "returnByValue": True},
                                                 frame.session)["result"].get("value")
        self.assertTrue(self.until(lambda: paid() == "paid 4242"), paid())
        got = self.call("click", ref=pay, expect=[{"ref": card, "js": "el.value === ''"}])   # checked in its frame
        self.assertTrue(got.get("isError"))
        self.assertIn('button "Pay now"', self.text("find", text="pay now"))           # found there too
        dx, dy = self.b.offset(self.bs.chrome.cdp(), frame)                            # where it is on the screen
        self.assertEqual((round(dx), round(dy)), (68, 230))
        part = self.text("snapshot", ref=self.ref(outline, 'Iframe "Payment'))          # a part: the frame's own
        self.assertIn('- textbox "Card"', part)
        self.assertIn('"paid 4242"', part)


MENDS = """<!doctype html><title>Mail</title><h1>Inbox</h1>
<div id=list><p>Lunch on Friday <button>Archive</button> <button>Delete</button></p>
<p>Budget review <button>Delete</button></p></div>
<label>Note <input id=note value="keep this"></label> <label><input type=checkbox id=star> Starred</label>
<label for=cv>Choose a CV</label><input id=cv type=file hidden>
<button onclick="letter.click()">Upload a cover letter</button><input id=letter type=file style="display:none">
<button>Nothing here</button> <p id=out></p>
<script>
for (const id of ['cv', 'letter']) document.getElementById(id).addEventListener('change',
  (e) => out.textContent += id + '=' + [...e.target.files].map((f) => f.name).join() + ' ');
</script>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class MendedTest(ChromeBase):
    """What used to fail, mended: a ref the page drew again, found by its role and name; files given to a label or a
    styled button; a script that never finishes; slips told with what to write instead; a tab by its address."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("mail.html", MENDS))
        self.outline = self.text("snapshot")

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def test_a_ref_the_page_drew_again_is_found_by_its_role_and_name(self):
        archive = self.ref(self.outline, 'button "Archive')
        delete = self.ref(self.outline, 'button "Delete')
        self.js("list.innerHTML = list.innerHTML + ''")                     # drawn again: every element a new one
        said = self.said(self.call("click", ref=archive, expect=[{"ref": archive, "js": "el.innerText === 'Archive'"}]))
        self.assertIn(f'Clicked button "Archive" [{archive}]', said)
        self.assertIn(f'{archive} (button "Archive") was taken away and drawn again by the page', said)
        got = self.call("click", ref=delete)                                # two of them now: not guessed
        self.assertTrue(got.get("isError"))

    def test_files_go_to_a_label_s_input_or_through_a_button_s_file_chooser(self):
        path = self.write("cv.pdf", "a cv")
        said = self.text("upload", ref=self.ref(self.outline, 'button "Upload a cover letter'), paths=[path])
        self.assertIn('Gave button "Upload a cover letter"', said)
        self.assertTrue(self.until(lambda: "letter=cv.pdf" in self.js("out.textContent")))
        got = self.call("upload", paths=[path])                            # two file inputs: which?
        self.assertIn("the page has 2 file inputs", self.said(got))
        self.js("letter.remove()")                                          # one, hidden, its label's: no ref needed
        self.assertIn("Gave the page's file input 1 file", self.text("upload", paths=[path]))
        self.assertTrue(self.until(lambda: "cv=cv.pdf" in self.js("out.textContent")))
        got = self.call("upload", ref=self.ref(self.outline, 'button "Nothing here'), paths=[path])
        self.assertIn("is no file input, and clicking it opened no file chooser", self.said(got))

    def test_a_script_that_never_finishes_is_told_to_wait_instead(self):
        with mock.patch.object(browser, "CALL_WAIT", 1.0):
            got = self.call("evaluate", expression="new Promise(() => {})", says="waiting forever")
        self.assertIn("the script did not finish in 1 s.", self.said(got))
        self.assertIn("To wait for the page, don't wait in a script", self.said(got))

    def test_slips_are_told_with_what_to_write(self):
        nothing, note = self.ref(self.outline, 'button "Nothing here'), self.ref(self.outline, 'textbox "Note')
        said = self.said(self.bs.call(self.key, "click", {"ref": nothing}))
        self.assertIn("needs `expect`", said)
        self.assertIn(f'From what you last saw, e.g.: [{{"ref": "{nothing}", "js": "el.innerText.includes(\'Nothing here\')"}}, '
                      '{"js": "location.href === ', said)
        said = self.said(self.bs.call(self.key, "type", {"ref": note, "text": "x", "expect": [{"js": "true"}]}))
        self.assertIn("is the same whatever the page shows", said)
        self.assertIn(f'{{"ref": "{note}", "js": "el.value === \'keep this\'"}}', said)
        said = self.said(self.bs.call(self.key, "click", {"ref": nothing, "expect": [{"js": "el.innerText === 'x'"}]}))
        self.assertIn("expect 1 uses `el` but gives no `ref`", said)
        said = self.said(self.call("click", ref=nothing, expect=[{"ref": nothing, "js": "el.value === 'Nothing here'"}]))
        self.assertIn("Nothing changed since you last saw the page: the check is not so of the page as you saw it", said)
        self.assertNotIn("the page changed itself", said)

    def test_a_tab_by_text_its_address_or_title_holds(self):
        self.text("tabs", action="new", url=self.write("other.html", "<title>Other place</title><p>other"))
        self.text("tabs", action="switch", url="mail.html", expect=HOLDS)
        self.assertEqual(self.b.active, 0)
        self.text("tabs", action="switch", url="other place", expect=HOLDS)
        self.assertEqual(self.b.active, 1)
        got = self.call("tabs", action="switch", url=".html", expect=HOLDS)
        self.assertIn('2 tabs hold ".html" in their address or title', self.said(got))


@unittest.skipUnless(browser.available(), "no Chrome here")
class WatchedTest(ChromeBase):
    """While the user watches, each action is shown coming (`next`) PACE seconds before it is done, and Esc stops it:
    that one, the rest of its steps, and every action after until their next message."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("invoices.html", INVOICES))
        self.outline = self.text("snapshot")
        self.a, self.b_ = self.ref(self.outline, "button \"Agent's"), self.ref(self.outline, "button \"User's")
        self.viewer = self.b.join(page="pg", visible=True)
        self.addCleanup(self.b.leave, self.viewer)

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def in_thread(self, name: str, **args):
        done = []
        t = threading.Thread(target=lambda: done.append(self.call(name, **args)))
        t.start()
        return t, done

    def test_an_action_is_shown_coming_while_watched_and_not_when_its_tab_is_behind(self):
        seen, start = [], time.time()
        t, done = self.in_thread("click", ref=self.a)
        self.until(lambda: (seen.append(self.b.state()["next"]) or seen[-1]) is not None)
        t.join()
        took = time.time() - start
        nxt = seen[-1]
        self.assertEqual(nxt["label"], "Clicking \"Agent's\"")
        self.assertEqual(nxt["tool"], "click")
        x, y = self.middle(self.a)
        self.assertTrue(nxt["box"][0] <= x <= nxt["box"][0] + nxt["box"][2] and nxt["box"][1] <= y <= nxt["box"][1] + nxt["box"][3])
        self.assertGreaterEqual(took, browser.PACE)
        self.assertIsNone(self.b.state()["next"])
        self.assertEqual(self.js("order.textContent"), "A")
        self.b.watch("pg", False)                                           # nobody watching: at full speed
        start = time.time()
        self.call("click", ref=self.a)
        self.assertLess(time.time() - start, browser.PACE)
        self.assertEqual(self.js("order.textContent"), "AA")

    def test_what_acts_outside_the_page_is_shown_where_it_acts(self):
        seen = []
        def coming(name, **args):
            seen.clear()
            t = threading.Thread(target=lambda: self.call(name, **args))
            t.start()
            self.until(lambda: (seen.append(self.b.state()["next"]) or seen[-1]) is not None)
            t.join()
            return seen[-1]
        page = self.write("other.html", "<title>Other</title><p>hi")
        nxt = coming("navigate", url=page)
        self.assertEqual((nxt["tool"], nxt["cue"], nxt["box"]), ("navigate", {"url": f"file://{page}"}, None))
        self.assertEqual(coming("press", key="Enter")["cue"], {"key": "Enter"})
        self.assertEqual(coming("scroll", direction="up")["cue"], {"direction": "up"})
        self.assertEqual(coming("tabs", action="new")["cue"], {"action": "new", "index": None})
        self.assertEqual(coming("tabs", action="switch", index=1)["cue"], {"action": "switch", "index": 1})
        nxt = coming("evaluate", expression="document.title", says="reading the title")     # a script: shown coming too
        self.assertEqual(nxt["label"], "Reading the title")

    def test_esc_stops_the_action_shown_coming_and_every_one_after_until_the_user_s_next_message(self):
        t, done = self.in_thread("click", ref=self.a)
        self.assertTrue(self.until(lambda: self.b.state()["next"] is not None))
        self.b.stop()
        t.join()
        self.assertTrue(done[0].get("isError"))
        self.assertIn("the user pressed Esc to stop you, before this was done", self.said(done[0]))
        self.assertEqual(self.js("order.textContent"), "")                 # not clicked
        self.assertEqual(self.b.state()["actions"][-1]["text"], "Didn't click \"Agent's\": you stopped it (Esc)")
        self.assertIn("the user stopped you (Esc)", self.said(self.call("click", ref=self.b_)))
        self.assertIn("page: Invoices", self.text("snapshot"))              # looking still is
        self.assertIn("pressed Esc to stop you", self.told(self.b))        # told the agent
        self.b.sent()
        self.b.watch("pg", False)
        self.text("click", ref=self.b_)
        self.assertEqual(self.js("order.textContent"), "B")

    def test_esc_during_steps_stops_the_rest(self):
        done = []
        t = threading.Thread(target=lambda: done.append(self.bs.call(self.key, "steps", {"steps": [
            {"tool": "click", "ref": self.a, "expect": HOLDS}, {"tool": "click", "ref": self.b_, "expect": HOLDS},
            {"tool": "click", "ref": self.a, "expect": HOLDS}]})))
        t.start()
        self.assertTrue(self.until(lambda: self.b.state()["playing"]))
        self.assertTrue(self.until(lambda: (self.b.state()["next"] or {}).get("label") == "Clicking \"User's\"", 5))
        self.b.stop()
        t.join()
        said = self.said(done[0])
        self.assertIn("Step 2 of 3, click: Not done: the user pressed Esc", said)
        self.assertIn("Stopped there: step 3 not run.", said)
        self.assertEqual(self.js("order.textContent"), "A")
        self.assertFalse(self.b.state()["playing"])

    def test_text_typed_while_watched_appears_a_character_at_a_time(self):
        note = self.ref(self.outline, 'textbox "Note')
        self.js("window.inputs = 0; note.addEventListener('input', () => inputs++)")
        start = time.time()
        self.text("type", ref=note, text="hello world")
        self.assertEqual(self.js("note.value"), "hello world")
        self.assertEqual(self.js("inputs"), 11)                            # one input per character
        self.assertLess(time.time() - start, browser.PACE + browser.TYPE_SHOWN + 1.5)



READING = """<!doctype html><title>Reading</title><p id="paper">Paper 755: MarkovSQL</p>
<script>var args = "the page's own";</script>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class ReadingTest(ChromeBase):
    """Reading a site with scripts, as an agent's program does: `evaluate`'s values given as `args`, never written into
    its text."""

    def setUp(self):
        super().setUp()
        self.text("navigate", url=self.write("reading.html", READING))
        self.outline = self.text("snapshot")

    def test_the_instructions_say_how_to_read_a_site(self):
        said = browser.instructions()
        for line in ("the snapshot's `data:` line names those requests", "`args={\"id\": 755}`", "one call with `seconds`",
                     "`save` it", "go through the site's own links, or space the visits out"):
            self.assertIn(line, said)

    def test_args_reach_the_script_as_they_were_given(self):
        given = {"s": "it's \"quoted\" \\ back\nslash </script>", "n": 1.5, "yes": True, "none": None,
                 "list": [1, "x", {"k": [2]}], "o": {" ": "line separator"}, "u": "naïve ☃"}
        self.assertEqual(json.loads(self.text("evaluate", expression="JSON.stringify(args)", args=given)), given)
        rx = {"re": r"^Paper (\d+):\s(\w+)$"}                             # a regex, its backslashes single
        self.assertEqual(self.text("evaluate", expression="new RegExp(args.re).exec(paper.textContent)[2]", args=rx),
                         "MarkovSQL")
        self.assertEqual(self.text("evaluate", expression=r"/^Paper \d+/.test(paper.textContent) && args.n",
                                   args={"n": 7}), "7")

    def test_args_with_await_and_let_and_an_element(self):
        self.assertEqual(self.text("evaluate", expression="await new Promise((r) => setTimeout(() => r(args.n * 2), 10))",
                                   args={"n": 21}), "42")
        for n in (1, 2):                                                    # `let` in it: its own, again and again
            self.assertEqual(self.text("evaluate", expression="let x = args.n; x + 1", args={"n": n}), str(n + 1))
        paper = self.ref(self.outline, 'paragraph')
        self.assertEqual(self.text("evaluate", expression="el.id + ' ' + args.what", ref=paper, args={"what": "found"}),
                         "paper found")

    def test_nothing_of_args_is_left_in_the_page(self):
        self.text("evaluate", expression="args.n", args={"n": 1})
        self.assertEqual(self.js("args"), "the page's own")                 # the page's own, untouched
        self.assertEqual(self.text("evaluate", expression="args"), "the page's own")   # and none given: the page's
        self.text("evaluate", expression="let kept = 5")                    # without args, as the console: kept
        self.assertEqual(self.text("evaluate", expression="kept"), "5")

    def test_a_long_script_runs_for_its_seconds_and_no_more(self):
        sleep = "await new Promise((r) => setTimeout(r, args.ms)); 'done'"
        with mock.patch.object(browser, "CALL_WAIT", 1.0), mock.patch.object(browser, "WAIT_MOST", 3.0):
            got = self.call("evaluate", expression=sleep, args={"ms": 1600})   # past the default
            self.assertTrue(got.get("isError"))
            self.assertIn("did not finish in 1 s", got["content"][0]["text"])
            self.assertIn("give `seconds`, up to 3", got["content"][0]["text"])
            self.assertEqual(self.text("evaluate", expression=sleep, args={"ms": 1600}, seconds=2.5), "done")
            start = time.time()
            got = self.call("evaluate", expression=sleep, args={"ms": 5000}, seconds=600)   # past the most: the most
            self.assertIn("did not finish in 3 s", got["content"][0]["text"])
            self.assertLess(time.time() - start, 4.5)
            got = self.call("evaluate", expression="1", seconds="soon")
            self.assertIn("`seconds` is a number", got["content"][0]["text"])

    def test_esc_stops_the_wait_for_a_long_script(self):
        got = {}
        running = threading.Thread(target=lambda: got.update(self.call(
            "evaluate", expression="await new Promise((r) => setTimeout(r, 30000)); 1", seconds=60)))
        running.start()
        self.assertTrue(self.until(lambda: self.b.state()["acting"] is not None))
        time.sleep(0.3)
        stopped = time.time()
        self.b.stop()
        running.join(5)
        self.assertFalse(running.is_alive())
        self.assertLess(time.time() - stopped, 2)
        self.assertTrue(got.get("isError"))
        self.assertIn("the user stopped you (Esc) while your script ran", got["content"][0]["text"])

    def test_a_long_value_is_cut_unless_whole(self):
        big = "'<p>' + 'x'.repeat(900000)"
        cut = self.text("evaluate", expression=big)
        self.assertEqual(len(cut.split("…")[0]), browser.MAX_EVAL)
        self.assertIn("(900,003 characters; in a program, `whole: true` returns all of it)", cut)
        whole = self.text("evaluate", expression=big, whole=True)
        self.assertEqual(len(whole), 900003)
        rows = [{"id": i, "title": f"Paper {i}"} for i in range(3000)]       # a value, as JSON: whole, so it parses
        self.assertEqual(json.loads(self.text("evaluate", expression="args.rows", args={"rows": rows}, whole=True)), rows)
        with mock.patch.object(browser, "MAX_WHOLE", 1000):
            got = self.call("evaluate", expression="'x'.repeat(2000)", whole=True)
        self.assertTrue(got.get("isError"))
        self.assertIn("its value is 2,000 characters, more than 1,000 even with `whole`", got["content"][0]["text"])

    def test_what_a_script_changed_comes_apart_from_its_value(self):
        got = self.call("evaluate", whole=True, expression="document.body.append(Object.assign("
                        "document.createElement('button'), {textContent: 'Added'})); JSON.stringify({n: 1})")
        self.assertFalse(got.get("isError"), got)
        self.assertEqual(json.loads(got["content"][0]["text"]), {"n": 1})   # the value alone, as JSON
        self.assertIn('button "Added"', "\n".join(c["text"] for c in got["content"][1:]))


SHELL = """<!doctype html><title>Reviews</title><div id="app">Loading…</div>
<script src="app.js"></script>"""
SHELL_JS = """fetch('/api/items.json?token=abc123&page=1', {headers: {'Authorization': 'Bearer xyz789', 'X-Api-Key': 'k-555',
  'Accept': 'application/json'}}).then((r) => r.json()).then((d) => {
  document.getElementById('app').textContent = d.items.map((i) => i.title).join(', '); });"""


class Site(http.server.SimpleHTTPRequestHandler):
    """The test site's server: its folder's files, and an API -- items as JSON (with a token in it), a login, a large
    body, one missing."""

    def answer(self, code: int, body: bytes, kind: str = "application/json", **headers) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/items.json"):
            items = [{"id": 755, "title": "MarkovSQL", "scores": [3, 4]}, {"id": 812, "title": "Joins", "scores": [2]}]
            return self.answer(200, json.dumps({"items": items, "access_token": "at-secret", "tokens": 5,
                                                "author": "Ada"}).encode(), Set_Cookie="sess=s3cr3t; Path=/")
        if self.path.startswith("/api/big.json"):
            return self.answer(200, json.dumps({"x": "y" * 3_000_000}).encode())
        if self.path.startswith("/api/n"):
            return self.answer(200, b'{"ok": true}')
        return super().do_GET()

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.answer(200, b'{"ok": true}')

    def log_message(self, *args):
        pass


class SecretsTest(unittest.TestCase):
    """What `network` hides in what it returns: secrets' values, by their names, and not the site's own data."""

    def test_names(self):
        for name in ("access_token", "accessToken", "client_secret", "password", "api_key", "apiKey", "X-CSRF-Token",
                     "sessionid", "session_id", "otp", "id_token", "pwd"):
            self.assertTrue(browser._secret(name), name)
        for name in ("tokens", "author", "key", "title", "session", "code", "max_tokens", "keyword", "passed"):
            self.assertFalse(browser._secret(name), name)
        self.assertTrue(browser._secret("key", query=True))
        self.assertTrue(browser._secret("code", query=True))

    def test_addresses(self):
        self.assertEqual(browser._hide_url("https://a.org/x?token=abc&page=2&Signature=zz#access_token=q&s=1"),
                         "https://a.org/x?token=(hidden)&page=2&Signature=(hidden)#access_token=(hidden)&s=1")
        self.assertEqual(browser._hide_url("https://a.org/api/Submissions(755)/Reviews"),
                         "https://a.org/api/Submissions(755)/Reviews")
        self.assertEqual(browser._hide_url("https://a.org/x?author=Ada&q=a%3Db"), "https://a.org/x?author=Ada&q=a%3Db")

    def test_bodies(self):
        got = json.loads(browser._hide_body('{"user": {"name": "a", "password": "p"}, "refresh_token": "r", '
                                            '"tokens": 3, "list": [{"apiKey": "k"}], "secret": null}'))
        self.assertEqual(got, {"user": {"name": "a", "password": "(hidden)"}, "refresh_token": "(hidden)", "tokens": 3,
                               "list": [{"apiKey": "(hidden)"}], "secret": None})
        self.assertEqual(browser._hide_body("user=a&password=hunter2&next=%2F"), "user=a&password=(hidden)&next=%2F")
        same = '{"items": [1, 2]}'
        self.assertEqual(browser._hide_body(same), same)                    # nothing hidden: as it came
        self.assertEqual(browser._hide_body("<p>password=1</p>"), "<p>password=1</p>")   # a page's text: its own


@unittest.skipUnless(browser.available(), "no Chrome here")
class NetworkTest(ChromeBase):
    """`network`, against a real Chrome and a site whose page draws its data with a script: the requests its pages
    made, found by address, type or failure, and one read in full -- its secrets hidden."""

    def setUp(self):
        super().setUp()
        self.write("app.js", SHELL_JS)
        self.write("shell.html", SHELL)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=self.root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.site = f"http://localhost:{server.server_address[1]}"
        self.text("navigate", url=self.site + "/shell.html")
        self.assertTrue(self.until(lambda: self.js("document.getElementById('app').textContent") == "MarkovSQL, Joins", 10))

    def ref_of(self, listed: str, has: str) -> str:
        return next(x for x in listed.splitlines() if x.startswith("r") and has in x).split()[0]

    def test_a_page_s_data_request_found_and_read(self):
        listed = self.text("network", type="data")
        line = next(x for x in listed.splitlines() if "/api/items.json" in x)
        self.assertRegex(line, r"^r\d+ GET 200 fetch application/json \d+ B /api/items.json\?token=\(hidden\)&page=1 "
                               r"\(\d+ s ago\)$")
        self.assertIn("By " + self.site + "/shell.html:", listed)
        self.assertNotIn("app.js", listed)                                  # a script: not data
        self.assertNotIn("Bearer", listed)                                  # no headers in the list
        ref = line.split()[0]
        full = self.text("network", request=ref)
        for secret in ("abc123", "xyz789", "k-555", "s3cr3t", "at-secret"):
            self.assertNotIn(secret, full)
        self.assertIn("authorization: (hidden)", full.lower())
        self.assertIn("x-api-key: (hidden)", full.lower())
        self.assertIn("accept: application/json", full.lower())
        self.assertIn('"access_token": "(hidden)"', full)
        body = json.loads(self.text("network", request=ref, body=True))     # the body alone: parses
        self.assertEqual(body["items"][0], {"id": 755, "title": "MarkovSQL", "scores": [3, 4]})
        self.assertEqual((body["tokens"], body["author"], body["access_token"]), (5, "Ada", "(hidden)"))
        self.assertIn("No request r999", self.call("network", request="r999")["content"][0]["text"])

    def test_a_snapshot_names_the_requests_its_page_read_its_data_from(self):
        ref = self.ref_of(self.text("network", url="items.json"), "items.json")
        outline = self.text("snapshot")
        self.assertIn(f"data: its scripts read GET /api/items.json?token=(hidden)&page=1 [{ref}] -- network(request=",
                      outline.splitlines()[2])
        self.assertNotIn("app.js", outline)                                  # its scripts aren't data
        self.text("navigate", url=self.site + "/two.html")
        self.assertNotIn("data:", self.text("snapshot"))                    # another page: none of its own

    def test_filters(self):
        self.js("fetch('/missing.json'); fetch('/api/n?x=1'); 0")
        self.assertTrue(self.until(lambda: "/missing.json" in self.text("network", failed=True)))
        failed = self.text("network", failed=True)
        self.assertIn("404", failed)
        self.assertNotIn("items.json", failed)
        self.assertIn("app.js", self.text("network", type="script"))
        self.assertNotIn("app.js", self.text("network", type="document"))
        self.assertIn("/shell.html", self.text("network", type="document"))
        self.assertEqual([x.split()[-4] for x in self.text("network", url="/api/n").splitlines()[2:]], ["/api/n?x=1"])
        one = self.text("network", limit=1)
        self.assertIn("the latest 1", one)
        self.assertEqual(len(one.splitlines()), 3)                           # its header, its page, it
        none = self.text("network", url="nowhere")
        self.assertIn("No request with address holding 'nowhere'", none)
        self.assertIn("`type` is one of", self.call("network", type="css")["content"][0]["text"])

    def test_what_a_page_sent_is_shown_its_secrets_hidden(self):
        self.js("fetch('/login', {method: 'POST', headers: {'Content-Type': 'application/x-www-form-urlencoded'}, "
                "body: 'user=ada&password=hunter2'}); fetch('/api/n?2', {method: 'POST', headers: {'Content-Type': "
                "'application/json'}, body: JSON.stringify({user: 'ada', otp: '123456'})}); 0")
        self.assertTrue(self.until(lambda: "/api/n?2" in self.text("network", url="/api/n?2")))
        login = self.text("network", request=self.ref_of(self.text("network", url="/login"), "/login"))
        self.assertIn("Body sent: user=ada&password=(hidden)", login)
        sent = self.text("network", request=self.ref_of(self.text("network", url="/api/n?2"), "/api/n?2"))
        self.assertIn('Body sent: {"user": "ada", "otp": "(hidden)"}', sent)
        self.assertNotIn("123456", sent)

    def test_kept_across_pages_and_only_the_latest(self):
        items = self.ref_of(self.text("network", url="items.json"), "items.json")
        self.text("navigate", url=self.site + "/two.html")
        gone = self.text("network", request=items)                          # its page left: Chrome let go of it
        self.assertIn(f"gone: the tab has opened or reloaded a page since, and Chrome keeps a page's responses only "
                      f"while it is shown (this one's: {self.site}/shell.html). fetch() its address", gone)
        listed = self.text("network")
        self.assertIn("By " + self.site + "/shell.html:", listed)
        self.assertIn("By " + self.site + "/two.html:", listed)
        self.assertLess(listed.index("/api/items.json"), listed.index("/two.html "))   # newest last
        with mock.patch.object(browser, "NET_KEEP", 3):
            self.js("for (let i = 0; i < 5; i++) fetch('/api/n?i=' + i); 0")
            self.assertTrue(self.until(lambda: "i=4" in self.text("network")))
            kept = self.text("network")
        self.assertEqual([x for x in kept.splitlines() if x.startswith("r")][-3:][0].split()[-4], "/api/n?i=2")
        self.assertNotIn("items.json", kept)
        self.assertIn("in tab 1's log", kept)

    def test_a_body_chrome_no_longer_keeps_is_said_gone(self):
        self.js("fetch('/api/big.json'); 0")
        self.assertTrue(self.until(lambda: " MB " in self.text("network", url="big.json"), 10))   # (its end: its size)
        ref = self.ref_of(self.text("network", url="big.json"), "big.json")
        self.assertIn("Response body: gone: Chrome keeps only", self.text("network", request=ref))
        got = self.call("network", request=ref, body=True)
        self.assertTrue(got.get("isError"))
        self.assertIn("Reload the page, or fetch it again", got["content"][0]["text"])


DOT = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")
SAVED = """<!doctype html><html><head><title>Paper 755: reviews</title>
<link rel="stylesheet" href="style.css"><link rel="stylesheet" href="{other}/other.css">
<style id="css-in-js"></style></head>
<body><h1 onclick="alert(1)">Reviews</h1><img id="own" src="dot.png"><img id="theirs" src="{other}/dot.png">
<input id="who"><input id="pw" type="password"><input id="ok" type="checkbox">
<select id="score"><option>1</option><option>2</option><option>3</option></select>
<a href="javascript:void(0)">nothing</a><a href="two.html">next</a>
<script>document.getElementById('css-in-js').sheet.insertRule('.made { color: rgb(1, 2, 3); }');</script></body></html>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class SaveTest(ChromeBase):
    """`save`: the page as one file in the downloads, listed there -- as Chrome saves it, as a PDF, or as HTML that
    opens anywhere: its styles and images in it, what was typed in, no scripts."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.root, "dot.png"), "wb") as fh:
            fh.write(DOT)
        self.write("style.css", "body { background: url(bg.png) no-repeat; } h1 { color: rgb(10, 20, 30); }")
        self.write("other.css", "h1 { font-weight: 900; } .x { background: url('img/x.png'); }")
        url = self.serve("saved.html", "")
        port = url.split(":")[2].split("/")[0]
        self.other = f"http://127.0.0.1:{port}"                            # the same server, as another site
        self.write("saved.html", SAVED.replace("{other}", self.other))
        self.text("navigate", url=url)
        self.assertTrue(self.until(lambda: self.js("[...document.images].every((i) => i.complete && i.naturalWidth)")))
        self.js("who.value = 'Ada'; pw.value = 'hunter2'; ok.checked = true; score.value = '3'")
        self.site = url.rsplit("/", 1)[0]

    def saved(self, said: str) -> str:
        return re.match(r"(.*) \(\d[\d.]* [kM]?B\)", said.split(" to ", 1)[1]).group(1)

    def save(self, **args) -> dict:
        return self.bs.call(self.key, "save", args)

    def text(self, name: str, **args) -> str:
        if name != "save":
            return super().text(name, **args)
        got = self.save(**args)
        self.assertFalse(got.get("isError"), got)
        return got["content"][0]["text"]

    def test_html_one_file_that_opens_anywhere(self):
        said = self.text("save", format="html")
        path = self.saved(said)
        self.assertEqual(os.path.dirname(path), browser.downloads_dir())
        self.assertEqual(os.path.basename(path), "Paper 755 reviews.html")
        self.assertIn("2 images in it", said)
        html = open(path, encoding="utf-8").read()
        self.assertIn("color: rgb(10, 20, 30)", html)                       # its own site's sheet
        self.assertIn(f'url("{self.site}/bg.png")', html)                   # ... its url()s absolute
        self.assertIn("font-weight: 900", html)                             # another site's, read from Chrome
        self.assertIn(f'url("{self.other}/img/x.png")', html)
        self.assertIn("color: rgb(1, 2, 3)", html)                          # a framework's, put in by script
        self.assertEqual(html.count('src="data:image/png;base64,'), 2)
        self.assertIn(f'<base href="{self.site}/saved.html">', html)
        self.assertIn('id="who" value="Ada"', html)
        self.assertNotIn("hunter2", html)                                   # never a password
        self.assertRegex(html, r'id="ok" type="checkbox" checked')
        self.assertIn("<option selected", html)
        for gone in ("<script", "onclick", "javascript:", "insertRule", "lighthouse-"):
            self.assertNotIn(gone, html)
        shown = self.b.state()["downloads"][-1]
        self.assertEqual((shown["name"], shown["by"], shown["state"], shown["gone"]),
                         ("Paper 755 reviews.html", "agent", "done", False))
        self.assertEqual(shown["total"], os.path.getsize(path))

    def test_mhtml_and_pdf(self):
        mhtml = self.saved(self.text("save"))                               # mhtml unless said
        self.assertTrue(mhtml.endswith(".mhtml"))
        data = open(mhtml, "rb").read()
        self.assertIn(b"Content-Location: " + f"{self.site}/style.css".encode(), data)
        self.assertIn(b"Content-Type: image/png", data)
        pdf = self.saved(self.save(format="pdf", name="reviews")["content"][0]["text"])
        self.assertEqual(os.path.basename(pdf), "reviews.pdf")
        self.assertTrue(open(pdf, "rb").read().startswith(b"%PDF"))
        self.assertEqual([d["name"] for d in self.b.state()["downloads"]][-2:], [os.path.basename(mhtml), "reviews.pdf"])

    def test_names(self):
        first = self.saved(self.save(format="html", name="paper.html")["content"][0]["text"])
        again = self.saved(self.save(format="html", name="paper")["content"][0]["text"])
        self.assertEqual([os.path.basename(first), os.path.basename(again)], ["paper.html", "paper (1).html"])
        for bad in ("../x", "sub/x", ".hidden", "a..b"):
            got = self.save(name=bad)
            self.assertTrue(got.get("isError"), bad)
            self.assertIn("`name` is a file's name, no folder", got["content"][0]["text"])
        self.assertIn("`format` is one of mhtml, pdf, html", self.save(format="png")["content"][0]["text"])

class UsersChromeTest(Home):
    """"mine" against a stand-in for the user's Chrome -- one with its debugging on (headless here, a profile of its
    own): reached over a WebSocket, the Browser's tab hidden in it, closed when the platform stops, the Chrome left
    running; and a change of `browser_profile` taken at the next use, the tabs opened again in the other Chrome."""

    def setUp(self):
        super().setUp()
        self.user = os.path.join(self.tmp.name, "userchrome")
        self.chrome = subprocess.Popen([browser.executable(), "--headless=new", "--remote-debugging-port=0",
                                        f"--user-data-dir={self.user}", "--no-first-run", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(browser.group_ended, self.chrome.pid)         # its helpers too, before its profile is removed
        self.addCleanup(self.chrome.wait, 10)
        self.addCleanup(self.chrome.terminate)
        end = time.time() + 15
        while time.time() < end and not os.path.exists(os.path.join(self.user, "DevToolsActivePort")):
            time.sleep(0.1)
        dirs = mock.patch.dict(browser.USER_DIRS, {sys.platform: [self.user]})
        dirs.start()
        self.addCleanup(dirs.stop)
        self.bs = self.browsers()
        self.addCleanup(self.bs.close)
        self.cfg = self.bs.keep(secrets.token_hex(8), self.root, "g")
        self.b = self.bs.get(self.cfg["key"])

    def text(self, name: str, **args) -> str:
        got = self.bs.call(self.cfg["key"], name, checked(name, args))
        self.assertFalse(got.get("isError"), got)
        return got["content"][0]["text"]

    @unittest.skipUnless(sys.platform == "darwin", "on Linux no frame comes from a tab hidden in the user's Chrome "
                                                   "(Lighthouse's Python server's TODO.md, Browser, Linux)")
    def test_a_browser_in_the_user_s_chrome(self):
        self.text("navigate", url=os.path.join(self.root, "index.html"))
        self.assertEqual(type(self.bs.chrome.conn), browser.PipeCdp)    # the platform's own, by default
        self.settings(profile="mine")
        self.assertIn("page: Shop checkout", self.text("snapshot"))     # the same page, opened again in the user's
        conn = self.bs.chrome.conn
        self.assertEqual(type(conn), browser.WsCdp)
        mine = self.b.tabs[0].target
        listed = {t["targetId"]: t for t in conn.call("Target.getTargets")["targetInfos"]}
        self.assertNotEqual(listed[mine]["type"], "page")                # hidden from the user's tab strip
        self.assertEqual(self.b.state()["chrome"], "mine")
        big = "x" * 70_000                                               # a message over a WebSocket frame's 16-bit length
        self.assertEqual(self.text("evaluate", expression=f"'{big}'.length"), "70000")
        self.b.resize(400, 300, 1)
        v = self.b.join()
        self.addCleanup(self.b.leave, v)
        seen, end = set(), time.time() + 10
        while time.time() < end and "frame" not in seen:
            seen |= {name for name, _ in v.take(1) or []}
        self.assertIn("frame", seen)
        self.bs.close()
        time.sleep(0.5)
        self.assertIsNone(self.chrome.poll())                            # the user's Chrome runs on
        self.assertEqual(conn.alive, False)

    def test_a_tab_a_page_opens_from_a_hidden_tab_is_opened_by_the_platform(self):
        self.settings(profile="mine")
        self.text("navigate", url=os.path.join(self.root, "index.html"))
        outline = self.text("snapshot")
        ref = lambda name: next(x for x in outline.splitlines() if f'link "{name}"' in x).split("[", 1)[1].split("]", 1)[0]
        got = self.text("click", ref=ref("New tab"))                    # target=_blank: Chrome says so, opens none
        self.assertIn("It opened a new tab (2), shown now:", got)
        self.assertTrue(got.rstrip(".").endswith("two.html"), got)
        self.text("tabs", action="switch", index=1)
        outline = self.text("snapshot")
        got = self.text("click", ref=ref("Next page"), modifiers=["Meta"])   # Cmd+click: behind
        self.assertIn("It opened a new tab (3), behind this one:", got)
        self.assertEqual([t.url.rsplit("/", 1)[-1] for t in self.b.tabs], ["index.html", "two.html", "two.html"])
        self.assertEqual(self.b.active, 0)


class LoginsTest(unittest.TestCase):
    """The user's Chrome's logins, copied: which site a cookie is of, and what of a cookie another Chrome takes."""

    def test_a_cookie_s_site(self):
        self.assertEqual(browser.site_of(".www.figma.com"), "figma.com")
        self.assertEqual(browser.site_of("figma.com"), "figma.com")
        self.assertEqual(browser.site_of(".news.bbc.co.uk"), "bbc.co.uk")
        self.assertEqual(browser.site_of("127.0.0.1"), "127.0.0.1")
        self.assertEqual(browser.site_of("localhost"), "localhost")
        bars = ["menubar", "toolbar", "status", "scrollbars", "resizable"]   # (as Chrome tells a plain window.open)
        for features, popup in ((["noopener", "width=500", "height=600"], True), (["popup"], True), (["left=10"], True),
                                (["width=400", "height=300", "resizable"], True), (bars[1:], True),
                                (bars, False), (bars + ["noopener"], False), (["noopener"], False),
                                (["noopener", "noreferrer"], False), ([], False), (None, False)):
            self.assertIs(browser.popup_window(features), popup, features)

    def test_a_cookie_as_another_chrome_takes_it(self):
        got = browser.cookie_param({"name": "a", "value": "b", "domain": ".x.com", "path": "/", "expires": -1,
                                    "size": 2, "session": True, "httpOnly": True, "sameSite": "Lax"})
        self.assertEqual(got, {"name": "a", "value": "b", "domain": ".x.com", "path": "/", "httpOnly": True, "sameSite": "Lax"})
        self.assertEqual(browser.cookie_param({"name": "a", "value": "b", "domain": "x.com", "expires": 2e9,
                                               "session": False})["expires"], 2e9)


@unittest.skipUnless(browser.available(), "no Chrome here")
class ImportLoginsTest(Home):
    """Logins from a stand-in for the user's Chrome (debugging on, headless, a profile of its own) into the platform's
    own: the sites listed by name and count, the picked ones' cookies copied -- and still there once the platform's
    Chrome stopped and started again (closed as it closes itself, so it wrote them)."""

    def setUp(self):
        super().setUp()
        self.user = os.path.join(self.tmp.name, "userchrome")
        self.chrome = subprocess.Popen([browser.executable(), "--headless=new", "--remote-debugging-port=0",
                                        f"--user-data-dir={self.user}", "--no-first-run", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(browser.group_ended, self.chrome.pid)         # its helpers too, before its profile is removed
        self.addCleanup(self.chrome.wait, 10)
        self.addCleanup(self.chrome.terminate)
        end = time.time() + 15
        while time.time() < end and not os.path.exists(os.path.join(self.user, "DevToolsActivePort")):
            time.sleep(0.1)
        dirs = mock.patch.dict(browser.USER_DIRS, {sys.platform: [self.user]})
        dirs.start()
        self.addCleanup(dirs.stop)
        found = browser.devtools_port()
        theirs = browser.WsCdp(found[0], found[1], lambda *a: None, lambda c: None)
        try:
            theirs.call("Storage.setCookies", {"cookies": [
                {"name": "sid", "value": "secret-1", "domain": ".figma.test", "path": "/", "httpOnly": True, "secure": True,
                 "expires": time.time() + 86400},
                {"name": "pref", "value": "dark", "domain": "www.figma.test", "path": "/", "expires": time.time() + 86400},
                {"name": "other", "value": "x", "domain": ".else.test", "path": "/", "expires": time.time() + 86400}]})
        finally:
            theirs.stop()

    def ours(self, bs: browser.Browsers) -> dict:
        return {c["name"]: c for c in bs.chrome.cdp().call("Storage.getCookies", {})["cookies"]}

    def test_the_picked_sites_logins_are_copied_for_every_browser_and_kept(self):
        bs = self.browsers()
        listed = {s["site"]: s["cookies"] for s in bs.login_sites()["sites"]}
        self.assertEqual((listed.get("figma.test"), listed.get("else.test")), (2, 1))
        self.assertNotIn("secret-1", json.dumps(listed))
        got = bs.import_logins(["figma.test"])
        self.assertEqual(got["imported"], [{"site": "figma.test", "cookies": 2}])
        self.assertIsNone(bs.logins)                                # the user's cookies not kept after
        ours = self.ours(bs)
        self.assertEqual((ours["sid"]["value"], ours["sid"]["httpOnly"]), ("secret-1", True))
        self.assertIn("pref", ours)
        self.assertNotIn("other", ours)                             # a site not picked: not copied
        bs.close()                                                  # its Chrome stopped: the cookies written to disk
        again = self.browsers()
        self.addCleanup(again.close)
        self.assertEqual(self.ours(again)["sid"]["value"], "secret-1")

    def test_with_the_user_s_chrome_used_already_there_is_nothing_to_import(self):
        self.settings(profile="mine")
        bs = self.browsers()
        self.addCleanup(bs.close)
        with self.assertRaisesRegex(browser.BrowserError, "own Chrome"):
            bs.login_sites()


if __name__ == "__main__":
    unittest.main()


POINTS = """<!doctype html><title>Points</title>
<style>body{margin:0;font:14px sans-serif} .b{position:absolute}</style>
<canvas id=c class=b width=300 height=150 style="left:20px;top:20px;border:1px solid"></canvas>
<div id=card class=b role=button aria-label=Card draggable=true style="left:20px;top:200px;width:80px;height:30px;border:1px solid">Card</div>
<div id=chip class=b draggable=true style="left:120px;top:200px;width:60px;height:30px">Chip</div>
<div id=list class=b role=region aria-label="Done list" style="left:300px;top:200px;width:150px;height:60px;border:1px dashed">Done</div>
<input id=r class=b type=range min=0 max=100 value=0 aria-label=Volume style="left:20px;top:300px;width:200px">
<div id=box class=b style="left:20px;top:400px;width:200px;height:80px;overflow:auto"><div style="height:600px">tall</div></div>
<p id=out class=b style="left:20px;top:520px"></p>
<div class=b role=region aria-label=Far style="left:20px;top:2500px;width:100px;height:40px">far</div>
<div style="height:3000px"></div>
<script>
const log = (s) => out.textContent += s + ' ';
c.addEventListener('click', (e) => log(`canvas ${e.offsetX},${e.offsetY} x${e.detail}`));
c.addEventListener('mouseover', () => log('over'));
let pts = 0, down = 0;
c.addEventListener('mousedown', () => { pts = 0; down = performance.now(); });
c.addEventListener('mousemove', (e) => { if (e.buttons) pts++; });
c.addEventListener('mouseup', () => log(`drawn ${pts} held ${Math.round((performance.now() - down) / 100) / 10}`));
card.addEventListener('dragstart', (e) => e.dataTransfer.setData('text/plain', 'card-1'));
list.addEventListener('dragover', (e) => e.preventDefault());
list.addEventListener('drop', (e) => { e.preventDefault(); log('dropped ' + e.dataTransfer.getData('text/plain')); });
r.addEventListener('change', () => log('range ' + r.value));
document.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') log('down'); });
</script>"""


def png_size(data: str):
    raw = base64.b64decode(data)
    return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")


@unittest.skipUnless(browser.available(), "no Chrome here")
class PointsTest(ChromeBase):
    """Where there is no element: `mouse` at a point of the page as shown, `drag` between elements and points, a
    screenshot's region and scale, `text`, a key pressed again, a long press, and waits for a request, a tab, a
    download."""

    def setUp(self):
        super().setUp()
        self.write("points.html", POINTS)
        self.text("navigate", url="file://" + os.path.join(self.root, "points.html"))

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def shot(self, **args) -> dict:
        got = self.call("screenshot", **args)
        self.assertFalse(got.get("isError"), got)
        return got

    def test_mouse_clicks_points_at_and_scrolls_at_a_point(self):
        said = self.shot()["content"][0]["text"]
        self.assertTrue(said.startswith("the page as shown, 1280 x 800 pixels: the points `mouse` and `drag` take"), said)
        self.assertEqual(self.text("mouse", x=120, y=70, action="hover"), "The mouse is over canvas at (120, 70).")
        said = self.text("mouse", x=120, y=70)
        self.assertTrue(said.startswith("Clicked canvas at (120, 70)."), said)
        self.assertIn("canvas 99,49 x1", self.page_says())
        self.assertIn("over", self.page_says())
        self.assertTrue(self.text("mouse", x=120, y=70, count=3).startswith("Triple-clicked canvas at (120, 70)."))
        self.assertIn("x3", self.page_says())
        said = self.text("mouse", x=100, y=440, action="scroll", amount=100)
        self.assertTrue(said.startswith("Scrolled down at div \"tall\" at (100, 440)"), said)
        self.assertEqual(self.js("[document.getElementById('box').scrollTop, scrollY]"), [100, 0])   # the box, not the page
        for args, says in (({"x": 5000, "y": 5}, "(5000, 5) is not on the page as shown, 1280 x 800 pixels"),
                           ({"x": "left", "y": 5}, "`x` and `y` are a point's pixels"),
                           ({"x": 5, "y": 5, "action": "drag"}, "`action` is click, hover or scroll"),
                           ({"x": 5, "y": 5, "count": 5}, "`count` is a whole number from 1 to 3")):
            got = self.call("mouse", **args)
            self.assertTrue(got.get("isError"), args)
            self.assertIn(says, self.said(got))
        self.assertEqual(self.text("mouse", x=150, y=215, action="hover"), 'The mouse is over div "Chip" at (150, 215).')
        said = self.text("mouse", x=55, y=215)           # what is there, named
        self.assertTrue(said.startswith('Clicked button "Card" at (55, 215).'), said)

    def test_a_point_is_refused_once_the_page_scrolled_since_it_was_looked_at(self):
        self.shot()
        self.text("scroll", direction="down", amount=300)
        got = self.call("mouse", x=120, y=70)
        self.assertTrue(got.get("isError"))
        self.assertIn("the page scrolled (by +0, +300) since you last looked at it in pixels", self.said(got))
        self.assertNotIn("canvas", self.page_says())
        self.shot()                                      # looked at again: its points are of now
        self.assertFalse(self.call("mouse", x=60, y=230).get("isError"))
        self.text("scroll", direction="up", amount=300)
        self.text("evaluate", expression="document.getElementById('c').getBoundingClientRect().top")   # a script too
        self.assertFalse(self.call("mouse", x=120, y=70).get("isError"))
        self.assertIn("canvas 99,49", self.page_says())
        self.text("navigate", url="file://" + os.path.join(self.root, "index.html"))
        got = self.call("mouse", x=120, y=70)
        self.assertIn("the page went to another page since you last looked at it", self.said(got))

    def test_drag_drops_moves_a_slider_and_draws(self):
        outline = self.text("snapshot")
        card, done, volume = self.ref(outline, 'button "Card'), self.ref(outline, 'region "Done list'), \
            self.ref(outline, 'slider "Volume')
        said = self.text("drag", ref=card, to=done)
        self.assertTrue(said.startswith(f'Dragged button "Card" [{card}] to region "Done list" [{done}].'), said)
        self.assertIn("dropped card-1", self.page_says())
        said = self.text("drag", ref=volume, to_x=170, to_y=308)
        self.assertTrue(said.startswith(f'Dragged slider "Volume" [{volume}] to slider "Volume" at (170, 308).'), said)
        self.assertGreater(int(re.search(r"range (\d+)", self.page_says()).group(1)), 60)
        said = self.text("drag", x=40, y=40, path=[[100, 60], [200, 100]], to_x=280, to_y=130)
        self.assertIn("through 2 points", said)
        self.assertGreater(int(re.search(r"drawn (\d+)", self.page_says()).group(1)), 15)
        far = self.ref(outline, 'region "Far')
        got = self.call("drag", ref=card, to=far)
        self.assertTrue(got.get("isError"))
        self.assertIn(f'region "Far" [{far}] is out of view', self.said(got))
        for args, says in (({"to": done}, "drag what?"), ({"ref": card}, "drag it where?"),
                           ({"ref": card, "path": [[1, 2, 3]]}, "each point of `path` is [x, y]")):
            got = self.call("drag", **args)
            self.assertTrue(got.get("isError"), args)
            self.assertIn(says, self.said(got))

    def test_a_region_is_shown_larger_and_a_scale_smaller(self):
        got = self.shot(region=[20, 20, 320, 170])
        self.assertEqual(png_size(got["content"][1]["data"]), (1200, 600))        # 4 times, to about 1200 across
        self.assertIn("the part (20, 20) to (320, 170) of the page as shown, 4 times its size: a point (px, py) of this "
                      "picture is (20 + px / 4, 20 + py / 4) on the page", got["content"][0]["text"])
        got = self.shot(scale=0.5)
        self.assertEqual(png_size(got["content"][1]["data"]), (640, 400))
        self.assertIn("this picture is 0.5 of its size", got["content"][0]["text"])
        for args, says in (({"region": [5, 5, 5, 5]}, "`region` holds none of the page as shown"),
                           ({"region": "top"}, "`region` is [x0, y0, x1, y1]"), ({"scale": 3}, "`scale` is a number")):
            got = self.call("screenshot", **args)
            self.assertTrue(got.get("isError"), args)
            self.assertIn(says, self.said(got))

    def test_text_reads_a_page_s_words_its_article_alone(self):
        words = "The quick brown fox jumps over the lazy dog. " * 8
        self.write("story.html", f"<!doctype html><title>Story</title><nav>Home About Contact</nav>"
                                 f"<article><h1>A story</h1><p>{words}</p></article><footer>Footer words</footer>")
        self.text("navigate", url="file://" + os.path.join(self.root, "story.html"))
        said = self.text("text")
        self.assertTrue(said.startswith('"Story" — file://'), said)
        self.assertIn(": its article only (`whole: true` for the whole page)", said.split("\n")[0])
        self.assertIn("A story\n\nThe quick brown fox", said)
        self.assertNotIn("About", said)
        said = self.text("text", whole=True)
        self.assertIn("Home About Contact", said)
        self.assertIn("Footer words", said)
        self.assertNotIn("only", said.split("\n")[0])

    def test_a_key_pressed_again_and_a_long_press(self):
        self.shot()
        said = self.text("mouse", x=120, y=70, hold=0.6)
        self.assertTrue(said.startswith("Pressed and held canvas at (120, 70) for 0.6 s."), said)
        self.assertRegex(self.page_says(), r"held 0\.[67]")
        said = self.text("press", key="ArrowDown", repeat=5)
        self.assertTrue(said.startswith("Pressed ArrowDown 5 times."), said)
        self.assertEqual(self.page_says().split().count("down"), 5)
        got = self.call("press", key="ArrowDown", repeat=500)
        self.assertIn("`repeat` is a whole number from 1 to 100", self.said(got))

    def test_waits_for_a_request_a_new_tab_and_a_download(self):
        self.write("data.json", '{"ok": true}')
        url = self.serve("w.html", "<!doctype html><title>Waits</title>"
                                   "<button onclick=\"setTimeout(() => fetch('data.json'), 800)\">Save</button>"
                                   "<a href=two.html target=_blank>Elsewhere</a>"
                                   "<a download=hello.txt href=\"data:text/plain,hi\">Download</a>")
        self.text("navigate", url=url)
        begun = time.time()
        said = self.said(self.call("click", ref='button "Save"', wait={"request": "data.json", "seconds": 10}))
        self.assertGreater(time.time() - begun, 0.7)
        self.assertRegex(said, r"Then met after \d+\.\d s: a request to \"data\.json\" to finish\. GET "
                               r"http://localhost:\d+/data\.json \[r\d+\]: 200\.")
        said = self.said(self.call("click", ref='link "Elsewhere"', wait={"new_tab": True}))
        self.assertRegex(said, r"a new tab to open\. tab 2 opened: .*/two\.html")
        self.text("tabs", action="switch", index=1, expect=[{"tab": 1, "js": "document.title === 'Waits'"}])
        said = self.said(self.call("click", ref='link "Download"', wait={"download": True}))
        self.assertRegex(said, r"a download to end\. \"hello\.txt\" finished, saved to .*hello")
        got = self.call("wait", request="never.json", seconds=0.3)
        self.assertTrue(got.get("isError"))
        self.assertIn('no request to an address holding "never.json" yet', self.said(got))



class SiteKeyTest(unittest.TestCase):
    def test_a_page_s_site_and_this_computer_s_own_pages(self):
        for url, site in (("https://news.bbc.co.uk/a?b=1", "bbc.co.uk"), ("https://www.figma.com/file/x", "figma.com"),
                          ("http://10.0.0.7:8080/", "10.0.0.7"), ("wss://chat.example.org/s", "example.org"),
                          ("http://localhost:3000/", None), ("http://app.localhost/", None), ("http://127.0.0.1:9/", None),
                          ("http://[::1]:8000/", None), ("file:///tmp/a.html", None), ("about:blank", None),
                          ("data:text/html,hi", None), ("chrome://version", None), ("", None), ("http://[bad", None)):
            self.assertEqual(browser._site_key(url), site, url)


@unittest.skipUnless(browser.available(), "no Chrome here")
class SitesTest(ChromeBase):
    """The sites agents may use: an agent's first action on, or look at, a site asks the user in the Browser's bar --
    the agent named -- for the agents of its group; the call waits for the answer, a while; a late answer wakes it.
    Here this computer's own pages (localhost, 127.0.0.1) are taken for sites, as the tests have no other."""

    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(browser, "OWN_HOSTS", ("0.0.0.0",)), mock.patch.object(browser, "ASK_WAIT", 5.0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.write("secret.html", "<!doctype html><title>Elsewhere</title><p>Secret page words</p>")
        self.url = self.serve("start.html", "<!doctype html><title>Start</title><a href=\"OTHER\">Go elsewhere</a>")
        self.other = self.url.replace("localhost", "127.0.0.1").replace("start.html", "secret.html")
        self.write("start.html", f"<!doctype html><title>Start</title><a href=\"{self.other}\">Go elsewhere</a>")

    def browsers(self) -> "browser.Browsers":
        return browser.Browsers(lambda key, text, *said: (self.noted.append((key, text, *said)) if said
                                                          else self.told_to.append((key, text))),
                                agent_name=lambda key, channel: {"c1": "Booking agent"}.get(channel, ""))

    def calling(self, name: str, channel: str = "c1", key: str = "", **args) -> dict:
        """The call, in a thread of its own (it waits for the user): {"got": its result, once it ends}."""
        out: dict = {}
        threading.Thread(target=lambda: out.setdefault("got", self.bs.call(key or self.key, name, checked(name, args),
                                                                             channel)), daemon=True).start()
        return out

    def asked(self, b=None) -> dict:
        b = b or self.b
        self.assertTrue(self.until(lambda: b.state()["asks"], 5), "not asked")
        return b.state()["asks"][0]

    def said(self, got: dict) -> str:
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def test_a_site_is_asked_once_and_allowed_for_the_group(self):
        self.settings(sites="ask")
        out = self.calling("navigate", url=self.url)
        ask = self.asked()
        self.assertEqual((ask["site"], ask["who"]), ("localhost", "Booking agent"))
        self.assertTrue(ask["what"].startswith("Opening localhost"), ask)
        self.assertNotIn("got", out)                     # (waiting for the answer)
        self.assertTrue(self.bs.answer_site(self.key, ask["n"], "hour"))
        self.assertTrue(self.until(lambda: "got" in out, 10))
        self.assertFalse(out["got"].get("isError"), out["got"])
        self.assertEqual(self.b.state()["asks"], [])
        self.assertEqual([(s["site"], s["rule"], s["until"] is not None) for s in self.bs.sites(self.key)],
                         [("localhost", "allow", True)])
        self.assertIn("Start", self.text("snapshot"))    # (asked no more)
        other = self.bs.keep(secrets.token_hex(8), self.root, "g")["key"]   # the group's other Browser: allowed too
        self.assertFalse(self.bs.call(other, "navigate", checked("navigate", {"url": self.url}), "c1").get("isError"))
        apart = self.bs.keep(secrets.token_hex(8), self.root, "h")["key"]   # another group's: asked
        with mock.patch.object(browser, "ASK_WAIT", 0.3):
            got = self.bs.call(apart, "navigate", checked("navigate", {"url": self.url}), "c1")
        self.assertIn("Not done yet: agents may use localhost once the user allows it", self.said(got))

    def test_not_allowed_is_a_plain_refusal_and_asked_no_more_for_a_while(self):
        self.settings(sites="ask")
        out = self.calling("navigate", url=self.other)
        ask = self.asked()
        self.assertEqual(ask["site"], "127.0.0.1")
        self.bs.answer_site(self.key, ask["n"], "deny")
        self.assertTrue(self.until(lambda: "got" in out, 10))
        self.assertTrue(out["got"].get("isError"))
        self.assertTrue(self.said(out["got"]).startswith("Not done: the user did not allow agents to use 127.0.0.1. "
                                                         "Tell them what you can't do without it"), self.said(out["got"]))
        begun = time.time()
        got = self.call("navigate", url=self.other)      # refused at once, not asked again
        self.assertLess(time.time() - begun, 2)
        self.assertIn("did not allow agents to use 127.0.0.1", self.said(got))
        self.assertEqual(self.b.state()["asks"], [])

    def test_an_answer_after_the_call_stopped_waiting_wakes_the_agent(self):
        self.settings(sites="ask")
        with mock.patch.object(browser, "ASK_WAIT", 0.5):
            got = self.bs.call(self.key, "navigate", checked("navigate", {"url": self.url}), "c1")
        said = self.said(got)
        self.assertIn("Not done yet: agents may use localhost once the user allows it, and they are asked in the "
                      "Browser's bar -- no answer in 0.5 s. End your turn now", said)
        self.assertIn("A question left unanswered goes from the bar after 24 hours, waking no one", said)
        ask = self.b.state()["asks"][0]                  # (the question stays)
        self.assertTrue(self.bs.answer_site(self.key, ask["n"], "always"))
        self.assertEqual(self.noted[-1][2:4], ("c1", browser.SITE_ANSWERED))
        self.assertIn("The user allowed agents to use localhost from now on", self.noted[-1][1])
        self.assertEqual([(s["site"], s["until"]) for s in self.bs.sites(self.key)], [("localhost", None)])
        self.assertFalse(self.call("navigate", url=self.url).get("isError"))
        self.assertTrue(self.bs.forget_site(self.key, "localhost"))   # taken back: asked again
        with mock.patch.object(browser, "ASK_WAIT", 0.3):
            self.assertIn("Not done yet", self.said(self.call("snapshot")))

    def test_an_action_that_goes_to_another_site_tells_none_of_its_page(self):
        self.settings(sites="ask")
        out = self.calling("navigate", url=self.url)
        self.bs.answer_site(self.key, self.asked()["n"], "hour")
        self.assertTrue(self.until(lambda: "got" in out, 10))
        out = self.calling("click", ref='link "Go elsewhere"')
        ask = self.asked()
        self.assertEqual(ask["site"], "127.0.0.1")
        self.bs.answer_site(self.key, ask["n"], "deny")
        self.assertTrue(self.until(lambda: "got" in out, 10))
        said = self.said(out["got"])
        self.assertTrue(out["got"].get("isError"))
        self.assertTrue(said.startswith('Clicked link "Go elsewhere"'), said)
        self.assertIn("It went to 127.0.0.1.\nNot done: the user did not allow agents to use 127.0.0.1.", said)
        self.assertNotIn("Secret page words", said)
        self.assertIn("did not allow", self.said(self.call("snapshot")))

    def test_any_site_is_allowed_by_default(self):
        self.assertFalse(self.call("navigate", url=self.other).get("isError"))
        self.assertEqual(self.b.state()["asks"], [])

    def test_new_default_honors_an_existing_site_denial_until_it_expires(self):
        self.settings(sites="ask")
        out = self.calling("navigate", url=self.other)
        self.assertTrue(self.bs.answer_site(self.key, self.asked()["n"], "deny"))
        self.assertTrue(self.until(lambda: "got" in out, 10))
        self.assertTrue(out["got"].get("isError"))

        self.settings()  # The site decision survives when the app follows the new default.
        got = self.call("navigate", url=self.other)
        self.assertIn("did not allow agents to use 127.0.0.1", self.said(got))
        self.assertFalse(self.call("navigate", url=self.url).get("isError"))
        browser.in_db(lambda conn: conn.execute("UPDATE sites SET until = ?", (time.time() - 1,)))
        self.assertFalse(self.call("navigate", url=self.other).get("isError"))
        self.assertEqual(self.b.state()["asks"], [])



@unittest.skipUnless(browser.available(), "no Chrome here")
class FindTest(ChromeBase):
    """`find`: the elements holding some words, or of a role, with their refs and what they are in -- no snapshot."""

    def setUp(self):
        super().setUp()
        self.write("rows.html", """<!doctype html><title>Invoices</title><h1>Invoices</h1>
<ul><li>Invoice #4411 <button>Open</button> <button>Delete</button></li>
<li>Invoice #4412 <button>Open</button> <button>Delete</button></li></ul>
<label>Search <input id=q></label><p id=out>no change yet</p>
<script>for (const b of document.querySelectorAll('li button')) b.onclick = () => out.textContent = b.textContent + ' ' + b.parentElement.firstChild.textContent.trim();</script>""")
        self.text("navigate", url="file://" + os.path.join(self.root, "rows.html"))

    def test_by_words_or_role_each_with_its_ref_and_what_it_is_in(self):
        said = self.text("find", text="delete")
        lines = said.split("\n")
        self.assertTrue(lines[0].startswith('2 elements ("delete") on the page "Invoices" — file://'), said)
        self.assertRegex(lines[1], r'^- button "Delete" \[e\d+\] -- in listitem "Invoice #4411" \[e\d+\]$')
        ref = re.search(r"\[(e\d+)\]", lines[2]).group(1)   # (its ref works, as a snapshot's)
        self.text("click", ref=ref)
        self.assertEqual(self.page_says(), "Delete Invoice #4412")
        said = self.text("find", role="textbox")
        self.assertRegex(said, r'^1 element \(textbox\) on the page .*\n- textbox "Search" \[e\d+\]$')
        said = self.text("find", text="#4411")              # its own words: the element they are in -- and what it
        self.assertRegex(said, r'\n- listitem \[e\d+\] \(level=1\): "Invoice #4411"(\n  - ListMarker .*)?\n  - button "Open" \[e\d+\]\n' # holds,
                               r'  - button "Delete" \[(e\d+)\]$')                                        # its refs
        delete = re.search(r'button "Delete" \[(e\d+)\]$', said).group(1)
        self.text("click", ref=delete)
        self.assertEqual(self.page_says(), "Delete Invoice #4411")
        said = self.text("find", text="open", role="button")
        self.assertEqual(said.count('- button "Open"'), 2)
        self.assertEqual(self.text("find", text="button"), 'No element holding "button" on the page "Invoices" — '
                         f'file://{os.path.join(self.root, "rows.html")}.')   # (a role's word is not its words)
        with mock.patch.object(browser, "FOUND_INSIDE", 1):
            said = self.text("find", role="list")         # (what it holds, cut)
        self.assertRegex(said, r'\n- list \[e\d+\]\n  - listitem \[e\d+\] \(level=1\)\n +…$')
        with mock.patch.object(browser, "FOUND_MOST", 1):
            said = self.text("find", role="button")
        self.assertIn("4 elements (button)", said)
        self.assertTrue(said.endswith("… and 3 more: give more of their words, or a role"), said)
        got = self.call("find")
        self.assertTrue(got.get("isError"))
        self.assertIn("find what?", got["content"][0]["text"])
