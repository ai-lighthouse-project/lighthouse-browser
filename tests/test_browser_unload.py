"""Tabs unloaded while no one shows them (core.py's `Browser._unload`), as Chrome discards tabs: a tab unshown for the
setting `unload`'s minutes has its page closed -- its address, title and icon kept, in its place -- unless its agent is
using it, a watch waits on it, or it holds what loading it again would lose; it loads again once it is shown or a tool
acts on it, the agent told so. After the Chrome stopped, a Browser's tabs open lazily: only the one in front. And a
Browser closed for good closes its pages (`Browsers.remove`). Against the desktop app's link by hand (FakeApp), and
against a real Chrome where one is installed -- there, the stall it is for: six pages of a site each holding a request
open (as a live reload's does) take every connection Chrome allows the site, and a seventh waits.

Run in the app's folder: python -m unittest discover -s tests."""
import functools
import http.server
import json
import secrets
import socketserver
import threading
import time
import unittest
from unittest import mock

from lighthouse_browser import core as browser
from test_browser import ChromeBase, Home
from test_browser_desktop import FakeApp, answered, until


class TalkingApp(FakeApp):
    """The desktop app's link, its pages answering what a page says of itself (KEEP_JS) as `said` has it."""

    def __init__(self, chrome, said=None):
        self.said = said if said is not None else {"typed": False, "playing": False, "x": 0, "y": 0}
        super().__init__(chrome)

    def _result(self, method, p):
        if method == "Runtime.evaluate" and p.get("expression") == browser.KEEP_JS:
            return {"result": {"type": "object", "value": self.said}}
        return answered(self.pages, method, p)

    def made(self):
        return [p for m, p, _ in self.sent if m == "Target.createTarget"]

    def closed_targets(self):
        return [p["targetId"] for m, p, _ in self.sent if m == "Target.closeTarget"]


class AppTabs(Home):
    """A Browser in the desktop app (its link by hand), with tabs open at two pages, the second in front and shown."""

    def setUp(self):
        super().setUp()
        self.bs = self.browsers()
        self.addCleanup(self.bs.close)
        with mock.patch.object(browser, "available", lambda: True):
            self.key = self.bs.keep(secrets.token_hex(8), self.root, "g")["key"]
        self.b = self.bs.get(self.key)
        self.app = TalkingApp(self.bs.chrome)
        self.b.saved = [{"url": "http://example.test/a", "title": "A"}, {"url": "http://example.test/b", "title": "B"}]
        self.b.saved_active = 1
        self.b.live()
        self.b.tab(0)                                   # (both open: a tool's look at the first)
        self.b.tab(1)
        self.viewer = self.b.join(native=True)
        self.addCleanup(self.b.leave, self.viewer)
        self.cdp = self.bs.chrome.cdp()
        self.a, self.bb = self.b.tabs

    def later(self, minutes: float) -> float:
        return time.time() + minutes * 60


