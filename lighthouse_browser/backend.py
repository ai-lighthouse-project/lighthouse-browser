"""The Browser's backend: a plain program, run as its manifest says (`python -m lighthouse_browser.backend`) --
`setup(lighthouse)` registers what it answers on the `lighthouse` object (connect()'s, or a test's FakeLighthouse's), then
`lighthouse.run()` serves it until the platform closes the connection, and its Chrome is stopped. The app's side of what
core.py does (module doc there):

    instances    an instance is a Browser: its key the instance's id, its folder the agent's; asleep with its task;
                 its title what it shows, its page's, its address under it (`titled`: instances.retitle, Lighthouse
                 1.28) -- told as it changes, so the Dock's menu and the list say which Browser shows what
    tools        core's TOOLS, each call run by its Browsers on the instance's Browser -- and, where the SDK gives its
                 caller `cancelled` (an Event set once the platform cancels the call), what the call waits on ended
                 then (core's `_wait`)
    notices      a watch an agent set (core's `watch`) said to the user as a notification (`notices.send`; capability
                 notify), which its click shows at its tab, settled (`notices.clear`) once the watch ends
    its agents   told what the user did there (`here.agents.tell`: the stream "Browser", said by "the user"); each
                 one's messages from the user followed (`events.on`, from its latest when it is first seen): the next
                 one puts away what the user picked and lifts a stop (`Browser.sent`) -- looked for before a tool runs
                 too, so the call that answers it never finds the stop still there; and the agent that set a watch
                 or a background wait (core's `watch`, `wait`'s `background`) told once the page shows what it
                 waits for -- a note of kind watch_met, which wakes it (Lighthouse 1.12: `noted`) -- and as its
                 `notify` asks while it runs (wait_note), or that it failed or ended unmet (wait_unmet, waking it;
                 watch_ended, after the user's Esc, its task or agent closed, not)
    settings     which Chrome, whose, and whether as video (app.toml's [[settings]]: chrome, profile, video), given
                 core at the start and as the user changes them (`core.use`)
    the desktop  app's link (`native.on_link`): the Chrome the Browsers' pages are in from then on (core's AppCdp)
    its panel    its requests, each a route (below)

Everything it keeps is in its own folder (lighthouse.data.folder(), `<home>/apps/browser/data`): its database (browser.db:
each Browser's tabs, and the pages the Browsers went to, visited.py), its Chrome's profile, log and downloads, the files
given pages, the picks' pictures; the pages in its Chrome's own history added once to the address bar's (`_seed`).

Its panel's requests (its lighthouse.request and lighthouse.stream):

    GET  stream?video=&page=&hidden=&native=   its state as it changes, and its screen: frames (Response.stream), each
                                               a head -- `e` what it is: "state" (`s` the Browser's state, core.py's
                                               `Browser.state`; no data), "frame" (a JPEG frame of the screencast: `w`,
                                               `h`; its data the JPEG), "video" (a chunk of the video, video.py: `t` key
                                               or delta, `ts`, and on a key frame `codec`, `w`, `h`; its data the chunk)
                                               -- and its bytes raw, never base64
    GET  config                                the Browser's key, folder and group
    POST input {events}, nav {url | action}, open {url}, resize {width, height, dpr}, hover {x, y}, mode {mode},
         unwatch {id} (a background wait or watch the agent set, `core.Browsers._away`, cancelled by the user: its
         agent told so, and woken),
         pick {x, y | box | screenshot}, unpick {id}, send {kind, ids, channel, text},
         design {on | action: undo {id}, reset, later} (design mode: core.py's
         `Browser.set_design`), dialog {accept, text}, copy {cut}, choose {n, index, value}, find {q, back,
         again}, file {name, data}, chosen {n, ids}, drop {x, y, ids}, reveal {n}, tab {action, index | id, url, to, muted,
         step}, stop, watch {page, visible}, where {i}, download {action: reveal | cancel {n} | folder | seen | clear}
         (the bar's list of its downloads: core.py's `Browser.download_begun`), site {n, answer: hour | always | deny}
         (the user's answer to whether agents of its group may use a site: core.py's `Browsers.answer_site`)
    GET  sites / POST sites {site}   what the user said of the sites its group's agents use / one taken back
    POST scheme {scheme}     the platform's theme, light or dark: every Browser's pages shown in it
    GET  logins / POST logins {sites}   the user's Chrome's sites with logins / those copied into the Browsers' Chrome
    GET  visited?q= / POST visited {forget}   the pages to suggest for what is typed in the address bar, {pages: [{url,
         title}]} (visited.py: every Browser's) / one of them forgotten

What core refuses (a BrowserError) and a value a request can't take are answered as a refusal is: {"error": kind,
"message"}, with the BrowserError's status."""

