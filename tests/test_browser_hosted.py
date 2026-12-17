"""The Browser as an app, its backend a process of its own (lighthouse_browser.backend, on lighthouse_app): driven as Lighthouse
drives it -- by the fake Lighthouse, in the test's process: its manifest, its settings, its instances, what the user does
told its agents in their channels, their next message seen, its panel's requests and its stream's frames (their bytes
raw), what a home had before taken over once -- and served by a real platform on a test home
(lighthouse.testing), the app in its own process: its panel's routes on the app's own origin, its stream through
the platform, an older Browser's actor adopted with its tabs.

Run in the app's folder: python -m unittest discover -s tests."""
import base64
import http.client
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from lighthouse.testing import Platform
from lighthouse_app import frames
from lighthouse_app.manifest import load
from lighthouse_app.testing import FakeLighthouse
from lighthouse_browser import backend, core, visited
from _scratch_home import ScratchHomeBase

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the app's folder: its app.toml
KEY = "0123456789abcdef"


def until(check, wait: float = 5.0):
    end = time.time() + wait
    while time.time() < end and not check():
        time.sleep(0.02)
    return check()


class Faked(unittest.TestCase):
    """The backend run by the fake Lighthouse (lighthouse_app.testing), its folder in a home of the test's own (`data`); a
    folder to work in; no Chrome started (`available` said yes)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(os.path.realpath(self.tmp.name), "home")
        self.data = os.path.join(self.home, "apps", "browser", "data")
        self.root = os.path.join(os.path.realpath(self.tmp.name), "site")
        os.makedirs(self.root)
        saved = core.DATA, dict(core.SETTINGS)
        self.addCleanup(core.use, *saved)
        avail = mock.patch.object(core, "available", lambda: True)
        avail.start()
        self.addCleanup(avail.stop)

    def fake(self):
        """The backend's setup run by a fake Lighthouse -> (the fake, the Browsers setup made)."""
        made = {}
        f = FakeLighthouse(lambda lighthouse: made.update(browsers=backend.setup(lighthouse)), folder=APP, data=self.data,
                        home=self.home)
        self.addCleanup(f.close)
        self.addCleanup(made["browsers"].close)
        return f, made["browsers"]

    def message(self, fake: FakeLighthouse, channel: str, text: str) -> None:
        """The user's message to agent `channel`, stored as the home stores one."""
        with fake.platform.changed:
            fake.platform.rows.append({"row_id": len(fake.rows) + 1, "type": "user_message", "at": 0, "text": None,
                                        "payload": {"text": text, "role": "user"}, "properties": {"channel": channel}})
            fake.platform.changed.notify_all()