class UnloadTest(AppTabs):

    def test_the_setting_is_minutes_and_0_or_none_it_takes_is_never_or_the_default(self):
        for given, want in ((None, 600.0), ("", 600.0), ("3", 180.0), (" 0.5 ", 30.0), ("0", 0.0), ("-2", 0.0),
                            ("soon", 600.0), ("inf", 0.0), ("nan", 0.0)):
            self.settings(**({} if given is None else {"unload": given}))
            self.assertEqual(browser.unload_after(), want, given)

    def test_a_tab_unshown_long_enough_is_unloaded_kept_in_its_place_and_opened_again_when_shown(self):
        self.a.icon = "https://example.test/favicon.ico"
        self.assertEqual(self.b.due(600, time.time()), [])                    # opened just now: seen
        self.assertEqual(self.b.due(600, self.later(11)), [self.a])          # the one in front is shown
        target = self.a.target
        self.assertTrue(self.b._unload(self.a, self.cdp))
        self.assertTrue(until(lambda: target in self.app.closed_targets()))
        self.assertEqual(self.b.tabs, [self.a, self.bb])                     # in its place
        self.assertTrue(self.a.unloaded)
        self.assertEqual((self.a.url, self.a.title, self.a.icon),
                         ("http://example.test/a", "A", "https://example.test/favicon.ico"))
        self.assertEqual(self.a.target, "")
        self.assertEqual(self.b.state()["tabs"][0]["unloaded"], True)
        self.assertEqual(self.b.state()["tabs"][0]["target"], "")           # (no pane places a page for it)
        self.assertNotIn(target, self.bs.owner)
        made = len(self.app.made())
        self.b.switch(0)                                                     # the user shows it: opened again
        self.assertFalse(self.a.unloaded)
        self.assertEqual(len(self.app.made()), made + 1)
        self.assertTrue(until(lambda: ("Page.navigate", {"url": "http://example.test/a"}, self.a.session) in self.app.sent))
        self.assertNotEqual(self.a.target, target)
        self.assertEqual(self.b.state()["tabs"][0]["target"], self.a.target)

    def test_the_tab_in_front_unloaded_while_hidden_opens_again_as_its_page_is_shown_again(self):
        self.b.watch("", False)                                              # the panel out of sight
        self.assertEqual(self.b.due(600, self.later(11)), [self.a, self.bb])   # nothing shown
        self.assertTrue(self.b._unload(self.bb, self.cdp))
        self.b.watch("", True)                                               # in sight again
        self.assertTrue(until(lambda: not self.bb.unloaded))
        self.assertTrue(until(lambda: ("Page.navigate", {"url": "http://example.test/b"}, self.bb.session) in self.app.sent))

    def test_a_tab_the_agent_uses_a_watch_waits_on_or_holding_a_dialog_or_sound_is_kept(self):
        later = self.later(11)
        self.a.used_at = later - 60                                          # the agent acted on it a minute ago
        self.assertEqual(self.b.due(600, later), [])
        self.a.used_at = 0
        for field, value in (("dialog", {"type": "alert"}), ("audible", True), ("windowed", True),
                             ("chooser", {"n": 1}), ("popup", {"n": 1})):
            setattr(self.a, field, value)
            self.assertEqual(self.b.due(600, later), [], field)
            setattr(self.a, field, None if field in ("dialog", "chooser", "popup") else False)
        self.bs.watches[self.key] = {"w1": {"key": self.key, "id": "w1", "target": self.a.target, "tab": 0}}
        self.assertEqual(self.b.due(600, later), [])
        self.bs.watches[self.key] = {"w1": {"key": self.key, "id": "w1", "target": None, "tab": 0}}   # (by its place)
        self.assertEqual(self.b.due(600, later), [])
        self.bs.watches.pop(self.key)
        for field, value in (("calling", 1), ("playing", 1), ("picking", "pick")):
            setattr(self.b, field, value)
            self.assertEqual(self.b.due(600, later), [], field)
            setattr(self.b, field, 0 if field != "picking" else None)
        self.b.downloads = [{"state": "running"}]
        self.assertEqual(self.b.due(600, later), [])
        self.b.downloads = [{"state": "done"}]
        self.assertEqual(self.b.due(600, later), [self.a])

    def test_a_page_with_a_form_filled_in_or_playing_sound_says_so_and_is_kept(self):
        for said in ({"typed": True}, {"playing": True}):
            self.app.said = said
            self.assertFalse(self.b._unload(self.a, self.cdp), said)
            self.assertFalse(self.a.unloaded)
        self.assertEqual(self.app.closed_targets(), [])

    def test_the_loop_unloads_as_the_setting_says_but_not_while_its_agent_is_in_a_turn(self):
        self.a.seen_at = time.time() - 3600
        self.settings(unload="0")                                            # never
        time.sleep(1.5)
        self.assertFalse(self.a.unloaded)
        self.bs.agent_busy = lambda key: True                               # its agent in a turn
        self.settings(unload="0.01")
        time.sleep(2.5)
        self.assertFalse(self.a.unloaded)
        self.bs.agent_busy = lambda key: None                               # not known: kept too
        time.sleep(2.5)
        self.assertFalse(self.a.unloaded)
        self.bs.agent_busy = lambda key: False
        self.assertTrue(until(lambda: self.a.unloaded, 5))
        self.assertFalse(self.bb.unloaded)                                   # the one shown

    def test_after_the_chrome_stopped_only_the_tab_in_front_opens_the_rest_as_shown(self):
        self.app.leave()
        self.assertTrue(until(lambda: not self.b.tabs))
        self.assertEqual([t["url"] for t in self.b.saved], ["http://example.test/a", "http://example.test/b"])
        back = TalkingApp(self.bs.chrome)                                    # watched: opened again as it connects
        self.assertTrue(until(lambda: len(self.b.tabs) == 2 and not self.b.tabs[1].unloaded))
        self.assertTrue(self.b.tabs[0].unloaded)
        self.assertEqual(len(back.made()), 1)
        self.assertEqual(self.b.tabs[0].url, "http://example.test/a")
        self.b.switch(0)
        self.assertEqual(len(back.made()), 2)

    def test_an_unloaded_tab_is_closed_without_opening_it(self):
        self.assertTrue(self.b._unload(self.a, self.cdp))
        made = len(self.app.made())
        self.b.close_tab(0)
        self.assertEqual(self.b.tabs, [self.bb])
        self.assertEqual(len(self.app.made()), made)
        self.assertEqual(self.b.closed[-1]["url"], "http://example.test/a")

    def test_a_browser_closed_for_good_closes_its_pages_those_unloaded_kept_as_they_are(self):
        self.assertTrue(self.b._unload(self.a, self.cdp))
        shown = self.bb.target
        self.bs.remove(self.key)
        self.assertTrue(until(lambda: shown in self.app.closed_targets()))
        self.assertEqual(len(self.app.closed_targets()), 2)                 # (the unloaded one's, once: as unloaded)
        self.assertNotIn(self.key, self.bs.open)
        self.assertTrue(self.viewer.closed)                                  # its panel's stream ended
        self.assertEqual([t["url"] for t in self.bs.get(self.key).saved],   # its tabs kept, as when put to sleep
                         ["http://example.test/a", "http://example.test/b"])