import os
import sqlite3
import threading
from typing import Any, Dict, Iterator, Optional, Tuple

from lighthouse_app import LighthouseError, Invalid, NotFound, Refused, Response, connect
from lighthouse_interface.events import context_stream

from lighthouse_browser import core, visited

SCREEN_WAIT = 15.0              # seconds the stream waits for something to send before it looks again
KINDS = {404: "not_found", 409: "refused"}   # a BrowserError's status -> the kind of refusal its panel is told
SEEDED = "seeded:chrome history"


#: (1.11) What the Browser's notes are: the kind of its [[messages]] (app.toml) each says it is.
DID = "did"


def noted(here, text: str, channel: str, kind: str, fields: dict) -> None:
    """`text` put in the context of the agent `channel` -- a context_stream from the stream "Browser" -- saying (1.10)
    what it is: `kind`, one of its [[messages]] (a watch's: core.WATCH_MET, which `wakes` the agent, Lighthouse 1.12:
    the message that starts its next turn where its turn is over), its data `fields`; the Browser's own, never the
    user's words."""
    event = context_stream("Browser", "Browser", str(text))
    event["payload"]["said"] = {"kind": kind, "fields": dict(fields), "by_user": False}
    here.events.insert([event], channel=channel)


def _folder_title(folder: Optional[str]) -> str:
    """A Browser's title where it shows no page: its folder's name ("Browser", in none)."""
    return os.path.basename((folder or "").rstrip("/")) or "Browser"


def told(here, text: str) -> None:
    """`text`, what the user did in the Browser, put in the context of every agent attached to it -- as the SDK's
    agents.tell puts it, a context_stream from the stream "Browser" said by "the user" -- saying (1.11) what it is: the
    kind DID of its [[messages]], its first line the notice's `what`, never the user's words. Built here, not by
    agents.tell (which says no kind), so it needs nothing of the SDK but what Lighthouse 1.11 has."""
    event = context_stream("Browser", "the user", str(text))
    first = str(text).strip().split("\n")[0][:300]
    event["payload"]["said"] = {"kind": DID, "fields": {"what": first}, "by_user": False}
    for channel in here.agents.attached():
        here.events.insert([event], channel=channel)