class AppTest(Faked):
    def test_its_manifest_an_agent_of_its_own_its_tools_and_a_native_page(self):
        m = load(APP)
        self.assertEqual((m.instances, m.access, m.agent.offered, m.capabilities.native_view, m.capabilities.reads,
                          m.capabilities.context), ("many", "task", True, True, ("user_message",), True))
        self.assertEqual(list(m.backend.command), ["python", "-m", "lighthouse_browser.backend"])
        self.assertEqual([t.name for t in m.tools], [t["name"] for t in core.TOOLS])   # tools.json: core's (make.py)
        self.assertTrue(all(t.handled_by == "backend" for t in m.tools))
        self.assertEqual(m.instructions.strip(), core.instructions().strip())            # instructions.md: core's
        self.assertEqual([(s.name, s.type, s.default, s.from_config) for s in m.settings],
                         [("chrome", "path", "", ""), ("profile", "choice", "own", ""), ("sites", "choice", "any", ""),
                          ("unload", "string", "10", ""), ("video", "boolean", True, "")])
        # (a watch said to the user as a notification, the agent that set it named: notify, actors)
        self.assertEqual((m.capabilities.notify, m.capabilities.actors), (True, True))
        self.assertEqual([(k.form, k.paths) for k in m.links], [("tab/<tab>", False)])   # a link to one of its tabs
        said = {k.kind: k.wakes for k in m.messages}   # (a late answer to whether agents may use a site wakes its agent)
        self.assertEqual(said.get("site_answered"), True)

    def test_an_instance_is_a_browser_on_its_folder_its_things_in_the_app_s_folder(self):
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        self.assertEqual(i.title, "site")
        self.assertEqual(bs.config(i.id), {"key": i.id, "root": self.root, "gatherer": "group"})
        self.assertEqual(core.DATA, self.data)
        self.assertEqual(os.path.dirname(core.profile_dir()), self.data)            # its Chrome's profile, downloads
        self.assertEqual(os.path.dirname(core.downloads_dir()), self.data)
        with mock.patch.object(core, "available", lambda: False):
            with self.assertRaisesRegex(Exception, "no Chrome here"):
                fake.open(folder=self.root)
        with self.assertRaisesRegex(Exception, "no directory"):
            fake.open(folder=os.path.join(self.root, "gone"))

    def test_its_title_is_the_page_it_shows_told_lighthouse_as_that_changes(self):
        """(Lighthouse 1.28: instances.retitle) so its row in the list and the Dock's menu say which Browser shows what"""
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        b = bs.get(i.id)
        b.tabs, b.active = [core.Tab("T1", "S1", "https://example.com/", "Example Domain")], 0
        b._publish()
        self.assertTrue(until(lambda: fake.instances[i.id].title == "Example Domain"), fake.instances[i.id].title)
        self.assertEqual(fake.details[i.id], "example.com")                            # its address, under it
        b.tabs = [core.Tab("T2", "S2", "about:blank", "")]               # a blank tab: titled by its folder again
        b._publish()
        self.assertTrue(until(lambda: fake.instances[i.id].title == "site"), fake.instances[i.id].title)
        b.tabs[0].title = "Example Domain"
        b._publish()
        self.assertTrue(until(lambda: fake.instances[i.id].title == "Example Domain"), fake.instances[i.id].title)
        with mock.patch.object(fake.lighthouse, "has", lambda call: call != "instances.retitle"):   # an older Lighthouse
            b.tabs[0].title = "Elsewhere"
            b._publish()
            done = threading.Event()
            b.chrome.later(done.set)
            self.assertTrue(done.wait(5))
        self.assertEqual(fake.instances[i.id].title, "Example Domain")                  # not asked of it

    def test_its_settings_given_its_core_at_its_start_and_as_the_user_changes_them(self):
        fake, bs = self.fake()
        self.assertEqual(core.SETTINGS, {"chrome": "", "profile": "own", "sites": "any", "unload": "10",
                                         "video": True})   # (defaults)
        self.assertEqual((core.mode(), core.video_on(), core.unload_after()), ("own", True, 600.0))
        exe = os.path.join(self.root, "chrome")
        with open(exe, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(exe, 0o755)
        fake.set_settings(chrome=exe, profile="mine", sites="ask", video=False, unload="0")
        self.assertTrue(until(lambda: core.mode() == "mine" and core.SETTINGS["sites"] == "ask"))
        self.assertEqual((core.executable(), core.video_on(), core.unload_after()), (exe, False, 0.0))

    def test_what_the_user_does_is_told_its_agents_in_their_channels(self):
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        fake.attach(i, "c1")
        b = bs.get(i.id)
        with mock.patch.object(core, "TELL_AFTER", 30):
            b.note('clicked button "Pay"')
        b._tell()
        rows = [r for r in fake.rows if r["type"] == "context_stream"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["properties"]["channel"], "c1")               # its agent's own, in its channel
        self.assertEqual((rows[0]["payload"]["stream"], rows[0]["payload"]["author"]), ("Browser", "the user"))
        self.assertIn('the user: clicked button "Pay"', rows[0]["payload"]["text"])
        # (1.11) what it is, as its app.toml's [[messages]] declares: the Browser's own note, its first line its notice
        said = rows[0]["payload"]["said"]
        self.assertEqual((said["kind"], said["by_user"]), ("did", False))
        self.assertEqual(said["fields"]["what"], rows[0]["payload"]["text"].strip().split("\n")[0])

    def test_send_delivers_only_to_the_chosen_agent_with_the_users_message(self):
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        fake.attach(i, "c1")
        b = bs.get(i.id)
        image = os.path.join(self.data, "screenshot.png")
        b.picks = [{"kind": "screenshot", "id": "p1", "label": "Checkout", "url": "https://example.com",
                    "image": image, "tab_link": f"ag://browser/tab/abc?instance={i.id}"}]
        send = {"kind": "picks", "ids": ["p1"], "channel": "c2", "text": "  Check this layout.  "}
        self.assertEqual(fake.request(i, "POST", "send", body={**send, "text": 42}).status, 400)
        self.assertEqual(fake.request(i, "POST", "send", body={**send, "ids": ["p2"]}).status, 409)
        self.assertEqual(fake.sent, [])
        self.assertEqual(fake.request(i, "POST", "send", body=send).status, 200)
        self.assertEqual(len(fake.sent), 1)
        channel, text = fake.sent[0]
        self.assertEqual(channel, "c2")
        self.assertTrue(text.startswith("Check this layout.\n\n"))
        self.assertIn("https://example.com", text)
        self.assertIn(image, text)
        self.assertEqual(b.picks, [])

    def test_a_watch_s_note_is_told_the_agent_that_set_it_alone_saying_it_wakes_it(self):
        """(1.12) The watch tool given its caller's channel; a watch met told that agent alone, as the kind of its
        [[messages]] that `wakes` it -- one ended unmet, as one that doesn't."""
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        fake.attach(i, "c1")
        fake.attach(i, "c2")
        with mock.patch.object(core.Browsers, "_watch", lambda self, key, args, channel: core._result(f"by {channel}")):
            self.assertEqual(fake.text(i, "watch", {"until": [{"js": "x.checked"}], "says": "tick it"}, caller="c2"),
                             "by c2")
        fields = {"id": "w1", "says": "you tick I agree", "page": "Consent", "url": "https://example.com/"}
        self.assertTrue(bs.tell(i.id, "(From the Browser: watch met) Your watch w1 is met.", "c2", core.WATCH_MET, fields))
        bs.tell(i.id, "(From the Browser: watch ended) ...", "c2", core.WATCH_ENDED, {"id": "w2", "says": "x", "why": "y"})
        rows = [r for r in fake.rows if r["type"] == "context_stream"]
        self.assertEqual([r["properties"]["channel"] for r in rows], ["c2", "c2"])
        self.assertEqual(rows[0]["payload"]["said"], {"kind": "watch_met", "fields": fields, "by_user": False})
        self.assertEqual(rows[1]["payload"]["said"]["kind"], "watch_ended")
        # whether its agent is open, as a watch asks before telling it (agents.state): one the user closed is not
        fake.set_state("c2", status="closed")
        fake.set_state("c1", status="idle")
        self.assertEqual((bs.open_agent(i.id, "c1"), bs.open_agent(i.id, "c2")), (True, False))
        kinds = {m.kind: m for m in load(APP).messages}
        self.assertTrue(kinds["watch_met"].wakes and not kinds["watch_ended"].wakes and not kinds["did"].wakes)
        self.assertTrue(kinds["wait_unmet"].wakes and kinds["wait_note"].wakes)   # a background wait's or watch's
        self.assertTrue(load(APP).capabilities.message_agents)

    def test_its_agents_next_message_puts_the_picks_away_and_lifts_a_stop(self):
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        self.message(fake, "c1", "before it was attached")
        fake.attach(i, "c1")                                   # its messages followed from its latest on
        b = bs.get(i.id)
        b.picks = [{"kind": "area", "id": "p1", "label": "an area", "box": [0, 0, 5, 5]}]
        b.halt.set()
        time.sleep(0.3)
        self.assertTrue(b.halt.is_set())                       # no message since: as it was
        self.assertEqual(len(b.picks), 1)
        self.message(fake, "c1", "now this")                   # the user's message to it, stored
        self.assertTrue(until(lambda: (b.picks, b.halt.is_set()) == ([], False)))
        self.assertIn(("events.subscribe", {"types": ["user_message"], "after": 1, "channel": "c1", "instance": i.id}),
                      fake.calls)                              # (as its capability `reads` lets it)

    def test_an_agent_attached_before_the_process_started_is_followed_from_the_browser_s_first_use(self):
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        with fake.platform.lock:                              # attached while another process of the app's ran
            fake.platform.attached[i.id].append("c1")
        self.message(fake, "c1", "before")
        self.assertEqual(fake.json(i, "GET", "config")[0], 200)  # its first use here
        b = bs.get(i.id)
        b.halt.set()
        time.sleep(0.3)
        self.assertTrue(b.halt.is_set())                       # "before" was not its next
        self.message(fake, "c1", "go on")
        self.assertTrue(until(lambda: not b.halt.is_set()))

    def test_a_tool_call_answering_the_message_finds_the_stop_lifted_though_it_was_not_followed_yet(self):
        fake, bs = self.fake()
        i = fake.open(folder=self.root)
        fake.attach(i, "c1")
        b = bs.get(i.id)
        b.halt.set()                                           # the user's Esc
        halted = []
        with mock.patch.object(bs, "call", lambda key, name, args, channel=None, **more: halted.append(bs.get(key).halt.is_set()) or {}):
            fake.tool(i, "snapshot", {}, caller="c1")
            self.assertEqual(halted, [True])                   # no message since
            fake.end_subscriptions()                           # its follower's stream ended: subscribed again later
            self.message(fake, "c1", "go on")
            fake.tool(i, "snapshot", {}, caller="c1")
        self.assertEqual(halted, [True, False])


class RequestTest(Faked):
    """Its panel's requests, as Lighthouse hands them to the backend."""

    def setUp(self):
        super().setUp()
        self.f, self.bs = self.fake()
        self.inst = self.f.open(folder=self.root)
        self.b = self.bs.get(self.inst.id)

    def post(self, path: str, body):
        return self.f.json(self.inst, "POST", path, body)

    def test_what_the_panel_shows_is_answered_and_a_file_kept_for_it(self):
        self.assertEqual(self.post("choose", {"n": 7, "index": 0})[0], 409)             # a list gone
        status, got = self.post("file", {"name": "a.txt", "data": base64.b64encode(b"hi").decode()})
        self.assertEqual(status, 200)
        self.assertEqual(os.path.dirname(os.path.dirname(self.b.uploads[got["id"]])), core.uploads_dir())
        with open(self.b.uploads[got["id"]]) as fh:
            self.assertEqual(fh.read(), "hi")
        self.assertEqual(self.post("file", {"name": "a.txt", "data": "not base64!"})[0], 400)
        self.assertEqual(self.post("reveal", {"i": 3})[0], 404)
        self.post("stop", {})                                                           # the user's Esc
        self.assertTrue(self.b.state()["halted"])
        viewer = self.b.join(page="pg1", visible=True)
        self.addCleanup(self.b.leave, viewer)
        self.assertTrue(self.b.watching())
        self.post("watch", {"page": "pg1", "visible": False})                           # its panel out of sight
        self.assertFalse(self.b.watching())
        self.assertEqual(self.f.request(self.inst, "POST", "nosuch", body=b"{}").status, 404)
        status, got = self.f.json(None, "POST", "nav", {})
        self.assertEqual((status, got["error"]), (404, "not_found"))                    # which Browser?
        self.assertEqual(self.post("nav", ["a", "list"]), (400, {"error": "invalid",
                                                                 "message": "a JSON object, please"}))

    def test_a_watch_s_notification_goes_through_lighthouse_and_a_tab_is_switched_to_by_its_own_id(self):
        """core's notice callback: notices.send (a watch set), notices.clear by the same key (it ended) -- on the
        Browser's instance; and the panel's `tab` route takes a tab by its id (a link's, or a notification's `where`)."""
        self.bs.notice_fn(self.inst.id, "watch:w1:7", "Parser fixes needs you in the Browser", "you sign in -- tab 1",
                          {"tab": "a1b2c3", "watch": "w1"})
        self.assertEqual([(n["instance"], n["key"], n["title"], n["where"]) for n in self.f.notices],
                         [(self.inst.id, "watch:w1:7", "Parser fixes needs you in the Browser",
                           {"tab": "a1b2c3", "watch": "w1"})])
        self.bs.notice_fn(self.inst.id, "watch:w1:7")
        self.assertEqual(self.f.cleared, [(self.inst.id, "watch:w1:7")])
        switched = []
        with mock.patch.object(type(self.b), "tab_index", lambda me, tid: {"a1b2c3": 1}[tid]), \
                mock.patch.object(type(self.b), "switch", lambda me, i, by_user=True: switched.append(i)):
            self.assertEqual(self.post("tab", {"action": "switch", "id": "a1b2c3"}), (200, {}))
        self.assertEqual(switched, [1])
        status, got = self.post("tab", {"action": "switch", "id": "ffffff"})
        self.assertEqual((status, got["error"]), (404, "not_found"))
        self.assertIn("that tab (ffffff) is closed", got["message"])

    def test_a_link_its_panel_is_given_is_opened_through_its_route_and_only_a_page_on_the_web(self):
        with mock.patch.object(type(self.b), "open_link", lambda me, url: url):
            self.assertEqual(self.post("open", {"url": "https://example.com/a"}), (200, {"done": "https://example.com/a"}))
        status, got = self.post("open", {"url": "file:///etc/hosts"})
        self.assertEqual((status, got["error"]), (400, "invalid"))
        self.assertIn("not a link a Browser opens", got["message"])

    def test_its_stream_is_its_frames_each_a_head_and_its_bytes_raw(self):
        r = self.f.request(self.inst, "GET", "stream", {"page": "pg1", "native": "1"})
        self.assertEqual((r.status, r.headers.get("Content-Type")), (200, frames.FRAMES))
        items = iter(r.stream)
        head, data = next(items)
        self.assertEqual((head["e"], data), ("state", None))
        self.assertEqual(head["s"]["tabs"], [])
        jpeg = b"\xff\xd8\xff\xe0 a frame \x00\x01"
        chunk = {"t": "key", "ts": 7, "d": b"\x00\x00\x00\x01\x67", "codec": "avc1.640033", "w": 2, "h": 2, "seq": 1}
        viewer = self.b.viewers[0]
        viewer.give(frame={"data": jpeg, "w": 2, "h": 1, "seq": 1})
        self.assertEqual(next(items), ({"e": "frame", "w": 2, "h": 1}, jpeg))             # its bytes as they are
        viewer.video = True
        viewer.give(chunk=chunk)
        self.assertEqual(next(items), ({"e": "video", "t": "key", "ts": 7, "codec": "avc1.640033", "w": 2, "h": 2},
                                       chunk["d"]))

    def test_its_stream_cancelled_its_page_leaves_the_browser(self):
        """The panel gone, Lighthouse cancels its stream: the page no longer counts as watching the Browser (else its
        screencast would run on, and its Chrome never stop for want of use)."""
        stream = self.f.platform.ask("request", {"instance": self.inst.to_dict(), "method": "GET", "path": "stream",
                                                  "query": {"_here": "1", "page": "pg1"}, "body": b""})
        self.assertEqual(next(stream)["status"], 200)
        self.assertEqual(next(stream)["head"]["e"], "state")
        self.assertEqual(len(self.b.viewers), 1)
        stream.close()
        end = time.time() + 5
        while time.time() < end and self.b.viewers:
            time.sleep(0.02)
        self.assertEqual(self.b.viewers, [])


@unittest.skipUnless(core.available(), "no Chrome here")
class ServedTest(ScratchHomeBase):
    """A platform on the test's home with the Browser installed, its backend a process of its own: its panel's routes
    on the app's own origin, as its panel asks them."""

    def setUp(self):
        super().setUp()
        self.root = os.path.join(os.path.realpath(self.tmp.name), "site")
        os.makedirs(self.root)
        self.d = Platform(apps=[APP]).within(self)
        self.inst = self.d.open("browser", "g", self.root)
        self.base = f"/api/w/g/{self.inst.id}"

    def test_its_process_is_its_own_on_its_own_folder(self):
        self.assertEqual(self.inst.title, "site")
        self.assertEqual(self.d.app_get("browser", self.inst, "config"),
                         {"key": self.inst.id, "root": self.root, "gatherer": "g"})
        pid = self.d.backend_pid("browser")
        self.assertNotIn(pid, (None, os.getpid(), self.d.pid))                 # not the platform's own, nor the test's

    def test_only_its_own_panel_may_post_and_an_unknown_browser_is_not_found(self):
        ask = self.d.app_ask
        self.assertEqual(ask("browser", self.inst, "POST", "nav", {"url": "x"}, origin="http://evil.example")[0], 403)
        self.assertEqual(ask("browser", self.inst, "POST", "nav", {"url": "x"}, origin="")[0], 403)
        unknown = type(self.inst)(id="0" * 16, app="browser", gatherer="g")
        self.assertEqual(ask("browser", unknown, "POST", "nav", {"url": "x"})[0], 404)
        self.assertEqual(ask("browser", self.inst, "POST", "nosuch", {})[0], 404)
        self.assertEqual(ask("browser", self.inst, "POST", "file", b"x" * 40_000_001)[0], 413)   # too large a body

    def test_the_sites_its_group_s_agents_may_use_answered_listed_and_taken_back(self):
        ask = self.d.app_ask
        self.assertEqual(ask("browser", self.inst, "POST", "site", {"n": 7, "answer": "hour"})[1], {"done": False})
        self.assertEqual(self.d.app_get("browser", self.inst, "sites"), {"sites": []})
        self.assertEqual(ask("browser", self.inst, "POST", "sites", {"site": "example.com"})[1], {"done": False})

    def test_the_address_bar_s_suggestions_for_every_browser(self):
        data = self.d.data_folder("browser")
        conn = sqlite3.connect(os.path.join(data, "browser.db"))       # the app's own database, where it keeps them
        conn.executescript(visited.SCHEMA)
        visited.visit(conn, "https://example.com/a", "A page")
        conn.commit()
        conn.close()
        ask = self.d.app_ask
        self.assertEqual(ask("browser", None, "GET", "visited?q=exam")[:2],
                         (200, {"pages": [{"url": "https://example.com/a", "title": "A page"}]}))
        self.assertEqual(ask("browser", None, "POST", "visited", {"forget": "https://example.com/a"})[0], 200)
        self.assertEqual(ask("browser", None, "GET", "visited?q=exam")[1], {"pages": []})
        self.assertEqual(ask("browser", None, "POST", "visited", {"forget": "x"}, origin="http://evil.example")[0], 403)

    def test_its_stream_comes_through_the_platform_its_frames_whole(self):
        port = int(self.d.origin("browser").rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        conn.request("GET", f"{self.base}/stream?page=pg1&native=1", headers={"Host": f"127.0.0.1:{port}"})
        r = conn.getresponse()
        self.assertEqual((r.status, r.getheader("content-type").split(";")[0]), (200, frames.FRAMES))
        reader, got = frames.Reader(), []
        while not got:
            got = reader.feed(r.read1(65536))
        head, data = got[0]
        self.assertEqual((head["e"], data), ("state", None))
        self.assertEqual(head["s"]["chrome"], "own")
        conn.close()

    def test_an_older_browser_s_actor_is_adopted(self):
        self.d.close()
        again = Platform(apps=[APP]).within(self)
        again.adopt_actors([{"session_id": "c1", "gatherer": "g", "cwd": self.root,
                             "role": json.dumps({"browser": KEY})}])            # as the platform adopts it as it starts
        (i,) = [x for x in again.instances("g", "browser") if x.id == KEY]
        self.assertEqual((i.id, again.agents_of(i)), (KEY, ["c1"]))
        self.assertEqual(again.app_get("browser", i, "config"), {"key": KEY, "root": self.root, "gatherer": "g"})


if __name__ == "__main__":
    unittest.main()