class EndedTest(AppTabs):
    """A tab whose page ended by itself -- not closed with its tab (`close_tab`), nor unloaded -- kept, asleep, to load
    again as it is shown (`Browser._dropped`): a tab leaves only when someone closes it. But a popup window a page
    opened goes as it closes itself (a sign-in's, done), and a page that ends again as soon as it is opened again closes
    itself: let go."""

    def ended(self, tab: browser.Tab) -> None:
        self.b.event("Target.targetDestroyed", {"targetId": tab.target}, None)

    def notes(self) -> str:
        return "\n".join(what for _, what in self.b.lately)

    def test_a_tab_whose_page_ended_by_itself_is_kept_asleep_and_opens_again_as_it_is_shown(self):
        target = self.a.target
        self.ended(self.a)
        self.assertEqual(self.b.tabs, [self.a, self.bb])                     # in its place
        self.assertTrue(self.a.unloaded)
        self.assertEqual((self.a.url, self.a.title, self.a.target), ("http://example.test/a", "A", ""))
        self.assertNotIn(target, self.bs.owner)
        self.assertEqual(self.b.state()["tabs"][0]["unloaded"], True)
        self.assertIn("tab 1's page closed by itself, its tab kept", self.notes())
        self.assertEqual([t["url"] for t in self.b._kept_tabs()], ["http://example.test/a", "http://example.test/b"])
        made = len(self.app.made())
        self.b.switch(0)                                                     # shown: opened again
        self.assertFalse(self.a.unloaded)
        self.assertEqual(len(self.app.made()), made + 1)
        self.assertTrue(until(lambda: ("Page.navigate", {"url": "http://example.test/a"}, self.a.session) in self.app.sent))

    def test_the_tab_in_front_whose_page_ended_opens_again_at_once(self):
        target = self.bb.target
        self.ended(self.bb)
        self.assertTrue(until(lambda: not self.bb.unloaded and self.bb.target not in ("", target)))
        self.assertEqual(self.b.tabs, [self.a, self.bb])

    def test_a_page_ending_again_as_soon_as_it_is_opened_again_closes_itself_and_its_tab_goes(self):
        self.ended(self.a)
        self.b.switch(0)
        self.ended(self.a)                                                   # at once: it closes itself
        self.assertEqual(self.b.tabs, [self.bb])

    def test_one_ending_again_long_after_it_was_opened_again_is_kept_again(self):
        self.ended(self.a)
        self.b.switch(0)
        self.b.switch(1)
        self.a.paged_at -= browser.ENDED_SOON + 1
        self.ended(self.a)
        self.assertEqual(self.b.tabs, [self.a, self.bb])
        self.assertTrue(self.a.unloaded)

    def test_a_popup_window_or_a_tab_being_closed_goes_with_its_page(self):
        self.a.windowed = True                                               # a sign-in popup, done: window.close
        self.ended(self.a)
        self.assertEqual(self.b.tabs, [self.bb])
        self.bb.closing = True                                               # its page's end told before `close_tab`
        self.ended(self.bb)                                                  # is answered
        self.assertEqual(self.b.tabs, [])
        self.assertNotIn("closed by itself", self.notes())

    def test_closing_a_tab_lets_its_page_end_without_keeping_it(self):
        self.b.close_tab(0)
        self.assertTrue(self.a.closing)
        self.ended(self.a)                                                   # (Chrome's word of it, after)
        self.assertEqual(self.b.tabs, [self.bb])
        self.assertEqual(self.b.closed[-1]["url"], "http://example.test/a")
        self.assertNotIn("closed by itself", self.notes())