def setup(lighthouse) -> "core.Browsers":
    """The Browser's handlers, registered on `lighthouse` -> its Browsers (which the program closes as it ends)."""
    core.use(lighthouse.data.folder(), lighthouse.settings.get())
    _seed(core.profile_dir())
    lock = threading.Lock()
    heres: Dict[str, Any] = {}                       # each Browser in use: its instance, bound (lighthouse.at)
    looked: set = set()                              # ... those whose agents attached were looked at in this process
    followers: Dict[Tuple[str, str], Any] = {}       # (its key, an agent's channel) -> that agent's messages followed
    acted: Dict[Tuple[str, str], int] = {}           # ... the row of its message last acted on

    def tell(key: str, text: str, channel: Optional[str] = None, kind: Optional[str] = None,
             fields: Optional[dict] = None) -> Optional[bool]:
        here = heres.get(key)
        if kind is not None and channel:
            if here is None:                             # (a watch set before this process started: its instance bound)
                here = lighthouse.at(key)
            noted(here, text, channel, kind, fields or {})
        elif here is not None:
            told(here, text)
        return None

    def open_agent(key: str, channel: str) -> Optional[bool]:
        """Whether the agent `channel` is open (agents.state): False, the user closed it, or it is gone; None, not
        known (core's: a watch of a closed agent ends, never waking it)."""
        here = heres.get(key)
        try:
            if here is None:
                here = lighthouse.at(key)
            return str((here.agents.state(channel) or {}).get("status") or "") != "closed"
        except NotFound:
            return False
        except LighthouseError:
            return None

    def agent_name(key: str, channel: str) -> str:
        """The agent `channel`'s name, as the list shows it (agents.state): "" if it can't be told."""
        here = heres.get(key)
        try:
            if here is None:
                here = lighthouse.at(key)
            return str((here.agents.state(channel) or {}).get("name") or "")
        except LighthouseError:
            return ""

    def agent_busy(key: str) -> Optional[bool]:
        """Whether an agent attached to Browser `key` is in a turn now (agents.state: its turn not over) -- its tabs then
        kept loaded, as it may come back to them; None, not known."""
        here = heres.get(key)
        try:
            if here is None:
                here = lighthouse.at(key)
            channels = here.agents.attached()
        except NotFound:
            return False
        except LighthouseError:
            return None
        for channel in channels:
            try:
                if (here.agents.state(channel) or {}).get("turn_over") is False:
                    return True
            except NotFound:
                continue
            except LighthouseError:
                return None
        return False

    def notice(key: str, which: str, title: Optional[str] = None, text: str = "", where: Optional[dict] = None) -> None:
        """The user notified (notices.send, `which` its key; the page's pop-up and its list), or -- no `title` -- that
        notification settled (notices.clear): a watch's, set and ended (core's `_noticed_user`). Its click opens the
        Browser's panel, handed `where` (the panel's notices.onOpen)."""
        here = heres.get(key)
        if here is None:
            here = lighthouse.at(key)
        if title is None:
            here.notices.clear(which)
        else:
            here.notices.send(title, text, key=which, where=where)

    def notification(watch: dict, pending: bool) -> None:
        """A passive Chat entry for the agent who scheduled this watch or wait."""
        try:
            here = heres.get(watch["key"]) or lighthouse.at(watch["key"])
            key = f"{watch['key']}:{watch['id']}:{watch['set_at']:.9f}"
            payload = {"key": key, "kind": watch["kind"], "label": watch["says"], "started": watch["set_at"],
                       "expires": watch["until"], "pending": pending}
            here.events.insert([{"type": "browser.pending_notification", "id": key + (":set" if pending else ":end"),
                                 "payload": payload}], channel=watch["channel"])
        except LighthouseError:
            pass  # The watch still runs if Chat's record could not be written.

    def titled(key: str, title: str, address: str) -> None:
        """(Lighthouse 1.28: instances.retitle) What Browser `key` shows now -- its page's title, and its address as
        the line under it (`detail`) -- said to Lighthouse, which names it by them in the Dock's menu and the list:
        which Browser shows what. A Browser that shows nothing (a blank tab) titled by its folder, as it opens. Not
        said to a Lighthouse before 1.28 (`has`), nor of a Browser closed meanwhile."""
        if not lighthouse.has("instances.retitle"):
            return
        try:
            here = heres.get(key) or lighthouse.at(key)
            here.instances.retitle(title or _folder_title(here.instance.folder), address)
        except LighthouseError:
            pass                                         # (closed meanwhile: its title goes with it)

    browsers = core.Browsers(tell, open_agent, agent_name, agent_busy=agent_busy, notice=notice,
                             notification=notification, titled=titled)

    def keep(here, opening: bool = False) -> None:
        """The instance a Browser of the app's (its row made, if it has none yet); at its first use in this process
        (not as it opens: none is attached yet, each followed as it attaches), the agents attached to it followed -- an
        instance open before the process started, or adopted with its agent."""
        with lock:
            known = here.instance.id in heres
            heres[here.instance.id] = here
            look = not opening and here.instance.id not in looked
            if look:
                looked.add(here.instance.id)
        if not known:
            browsers.keep(here.instance.id, here.instance.folder or "", here.instance.gatherer)
        if look:
            for channel in here.agents.attached():
                follow(here, channel)

    def browser(here) -> "core.Browser":
        if here is None:
            raise NotFound("which Browser? (its gatherer and instance)")
        keep(here)
        return browsers.get(here.instance.id)

    # -- its instances

    @lighthouse.instances.on_open
    def opened(here, args):
        if not core.available():
            raise Refused(f"no Chrome here: {core.NO_CHROME}")
        folder = here.instance.folder or ""
        if folder and not os.path.isdir(folder):
            raise Invalid(f"no directory {folder}")
        keep(here, opening=True)
        return {"title": _folder_title(folder)}

    @lighthouse.instances.on_close
    def closed(here):
        """Closed for good: its pages closed with it, none left running out of sight (core's `remove`)."""
        with lock:
            heres.pop(here.instance.id, None)
            looked.discard(here.instance.id)
        unfollow(here.instance.id)
        browsers.remove(here.instance.id)

    @lighthouse.instances.on_sleep
    def slept(here):
        """Its task closed: its tabs closed, their pages kept, opened again as they were on its next use."""
        browsers.sleep(here.instance.id)

    # -- its agents: their tools, and their messages from the user

    def tool(name: str):
        def run(here, args, caller):
            keep(here)
            caught_up(here)
            cancelled = getattr(caller, "cancelled", None)   # (an SDK that gives it: the platform cancelled the call)
            return browsers.call(here.instance.id, name, args, getattr(caller, "channel", None),
                                 **({"cancelled": cancelled} if cancelled is not None else {}))
        return run
    for t in core.TOOLS:
        lighthouse.tools.handle(t["name"], tool(t["name"]))

    def follow(here, channel: str) -> None:
        """The agent `channel`'s messages from the user followed, from its latest on."""
        k = (here.instance.id, channel)
        with lock:
            if k in followers:
                return
            followers[k] = None
        try:
            after = _last_message(here, channel)
            with lock:
                acted[k] = max(acted.get(k, 0), after)
            f = here.events.on(["user_message"], lambda h, event: messaged(k, event), channel=channel, after=after)
        except LighthouseError:
            with lock:
                followers.pop(k, None)                   # (followed when it attaches again, or at a first use)
            return
        with lock:
            if k in followers:
                followers[k] = f
                return
            acted.pop(k, None)                           # (detached meanwhile)
        f.close()

    def unfollow(key: str, channel: Optional[str] = None) -> None:
        with lock:
            gone = [k for k in followers if k[0] == key and channel in (None, k[1])]
            fs = [followers.pop(k) for k in gone]
            for k in gone:
                acted.pop(k, None)
        for f in fs:
            if f is not None:
                f.close()

    def messaged(k: Tuple[str, str], event: dict) -> None:
        """The agent's message from the user, after the last acted on: what the user picked put away, a stop lifted."""
        with lock:
            if k not in acted or event.get("row_id", 0) <= acted[k]:
                return
            acted[k] = event["row_id"]
        b = browsers.open.get(k[0])
        if b is not None and (b.picks or b.halt.is_set()):
            b.sent()

    def caught_up(here) -> None:
        """Before a tool runs, where its Browser waits on one (picks shown, a stop): its agents' messages stored by
        now, though their followers have not been given them yet."""
        b = browsers.open.get(here.instance.id)
        if b is None or not (b.picks or b.halt.is_set()):
            return
        with lock:
            mine = [(k, acted.get(k, 0)) for k in followers if k[0] == here.instance.id]
        for k, after in mine:
            got = here.events.read(["user_message"], after=after, channel=k[1], limit=1)
            if got:
                messaged(k, got[0])

    @lighthouse.agents.on_attached
    def attached(here, channel):
        follow(here, channel)

    @lighthouse.agents.on_detached
    def detached(here, channel):
        unfollow(here.instance.id, channel)

    # -- its settings, and the desktop app's link

    @lighthouse.settings.on_change
    def settings_changed(settings):
        core.use(settings=settings)

    @lighthouse.native.on_link
    def native(link):
        """The desktop app connected: its link is the Chrome the Browsers' pages are in from now on (core's AppCdp)."""
        def send(text: str) -> None:
            try:
                link.send(text)
            except LighthouseError as exc:
                raise OSError(str(exc)) from None        # (the Chrome's connection gone: core's word for it)
        return browsers.chrome.attach_app(send, link.close).got

    # -- its panel's requests

    def route(method: str, path: str):
        """A route of its panel's (requests.route), what core refuses answered as the refusal it is: not the app's
        bug (500)."""
        def register(fn):
            def answered(here, data):
                if method == "POST" and not isinstance(data, dict):
                    return Response.error("invalid", "a JSON object, please")
                try:
                    return fn(here, data)
                except core.BrowserError as exc:
                    return Response.error(KINDS.get(exc.status, "invalid"), str(exc), exc.status)
                except (ValueError, TypeError, OSError) as exc:
                    return Response.error("invalid", f"{type(exc).__name__}: {exc}")
            lighthouse.requests.route(method, path, answered)
            return fn
        return register

    @route("GET", "stream")
    def stream(here, query):
        b = browser(here)
        viewer = b.join(query.get("video") == "1", str(query.get("page") or "")[:64], query.get("hidden") != "1",
                        query.get("native") == "1")
        return Response.stream(Screen(b, viewer))

    @route("GET", "config")
    def config(here, query):
        return browsers.config(browser(here).key)

    @route("POST", "input")
    def user_input(here, body):
        return browser(here).input(body.get("events") if isinstance(body.get("events"), list) else [])

    @route("POST", "nav")
    def nav(here, body):
        return {"done": browser(here).navigate(_text(body, "url"), _text(body, "action"))}

    @route("POST", "open")
    def open_link(here, body):                           # a link clicked in the platform (the open-url intent)
        return {"done": browser(here).open_link(_text(body, "url"))}

    @route("POST", "resize")
    def resize(here, body):
        browser(here).resize(int(body.get("width") or 0), int(body.get("height") or 0), float(body.get("dpr") or 1))
        return {}

    @route("POST", "hover")
    def hover(here, body):
        browser(here).hover(_number(body, "x"), _number(body, "y"))
        return {}

    @route("POST", "mode")
    def mode(here, body):
        browser(here).set_mode(body.get("mode") if isinstance(body.get("mode"), str) else None)
        return {}

    @route("POST", "design")
    def design(here, body):                              # design mode (design.py): on or off, and its changes
        b = browser(here)
        action = _text(body, "action")
        if action == "undo":
            return b.design_undo(_text(body, "id"))
        if action == "later":                            # on in a moment, what is hovered then held open
            return b.design_later()
        if action == "reset":
            return b.design_reset()
        return b.set_design(body.get("on") is True)

    @route("POST", "pick")
    def pick(here, body):
        box = body.get("box")
        return browser(here).pick(_number(body, "x"), _number(body, "y"),
                                  box if isinstance(box, list) and len(box) == 4 else None,
                                  screenshot=body.get("screenshot") is True)

    @route("POST", "send")
    def send_selection(here, body):
        kind, ids = body.get("kind"), _ids(body)
        if kind not in ("design", "picks") or not ids or not all(isinstance(i, str) for i in ids):
            raise core.BrowserError("Which Browser selection should be sent?")
        channel, text = body.get("channel"), body.get("text", "")
        if not isinstance(channel, str) or not channel.strip() or not isinstance(text, str):
            raise core.BrowserError("Choose an agent and enter a message if needed.")
        b = browser(here)

        def send(details):
            message = text.strip() or ("Please make these design changes." if kind == "design"
                                       else "Please look at this Browser selection.")
            here.agents.send(channel, f"{message}\n\n{details}")

        if kind == "design":
            b.design_send(ids, send)
        else:
            b.send_picks(ids, send)
        return {}

    @route("POST", "unpick")
    def unpick(here, body):
        browser(here).unpick(_text(body, "id"))
        return {}

    @route("POST", "dialog")
    def dialog(here, body):
        text = body.get("text")
        return {"done": browser(here).answer_dialog(bool(body.get("accept")), text if isinstance(text, str) else None)}

    @route("POST", "copy")
    def copy(here, body):
        return browser(here).copy(bool(body.get("cut")))

    @route("POST", "choose")
    def choose(here, body):
        index, value = body.get("index"), body.get("value")
        browser(here).choose(int(body.get("n") or 0), None if index is None else int(index),
                             None if value is None else str(value))
        return {}

    @route("POST", "find")
    def find(here, body):
        return browser(here).find(_text(body, "q"), bool(body.get("back")), bool(body.get("again")))

    @route("POST", "file")
    def upload(here, body):
        return {"id": browser(here).upload(_text(body, "name"), _text(body, "data"))}

    @route("POST", "chosen")
    def chosen(here, body):
        return {"given": browser(here).chosen(int(body.get("n") or 0), _ids(body))}

    @route("POST", "drop")
    def drop(here, body):
        return {"given": browser(here).drop(_number(body, "x") or 0.0, _number(body, "y") or 0.0, _ids(body))}

    @route("POST", "reveal")
    def reveal(here, body):
        browser(here).reveal(int(body.get("n") or body.get("i") or 0))
        return {}

    @route("POST", "download")
    def download(here, body):
        b, action, n = browser(here), _text(body, "action"), int(body.get("n") or 0)
        if action == "reveal":
            b.reveal(n)
        elif action == "cancel":
            b.cancel_download(n)
        elif action == "folder":
            b.downloads_folder()
        elif action == "seen":
            b.downloads_seen()
        elif action == "clear":
            return {"cleared": b.downloads_cleared()}
        else:
            raise core.BrowserError(f"no such action: {action!r}")
        return {}

    @route("POST", "tab")
    def tab(here, body):
        b, action, i = browser(here), _text(body, "action"), int(body.get("index") or 0)
        if body.get("id") is not None:                   # (a tab by its own id: a link's, core.TAB_FORM)
            i = b.tab_index(_text(body, "id"))
        which = None if body.get("index") is None and body.get("id") is None else i
        if action == "switch":
            b.switch(i)
        elif action == "close":
            b.close_tab(i)
        elif action == "new":
            b.new_tab(_text(body, "url"))
        elif action == "reopen":
            b.reopen_tab()
        elif action == "move":
            b.move_tab(i, int(body.get("to") or 0))
        elif action == "mute":
            return {"muted": b.mute(which, bool(body.get("muted")))}
        elif action == "zoom":
            return {"zoom": b.zoom(which, int(body.get("step") or 0))}
        else:
            raise core.BrowserError("switch, close, new, reopen, move, mute or zoom")
        return {}

    @route("POST", "stop")
    def stop(here, body):
        browser(here).stop()
        return {}

    @route("POST", "unwatch")
    def unwatch(here, body):                             # the user's x on what the agent waits for them to do
        browser(here)
        return {"done": browsers.unwatch(here.instance.id, _text(body, "id"), "the user canceled it")}

    @route("POST", "watch")
    def watch(here, body):
        browser(here).watch(_text(body, "page")[:64], bool(body.get("visible")))
        return {}

    @route("POST", "site")
    def site(here, body):                                # the user's answer: may agents of its group use a site?
        browser(here)
        return {"done": browsers.answer_site(here.instance.id, int(body.get("n") or 0), _text(body, "answer"))}

    @route("GET", "sites")
    def sites(here, query):                              # what the user said of the sites its group's agents use
        browser(here)
        return {"sites": browsers.sites(here.instance.id)}

    @route("POST", "sites")
    def forget_site(here, body):                         # one of them taken back: asked again next time
        browser(here)
        return {"done": browsers.forget_site(here.instance.id, _text(body, "site"))}

    @route("POST", "where")
    def where(here, body):
        return {"box": browser(here).where(int(body.get("i") or 0))}

    # every Browser's, no instance needed

    @route("POST", "scheme")
    def scheme(here, body):
        return browsers.set_scheme(_text(body, "scheme"))

    @route("GET", "logins")
    def login_sites(here, query):
        return browsers.login_sites()

    @route("POST", "logins")
    def import_logins(here, body):
        return browsers.import_logins(body.get("sites") or [])

    @route("GET", "visited")
    def suggested(here, query):
        q = str(query.get("q") or "")[:visited.LONGEST]
        return {"pages": core.in_db(lambda conn: visited.suggest(conn, q))}

    @route("POST", "visited")
    def forget(here, body):
        url = _text(body, "forget")
        core.in_db(lambda conn: visited.forget(conn, url))
        return {}

    return browsers