#: A site whose pages each keep a request open, as a live reload's script does (mkdocs serve's): /poll answered only
#: after HOLD seconds, then asked again.
HOLD = 8.0
LIVE = """<!doctype html><title>Live {n}</title><h1>Page {n}</h1><div style="height:3000px"></div>
<script>(function poll() {{ fetch('/poll?{n}').then(poll, () => setTimeout(poll, 500)); }})();</script>"""


class LongPoll(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.startswith("/poll"):
            time.sleep(HOLD)
            body = b"ok"
            ctype = "text/plain"
        else:
            body = LIVE.format(n=self.path.strip("/").split("?")[0] or "0").encode()
            ctype = "text/html"
        self.send_response(200)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(browser.available(), "no Chrome here")
class ChromeUnloadTest(ChromeBase):
    """Against a real Chrome, headless."""

    def live_site(self) -> str:
        class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass                                     # (a page closed mid-request: Chrome hangs up)
        server = Server(("127.0.0.1", 0), LongPoll)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/"

    def all_text(self, name: str, **args) -> str:
        got = self.call(name, **args)
        self.assertFalse(got.get("isError"), got)
        return "\n".join(c["text"] for c in got["content"] if c.get("type") == "text")

    def load_time(self, url: str) -> float:
        """Seconds a new tab takes to load `url`, from asking for it."""
        begun = time.time()
        tab = self.b.new_tab(url)
        self.assertTrue(self.until(lambda: not tab.loading and tab.loads > 0, 30), "never loaded")
        return time.time() - begun

    def test_an_unloaded_tab_the_agent_uses_loads_again_scrolled_back_and_it_is_told(self):
        url = self.serve("long.html", "<!doctype html><title>Long</title><h1 id=top>Top</h1>"
                                      "<div style='height:4000px'></div><p>bottom</p>")
        self.text("navigate", url=url)
        self.js("scrollTo(0, 900)")
        self.text("tabs", action="new", url=self.serve("two.html", "<!doctype html><title>Two</title><p>two</p>"))
        viewer = self.b.join(native=True)
        self.addCleanup(self.b.leave, viewer)
        first = self.b.tabs[0]
        target = first.target
        self.assertTrue(self.b._unload(first, self.bs.chrome.cdp()))
        pages = lambda: [t["targetId"] for t in self.bs.chrome.cdp().call("Target.getTargets")["targetInfos"]]
        self.assertTrue(self.until(lambda: target not in pages()))
        self.assertIn("(unloaded", self.text("tabs"))
        said = self.all_text("tabs", action="switch", index=1)
        self.assertIn("Tab 1 had been unloaded", said)
        self.assertIn(url, said)
        self.assertTrue(self.until(lambda: self.js("scrollY") == 900, 10), self.js("scrollY"))
        self.assertIn("bottom", self.all_text("text"))
        self.assertNotIn("had been unloaded", self.all_text("text"))        # told once

    def test_a_tab_with_a_form_filled_in_is_kept(self):
        self.text("navigate", url=self.serve("form.html", "<!doctype html><title>Form</title><input id=q>"))
        self.js("document.getElementById('q').value = 'half typed'")
        self.text("tabs", action="new")
        self.assertFalse(self.b._unload(self.b.tabs[0], self.bs.chrome.cdp()))
        self.js("1")                                                         # (tab 2 in front)
        self.assertFalse(self.b.tabs[0].unloaded)

    def test_six_unshown_pages_holding_a_request_open_stall_a_seventh_until_they_are_unloaded(self):
        site = self.live_site()
        viewer = self.b.join(native=True)
        self.addCleanup(self.b.leave, viewer)
        for n in range(1, 7):                                               # six pages, each its request held open
            self.b.new_tab(f"{site}{n}")
        self.assertTrue(self.until(lambda: all(t.loads for t in self.b.tabs[1:]), 30))
        self.b.switch(0)                                                     # none of them shown
        time.sleep(1.0)                                                      # (each one's poll under way)
        stalled = self.load_time(f"{site}7")
        self.assertGreater(stalled, 3.0, "the seventh page loaded at once: no stall to fix")
        for t in self.b.tabs[1:7]:
            self.assertTrue(self.b._unload(t, self.bs.chrome.cdp()))
        self.b.switch(0)
        time.sleep(0.5)
        quick = self.load_time(f"{site}8")
        print(f"\nseventh page with six others holding a request open: {stalled:.1f} s; once they were unloaded: "
              f"{quick:.2f} s")
        self.assertLess(quick, 2.0)


    def opened_by(self, url: str, features: str = "") -> browser.Tab:
        """A tab the page in front opens (window.open, as a click of its would), the page keeping hold of it (window.w):
        once its tab is among the Browser's, loaded."""
        n, tab = len(self.b.tabs), self.b.tab()
        self.bs.chrome.cdp().call("Runtime.evaluate", {
            "expression": f"window.w = window.open({json.dumps(url)}, '_blank', {json.dumps(features)}); 1",
            "userGesture": True}, tab.session)
        self.assertTrue(self.until(lambda: len(self.b.tabs) == n + 1 and self.b.tabs[-1].url == url
                                   and self.b.tabs[-1].title and not self.b.tabs[-1].loading, 15),
                        [(t.url, t.title) for t in self.b.tabs])  # (loaded: adopted, its `loads` may stay 0)
        return self.b.tabs[-1]

    def pages(self):
        return [t["targetId"] for t in self.bs.chrome.cdp().call("Target.getTargets")["targetInfos"]]

    def test_a_tab_whose_page_the_page_that_opened_it_closed_is_kept_and_loads_again_as_shown(self):
        """As a doc Drive opened went, in the ag app, with Drive's tab unloaded: its page ended, its tab stays."""
        opener = self.serve("opener.html", "<!doctype html><title>Opener</title><p>opener</p>")
        doc = self.serve("doc.html", "<!doctype html><title>Doc</title><p>the doc</p>")
        self.text("navigate", url=opener)
        viewer = self.b.join(native=True)
        self.addCleanup(self.b.leave, viewer)
        opened = self.opened_by(doc)
        self.assertFalse(opened.windowed)
        target = opened.target
        self.b.switch(0)
        self.js("window.w.close()")                                          # the opener's page closes it
        self.assertTrue(self.until(lambda: target not in self.pages() and opened.unloaded, 10))
        self.assertEqual(len(self.b.tabs), 2)
        self.assertIs(self.b.tabs[1], opened)
        self.assertEqual((opened.url, opened.title), (doc, "Doc"))
        self.assertIn("(unloaded", self.text("tabs"))
        self.b.switch(1)                                                     # shown: loaded again
        self.assertTrue(self.until(lambda: not opened.unloaded and opened.loads > 0, 10))   # (opened here: counted)
        self.assertEqual(self.js("document.querySelector('p').textContent"), "the doc")

    def test_a_popup_window_that_closes_itself_goes(self):
        opener = self.serve("opener.html", "<!doctype html><title>Opener</title><p>opener</p>")
        pop = self.serve("pop.html", "<!doctype html><title>Signed in</title><p>done</p>")
        self.text("navigate", url=opener)
        popup = self.opened_by(pop, "width=400,height=300")
        self.assertTrue(popup.windowed)
        self.assertIs(self.b.tab(), popup)
        self.js("window.close()")                                            # done: closes itself
        self.assertTrue(self.until(lambda: popup not in self.b.tabs, 10), [t.url for t in self.b.tabs])
        self.assertEqual([t.url for t in self.b.tabs], [opener])

if __name__ == "__main__":
    unittest.main()