def _text(body: dict, key: str) -> str:
    return str(body.get(key) or "")


def _number(body: dict, key: str) -> Optional[float]:
    return None if body.get(key) is None else float(body[key])


def _ids(body: dict) -> list:
    return body["ids"] if isinstance(body.get("ids"), list) else []


def _last_message(here, channel: str) -> int:
    """The row of the agent's latest message from the user (0: none yet): where following its next one begins."""
    last = 0
    while True:
        got = here.events.read(["user_message"], after=last, channel=channel, limit=500)
        if not got:
            return last
        last = max(e["row_id"] for e in got)
        if len(got) < 500:
            return last


def frame(name: str, value: dict) -> Tuple[dict, Optional[bytes]]:
    """What a Viewer gives (core.py: ("state", state), ("frame", {data, w, h}), ("video", {t, ts, d, codec?...})), as a
    frame of the stream: its head, and the JPEG's or the chunk's bytes."""
    if name == "state":
        return {"e": "state", "s": value}, None
    if name == "frame":
        return {"e": "frame", "w": value.get("w"), "h": value.get("h")}, value.get("data") or b""
    return {"e": name, **{k: v for k, v in value.items() if k not in ("d", "seq")}}, value.get("d") or b""


class Screen:
    """A panel's stream (Response.stream): its viewer's frames as they come, until it is closed -- by the panel going
    (Lighthouse then calls `close`, from another thread: the viewer left, so its wait ends) or the Browser's end."""

    def __init__(self, b: "core.Browser", viewer: "core.Viewer"):
        self.b, self.viewer = b, viewer

    def __iter__(self) -> Iterator[Tuple[dict, Optional[bytes]]]:
        try:
            while True:
                got = self.viewer.take(SCREEN_WAIT)
                if got is None:
                    return
                for name, value in got:
                    yield frame(name, value)
        finally:
            self.close()

    def close(self) -> None:
        self.b.leave(self.viewer)


# ---- the address bar's pages, from its Chrome's own history


def _seed(profile: str) -> None:
    """The pages in the Browsers' Chrome's own history (its profile's), added once to those the address bar suggests:
    a home whose Browsers ran before they were kept here has them from the start. Not the user's own Chrome's."""
    conn = core._db()
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS kept (name TEXT PRIMARY KEY)")
        if conn.execute("SELECT 1 FROM kept WHERE name = ?", (SEEDED,)).fetchone():
            return
        try:
            visited.seed(conn, profile)
        except (OSError, sqlite3.Error):
            return                                       # (tried again next time)
        conn.execute("INSERT OR IGNORE INTO kept (name) VALUES (?)", (SEEDED,))
    finally:
        conn.close()


if __name__ == "__main__":
    lighthouse = connect()
    browsers = setup(lighthouse)
    lighthouse.run()
    browsers.close()                                     # its Chrome stopped with it
