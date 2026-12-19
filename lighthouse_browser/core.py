"""The Browser app's core: a Chrome tab the user and an agent use together. The user sees the tab live in the app's panel
and clicks, types and navigates in it; the agent -- an actor of the group attached to the Browser (started with it: the
manifest's [agent]) -- uses it through the app's tools (browser_<tool>, as Lighthouse gives an app's tools to its agents).
It runs in the app's own process (backend.py), which hands it what it needs of Lighthouse: its own folder and its settings
(`use`), what it tells its agent (`Browsers.tell`), the desktop app's link (`Chrome.attach_app`).
What each piece is:

    the Chrome            `Chrome`: ONE Chrome for every Browser the app serves, as the app's setting `profile`
                          says (`mode`) --
                          - "own" (the default): the app's own, headless -- a child of the app's process -- started on
                            first use and stopped once none was used for IDLE_STOP; spoken to over a pipe
                            (--remote-debugging-pipe, the Chrome DevTools Protocol), so it opens no port: nothing else
                            on the machine can drive it. Its profile is in the app's folder (`profile_dir`): logins made
                            in it last, apart from the user's own Chrome. Its user agent is ordinary Chrome's, not
                            headless Chrome's (`ordinary_ua`, `ua_metadata`): some sites refuse a headless one. Nor
                            does it say it is driven (navigator.webdriver false: AUTOMATION_HIDDEN): Google refuses a
                            sign-in in a Chrome that does ("This browser or app may not be secure"). Which Chrome:
                            the setting `chrome`, else one installed (`executable`); none: no Browser is offered
                            (`available`)
                          - "mine": the user's own Chrome, running, its logins and history -- its remote debugging turned
                            on by them (chrome://inspect/#remote-debugging, Chrome 144+), reached by a WebSocket to the
                            port its DevToolsActivePort names (`devtools_port`), once they click Allow in it; one
                            connection kept (each new one asks again). Each tab is hidden from their tab strip (else in a
                            minimized window of its own), closed when the platform stops; their downloads and windows
                            are left as they are
    each Browser          an instance of the app: its KEY the instance's id, its folder the instance's (`Browsers.keep`);
                          its own tabs, opened in the Chrome when it is used and again after the Chrome stopped (their
                          pages kept in the app's database, `browser`) -- then only the one in front at once, the rest
                          as they are shown or used; their pages shown in the platform's theme, light or dark
                          (`Browsers.set_scheme`). A tab no one has shown for the setting `unload`'s minutes is
                          unloaded, as Chrome discards tabs: its page closed, freeing what it held, the tab kept and
                          opened again as it is shown or used (`Browser._unload`, `_wake`). Closed for good, its pages
                          are closed (`Browsers.remove`)
    what the user sees    `Browser.join`: while a page shows the Browser's view, the tab's screen, as it changes, to the
                          panel's stream (backend.py's `stream`) -- in the platform's own Chrome as video (H.264,
                          `Capture`: video.py) to a page that can decode it, else as the JPEG frames of Chrome's
                          screencast (also until the video comes, and if it fails: `_recast`) -- and its state -- tabs,
                          what the user picked, what the agent does now and did lately, done or not and why (`show`), a
                          dialog open; at the view's size (`resize`), which the agent's screenshots then have too
    what the user does    `input`: the page's mouse, wheel and keys, given to the tab as Chrome's own input (a page
                          asking for a passkey keeps taking it: PASSKEYS); copy, cut and paste, the page's own,
                          through Chrome's clipboard to and from the user's (`copy`); `navigate`;
                          noted (`log`) as the agent is to hear it: "clicked button "Pay"", "typed into textbox "Email""
                          -- never what was typed
    what Chrome shows     a Chrome with no window draws nothing of its own: UI_JS, a script of the platform's in each
    itself                of the tab's pages, in a world of its own (the page neither sees nor changes it), tells it
                          (`_ui`) what Chrome would show -- the pointer's shape, a tooltip, a drop-down's list or a
                          date or color picker (whose opening it stops: they open unseen, if at all), the right-click
                          menu where the page has none of its own, Cmd+F where the page takes it not -- for the view
                          to draw (a list or picker in the user's own Chrome: `choose` sets what they chose); a file
                          chooser the page opens (`chooser`): the user's own, the files sent here (`upload`) and given
                          it (`chosen`); files dropped on the view, dropped on the page (`drop`); text found
                          (`find`); its downloads, listed in the bar as they go (`download_begun`, kept in the app's
                          database), one done shown in its folder (`reveal`), one running canceled
    what the user points  `pick`: an element (the one under a click, its tag, text, CSS path, HTML, styles, role and name,
    at                    and a picture of it) or an area (a picture of it, its text): p1, p2, ... a ref the tools take
    the agent's tools     `TOOLS`: snapshot, click, type, press, select, hover, scroll, navigate, back, forward,
                          reload, tabs, screenshot, console, evaluate, wait, dialog, upload, and `steps` (several of
                          them in one call, in order, stopped at the first not done): the app's tools (tools.json,
                          written from TOOLS by make.py), each call run here, on the tab -- with or without a panel open.
                          One that acts (ACTS) carries `expect`, the agent's checks of what it relies on that the user
                          could have changed meanwhile -- JavaScript run in the page twice (`Browsers.call`): as it is,
                          a false one refused then, holding nothing; again right before the action, the user's input
                          held off from them until it has acted -- and is refused, told what is there now and what the
                          user did, if one is false or its element is no longer what its snapshot showed (`_unchanged`);
                          and may carry `wait`, what shows it took effect, waited for after it as the wait tool waits
                          (`_wait`: checks, text, the page loaded or idle -- its requests followed, `Tab.network` --
                          looked at every WAIT_EVERY seconds, holding nothing, until they hold or its seconds pass)
    what the agent is     `Browser.tell_soon`: what the user did, the page they went to, what they picked -- told the
    told                  attached agent (a context_stream in its channel, `Browsers.tell`) TELL_AFTER seconds after the
                          user last did something, or at once on a pick; picks put away once their next message to the
                          agent is seen (`sent`), their refs still working
    what the agent waits  `Browsers._away`: a background wait (`wait`'s `background`) or a watch (what only the user
    for, its turn over    can do in a page) an agent set -- what the page shows once it holds, in a tab -- kept in the
                          app's database (`watches`), shown in the view under the bar (its x cancels it: `unwatch`), its
                          Chrome kept running meanwhile; looked at every WATCH_EVERY seconds (`_watching`), holding
                          nothing: once it holds, that agent told -- a note of kind WATCH_MET, which wakes it (Lighthouse
                          1.12: [[messages]]' `wakes`); what its `notify` asks for, while it runs (WAIT_NOTE, waking it
                          too); once it fails (`fail_if`), stalls (`stalled`), runs out, its tab closes or the user's x
                          drops it, WAIT_UNMET, which wakes it -- but the user's Esc, its task or its agent closed,
                          WATCH_ENDED, which never does. A wait the agent's call waits on (`_wait`) ends the same ways,
                          and at once when the call is cancelled (`call`'s `cancelled`). A watch -- the user's, never a
                          background wait -- is also said to the user as a notification (`_noticed_user`: Lighthouse's
                          notices.send, the agent that set it named), which shows the Browser at its tab, settled once it
                          ends however it ends (`_drop`)
    links to its tabs     each tab's own id (Tab.id), kept with its pages across the Chrome's stop: TAB_FORM,
                          `ag://browser/tab/<id>?instance=<key>` -- handed ready by the tabs tool and a watch's answer
    what the user changes `set_design`: design mode (design.py) -- the page's look changed by hand, in the page, each
    by hand               change drawn over it and kept here (`design_changes`: the rule it is made in, where that is
                          from, the value before and after); `design_send` hands them to the agent to make in the
                          page's source, which then takes them off the page (the design tool: `design_clear`)

Standard library only."""
import base64
import binascii
import collections
import contextlib
import functools
import json
import math
import os
import platform
import queue
import re
import secrets
import shlex
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple

from lighthouse_browser import design as browser_design
from lighthouse_browser import video as browser_video
from lighthouse_browser import visited
from lighthouse_browser.tlds import TLDS

DATA = ""                   # the app's own folder (`use`): its database, its Chrome's profile and log, downloads, the
                            # files given pages, the picks' pictures, the capture extension, the mark that the desktop
                            # app keeps its Browsers
SETTINGS: Dict[str, Any] = {}   # the app's settings (`use`: app.toml's [[settings]], as the user set them) -- `chrome`,
                                # the Chrome it runs; `profile`, whose ("own" or "mine"); `video`, whether as video;
                                # `unload`, the minutes a tab goes unshown before its page is unloaded
TOOL_PREFIX = "browser_"    # the tools as agents are given them (the tool gateway's <app>_<tool>)
APP = "browser"             # the app's name: its links' (`ag://browser/...`)
TAB_FORM = "tab/<tab>"      # a link to one of a Browser's tabs (app.toml's [[links]]): `ag://browser/tab/<its id>?instance=
                            # <the Browser's>` -- its id the tab's own (Tab.id), kept as Chrome's target and its number
                            # are not: the panel shows that tab (panel.js's links.onOpen), "that tab is closed" if gone
TAB_ID_BYTES = 3            # a tab's id: so many random bytes, as hex (6 characters), one no other tab of its Browser has
NO_CHROME = "install Google Chrome (or Chromium), or name one in the Browser's settings (the Apps page)"
TELL_AFTER = 2.0            # seconds after the user last did something in a Browser that it is told its agent
KEY = re.compile(r"[0-9a-f]{16}")
IDLE_STOP = 600.0           # seconds the Chrome runs on with no Browser used
UNLOAD_AFTER = 10.0         # minutes a tab goes unshown before its page is unloaded (`Browser._unload`), unless the
                            # setting `unload` says (`unload_after`)
UNLOAD_EVERY = 30.0         # the most seconds between looks at which tabs are due to be unloaded (`Browsers._unloading`)
AGENT_KEEP = 300.0          # seconds a tab the agent's tool acted on stays loaded after, shown or not
ENDED_SOON = 10.0           # seconds: a tab kept after its page ended by itself (`Browser._dropped`), whose page, opened
                            # again, ends by itself again so soon, closes itself: let go, as Chrome lets it
UNLOAD_ASK = 2.0            # the most seconds a page is waited on to say whether it holds what unloading would lose
CALL_WAIT = 20.0            # the most a call to Chrome is waited for
NAV_WAIT = 20.0             # the most the agent's navigation waits for its site to answer, before it is stopped
SEARCH = "https://www.google.com/search?q="   # where words typed in the address bar are searched for
TYPED_WAIT = 30.0           # seconds within which a page opened in a tab is the one the user typed in its address bar
LOAD_WAIT = 15.0            # the most an action waits for the page it started loading
SCHEMES = ("light", "dark")   # the platform's theme as shown, its Browsers' pages' prefers-color-scheme
SETTLE = 0.25               # seconds after an action at least, before what it did is looked at (`Browsers._settle`):
QUIET_DOM = 0.4             # then until the page's elements have not changed for so long since it, no request of its
                            # running (a debounced search's starts ~0.3 s after the typing),
SETTLE_MOST = 3.0           # ... for at most so long, from the action
MAX_REPORT = 4_000          # the most characters of what an action changed on the page, or of a page it opened
OPTIONS_WAIT = 3.0          # the most seconds a drop-down that is not a <select> is waited on to show its options
FRAMES_DEEP = 3             # frames within frames outlined, at most so deep
FRAMES_ATTACHED = {"autoAttach": True, "waitForDebuggerOnStart": False, "flatten": True}   # (`Browser._attached`)
CHOOSER_WAIT = 2.0          # the most seconds a button `upload` clicks is waited on to open its page's file chooser
NEW_PAGE_SHARE = 0.6        # a page with more of its lines new or changed than this since the agent looked: told whole
WAIT_EVERY = 0.25           # seconds between looks at what a wait waits for (`Browsers._wait`)
WAIT_DEFAULT = 30.0         # the most seconds a wait waits, unless it says
WAIT_MOST = 280.0           # ... and at most: Lighthouse waits 300 s for an app's tool call (its backends' CALL_WAIT)
QUIET = 0.5                 # seconds with no request of the page's running before it is idle
LONG_REQUEST = 10.0         # seconds a request runs before it is taken for a long-lived one (a long poll): not waited on
NETWORK_BUFFER = 10 << 20   # bytes of a tab's latest responses Chrome keeps, for `network` to read their bodies
NETWORK_RESPONSE = 2 << 20  # ... of one response at most: a larger one's body not kept
NET_KEEP = 500              # the requests a tab's log keeps (`network`), in the Browser's memory only: the oldest let go
NET_LIST = 30               # the requests `network` lists unless given `limit`
DATA_SHOWN = 3              # the data requests a snapshot names, the page's latest (`_fed_by`)
MAX_SENT = 2_000            # the most characters of a request's body (sent) shown
WATCH_EVERY = 0.5           # seconds between looks at what each watch waits for (`Browsers._watching`)
WATCH_DEFAULT = 30.0        # minutes a watch lasts, unless it says
WATCH_MOST = 240.0          # ... and at most: its Browser's Chrome kept running meanwhile
WATCH_KEEP = 20             # the most watches a Browser keeps at once
WATCH_AGENT_EVERY = 15.0    # seconds between looks at whether a watch's agent is still open (closed: it ends)
WAIT_AWAY = 600.0           # seconds a background wait (`wait`'s `background`: `Browsers._away`) lasts, unless it says
WAIT_AWAY_MOST = WATCH_MOST * 60   # ... and at most: a watch's longest
STALLED_LEAST = 5.0         # the least `stalled`: seconds with nothing changing on the page before a wait fails
NOTIFY_LEAST = 30.0         # the least `every` of a background wait's or watch's notes while it runs (`notify`)
NOTE_GAP = 10.0             # seconds at least between two of its notes: what happened meanwhile told in the next
NOTES_MOST = 40             # the most notes it sends before it ends: then only its end
NOTIFY_ON = ("navigated", "user", "dialog", "download")   # what `notify`'s `on` may name: the tab went elsewhere, the
                            # user acted in the page, a dialog opened, a download began
ASK_WAIT = 60.0             # seconds an agent's call waits for the user to say whether agents may use a site (`_ask`)
ASK_LASTS = 86400.0         # ... and the most a question stays in the Browser's bar unanswered: dropped then, waking no one
FOR_NOW = 3600.0            # seconds "Allow for an hour" lasts, and "Don't allow": for the group's agents (`answer_site`)
OWN_HOSTS = ("localhost", "127.0.0.1", "::1", "0.0.0.0")   # this computer's own: its pages need no asking (*.localhost too)
SITE_ANSWERED = "site_answered"   # the kind of the [[messages]] (app.toml) telling an agent the user's late answer: it wakes
WATCH_MET = "watch_met"     # the kinds of the [[messages]] (app.toml) a watch's notes say they are: met (it wakes
WATCH_ENDED = "watch_ended"  # its agent: `wakes`, Lighthouse 1.12) or ended by the user's Esc, its task or agent closed
                            # (never wakes) -- also a background wait's
WAIT_UNMET = "wait_unmet"   # a background wait or watch ended unmet -- failed, stalled, its time up, its tab closed, the
                            # user's x: it wakes its agent
WAIT_NOTE = "wait_note"     # ... its note while it runs (`notify`): it wakes its agent
DESIGN_PAGE_KEYS = ("id", "kind", "scope", "selector", "wraps", "mark", "path", "prop", "before", "after", "from", "to",
                    "html_before", "html_after", "el", "doc")   # of a design change, what its page's script is given to
                                                                # draw it (design.py)
DESIGN_EVENTS = frozenset({"Runtime.bindingCalled", "CSS.styleSheetAdded", "CSS.styleSheetRemoved",
                           "Runtime.executionContextCreated", "Runtime.executionContextDestroyed",
                           "Runtime.executionContextsCleared"})   # what design mode hears of a tab's frames
DESIGN_LATER = 3.0          # seconds a delayed start of design mode waits: the user hovers what is to stay open
ACTING_KEEP = 1.2           # seconds after the agent's action a change of the page is still taken as its doing
SHOWN_KEEP = 10             # the agent's latest actions the view lists, as the user is told them (`Browser.shown`)
PACE = 0.6                  # seconds each of the agent's actions is shown coming before it is done, while the user watches
TYPE_SHOWN = 1.0            # the most seconds text the agent types takes to appear, a character at a time, while watched
EXPECT_WORLD = "ag-expect"  # the world an action's checks (`expect`) run in, in each of a tab's pages: of their own
EXPECT_TIME = 200           # the most milliseconds one check may run
EXPECT_WAIT = 2.0           # the most seconds a check's calls to Chrome are waited for, as the user's input waits on
                            # them: a page still opening another (its site slow to answer), or busy, answers none
SINCE_TOLD = 6              # the most of what the user did lately told the agent with an action
OPENED_BY_CLICK = 3.0       # seconds after a click in a Browser a tab that names no opener is taken as one it opened
APP_OPENED_WAIT = 3.0       # the same in the ag app, which opens each itself (its opener kept): only if it never says
OPENED_WAIT = 0.6           # seconds a tab a page opens is waited for, before the platform opens it itself: a tab
                            # hidden from the user's tab strip opens none (Chrome says it would, then doesn't)
VIEWPORT = (1280, 800, 1.0)  # the tab's size when no page has said its view's: (width, height, device pixel ratio)
QUALITY = 50                # the screencast's JPEG quality: at 2x, 70 costs Chrome ~20% more per frame, unseen
QUICK_SCALE = 1.5           # the density the screen is sent at while the user scrolls or drags (a 2x frame takes
                            # Chrome ~3x as long to make as a 1x one), full again QUICK_FOR seconds after the last
QUICK_FOR = 0.2             # (wheel notches come ~0.1-0.15 s apart while scrolling: no flicker to sharp between)
DRAG_PX = 4                 # how far a held button moves before it is a drag, not a shaky click
MOVE_PX = 12                # the most pixels the mouse moves at once as the agent drags (`_t_drag`): its way in steps
MOVES_MOST = 400            # ... and the most moves one drag makes (a long way: longer steps)
MOVE_PAUSE = 0.008          # seconds between a drag's moves, as a hand's come
DRAG_PAUSE = 0.05           # ... and after its press, and before its release: a page's drag begins and ends on them
HOLD_MOST = 10.0            # the most seconds a click's button is held down (`hold`: a long press)
REPEAT_MOST = 100           # the most times one call presses its key (`repeat`)
KEY_EVERY = 0.02            # seconds between those presses
ZOOM_MOST = 4.0             # the most a screenshot's region is enlarged, its pixels to the page's
ZOOM_TO = 1200              # ... by default, to about so many pixels along its longer side
TEXT_PART = 200             # the least characters of a page's one main part (article, main) for `text` to give it alone
FOUND_MOST = 20             # the most elements `find` gives
FOUND_INSIDE = 8            # ... and the most lines of what each holds (a row's buttons), as a snapshot would show them
MAX_SNAPSHOT = 40_000       # the most characters of a snapshot
MAX_EVAL = 20_000           # the most characters of an evaluation's result
MAX_WHOLE = 10_000_000      # ... and with `whole`: a page's HTML whole, for a program, which keeps it (not a model)
MAX_PASTE = 1_000_000       # the most characters of a paste's text, and of its HTML
MAX_HTML = 1_500            # the most characters of a pick's HTML
CONSOLE_KEEP = 200          # the console messages kept per tab
CLOSED_KEEP = 25            # tabs closed, kept to reopen (Cmd+Shift+T), latest last
ICON_MAX = 8000             # characters of a tab's icon's address kept (a data: one can be long), else none
UI_WORLD = "ag-ui"          # the world UI_JS runs in, in each of a tab's pages: of its own, apart from the page's
UI_BINDING = "__lighthouseUISay"    # how it tells the platform (Runtime.addBinding, in that world only)
UPLOAD_KEEP = 86400.0       # seconds a file the user gave a page is kept (the page reads it when it sends it, later)
MAX_UPLOAD = 22_000_000     # the largest file the user gives a page through the view (sent as base64, in JSON)
DOWNLOADS_KEPT = 50         # the downloads a Browser keeps listed (its `downloads` rows), the latest
MAX_INLINE = 20_000_000     # the most characters of images a page saved as HTML (`save`) holds in itself, as data:
SAVED_AS = {"mhtml": ".mhtml", "pdf": ".pdf", "html": ".html"}   # what `save` writes, and its files' endings
DOWNLOAD_SAID = 0.25        # the least seconds between two states given its view for a download's progress alone
#: navigator.webdriver false in ag's own Chrome. Started for automation (headless, a DevTools pipe), Chrome says so to
#: every page, and Google's sign-in refuses it -- "Couldn't sign you in: This browser or app may not be secure", a
#: personal account's sign-in, Figma's "Continue with Google" -- while the same Chrome without it signs in. The user's
#: choice (2026-11-04): signing in inside the Browser over sites being able to tell an agent drives it.
AUTOMATION_HIDDEN = "--disable-blink-features=AutomationControlled"
ARGS = ["--headless=new", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
        "--use-mock-keychain", "--password-store=basic", "--mute-audio", "--hide-crash-restore-bubble",
        "--disable-features=Translate,OptimizationHints,MediaRouter", "--disable-search-engine-choice-screen",
        AUTOMATION_HIDDEN]
#: The platform a Chrome names in its user agent, by sys.platform: fixed since Chrome reduced its user agent (101-110) --
#: an Apple silicon Mac's is "Intel", any Linux's "x86_64".
UA_PLATFORMS = {"darwin": "Macintosh; Intel Mac OS X 10_15_7", "linux": "X11; Linux x86_64",
                "win32": "Windows NT 10.0; Win64; x64"}
APPS = ["Google Chrome.app/Contents/MacOS/Google Chrome", "Chromium.app/Contents/MacOS/Chromium",
        "Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "Brave Browser.app/Contents/MacOS/Brave Browser"]
#: Run as `python -c PLACE_PIPES R W exe args...`: fds R and W, passed as they are, become 3 and 4 -- where Chrome's
#: --remote-debugging-pipe reads and writes -- and exe runs with them. Not a shell's `3<&R 4>&W`: dash, Linux's
#: /bin/sh, refuses an fd past 9 ("Bad fd number"), and a server's pipes are mostly past 9. Each is copied above 9
#: first, so neither is overwritten by the other moved to 3 or 4.
PLACE_PIPES = ("import fcntl, os, sys; r, w = (int(a) for a in sys.argv[1:3]); "
               "hi = [fcntl.fcntl(f, fcntl.F_DUPFD, 10) for f in (r, w)]; "
               "[os.close(f) for f in {r, w}]; os.dup2(hi[0], 3); os.dup2(hi[1], 4); [os.close(f) for f in hi]; "
               "os.execvp(sys.argv[3], sys.argv[3:])")
COMMANDS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"]
ALLOW_WAIT = 120.0          # the most the user's Chrome is waited on to be allowed (its "Allow remote debugging?")
USER_DIRS = {               # where the user's Chrome keeps its profiles (and DevToolsActivePort, its debugging on)
    "darwin": ["~/Library/Application Support/Google/Chrome", "~/Library/Application Support/Google/Chrome Beta",
               "~/Library/Application Support/Chromium", "~/Library/Application Support/Microsoft Edge",
               "~/Library/Application Support/BraveSoftware/Brave-Browser"],
    "linux": ["~/.config/google-chrome", "~/.config/google-chrome-beta", "~/.config/chromium",
              "~/.config/microsoft-edge", "~/.config/BraveSoftware/Brave-Browser"],
}

SCHEMA = """
-- A watch an agent set (`Browsers._watch`), what it waits for the user to bring about in a tab of the Browser `key`,
-- or a background wait (`kind` "wait"), what it waits for the page to show: kept so the app's restart keeps it --
-- `channel` the agent told once it holds, `checks` its `until` (JSON), `says` what the user is to do (a wait's: what it
-- waits for), `tab` the tab's index as it was set (from 0), `until` when it ends unmet (epoch seconds), `more` the rest
-- of what it waits for and what ends it (JSON: `_wait_spec`'s, but `until`). (WATCH_COLUMNS: added to a table from
-- before background waits, `_db`.)
CREATE TABLE IF NOT EXISTS watches (
    key         TEXT NOT NULL,
    id          TEXT NOT NULL,
    channel     TEXT NOT NULL,
    checks      TEXT NOT NULL,
    says        TEXT NOT NULL,
    tab         INTEGER NOT NULL DEFAULT 0,
    set_at      REAL NOT NULL,
    until       REAL NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'watch',
    more        TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (key, id)
);
CREATE TABLE IF NOT EXISTS browser (
    key         TEXT PRIMARY KEY,
    gatherer    TEXT NOT NULL,
    root        TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    created_at  REAL NOT NULL,
    tabs        TEXT NOT NULL DEFAULT '[]',
    active      INTEGER NOT NULL DEFAULT 0,
    named       INTEGER NOT NULL DEFAULT 0
);
-- A Browser's downloads, the latest DOWNLOADS_KEPT (`Browser.download_begun`): `guid` Chrome's (the desktop app's), one
-- row per Browser it was told to; `by` "user" or "agent" (whose action it came of); `state` "running", "done",
-- "canceled" or "failed"; `received`/`total` bytes (total 0: not known); `seen` once the user opened the list after.
CREATE TABLE IF NOT EXISTS downloads (
    n           INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT NOT NULL,
    guid        TEXT NOT NULL,
    name        TEXT NOT NULL,
    path        TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '',
    site        TEXT NOT NULL DEFAULT '',
    by          TEXT NOT NULL DEFAULT 'user',
    state       TEXT NOT NULL DEFAULT 'running',
    received    INTEGER NOT NULL DEFAULT 0,
    total       INTEGER NOT NULL DEFAULT 0,
    started     REAL NOT NULL,
    ended       REAL,
    seen        INTEGER NOT NULL DEFAULT 0,
    UNIQUE (key, guid)
);
-- What the user said of agents of a group (`gatherer`) using a site, in its Browsers (`Browsers.answer_site`): `rule`
-- "allow" or "deny", `until` when it ends (epoch seconds; NULL, for good: "Always allow").
CREATE TABLE IF NOT EXISTS sites (
    gatherer    TEXT NOT NULL,
    site        TEXT NOT NULL,
    rule        TEXT NOT NULL,
    until       REAL,
    at          REAL NOT NULL,
    PRIMARY KEY (gatherer, site)
)"""
DOWNLOAD_FIELDS = ("n", "guid", "name", "path", "url", "site", "by", "state", "received", "total", "started", "ended",
                   "seen")
#: The watches' columns a table made before background waits has not: added as it is opened (`_db`).
WATCH_COLUMNS = (("kind", "TEXT NOT NULL DEFAULT 'watch'"), ("more", "TEXT NOT NULL DEFAULT '{}'"))
_UP_TO_DATE: set = set()    # the databases whose watches' table has them, as this process found


class BrowserError(ValueError):
    """What the page, or the agent, is told: why it cannot be done. `status`: the HTTP status it is answered with."""

    def __init__(self, text: str, status: int = 400):
        super().__init__(text)
        self.status = status


class Downloading(str):
    """An address `Browser.navigate` went to that is a file to download, not a page (its tab stays where it was): the
    address, as any navigation's answer is."""


def _result(text: str, error: bool = False) -> dict:
    """A tool's result, as MCP has it."""
    return {"content": [{"type": "text", "text": text}], **({"isError": True} if error else {})}


def use(folder: Optional[str] = None, settings: Optional[Dict[str, Any]] = None) -> None:
    """What the Browsers work with, as the backend gives it (backend.py): the app's own folder (lighthouse.data.folder()),
    where everything it keeps is (`DATA`); its settings (lighthouse.settings.get(): {chrome, profile, video, unload}), given again
    each time the user changes them (`SETTINGS`), each read at its next use. Either one left out: as it was."""
    global DATA
    if folder is not None:
        DATA = folder
    if settings is not None:
        SETTINGS.clear()
        SETTINGS.update(settings)


def db_path() -> str:
    """The app's database, in its folder ("": none set, as a unit test may leave it -- SQLite's own, thrown away)."""
    return os.path.join(DATA, "browser.db") if DATA else ""


def _db() -> sqlite3.Connection:
    os.makedirs(DATA or ".", exist_ok=True)
    conn = sqlite3.connect(db_path(), timeout=8, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA + ";\n" + visited.SCHEMA)
    if db_path() not in _UP_TO_DATE:
        has = {r[1] for r in conn.execute("PRAGMA table_info(watches)")}
        for name, decl in WATCH_COLUMNS:
            if name not in has:
                try:
                    conn.execute(f"ALTER TABLE watches ADD COLUMN {name} {decl}")
                except sqlite3.OperationalError as exc:  # (another process added it meanwhile)
                    if "duplicate column" not in str(exc):
                        raise
        _UP_TO_DATE.add(db_path())
    return conn


def in_db(job: Callable[[sqlite3.Connection], Any]) -> Any:
    """`job` run on a connection to the app's database, closed after."""
    conn = _db()
    try:
        return job(conn)
    finally:
        conn.close()


def executable() -> Optional[str]:
    """The Chrome the Browsers run: the setting `chrome`, else Chrome, Chromium, Edge or Brave where macOS installs them,
    else on the PATH. None: none here."""
    named = SETTINGS.get("chrome")
    if isinstance(named, str) and named.strip():
        path = os.path.expanduser(named.strip())
        found = path if os.path.isfile(path) else shutil.which(path)
        return found if found and os.access(found, os.X_OK) else None
    for top in ("/Applications", os.path.expanduser("~/Applications")):
        for app in APPS:
            path = os.path.join(top, app)
            if os.access(path, os.X_OK):
                return path
    for name in COMMANDS:
        found = shutil.which(name)
        if found:
            return found
    return None


_ua_known: Dict[Tuple[str, float], Optional[str]] = {}


#: What Chrome tells of a window.open that asked for no popup window (Page.windowOpen's windowFeatures): each of these
#: bars, on (with noopener or noreferrer, if asked) -- told of a plain window.open(url) as well as of one with no
#: features at all. A popup window's turns one off, or asks for a size or a place (`popup_window`).
BARS = frozenset(("menubar", "toolbar", "status", "scrollbars", "resizable"))
PLACED = frozenset(("popup", "width", "height", "left", "top", "innerwidth", "innerheight", "outerwidth", "outerheight",
                    "screenx", "screeny"))


def popup_window(features) -> bool:
    """Whether a page's window.open asked for a popup window -- a size, a place, or a bar off: Chrome opens it in a
    window without a toolbar, whatever the page then reads of its bars (one opened noopener reads them visible). Not a
    tab a page opened as Drive opens a doc (window.open(url): every bar on, BARS) -- a tab as any other."""
    names = {str(f).split("=")[0].strip().lower() for f in features or []} - {"noopener", "noreferrer", ""}
    return bool(names & PLACED) or (bool(names) and not BARS <= names)


def ordinary_ua(exe: str) -> Optional[str]:
    """The user agent the Chrome `exe` sends with a window, for the platform's own to send headless. Headless, Chrome
    names itself "HeadlessChrome/156.0.0.0" in it -- in every request's User-Agent and navigator.userAgent, a worker's
    too -- and some sites refuse it outright: Figma's CloudFront answers a file's page with a 403 "Request blocked",
    whatever the login. Given at launch (--user-agent) it is every request's, workers' and frames' alike; its client
    hints' brands (Sec-CH-UA: "Google Chrome") are already the ordinary ones, their detail Chrome then leaves empty
    (`ua_metadata`). Only the name changes (navigator.webdriver: AUTOMATION_HIDDEN). Its major version from `exe --version`
    ("Google Chrome 156.0.8078.80", ~20 ms), once per Chrome installed; None -- its own then -- if that names none (or
    one under 100: not Chrome's), or this platform's is unknown."""
    try:
        key = (exe, os.stat(exe).st_mtime)
    except OSError:
        return None
    if key not in _ua_known:
        try:
            said = subprocess.run([exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=10, env=_chrome_env()).stdout
        except (OSError, subprocess.SubprocessError):
            said = ""
        major = re.search(r"\b(\d+)\.\d+", said)
        system = UA_PLATFORMS.get("linux" if sys.platform.startswith("linux") else sys.platform)
        ua = None
        if major and int(major.group(1)) >= 100 and system:
            v = f"{major.group(1)}.0.0.0"
            ua = f"Mozilla/5.0 ({system}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v} Safari/537.36"
            if "Edge" in said:
                ua += f" Edg/{v}"
        _ua_known[key] = ua
    return _ua_known[key]


UA_DATA_JS = "location.protocol === 'file:' && navigator.userAgentData ? navigator.userAgentData.toJSON() : null"


def ua_metadata(cdp: "Cdp") -> Optional[dict]:
    """The detail of the client hints the platform's own Chrome, its user agent given (`ordinary_ua`), would send --
    its full version, its platform's version: Chrome sends them empty for a user agent given at launch (a site asking
    gets "" where ordinary Chrome says "156.0.8078.80"), so each tab is given them (`_open`,
    Emulation.setUserAgentOverride). Its brands and platform, which Chrome keeps, read from a page of its own that is a
    secure context (navigator.userAgentData is only there): a file: page, its profile's listing, open a moment; the
    full version from Chrome; the platform's version and the architecture this machine's, as Chrome tells them. None
    if Chrome tells none."""
    try:
        version = re.search(r"/((\d+)\.\d+\.\d+\.\d+)", cdp.call("Browser.getVersion", {}).get("product", ""))
        if not version:
            return None
        target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        try:
            session = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.navigate", {"url": "file://" + urllib.parse.quote(profile_dir())}, session)
            end = time.time() + 3
            while True:
                data = cdp.call("Runtime.evaluate", {"expression": UA_DATA_JS, "returnByValue": True},
                                session).get("result", {}).get("value")
                if data or time.time() > end:
                    break
                time.sleep(0.05)
        finally:
            cdp.post("Target.closeTarget", {"targetId": target})
    except BrowserError:
        return None
    if not isinstance(data, dict) or not data.get("brands"):
        return None
    full, major = version.group(1), version.group(2)
    brands = [{"brand": str(b.get("brand", "")), "version": str(b.get("version", ""))} for b in data["brands"]]
    if sys.platform == "darwin":
        os_version = platform.mac_ver()[0]
    else:
        os_version = os.uname().release
    numbers = re.findall(r"\d+", os_version)[:3]
    return {"brands": brands,
            "fullVersionList": [{"brand": b["brand"], "version": full if b["version"] == major else f"{b['version']}.0.0.0"}
                                for b in brands],
            "fullVersion": full, "platform": str(data.get("platform") or ""),
            "platformVersion": ".".join(numbers + ["0"] * (3 - len(numbers))) if numbers else "",
            "architecture": "arm" if platform.machine().lower() in ("arm64", "aarch64") else "x86",
            "model": "", "mobile": False, "bitness": "64", "wow64": False, "formFactors": ["Desktop"]}


def available() -> bool:
    """Whether a Browser can be started here: a Chrome -- the ag app's (frontend/desktop/DESIGN.md), the platform's own, or the
    user's (`mode`) -- on Unix (its own is handed its pipe by a shell)."""
    return os.name == "posix" and (mode() in ("app", "mine") or executable() is not None)


def profile_dir() -> str:
    """The app's own Chrome's profile: its logins, apart from the user's own Chrome's."""
    return os.path.join(DATA, "profile")


def downloads_dir() -> str:
    """Where its pages' downloads go -- the desktop app's too (frontend/desktop/src/main.ts's `downloads`)."""
    return os.path.join(DATA, "downloads")


def _kept(job: Callable[[sqlite3.Connection], Any]) -> Any:
    """`job` on the app's database (`in_db`), for what a Browser keeps of its downloads: None if the database
    refuses -- the list in memory goes on, Chrome's events (whose thread this may be) unharmed."""
    try:
        return in_db(job)
    except sqlite3.Error:
        return None


def _downloads_of(key: str, going: set) -> List[dict]:
    """Browser `key`'s downloads kept, the latest DOWNLOADS_KEPT, oldest first. One kept running whose guid is not
    `going` (Chrome's downloads under way) failed: the process it ran in is gone, and none will say it ended."""
    def job(conn: sqlite3.Connection) -> List[dict]:
        rows = [dict(r) for r in conn.execute(f"SELECT {', '.join(DOWNLOAD_FIELDS)} FROM downloads WHERE key = ? "
                                              "ORDER BY n DESC LIMIT ?", (key, DOWNLOADS_KEPT))]
        now = time.time()
        for r in rows:
            if r["state"] == "running" and r["guid"] not in going:
                r["state"], r["ended"] = "failed", now
                conn.execute("UPDATE downloads SET state = 'failed', ended = ? WHERE n = ?", (now, r["n"]))
        return rows[::-1]
    return _kept(job) or []


def _whole(x: Any) -> int:
    """A count Chrome gives (bytes): 0 if none, or not a number."""
    try:
        return max(0, int(float(x)))
    except (TypeError, ValueError, OverflowError):
        return 0


def _download_site(url: str, page: str) -> str:
    """The site a download is said to come from: its address's host ("www." left off), else -- a data: one, or a blob:
    one with no host (a page's own) -- the page's it came from."""
    for u in (url[len("blob:"):] if url.startswith("blob:") else url, page):
        host = (urllib.parse.urlsplit(u).hostname or "").lower()
        if host:
            return host[len("www."):] if host.startswith("www.") else host
    return ""


def _shown_in_files(path: str, select: bool) -> None:
    """`path` shown in the Finder -- picked in its folder (`select`), else the folder it is opened -- or the desktop's
    file manager (its folder). Never opened by the app it is of."""
    if sys.platform == "darwin":
        cmd = ["open", "-R", path] if select else ["open", path]
    else:
        cmd = ["xdg-open", os.path.dirname(path) if select else path]
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError as exc:
        raise BrowserError(f"it could not be shown: {exc}") from None


def uploads_dir() -> str:
    """Where the files the user gives a page (its file chooser, a file dropped on it) are kept, UPLOAD_KEEP."""
    return os.path.join(DATA, "uploads")


def pictures_dir() -> str:
    """Where the pictures of what the user picked are kept, for the agent to read."""
    return os.path.join(DATA, "pictures")


def chrome_log() -> str:
    """What the app's own Chrome says on its stdout and stderr."""
    return os.path.join(DATA, "chrome.log")


# ---- the Chrome: its own, over a pipe; or the user's, over a WebSocket ------------------------------------------

class Cdp:
    """A connection to a Chrome, the DevTools protocol over it: messages are JSON. `call` waits for the answer; `post`
    does not (for what an event handler sends: it runs on the reader's thread, which a wait there would block). Events
    go to `on_event(method, params, session)`; `on_exit(self)` once the connection is gone. What carries the messages
    is the subclass's: `_send` one, `_read` them all (each to `_got`), `_closed` once done."""

    mode = ""
    ua: Optional[str] = None             # the user agent it was started with (`ordinary_ua`): its own Chrome's
    ua_meta: Optional[dict] = None       # and its client hints' detail, for each tab (`ua_metadata`)

    def __init__(self, on_event: Callable, on_exit: Callable):
        self.on_event, self.on_exit = on_event, on_exit
        self.lock = threading.Lock()
        self.n = 0
        self.waiting: Dict[int, "queue.Queue"] = {}
        self.alive = True

    def _start(self) -> None:
        threading.Thread(target=self._run, name="ag-browser-cdp", daemon=True).start()

    def _write(self, message: dict) -> None:
        data = json.dumps(message).encode("utf-8")
        with self.lock:
            if not self.alive:
                raise BrowserError("the browser stopped: try again")
            try:
                self._send(data)
            except OSError:
                raise BrowserError("the browser stopped: try again") from None

    def _id(self) -> int:
        with self.lock:
            self.n += 1
            return self.n

    def call(self, method: str, params: Optional[dict] = None, session: Optional[str] = None,
             timeout: float = CALL_WAIT, until: Optional[Callable[[], bool]] = None,
             sent: Optional[Callable[[], None]] = None) -> dict:
        """Chrome's answer. `until`: what, once true, makes the answer not waited for ({} then) -- a click whose page
        opened an alert is answered only once the alert is. `sent`: run once the call is on its way, before its answer
        is waited for (a Browser's `let_go`: a navigation sent, its site's answer not to hold up the user)."""
        mid = self._id()
        box: "queue.Queue" = queue.Queue(1)
        self.waiting[mid] = box
        try:
            self._write({"id": mid, "method": method, "params": params or {}, **({"sessionId": session} if session else {})})
            if sent is not None:
                sent()
            end = time.time() + timeout
            while True:
                try:
                    got = box.get(timeout=min(0.1, max(0.0, end - time.time())) if until else timeout)
                    break
                except queue.Empty:
                    if until is not None and until():
                        return {}
                    if time.time() >= end:
                        raise Unanswered(f"the browser did not answer ({method}) in {timeout:.0f} s") from None
        finally:
            self.waiting.pop(mid, None)
        if got is None:
            raise BrowserError("the browser stopped: try again")
        if "error" in got:
            raise CdpError(method, got["error"].get("message") or str(got["error"]))
        return got.get("result") or {}

    def post(self, method: str, params: Optional[dict] = None, session: Optional[str] = None) -> None:
        try:
            self._write({"id": self._id(), "method": method, "params": params or {},
                         **({"sessionId": session} if session else {})})
        except BrowserError:
            pass

    def _got(self, raw: bytes) -> None:
        try:
            message = json.loads(raw)
        except ValueError:
            return
        if "id" in message:
            box = self.waiting.get(message["id"])
            if box is not None:
                box.put(message)
        elif "method" in message:
            try:
                self.on_event(message["method"], message.get("params") or {}, message.get("sessionId"))
            except Exception:  # noqa: BLE001 - one event's trouble stops no other
                pass

    def _run(self) -> None:
        try:
            self._read()
        except (OSError, EOFError, ValueError):
            pass
        finally:
            with self.lock:
                self.alive = False
            for box in list(self.waiting.values()):
                box.put(None)
            self._closed()
            self.on_exit(self)

    def _send(self, data: bytes) -> None:
        raise NotImplementedError

    def _read(self) -> None:
        raise NotImplementedError

    def _closed(self) -> None:
        pass

    def stop(self) -> None:
        raise NotImplementedError


class PipeCdp(Cdp):
    """The platform's own Chrome, started headless with its DevTools pipe on fds 3 (it reads) and 4 (it writes), each
    message ended by a NUL; stopping it ends the Chrome."""

    mode = "own"

    def __init__(self, exe: str, profile: str, on_event: Callable, on_exit: Callable):
        super().__init__(on_event, on_exit)
        os.makedirs(profile, exist_ok=True)
        r3, w3 = os.pipe()
        r4, w4 = os.pipe()
        log = open(chrome_log(), "ab")
        try:   # PLACE_PIPES hands Chrome the pipes as 3 and 4: they keep the numbers they have here otherwise
            self.ua = ua = ordinary_ua(exe)
            self.proc = subprocess.Popen([sys.executable, "-c", PLACE_PIPES, str(r3), str(w4), exe, *ARGS,
                                          *browser_video.FLAGS, *([f"--user-agent={ua}"] if ua else []),
                                          f"--user-data-dir={profile}", "about:blank"],
                                         pass_fds=(r3, w4), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                         start_new_session=True, env=_chrome_env())
        finally:
            os.close(r3)
            os.close(w4)
            log.close()
        self.out, self.inp = w3, r4
        self._start()

    def _send(self, data: bytes) -> None:
        data += b"\0"
        while data:
            data = data[os.write(self.out, data):]

    def _read(self) -> None:
        buf = b""
        while True:
            chunk = os.read(self.inp, 1 << 16)
            if not chunk:
                return
            buf += chunk
            while b"\0" in buf:
                raw, buf = buf.split(b"\0", 1)
                self._got(raw)

    def _closed(self) -> None:
        for fd in (self.inp, self.out):
            try:
                os.close(fd)
            except OSError:
                pass

    def stop(self) -> None:
        """Chrome closed as it closes itself -- what it holds written to disk: a cookie set lately (a login, one
        imported) is lost to a Chrome only killed -- else ended. What it tells while it closes (each tab closed) is not
        heard: its tabs are to open again, as they were, on the next use."""
        self.on_event = lambda *a: None
        if self.alive:
            try:
                self.call("Browser.close", {}, timeout=5)
                self.proc.wait(5)
                group_ended(self.proc.pid)
                return
            except (BrowserError, subprocess.TimeoutExpired, OSError):
                pass
        try:
            self.proc.terminate()
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        except OSError:
            pass
        group_ended(self.proc.pid)


def group_ended(pgid: int, wait: float = 5.0) -> None:
    """The rest of a Chrome's process group ended, after its browser process: its helpers outlive it a moment (on
    Linux, the network service still writing the profile's cookies), else killed after `wait` seconds. A Chrome
    started in a session of its own, so the group is its alone."""
    end = time.time() + wait
    while True:
        try:
            os.killpg(pgid, 0)
        except (ProcessLookupError, PermissionError):
            return
        if time.time() >= end:
            break
        time.sleep(0.05)
    try:
        os.killpg(pgid, 9)
    except (ProcessLookupError, PermissionError):
        return
    end = time.time() + 2
    while time.time() < end:
        try:
            os.killpg(pgid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.05)


class WsCdp(Cdp):
    """The user's own Chrome, its remote debugging turned on (chrome://inspect/#remote-debugging): a WebSocket to the
    port its DevToolsActivePort names, opened once the user has allowed it in Chrome (which asks at each new
    connection: one is kept). Stopping it closes the connection; the Chrome runs on."""

    mode = "mine"

    def __init__(self, port: int, path: str, on_event: Callable, on_exit: Callable, wait: float = 0):
        super().__init__(on_event, on_exit)
        try:
            self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        except OSError:
            raise BrowserError(MINE_OFF, 409) from None
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
                          .encode("ascii"))
        self.sock.settimeout(wait or ALLOW_WAIT)         # Chrome answers once the user has said Allow
        head = b""
        try:
            while b"\r\n\r\n" not in head:
                chunk = self.sock.recv(4096)
                if not chunk:
                    raise BrowserError("Chrome closed the connection: was it not allowed?", 409)
                head += chunk
        except socket.timeout:
            self.sock.close()
            raise BrowserError("Chrome did not let the platform in: click Allow in its \"Allow remote debugging?\" "
                               "dialog, then try again", 409) from None
        head, rest = head.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101" not in status:
            self.sock.close()
            raise BrowserError(f"Chrome refused the connection ({status})", 409)
        self.sock.settimeout(None)
        self.buf = bytearray(rest)
        self._start()

    def _send(self, data: bytes, op: int = 1) -> None:
        n, mask = len(data), os.urandom(4)
        head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big")
                                     if n < 1 << 16 else bytes([0x80 | 127]) + n.to_bytes(8, "big"))
        masked = (int.from_bytes(data, "big") ^ int.from_bytes((mask * (n // 4 + 1))[:n], "big")).to_bytes(n, "big") if n else b""
        self.sock.sendall(head + mask + masked)

    def _take(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise EOFError
            self.buf += chunk
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def _read(self) -> None:
        message = bytearray()
        while True:
            b0, b1 = self._take(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = int.from_bytes(self._take(2), "big")
            elif n == 127:
                n = int.from_bytes(self._take(8), "big")
            mask = self._take(4) if b1 & 0x80 else None
            data = self._take(n)
            if mask:
                data = (int.from_bytes(data, "big") ^ int.from_bytes((mask * (n // 4 + 1))[:n], "big")).to_bytes(n, "big")
            if op == 8:                                  # Chrome closed it
                return
            if op == 9:                                  # ping: pong
                with self.lock:
                    self._send(data, 10)
                continue
            if op in (0, 1, 2):
                message += data
                if b0 & 0x80:
                    self._got(bytes(message))
                    message = bytearray()

    def _closed(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def stop(self) -> None:
        try:
            with self.lock:
                self._send(b"", 8)
        except OSError:
            pass
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class Unanswered(BrowserError):
    """Chrome did not answer a call in time."""


class AppCdp(Cdp):
    """The ag app's Chromium (frontend/desktop/DESIGN.md, "The app link"): the app connected to the platform (api/desktop.py's
    socket) and plays the browser's part over it -- its targets are its native pages, each session one page's own
    in-app connection. Messages come in by `got` (from the socket's task) and go out by `send` (to it, from any thread);
    the app opens no port. Stopping it closes the socket: the app closes its pages, to open them again when it connects
    next."""

    mode = "app"

    def __init__(self, send: Callable[[str], None], close: Callable[[], None], on_event: Callable, on_exit: Callable):
        super().__init__(on_event, on_exit)
        self.send, self.close = send, close
        self.inbox: "queue.Queue" = queue.Queue()
        self._start()

    def got(self, text: Optional[str]) -> None:
        """A message from the app; None: the socket closed."""
        self.inbox.put(text)

    def notify(self, method: str, params: dict) -> None:
        """A message of ag's own to the app, not the protocol's (no id, no answer): App.hold, its user's input held off
        a page while the agent acts; App.esc, whether the user's Esc on a page is ag's (to stop the agent, or a Pick)."""
        try:
            self._write({"method": method, "params": params})
        except BrowserError:
            pass

    def _send(self, data: bytes) -> None:
        self.send(data.decode("utf-8"))

    def _read(self) -> None:
        while True:
            text = self.inbox.get()
            if text is None:
                return
            self._got(text.encode("utf-8"))

    def stop(self) -> None:
        self.inbox.put(None)
        try:
            self.close()
        except Exception:  # noqa: BLE001 - the socket gone already
            pass


class CdpError(BrowserError):
    def __init__(self, method: str, text: str):
        super().__init__(f"{method}: {text}")
        self.method, self.text = method, text


LOGINS_KEEP = 300.0         # seconds the user's Chrome's cookies, read to pick sites from, are kept (in memory) for the
                            # import; dropped then, and once imported
COOKIE_KEYS = ("name", "value", "domain", "path", "secure", "httpOnly", "sameSite", "expires", "priority",
               "sourceScheme", "sourcePort", "partitionKey")   # what Storage.setCookies takes of what getCookies gives
SECOND_LEVEL = {"co", "com", "net", "org", "ac", "gov", "edu", "ne", "or", "go"}   # co.uk, com.au, ...: a site is one more


def _site_key(url: str) -> Optional[str]:
    """The site whose use by agents the user is asked about, of a page's address: its registrable domain (`site_of`:
    bbc.co.uk for news.bbc.co.uk), an IP address as it is -- None for this computer's own pages (OWN_HOSTS,
    *.localhost) and what is no site (file:, about:, data:, chrome:, a blank tab), which need no asking."""
    try:
        u = urllib.parse.urlsplit(url or "")
        host = (u.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if u.scheme not in ("http", "https", "ws", "wss") or not host or host in OWN_HOSTS or host.endswith(".localhost"):
        return None
    return site_of(host)


def site_of(domain: str) -> str:
    """The site a cookie's domain is of, as a person names it: figma.com for .www.figma.com; bbc.co.uk."""
    d = (domain or "").strip(".").lower()
    parts = d.split(".")
    if len(parts) < 2 or all(p.isdigit() for p in parts):
        return d
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


SCHEME_CALL = "Emulation.setEmulatedMedia"


def scheme_params(scheme: str) -> dict:
    """A tab's pages told `scheme` is the user's (prefers-color-scheme): a site with a light and a dark look shows the
    one asked for; a site with one look keeps it."""
    return {"features": [{"name": "prefers-color-scheme", "value": scheme}]}


def cookie_param(c: dict) -> dict:
    """A cookie as read from a Chrome, as one to set in another: its session cookies with no expiry."""
    p = {k: v for k, v in c.items() if k in COOKIE_KEYS}
    if c.get("session") or not isinstance(p.get("expires"), (int, float)) or p["expires"] < 0:
        p.pop("expires", None)
    return p


MINE_OFF = ("Your Chrome is not open to the platform: open chrome://inspect/#remote-debugging in it and turn remote "
            "debugging on (Chrome 144 or later), then try again")
PAUSED = ("This Browser is paused while the ag app is closed: its pages live in the app, and come back when it opens. "
          "Ask the user to open the ag app")


def app_marker() -> str:
    """The home's mark that its Browsers live in the ag app (frontend/desktop/DESIGN.md, "Which Browsers live in the app"): made
    when the app first connects; its Browsers are paused, not moved, while the app is closed."""
    return os.path.join(DATA, "desktop-browsers")


def _chrome_env() -> Dict[str, str]:
    """The environment the Chrome runs in: the app's own, which Lighthouse starts it with less what would tie it to an
    agent's session (the platform's apps/process.py, `environment`)."""
    return dict(os.environ)


_NO_LOCK = contextlib.nullcontext()


def video_on() -> bool:
    """Whether a Browser in the platform's own Chrome is shown as video (video.py): the setting `video`, true unless
    it says false."""
    return SETTINGS.get("video", True) is not False


def unload_after() -> float:
    """Seconds a tab goes unshown before its page is unloaded (`Browser._unload`): the setting `unload`, in minutes --
    UNLOAD_AFTER where it is not a number; 0 (or less): never, which is 0 here too."""
    raw = str(SETTINGS.get("unload") if SETTINGS.get("unload") is not None else "").strip()
    try:
        minutes = float(raw) if raw else UNLOAD_AFTER
    except ValueError:
        minutes = UNLOAD_AFTER
    return minutes * 60 if math.isfinite(minutes) and minutes > 0 else 0.0


#: Asked of a page about to be unloaded (`Browser._unload`): what it holds that loading it again would lose, as Chrome
#: keeps such a tab -- a form's field changed by the user and not sent; a sound or a video playing, heard -- and where it
#: is scrolled to, to put back.
KEEP_JS = r"""(() => {
  const typed = [...document.querySelectorAll('input, textarea, select')].some((e) => {
    if (e.disabled) return false;
    if (e.tagName === 'SELECT') return [...e.options].some((o) => o.selected !== o.defaultSelected);
    if (e.type === 'checkbox' || e.type === 'radio') return e.checked !== e.defaultChecked;
    if (e.type === 'file') return !!(e.files && e.files.length);
    if (['hidden', 'submit', 'button', 'reset', 'image'].includes(e.type)) return false;
    return e.value !== e.defaultValue;
  });
  const playing = [...document.querySelectorAll('audio, video')].some((m) => !m.paused && !m.ended && !m.muted && m.volume > 0);
  return {typed, playing, x: scrollX, y: scrollY};
})()"""


def mode() -> str:
    """Which Chrome the Browsers run in: "app", the ag app's native pages, once the app has connected to this home
    (`app_marker`); "mine", the user's own (the setting `profile` "mine": their logins and history); else "own", the
    app's own, its profile in the app's folder."""
    if os.path.exists(app_marker()):
        return "app"
    return "mine" if SETTINGS.get("profile") == "mine" else "own"


def devtools_port() -> Optional[Tuple[int, str]]:
    """Where the user's Chrome takes a connection, its remote debugging on: the port and path its DevToolsActivePort
    (in its user data folder) names -- Chrome's, else Chromium's, Edge's or Brave's. None: none says one."""
    for d in USER_DIRS.get(sys.platform, USER_DIRS["linux"]):
        try:
            with open(os.path.join(os.path.expanduser(d), "DevToolsActivePort")) as fh:
                lines = fh.read().split()
        except OSError:
            continue
        if len(lines) >= 2 and lines[0].isdigit() and lines[1].startswith("/devtools/browser/"):
            return int(lines[0]), lines[1]
    return None


class Chrome:
    """The Chrome every Browser uses (module doc): connected by `cdp()` -- the platform's own, started headless, or
    the user's, as `mode` says, a change of it taken at the next use -- its events handed to the Browser whose tab
    they are of. Its own is stopped by `idle` once no Browser was used for IDLE_STOP; the user's stays connected (a
    new connection is one more "Allow" for the user to click)."""

    def __init__(self, browsers: "Browsers"):
        self.browsers = browsers
        self.lock = threading.Lock()
        self.conn: Optional[Cdp] = None
        self.used = time.time()
        self.closed = False
        self.status = ""                                 # "allow": waiting on the user to allow the platform in Chrome
        self.app: Optional[AppCdp] = None                # the ag app's link, while it is connected (`attach_app`)
        self.chores: "queue.Queue" = queue.Queue()       # what an event asks done that must wait on Chrome: not on its reader
        threading.Thread(target=self._chores, name="ag-browser-chores", daemon=True).start()
        threading.Thread(target=self._idle, name="ag-browser-idle", daemon=True).start()

    def cdp(self) -> Cdp:
        with self.lock:
            self.used = time.time()
            want = mode()
            if want == "app":                            # the app's pages, or none: paused, never moved elsewhere
                app = self.app if self.app is not None and self.app.alive else None
                if self.conn is not app:
                    old, self.conn = self.conn, app
                    if old is not None:
                        old.stop()
                        self.browsers.chrome_gone()
                if app is None:
                    raise BrowserError(PAUSED, 409)
                return app
            if self.conn is not None and self.conn.alive and self.conn.mode == want:
                return self.conn
            if self.closed:
                raise BrowserError("the platform is stopping")
            if self.conn is not None:                    # the other Chrome, or one gone: its tabs to open again here
                old, self.conn = self.conn, None
                old.stop()
                self.browsers.chrome_gone()
            self.conn = self._mine() if want == "mine" else self._own()
            return self.conn

    def _own(self) -> Cdp:
        exe = executable()
        if exe is None:
            raise BrowserError(f"no Chrome here: {NO_CHROME}", 409)
        conn = PipeCdp(exe, profile_dir(), self._event, self._exited)
        try:
            if conn.ua:
                conn.ua_meta = ua_metadata(conn)
            conn.call("Target.setDiscoverTargets", {"discover": True}, timeout=30)
            os.makedirs(downloads_dir(), exist_ok=True)
            conn.call("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": downloads_dir(),
                                                      "eventsEnabled": True})
        except BrowserError as exc:
            conn.stop()
            raise BrowserError(f"Chrome did not start ({exc}): see {chrome_log()}", 409) from None
        return conn

    def _mine(self) -> Cdp:
        found = devtools_port()
        if found is None:
            raise BrowserError(MINE_OFF, 409)
        self.status = "allow"                            # the user's Chrome asks them first: the pages say so
        self.browsers.publish()
        try:
            conn = WsCdp(found[0], found[1], self._event, self._exited)
            try:
                conn.call("Target.setDiscoverTargets", {"discover": True}, timeout=30)
            except BrowserError:
                conn.stop()
                raise
            return conn
        finally:
            self.status = ""
            self.browsers.publish()

    def attach_app(self, send: Callable[[str], None], close: Callable[[], None]) -> AppCdp:
        """The ag app connected (api/desktop.py), `send` and `close` its socket's: its link. The home is marked as the
        app's (`app_marker`), and the Browsers being watched open their pages in it now, not on their next use."""
        conn = AppCdp(send, close, self._event, self._exited)
        os.makedirs(os.path.dirname(app_marker()), exist_ok=True)
        with open(app_marker(), "a"):
            pass
        with self.lock:
            old, self.app = self.app, conn
        if old is not None and old is not conn:
            old.stop()
        self.browsers.revive()
        return conn

    def new_target(self, cdp: Cdp, size: Optional[Tuple[int, int]] = None) -> str:
        """A new tab for a Browser: in the ag app, a native page of its own, laid out at `size` (its view's) while no
        pane shows it; in its own Chrome, a page; in the user's, one hidden from their tab strip (Chrome renders it all
        the same), else in a window of its own, minimized, out of their way."""
        if cdp.mode == "app":
            sized = {"width": size[0], "height": size[1]} if size else {}
            return cdp.call("Target.createTarget", {"url": "about:blank", **sized})["targetId"]
        if cdp.mode != "mine":                           # a window of its own: sized to its view, for its video
            return cdp.call("Target.createTarget", {"url": "about:blank", "newWindow": True})["targetId"]
        try:
            return cdp.call("Target.createTarget", {"url": "about:blank", "hidden": True})["targetId"]
        except CdpError:
            target = cdp.call("Target.createTarget", {"url": "about:blank", "newWindow": True, "background": True})["targetId"]
            try:
                window = cdp.call("Browser.getWindowForTarget", {"targetId": target})["windowId"]
                cdp.call("Browser.setWindowBounds", {"windowId": window, "bounds": {"windowState": "minimized"}})
            except (CdpError, KeyError):
                pass
            return target

    def running(self) -> bool:
        return self.conn is not None and self.conn.alive

    def which(self) -> str:
        """The Chrome in use now, or to be used next: "own" or "mine"."""
        conn = self.conn
        return conn.mode if conn is not None and conn.alive else mode()

    def touch(self) -> None:
        self.used = time.time()

    def later(self, job: Callable) -> None:
        self.chores.put(job)

    def _chores(self) -> None:
        while True:
            job = self.chores.get()
            if job is None:
                return
            try:
                job()
            except Exception:  # noqa: BLE001 - one chore's trouble stops no other
                pass

    def _event(self, method: str, params: dict, session: Optional[str]) -> None:
        self.browsers.event(method, params, session)

    def _exited(self, conn: Cdp) -> None:
        """A connection gone: if it is the one in use (its Chrome quit, or closed it), its tabs are gone too."""
        with self.lock:
            current = self.conn is conn
            if current:
                self.conn = None
            if self.app is conn:
                self.app = None
        if current:
            self.browsers.chrome_gone()
            if conn.mode == "app":                       # the app quit: the pages watched say they are paused
                self.browsers.revive()

    def _idle(self) -> None:
        while not self.closed:
            time.sleep(10)
            with self.lock:
                conn = self.conn
                quiet = conn is not None and conn.mode == "own" and time.time() - self.used > IDLE_STOP \
                    and not self.browsers.watched() and not self.browsers.waits()   # (a watch's page kept as it is)
                if quiet:
                    self.conn = None
            if quiet:
                conn.stop()
                self.browsers.chrome_gone()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            conn, self.conn = self.conn, None
        self.chores.put(None)
        if self.app is not None and self.app is not conn:
            self.app.stop()
        if conn is not None:
            if conn.mode == "mine":                      # the user's Chrome runs on: the platform's tabs closed in it
                for b in list(self.browsers.open.values()):
                    for t in list(b.tabs):
                        if not t.unloaded:
                            t.closing = True
                            conn.post("Target.closeTarget", {"targetId": t.target})
            conn.stop()


# ---- a Browser's tabs, its viewers, its picks ------------------------------------------------------------------

class Tab:
    def __init__(self, target: str, session: str, url: str = "", title: str = "", tid: str = ""):
        self.target, self.session = target, session
        # its own id, kept with the Browser's pages (`Browser._save`) and given it again when it is opened again after
        # the Chrome stopped (`live`): a link to the tab (TAB_FORM) stays its own though Chrome's target id changes then
        # and its number changes as tabs before it close
        self.id = tid or secrets.token_hex(TAB_ID_BYTES)
        self.url, self.title = url, title
        self.loading = False
        self.starts = 0             # main-frame loads started, ever: an action looks whether one started after it
        self.loads = 0              # main-frame loads finished
        self.requests: Dict[str, Tuple[float, str]] = {}   # its page's requests running: id -> (since, url) (`idle`)
        self.net_at = 0.0           # when one last began or ended
        # its pages' requests, for `network`: the latest NET_KEEP, oldest first -- in this process's memory only, gone
        # with the tab -- each {n (its ref's: r<n>), id, at, method, url, type, page, headers, sent; then status, mime,
        # rheaders, done, size, failed; `doc`, the tab's main-frame loads begun by then: `starts`}; by Chrome's id
        # (`log_by`: a redirect's, the latest of the id's)
        self.log: "collections.deque" = collections.deque()
        self.log_by: Dict[str, dict] = {}
        self.net_n = 0
        self.net_lock = threading.Lock()
        self.console: "collections.deque" = collections.deque(maxlen=CONSOLE_KEEP)
        self.dialog: Optional[dict] = None
        # its page's frames of other sites, each run by Chrome in a process of its own: an out-of-process iframe's
        # target id (its frame's id) -> its session, attached as it comes (Target.setAutoAttach: `Browser._attached`)
        self.frames: Dict[str, str] = {}
        self.cast: Optional[Tuple[int, int]] = None   # the screencast's size, while it runs
        # what Chrome would show of it itself (UI_JS: `Browser._ui`), the view draws
        self.cursor = ""                                # the pointer's shape, as CSS has it
        self.tip: Optional[dict] = None                 # the tooltip shown: {text, at: [x, y] | None}
        self.popup: Optional[dict] = None               # the list, picker, menu or find bar asked for last: {n, k}
        self.chooser: Optional[dict] = None             # its file chooser, open: {n, mode, accept, node}
        self.ui_ctx: Optional[int] = None               # UI_JS's world in its main frame (Runtime's context id)
        self.cue_ctx: Optional[int] = None              # CUES_JS's (the ag app's native page: `Browser._draw_cues`)
        self.cues_sent = ""                             # what it was told to draw last
        # design mode (design.py), once turned on in it: its script's world in its main frame, what it was told last,
        # its page's stylesheets as Chrome tells of them (CSS.styleSheetAdded), their source maps read, and what the
        # user selected last, in whichever frame: {n, session, ctx, path, label, component, rules} (`Browser.
        # _design_select`); the mode's script's world in each of its frames, by session and context (`_design_event`)
        self.design_ctx: Optional[int] = None           # (its main frame's)
        self.design_frames: Dict[Tuple[str, Any], dict] = {}
        self.design_in: set = set()                     # the sessions its script and binding were asked of
        self.design_sent = ""
        self.sheets: Dict[Tuple[str, str], dict] = {}   # (by session and sheet)
        self.maps: Dict[str, Optional[browser_design.SourceMap]] = {}
        self.design_sel: Optional[dict] = None
        self.design_pins: Dict[Tuple[str, int], List[str]] = {}   # the states held on its elements (`_design_force`):
                                                        # by session and node
        self.design_docs: set = set()                   # the sessions whose document was asked of Chrome
        self.frames_through = False                     # in the ag app: its frames passed through (`_frames_through`)
        self.windowed = False                           # a popup window a page opened (`popup_window`): no video for it
        self.visited = ""                               # the page last kept as opened in it (`Browser._visited`)
        # what a browser's tab strip and bar show of it (`Browser._look`): its site's icon, whether it can go back or
        # forward; opened by the agent; and, in the ag app only (its page's own: frontend/desktop/src/browsers.ts), whether it
        # plays sound, is muted, and its zoom
        self.icon = ""
        self.back = self.fwd = False
        self.agent = False
        self.audible = self.muted = False
        self.zoom = 1.0
        # while no one shows it: its page closed, to free what it held (`Browser._unload`) -- its address, title and icon
        # kept, its target and session "" -- and opened again once it is shown or used (`Browser._wake`)
        self.unloaded = False
        self.unloaded_at = 0.0
        self.seen_at = time.time()  # when it was last shown (or opened, or opened again)
        self.paged_at = self.seen_at   # when its page was opened (or opened again: `_wake`)
        self.ended_at = 0.0         # when its page last ended by itself, the tab kept (`Browser._dropped`)
        self.closing = False        # closed here (`close_tab`, the user's Chrome let go): its page's end no surprise
        self.used_at = 0.0          # when the agent's tool last acted on it
        self.scroll: Optional[Tuple[float, float]] = None   # where its page was scrolled to as it was unloaded: put back
        self.scroll_from = 0        # ... once a load begun after `starts` was this (opened again) has finished


    def network(self, method: str, params: dict) -> None:
        """A request of its page's begun or ended (the Network domain's events): kept while it runs -- but a WebSocket's
        or an EventSource's, which never end -- for `idle`; and in its log (`logged`), for `network`."""
        rid = str(params.get("requestId") or "")
        self.logged(method, params, rid)
        if method == "Network.requestWillBeSent":
            if params.get("type") in ("WebSocket", "EventSource"):
                return
            now = time.time()
            if len(self.requests) > 200:                 # one whose end never came (its page gone first): let go of
                self.requests = {k: v for k, v in self.requests.items() if now - v[0] < 6 * LONG_REQUEST}
            self.requests[rid] = (now, str((params.get("request") or {}).get("url") or ""))
        elif method in ("Network.loadingFinished", "Network.loadingFailed"):
            if self.requests.pop(rid, None) is None:
                return
        else:
            return
        self.net_at = time.time()

    def logged(self, method: str, params: dict, rid: str) -> None:
        """Its log (`log`) told of a request's event: one begun (a redirect: the one it ends, and one begun), its
        response, its end."""
        now = time.time()
        with self.net_lock:
            e = self.log_by.get(rid)
            if method == "Network.requestWillBeSent":
                moved = params.get("redirectResponse")
                if e is not None and moved:
                    e.update(status=moved.get("status"), mime=moved.get("mimeType") or "", done=now, moved=True,
                             rheaders=dict(moved.get("headers") or {}))
                req = params.get("request") or {}
                url = str(req.get("url") or "")
                self.net_n += 1
                e = {"n": self.net_n, "id": rid, "at": now, "method": str(req.get("method") or "GET"),
                     "url": url[:100] + "…" if url.startswith("data:") and len(url) > 100 else url[:8000],
                     "type": str(params.get("type") or "Other"), "page": str(params.get("documentURL") or ""),
                     "headers": dict(req.get("headers") or {}), "sent": str(req.get("postData") or "")[:65536],
                     "doc": self.starts,
                     "unsent": bool(req.get("hasPostData")) and not req.get("postData")}
                if len(self.log) >= NET_KEEP:
                    old = self.log.popleft()
                    if self.log_by.get(old["id"]) is old:
                        del self.log_by[old["id"]]
                self.log.append(e)
                self.log_by[rid] = e
            elif e is None:
                return
            elif method == "Network.responseReceived":
                r = params.get("response") or {}
                e.update(status=r.get("status"), mime=r.get("mimeType") or "", rheaders=dict(r.get("headers") or {}))
                if params.get("type"):
                    e["type"] = str(params["type"])
            elif method == "Network.loadingFinished":
                e.update(done=now, size=params.get("encodedDataLength"))
            elif method == "Network.loadingFailed":
                e.update(done=now, failed="canceled" if params.get("canceled") else str(params.get("errorText") or "failed"))

    def running(self, now: float) -> List[str]:
        """The addresses of its page's requests running now, but those running LONG_REQUEST seconds or more."""
        return [url for since, url in list(self.requests.values()) if now - since < LONG_REQUEST]

    def idle(self, now: float) -> bool:
        """Its page loaded, and none of its requests running (`running`) for QUIET seconds."""
        return not self.loading and not self.running(now) and now - self.net_at >= QUIET


class FrameTab:
    """A frame of another site in a tab's page, as the tools act on it -- Chrome runs it in a process of its own: its
    own session (`session`) and target (`target`, its frame's id, the refs of its elements made with it), else its
    tab's everything (its loading, its dialog, its log). Its elements' points are the frame's own, which input sent to
    its session takes as they are; on the screen they are `offset` from the page's."""

    def __init__(self, tab: "Tab", target: str, session: str, owner: Optional[Tuple[str, int]]):
        object.__setattr__(self, "tab", tab)
        object.__setattr__(self, "target", target)
        object.__setattr__(self, "session", session)
        object.__setattr__(self, "owner", owner)          # (the target it is in, its iframe element's node there)
        object.__setattr__(self, "title", "")

    def __getattr__(self, name: str) -> Any:
        return getattr(self.tab, name)

    def __setattr__(self, name: str, value: Any) -> None:   # (its own: never its tab's, which its page's are)
        object.__setattr__(self, name, value)


class _Session:
    """A session as a tab is given to what needs only its `session`."""

    def __init__(self, session: str):
        self.session = session


class Viewer:
    """A page showing a Browser: what its stream sends next -- the state if it changed, the latest frame if newer than
    the one it sent last (frames between are dropped: a slow page gets the screen as it is, not a backlog); and, if
    the page can decode video (`video`), every video chunk since the last key frame, in order (a chunk can't be
    dropped: the next is drawn on it; a page too far behind, KEEP_CHUNKS, waits for a new key frame)."""

    def __init__(self, video: bool = False, page: str = "", visible: bool = True, native: bool = False):
        self.cond = threading.Condition()
        self.page, self.visible = page, visible          # which page it is; whether it is shown (its tab, in front)
        self.native = native                             # the ag app's page: the tab is shown natively, no frames sent
        self.state: Optional[dict] = None
        self.frame: Optional[dict] = None
        self.video = video
        self.chunks: List[dict] = []
        self.need_key = True
        self.closed = False

    def give(self, state: Optional[dict] = None, frame: Optional[dict] = None, chunk: Optional[dict] = None) -> bool:
        """False: a chunk dropped the page's backlog -- a key frame is wanted."""
        with self.cond:
            if state is not None:
                self.state = state
            if frame is not None:
                self.frame = frame
            wanted = True
            if chunk is not None:
                if chunk["t"] == "key":
                    self.chunks, self.need_key = [chunk], False
                elif not self.need_key:
                    self.chunks.append(chunk)
                    if len(self.chunks) > browser_video.KEEP_CHUNKS:
                        self.chunks, self.need_key, wanted = [], True, False
            self.cond.notify_all()
            return wanted

    def take(self, timeout: float) -> Optional[List[Tuple[str, dict]]]:
        """What to send now ([] after `timeout` with nothing), or None: closed."""
        with self.cond:
            if self.state is None and self.frame is None and not self.chunks and not self.closed:
                self.cond.wait(timeout)
            if self.closed:
                return None
            out = []
            if self.state is not None:
                out.append(("state", self.state))
            if self.frame is not None:
                out.append(("frame", self.frame))
            out += [("video", c) for c in self.chunks]
            self.state = self.frame = None
            self.chunks = []
            return out

    def close(self) -> None:
        with self.cond:
            self.closed = True
            self.cond.notify_all()


def _users(method):
    """A method of the user's (the view's): run holding the Browser's `acts`, so it never lands between an action's
    checks and the action (`Browsers.call`) -- the user's click waits the few milliseconds those take. One the agent's
    tools call themselves passes by_user=False, and runs as it is (they hold `acts` already)."""
    @functools.wraps(method)
    def run(self, *args, **kw):
        if kw.get("by_user", True) is False:
            return method(self, *args, **kw)
        self.acts.acquire()
        self.acts_by = threading.get_ident()
        try:
            if method.__name__ != "input":           # (input says itself which of it is the user acting)
                self.user_at = time.time()
            return method(self, *args, **kw)
        finally:
            self.let_go()
    return run


class Browser:
    """One Browser's tabs and what happens in them (module doc). Its lock guards its fields; calls to Chrome are made
    outside it. `acts`: the agent's action, from its checks on (`Browsers.call`), or the user's input -- one at a
    time."""

    def __init__(self, browsers: "Browsers", key: str, row: dict):
        self.browsers, self.chrome, self.key = browsers, browsers.chrome, key
        self.gatherer, self.root = row["gatherer"], row["root"]
        try:
            saved = json.loads(row.get("tabs") or "[]")
        except ValueError:
            saved = []
        self.saved = [t for t in saved if isinstance(t, dict) and isinstance(t.get("url"), str)]
        self.saved_active = int(row.get("active") or 0)
        self.lock = threading.RLock()
        self.opening = threading.Lock()                  # one opening of its tabs at a time
        self.sending_selection = threading.Lock()
        self.tabs: List[Tab] = []
        self.active = 0
        self.viewport = VIEWPORT
        # each tab's (target's) page and where it was scrolled to when the agent last looked at it in pixels -- a
        # screenshot of what shows, a script: the points it acts at are of then (`Browsers._still_where`)
        self.shots: Dict[str, Tuple[str, float, float]] = {}
        # each frame of another site outlined: the target it is in and its iframe element's node there (`_framed`)
        self.frame_owner: Dict[str, Tuple[str, int]] = {}
        # what it asks the user: whether agents of its group may use a site (`Browsers._ask`), one question a site --
        # {n, site, who, what, at, channels (the agents waiting on it), done (an Event), rule (their answer), late}
        self.asks: List[dict] = []
        self.ask_n = 0
        self.viewers: List[Viewer] = []
        self.frame: Optional[dict] = None                # the last frame, for a viewer joining
        self.seq = 0
        self.casting: Optional[str] = None               # the session whose screen is cast now
        self.picks: List[dict] = []                      # picked since the user's last message (told the agent at once)
        self.kept_picks: Dict[str, dict] = {}            # every pick, sent or not: its ref keeps working
        self.pick_n = 0
        self.log: List[str] = []                         # what the user did since the agent was last told
        self.lately: collections.deque = collections.deque(maxlen=40)   # and when: (time, what), told the agent
        self.acts = threading.Lock()                     # one action at a time: the agent's (checked) or the user's
        self.acts_by: Optional[int] = None               # the thread whose action holds it, the agent's or the user's
        self.snapped = 0.0                               # when the agent last took a snapshot
        self.told = 0.0                                  # what the user did until then: told the agent already
        self.telling: Optional[threading.Timer] = None   # the agent to be told what the user did (`tell_soon`)
        self.told_picks: set = set()                     # the picks told it
        self.acted_on: Optional[Tuple[str, Tab, int]] = None   # the ref the agent's action now is on, its tab and node
        self.named: Dict[str, Tuple[str, str]] = {}      # "e12" -> its (role, name) in the agent's last snapshot of it
        self.worlds: Dict[str, int] = {}                 # a tab's target -> the context its page's checks run in (a
                                                         # frame of it: "<target> <frame id>")
        self.frame_of: Dict[Tuple[str, int], str] = {}   # an element in a frame of a tab's page (target, node) -> the
                                                         # frame's id: where its checks run (`Browsers._check`)
        self.seen: Dict[str, dict] = {}                  # a tab's target -> what the agent last saw of its page, by
                                                         # its snapshot and what its actions were told changed since:
                                                         # {lines: {key: (text, parent's key)}, url, tabs} (`_changes`)
        self.mutated = False                             # its last script changed the page's elements (`_t_evaluate`)
        self.found_again: List[str] = []                 # the agent's refs its action found again (`_found_again`)
        self.refs: Dict[str, Tuple[str, int]] = {}       # "e12" -> (target, backend node id)
        self.ref_of: Dict[Tuple[str, int], str] = {}
        self.ref_n = 0
        self.acting: Optional[dict] = None               # what the agent does now: {label, box}
        self.acting_since = 0.0                          # when it began that
        self.doing = ""                                  # what the agent does now, as the user is told it
        self.doing_tool = ""                             # with which tool
        self.doing_cue: dict = {}                        # and where outside the page it acts: `_cue`
        self.on: Optional[dict] = None                   # what its action is on (`Browsers._seen`)
        self.checked: List[dict] = []                    # its action's checks (`expect`)
        self.shown: collections.deque = collections.deque(maxlen=SHOWN_KEEP)   # its latest actions, as the user
        self.shown_n = 0                                 # is told them: {i, at, ok, text, box, detail, el}
        self.next: Optional[dict] = None                 # what it is about to do, shown first (`Browsers._lead_in`)
        self.playing = 0                                 # its `steps` calls under way
        self.halt = threading.Event()                    # set: the user stopped it (Esc), until their next message
        self.picking: Optional[str] = None               # in the ag app, the user's Pick or Area under way (`set_mode`)
        self.hover_session: Optional[str] = None         # the session whose element Pick's outline is on (`hover`)
        self.designing = False                           # design mode on (`set_design`): in the tab shown
        self.design_changes: List[dict] = []             # what the user changed in it, oldest first: live in its page
        self.design_n = 0                                # ... until sent and taken off (`design_clear`), or undone
        self.design_at = 0.0                             # when design mode turns on by itself (`design_later`): 0, none due
        self.held: Optional[str] = None                  # in the ag app, the page their input is held off (`_hold`)
        self.esc_sent: Tuple[str, bool] = ("", False)    # in the ag app, whose Esc is ag's, as last told it
        self.cues_on = ""                                # in the ag app, the tab whose page its marks were drawn in
        self.publish_lock = threading.Lock()             # (`_publish`: one thread at a time gives the latest state)
        self.title_said: Optional[Tuple[str, str]] = None   # what it shows, as Lighthouse was last told (`_say_title`)
        self.publish_due = self.publishing = False
        self.user_at = 0.0                               # when the user last pressed, typed or chose in it
        self.clicked = 0.0                               # when the user or the agent last clicked in it
        self.behind = False                              # whether that click opens a link behind: Cmd/Ctrl, middle
        self.pending: List[dict] = []                    # tabs its pages asked for, Chrome not yet seen to open
        self.closed: List[dict] = []                     # tabs closed, to reopen: {url, title, index}, latest last
        self.address_asked = 0                           # times the view's address bar was asked for (`ask_address`)
        self.popup_asked = 0.0                           # when a page last asked for a popup window (`popup_window`)
        self.asked = 0                                   # tabs its pages asked for not yet among its tabs: Chrome's
                                                         # not yet taken in (`adopt`), or not yet opened by the platform
        self.quick_until = 0.0                           # the screen sent at QUICK_SCALE until then
        self.pressed_at: Optional[Tuple[float, float]] = None   # where the button went down, for a drag
        self.sharpen: Optional[threading.Timer] = None   # what sends it at full density again after
        self.video = browser_video.Capture(lambda i: self.browsers.owner.__setitem__(i, self.key), DATA,
                                           self.chrome.later, lambda: self.chrome.later(self._video_changed))
        self.vseq = 0
        self.acting_until = 0.0
        self.error = ""
        self.saving = False
        self.typed_in: Optional[Tuple[str, float]] = None   # (tab, when) a page was last opened from the address bar
        self.downloads: List[dict] = _downloads_of(key, set(browsers.begun))   # its latest DOWNLOADS_KEPT, oldest
        self.dl_said = 0.0                               # first; when a download's progress was last given its view,
        self.dl_saying: Optional[threading.Timer] = None   # and the next such state, held to DOWNLOAD_SAID after
        self.dl_told: List[str] = []                     # the downloads ended since its agent was last told
        self.ui_n = 0                                    # the lists, pickers, menus and choosers asked for, so far
        self.uploads: Dict[str, str] = {}                # a file the user sent for a page: its id -> where it is kept
        self.waking = threading.Lock()                   # one unloading, or opening again, of its tabs at a time
        self.calling = 0                                 # the agent's tool calls under way on it (`Browsers.call`)
        self.woken: List[str] = []                       # what those calls opened again, to tell the agent

    # -- its tabs, opened in the Chrome

    def live(self, loaded: bool = False) -> Cdp:
        """The Chrome, with this Browser's tabs in it: those it had (the pages kept), else one, blank -- each unloaded
        (`_unload`), as Chrome restores a session's tabs, but the one in front, opened now where a page shows it or
        `loaded`; the rest open as they are shown or used (`tab`). `loaded`: the one in front has loaded (up to
        LOAD_WAIT) -- for the agent's tools, which would otherwise read a page still empty; a page showing it wants the
        picture of its loading at once."""
        try:
            cdp = self.chrome.cdp()
        except BrowserError as exc:
            with self.lock:
                self.error = str(exc)
            self._publish()
            raise
        with self.opening:
            with self.lock:
                if self.tabs:
                    return cdp
                for t in self.saved or [{"url": "about:blank"}]:
                    tab = Tab("", "", t["url"] if _openable(t["url"]) else "about:blank", str(t.get("title") or ""),
                              tid=_free_id(self.tabs, str(t.get("id") or "")))
                    icon = str(t.get("icon") or "")
                    tab.icon = icon if len(icon) <= ICON_MAX and re.match(r"(?i)(https?:|data:image/)", icon) else ""
                    tab.unloaded = True
                    self.tabs.append(tab)
                self.active = min(max(self.saved_active, 0), len(self.tabs) - 1)
                shown = self.tabs[self.active]
            if loaded or self.watching():
                try:
                    self._wake(shown)
                except BrowserError as exc:
                    with self.lock:
                        self.error = str(exc)
                    self._publish()
                    raise
            with self.lock:
                self.error = ""
            self._recast()
            self._publish()
        if loaded:
            end = time.time() + LOAD_WAIT
            while shown.loading and time.time() < end and not shown.dialog:
                time.sleep(0.05)
            self._retitle(shown)
        return cdp

    def _open(self, cdp: Cdp, url: str, select: bool = True, target: Optional[str] = None, by_user: bool = True,
              sent: Optional[Callable[[], None]] = None) -> Tab:
        """A tab of this Browser's: a new one, opened at `url`; or `target`, one Chrome opened for it, at the page it
        has (`url`). `by_user`, `sent`: as in `_go`."""
        adopted = target
        target, session = self._target(cdp, target)
        with self.lock:
            tab = Tab(target, session, url, tid=_free_id(self.tabs))
            self.tabs.append(tab)
            if select:
                self.active = len(self.tabs) - 1
        self._ready(cdp, tab)
        if url and url != "about:blank" and adopted is None:
            tab.loading = True        # from now: Page.navigate answers before its frameStartedLoading is handled
            try:
                went = self._go(cdp, tab, url, by_user, sent)
            except BaseException:
                tab.loading = False
                raise
            if went.get("errorText") and not went.get("loaderId"):   # nothing loading: a download, or aborted
                tab.loading = False
        return tab

    def _target(self, cdp: Cdp, target: Optional[str] = None) -> Tuple[str, str]:
        """A page for one of its tabs: `target`, one Chrome opened for it, else a new one -- attached to, its events
        this Browser's. -> (its target, its session)."""
        with browser_video.WINDOWS if cdp.mode == "own" else _NO_LOCK:   # (its windows: video.py)
            if target is None:
                target = self.chrome.new_target(cdp, self.viewport[:2])
            session = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.browsers.owner[target] = self.key
        self.browsers.owner[session] = self.key
        return target, session

    def _ready(self, cdp: Cdp, tab: Tab) -> None:
        """A tab's page, new or opened again, told what the platform needs of it: what Chrome tells of it, its user agent's
        client hints, the platform's scripts and theme, its size."""
        hints = (("Emulation.setUserAgentOverride", {"userAgent": cdp.ua, "userAgentMetadata": cdp.ua_meta}),) \
            if cdp.ua and cdp.ua_meta else ()   # its client hints' detail, as ordinary Chrome's: `ua_metadata`
        native = (("Runtime.addBinding", {"name": CUES_BINDING, "executionContextName": CUES_WORLD}),   # the
                  ("Page.addScriptToEvaluateOnNewDocument", {"source": CUES_JS, "worldName": CUES_WORLD,  # platform's
                                                              "runImmediately": True})) \
            if cdp.mode == "app" else ()                 # marks, drawn in the ag app's page itself: `_draw_cues`
        windowless = () if cdp.mode == "app" else (   # a native page in the ag app shows its own choosers, passkey
            ("Page.setInterceptFileChooserDialog", {"enabled": True}),   # prompts, lists and pointer: the user's own,
            ("WebAuthn.enable", {"enableUI": False}),                    # `chooser`; passkeys: PASSKEYS; UI_JS
            ("Runtime.addBinding", {"name": UI_BINDING, "executionContextName": UI_WORLD}),
            ("Page.addScriptToEvaluateOnNewDocument", {"source": UI_JS, "worldName": UI_WORLD, "runImmediately": True}))
        scheme = self.browsers.scheme
        themed = ((SCHEME_CALL, scheme_params(scheme)),) if scheme else ()   # the platform's theme: `set_scheme`
        network = ("Network.enable", {"maxTotalBufferSize": NETWORK_BUFFER, "maxResourceBufferSize": NETWORK_RESPONSE})
        for method, params in (*hints, ("Page.enable", {}), ("Runtime.enable", {}), ("Log.enable", {}), ("DOM.enable", {}),
                               network, ("Overlay.enable", {}),
                               ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
                               ("Target.setAutoAttach", FRAMES_ATTACHED),   # its frames of other sites: `_attached`
                               *themed, *windowless, *native):
            try:
                cdp.call(method, params, tab.session)
            except CdpError:
                pass
        self._size(cdp, tab)
        tab.design_in, tab.design_ctx, tab.design_sent, tab.design_sel = set(), None, "", None
        tab.sheets, tab.maps, tab.design_pins, tab.design_frames, tab.design_docs = {}, {}, {}, {}, set()
        tab.frames_through = False

    def _go(self, cdp: Cdp, tab: Tab, url: str, by_user: bool = True, sent: Optional[Callable[[], None]] = None) -> dict:
        """The tab taken to `url`: Page.navigate's answer, given once the site answers (or the navigation is cut short:
        net::ERR_ABORTED -- the user, or the page, went elsewhere first). `sent`: run once it is sent -- `let_go`, for a
        navigation the user or the agent asked for: the page it leaves still takes input, and no one's is to wait on a
        site's answer. The agent's (not `by_user`) stopped if its
        site has not answered in NAV_WAIT: Unanswered -- else it would go on, its page answering nothing meanwhile (no
        snapshot, no check: Chrome holds them until the navigation is answered), and go to the site whenever it does,
        after the agent was told it did not. The user's goes on, as in their own browser."""
        try:
            return cdp.call("Page.navigate", {"url": url}, tab.session, timeout=CALL_WAIT if by_user else NAV_WAIT,
                            sent=sent)
        except Unanswered:
            if by_user:
                raise
            try:
                cdp.call("Page.stopLoading", {}, tab.session, timeout=5)
            except BrowserError:
                pass
            raise Unanswered(f"{url} did not answer in {NAV_WAIT:.0f} s, so its loading was stopped: the site may be "
                             "down, or slow") from None

    # PASSKEYS. A page asking for a passkey (Touch ID, a security key, a phone: WebAuthn) makes Chrome show its own
    # prompt over the tab, which no one sees in the platform's own Chrome (headless; nor, likely, on a tab hidden in
    # the user's) -- and while it is up, Chrome drops the tab's input: the user's clicks and keys, and the agent's, so
    # the page's other ways ("Other options", "Try another way") can't be clicked. With WebAuthn's test mode on
    # (`WebAuthn.enable`), Chrome shows no prompt and has no authenticator for the request: it waits on the page, which
    # takes input. Passkeys can't be used in a Browser, then (in the platform's own Chrome the user's aren't there
    # anyway), and none is made: a request to make one waits the same.

    def _size(self, cdp: Cdp, tab: Tab) -> None:
        if cdp.mode == "app":                            # a native page: the size of the pane it is placed in
            return
        w, h, _ = self.viewport
        try:
            cdp.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": self._drawn_at(cdp),
                                                            "mobile": False}, tab.session)
        except CdpError:
            pass

    def _drawn_at(self, cdp: Cdp) -> float:
        """The density a tab's page is drawn at: in the platform's own Chrome its screen's (video.SCREEN), whatever the
        view's -- a page drawn at another density than its screen's, Chrome (159) lays a frame of another site in it out
        at the screen's (an iframe 400x300 says 800x600), and a press in that frame goes to the page instead, at the
        iframe, as soon as anything of the page's overlaps it (design mode's panel, a site's own menu); elsewhere the
        view's (`viewport`). The view's density still sizes what is sent of the page -- its frames (`_recast`), its
        pictures (a screenshot's clip scaled by `dpr / _drawn_at`)."""
        return float(browser_video.SCREEN) if cdp.mode == "own" else self.viewport[2]

    def let_go(self) -> None:
        """`acts`, let go if this thread holds it: once what it does is under way, as the waits after (a site to
        answer, a page loading, the page settling) are not to hold up the other's input or action."""
        if self.acts_by == threading.get_ident():
            self.acts_by = None
            if self.held is not None:
                self._hold(False)
            self.acts.release()

    def tab(self, index: Optional[int] = None, wake: bool = True) -> Tab:
        """Tab `index` (from 0; None, the one in front) -- one unloaded (`_unload`) opened again first, its page waited
        on to load (up to LOAD_WAIT), and the agent's call that wanted it told so (`woken`); unless not to `wake` it.
        One the agent's call uses stays loaded a while (`used_at`, AGENT_KEEP)."""
        with self.lock:
            if not self.tabs:
                raise BrowserError("no tab is open")
            i = self.active if index is None else index
            if not 0 <= i < len(self.tabs):
                raise BrowserError(f"no tab {i + 1}: there are {len(self.tabs)}")
            t = self.tabs[i]
            if self.calling:
                t.used_at = time.time()
            if not t.unloaded or not wake:
                return t
            unshown = t.unloaded_at - t.seen_at if t.unloaded_at else 0.0
        if self._wake(t):
            with self.lock:
                if self.calling:
                    after = f" after {_ago(unshown).replace(' ago', '')} unshown" if unshown >= 60 else ""
                    self.woken.append(f"Tab {i + 1} had been unloaded{after} (its page closed, to free what it held), "
                                      f"so it was loaded again at its address, {t.url or 'about:blank'}: a fresh page, "
                                      "its back and forward history gone.")
        end = time.time() + LOAD_WAIT
        while t.loading and time.time() < end and not t.dialog:
            time.sleep(0.05)
        return t

    # -- its tabs unloaded while no one shows them, and opened again, as Chrome discards tabs

    def _wake(self, tab: Tab) -> bool:
        """An unloaded tab (`_unload`) opened again, in its place: a page of its own, made ready as a new tab's is
        (`_ready`), taken to the address it had -- its loading not waited on here (the site may be slow, and this may be
        the chores' thread: whoever needs it loaded waits, `tab`), and scrolled back to where it was once it has loaded
        (`event`). Whether it was unloaded."""
        with self.waking:
            with self.lock:
                if not tab.unloaded or tab not in self.tabs:
                    return False
                url = tab.url if _openable(tab.url) else "about:blank"
            cdp = self.chrome.cdp()
            target, session = self._target(cdp)
            with self.lock:
                tab.target, tab.session = target, session
            try:
                self._ready(cdp, tab)
            except BaseException:
                with self.lock:
                    tab.target = tab.session = ""
                for k in (target, session):
                    self.browsers.owner.pop(k, None)
                cdp.post("Target.closeTarget", {"targetId": target})
                raise
            with self.lock:
                tab.unloaded, tab.seen_at, tab.scroll_from = False, time.time(), tab.starts
                tab.paged_at = tab.seen_at
                tab.loading = url != "about:blank"   # (from now: Page.navigate answers after its frameStartedLoading)
        if url != "about:blank":
            threading.Thread(target=self._reload, args=(cdp, tab, url), name="ag-browser-wake", daemon=True).start()
        self.chrome.later(self._recast)
        self._publish()
        return True

    def _reload(self, cdp: Cdp, tab: Tab, url: str) -> None:
        """A tab opened again (`_wake`) taken to its address, on a thread of its own: its site's answer waited on here."""
        try:
            went = self._go(cdp, tab, url)
        except BrowserError:
            return                                       # (its site slow to answer: it loads on; or the page is gone)
        if went.get("errorText") and not went.get("loaderId"):
            tab.loading = False                          # (nothing loading: a download, or aborted)
            self._publish()

    def _wake_shown(self) -> None:
        """The tab in front, unloaded while a page shows this Browser: opened again (`_wake`), as Chrome does a
        discarded tab as it is shown."""
        with self.lock:
            tab = self.tabs[self.active] if self.tabs and any(v.visible for v in self.viewers) else None
        if tab is None or not tab.unloaded:
            return
        try:
            self._wake(tab)
        except BrowserError as exc:
            with self.lock:
                self.error = str(exc)
            self._publish()

    def due(self, after: float, now: float) -> List[Tab]:
        """Its tabs to unload now (`Browsers._unloading`): those open that no one has seen for `after` seconds -- the
        tab in front counts as seen while a page shows this Browser in sight (`watching`) -- but, as Chrome keeps such a
        tab, not one
        - its agent acted on in the last AGENT_KEEP seconds, nor any while one of its calls, or its steps, are under way;
        - a watch waits on (the `watch` tool);
        - with a page's dialog, file chooser, list or menu open; playing sound (`audible`, in the ag app); a popup
          window its opener may be waiting on (`windowed`);
        - while a download runs, or the user's Pick or Area is on.
        What only its page can say (a form filled in, a video playing) is asked of it as it is unloaded (`_unload`)."""
        watched = self.browsers.watched_tabs(self.key)
        with self.lock:
            shown = self.tabs[self.active] if self.tabs and any(v.visible for v in self.viewers) else None
            if shown is not None:
                shown.seen_at = now
            if self.calling or self.playing or self.picking or any(d.get("state") == "running" for d in self.downloads):
                return []
            return [t for i, t in enumerate(self.tabs)
                    if not t.unloaded and t.target and t is not shown and now - t.seen_at >= after
                    and now - t.used_at >= AGENT_KEEP and t.target not in watched and i not in watched
                    and not (t.dialog or t.chooser or t.popup or t.audible or t.windowed)]

    def _unload(self, tab: Tab, cdp: Cdp) -> bool:
        """The tab's page closed, to free what it held -- its memory, its processor, and its connections (a page holding a
        request open, as a live reload's does, holds one of the six Chrome allows a site at once: a seventh page of
        the site waits for one) -- unless it holds what loading it again would lose (KEEP_JS). Its address, title and
        icon kept, in its place among the tabs, marked unloaded (its view dims it), with where it was scrolled to;
        opened again once it is shown or the agent's tool uses it (`_wake`). Its back and forward history is lost:
        Chrome's DevTools protocol can't put a page's history back. Whether it was unloaded."""
        try:
            said = cdp.call("Runtime.evaluate", {"expression": KEEP_JS, "returnByValue": True}, tab.session,
                            timeout=UNLOAD_ASK)
            held = (said.get("result") or {}).get("value") or {}
        except BrowserError:
            held = {}                                    # (a page too busy to answer: nothing it holds is seen)
        if not isinstance(held, dict) or held.get("typed") or held.get("playing"):
            return False
        x, y = held.get("x"), held.get("y")
        with self.waking:
            with self.lock:
                shown = self.tabs[self.active] if self.tabs and any(v.visible for v in self.viewers) else None
                if tab.unloaded or tab not in self.tabs or tab is shown or tab.dialog:
                    return False
                was = self._asleep(tab)
                tab.scroll = (float(x), float(y)) if isinstance(x, (int, float)) and isinstance(y, (int, float)) \
                    and (x or y) else None
            self._let_go(tab, *was)
            cdp.post("Target.closeTarget", {"targetId": was[0]})
        self.chrome.later(self._recast)
        self._publish()
        self._save()
        return True

    def _asleep(self, tab: Tab) -> Tuple[str, str, List[str]]:
        """The tab marked unloaded, its page let go of: its target and session "", what Chrome told of its page
        forgotten -- its address, title and icon kept, to open again (`_wake`). Its lock held; `_let_go` after, with what
        it returns -- the page's target, session and frames' sessions, as they were."""
        target, session, frames = tab.target, tab.session, list(tab.frames.values())
        tab.unloaded, tab.unloaded_at = True, time.time()
        tab.target = tab.session = ""
        tab.scroll = None
        tab.loading, tab.frames, tab.requests = False, {}, {}
        tab.tip = tab.popup = tab.chooser = tab.dialog = None
        tab.ui_ctx = tab.cue_ctx = tab.design_ctx = None
        tab.design_in, tab.design_sent, tab.design_sel = set(), "", None
        tab.design_frames, tab.design_docs, tab.design_pins, tab.frames_through = {}, set(), {}, False
        tab.cues_sent, tab.cast, tab.back, tab.fwd = "", None, False, False
        if self.casting == session:
            self.casting = None
        if self.cues_on == target:
            self.cues_on = ""
        self.shots.pop(target, None)
        for f in [f for f, (t, _) in self.frame_owner.items() if t == target]:
            del self.frame_owner[f]
        return target, session, frames

    def _let_go(self, tab: Tab, target: str, session: str, frames: List[str]) -> None:
        """What else held a page put to sleep (`_asleep`) let go of: which Browser its events are, its elements' refs,
        its video. Its lock not held."""
        for k in (target, session, *frames):
            self.browsers.owner.pop(k, None)
        self._forget_refs(target)
        if self.video.tab is tab:
            self.video.gone()

    def _kept_tabs(self) -> List[dict]:
        """Its tabs as its row keeps them (`browser`.tabs): each one's address, title and own id (Tab.id: a link to it
        stays its own, TAB_FORM), and its icon."""
        with self.lock:
            return [{"url": t.url, "title": t.title, "id": t.id, **({"icon": t.icon} if t.icon else {})}
                    for t in self.tabs]

    def tab_index(self, tid: str) -> int:
        """The place (from 0) of its tab whose id is `tid` (Tab.id: a link's, TAB_FORM) -- its tabs opened again first
        if they are not (asleep, or its Chrome stopped: their ids kept, `live`); BrowserError: none such open."""
        with self.lock:
            asleep = not self.tabs
        if asleep:
            self.live()
        with self.lock:
            i = next((n for n, t in enumerate(self.tabs) if t.id == tid), None)
        if i is None:
            raise BrowserError(f"that tab ({tid}) is closed", 404)
        return i

    def _tab_of(self, session: Optional[str] = None, target: Optional[str] = None) -> Optional[Tab]:
        with self.lock:
            for t in self.tabs:
                if (session and t.session == session) or (target and t.target == target):
                    return t
        return None

    # -- what Chrome says

    def event(self, method: str, params: dict, session: Optional[str]) -> None:
        if method == "Page.screencastFrame":
            return self._frame(params, session)
        if method == "App.escape":                       # the user's Esc on the ag app's page, ours (`_draw_cues`)
            return self.chrome.later(self._escape)
        if method == "App.findBar":                      # "Find in page..." in the app's own menu on its page
            tab = self._tab_of(target=params.get("targetId"))
            return self._find_bar(tab) if tab is not None else None
        if method == "App.key":                          # a browser's key pressed on the ag app's page
            tab, key = self._tab_of(target=params.get("targetId")), str(params.get("key") or "")
            return self.chrome.later(lambda: self.browser_key(key, tab)) if tab is not None else None
        if method == "Runtime.bindingCalled" and session is not None and session == self.video.session:
            if params.get("name") == browser_video.BINDING:
                self._chunk(self.video.got(str(params.get("payload") or "")))
            return
        if method in ("Target.attachedToTarget", "Target.detachedFromTarget") and session is not None:
            return self._attached(method, params, session)
        if method.startswith("Target."):
            return self._target_event(method, params)
        tab = self._tab_of(session=session)
        if tab is None:
            if (method in DESIGN_EVENTS or method == "Overlay.inspectNodeRequested") and session:   # in a frame of
                with self.lock:                                                                      # another site
                    tab = next((t for t in self.tabs if session in t.frames.values()), None)
                if tab is not None and method == "Overlay.inspectNodeRequested":   # the user's Pick, clicked there
                    node = params.get("backendNodeId")
                    self.chrome.later(lambda: self._picked(node=node, session=session))
                elif tab is not None:
                    self._design_event(tab, method, params, session)   # design mode there (`_design_event`)
            return
        if method in DESIGN_EVENTS:
            self._design_event(tab, method, params, session)
        if method.startswith("Network."):                # its page's requests, as an idle wait waits on them
            return tab.network(method, params)
        frame = params.get("frame") or {}
        if method == "Page.frameStartedLoading" and params.get("frameId") == tab.target:
            tab.loading, tab.starts = True, tab.starts + 1
            self._publish()
        elif method == "Page.frameStoppedLoading" and params.get("frameId") == tab.target:
            tab.loading, tab.loads = False, tab.loads + 1
            self._publish()
            if tab.scroll is not None and tab.starts > tab.scroll_from:   # opened again (`_wake`): where it was
                x, y = tab.scroll
                tab.scroll = None
                cdp = self.chrome.conn
                if cdp is not None:
                    cdp.post("Runtime.evaluate", {"expression": f"scrollTo({x:.0f}, {y:.0f})"}, tab.session)
            self.chrome.later(lambda: self._retitle(tab))
            self.chrome.later(lambda: self._look(tab))
        elif method == "Page.domContentEventFired":
            self.chrome.later(lambda: self._retitle(tab))
        elif method == "Page.frameNavigated" and not frame.get("parentId"):
            url = frame.get("url", "") + frame.get("urlFragment", "")
            with self.lock:                              # what the page it had showed went with it
                tab.tip = tab.popup = tab.chooser = None
            self._visited(tab, url)
            if url != tab.url:
                tab.url = url
                self._forget_refs(tab.target)
                if self.video.failed_on is tab:          # its video failed on the page it had: worth trying again
                    self.video.retry()
                    self.chrome.later(self._recast)
                with self.lock:
                    shown = bool(self.tabs) and self.tabs[self.active] is tab
                if shown and not self._acting_now():
                    self.note(f"the page went to {url}")
            self._design_left(tab)
            self._publish()
            self._save()
            self.chrome.later(lambda: self._look(tab, icon=False))   # (its icon once the page is there: loaded)
        elif (method == "Page.windowOpen" and params.get("userGesture")) or (
                method == "Page.frameRequestedNavigation" and params.get("disposition") in ("newTab", "newWindow")):
            if method == "Page.windowOpen" and popup_window(params.get("windowFeatures")):
                with self.lock:                          # a popup window, asked for: its tab, once adopted, `windowed`
                    self.popup_asked = time.time()
            self._asked_for(params.get("url") or "")     # window.open, target=_blank; a link Cmd/Ctrl/middle-clicked
        elif method == "Page.navigatedWithinDocument" and params.get("frameId") == tab.target:
            tab.url = params.get("url", tab.url)
            self._visited(tab, tab.url)
            self._publish()
            self._save()
            self.chrome.later(lambda: self._retitle(tab))
            self.chrome.later(lambda: self._look(tab, icon=False))
        elif method == "Page.javascriptDialogOpening":
            tab.dialog = {"type": params.get("type"), "message": params.get("message", ""),
                          "default": params.get("defaultPrompt", "")}
            self._publish()
        elif method == "Page.javascriptDialogClosed":
            tab.dialog = None
            self._publish()
        elif method == "Runtime.bindingCalled" and params.get("name") == UI_BINDING:
            self._ui(tab, params)
        elif method == "Runtime.bindingCalled" and params.get("name") == CUES_BINDING:
            self._cue_said(tab, params)
        elif method == "Runtime.executionContextCreated":
            c = params.get("context") or {}
            if c.get("name") == UI_WORLD and (c.get("auxData") or {}).get("frameId") == tab.target:
                tab.ui_ctx = c.get("id")
            if c.get("name") == CUES_WORLD and (c.get("auxData") or {}).get("frameId") == tab.target:
                tab.cue_ctx, tab.cues_sent = c.get("id"), ""
                self.chrome.later(self._publish)         # a new page: its marks as they are now (`_draw_cues`)
        elif method == "Runtime.executionContextsCleared":
            tab.ui_ctx = tab.cue_ctx = None
        elif method == "Overlay.inspectNodeRequested":   # the user's Pick, clicked (`set_mode`)
            node = params.get("backendNodeId")
            self.chrome.later(lambda: self._picked(node=node, session=session))
        elif method == "Page.fileChooserOpened":
            self.chrome.later(lambda: self._chooser(tab, params))
        elif method == "Runtime.consoleAPICalled":
            text = " ".join(_remote_text(a) for a in params.get("args") or [])
            tab.console.append(f"[{params.get('type', 'log')}] {text}"[:2000])
        elif method == "Runtime.exceptionThrown":
            d = params.get("exceptionDetails") or {}
            text = (d.get("exception") or {}).get("description") or d.get("text") or "an exception"
            tab.console.append(f"[exception] {text}"[:2000])
        elif method == "Log.entryAdded":
            e = params.get("entry") or {}
            tab.console.append(f"[{e.get('level', 'log')}] {e.get('text', '')}{' ' + e['url'] if e.get('url') else ''}"[:2000])

    def _attached(self, method: str, params: dict, session: str) -> None:
        """A frame of another site in one of its tabs' pages (an out-of-process iframe, attached as it comes: Target.
        setAutoAttach), or a frame in one -- kept by its tab (`Tab.frames`), its session the Browser's, so its elements
        are outlined and acted on through it -- or gone."""
        info = params.get("targetInfo") or {}
        sid = str(params.get("sessionId") or "")
        if method == "Target.detachedFromTarget":
            with self.lock:
                for t in self.tabs:
                    for fid, s in list(t.frames.items()):
                        if s == sid:
                            del t.frames[fid]
            self.browsers.owner.pop(sid, None)
            return
        if info.get("type") != "iframe" or not sid:
            return
        with self.lock:
            tab = next((t for t in self.tabs if t.session == session or session in t.frames.values()), None)
            if tab is not None:
                tab.frames[str(info.get("targetId") or "")] = sid
        if tab is None:
            return
        self.browsers.owner[sid] = self.key
        cdp = self.chrome.cdp()                          # (its own frames of other sites: attached too, later --
        self.chrome.later(lambda: _quietly(lambda: cdp.call("Target.setAutoAttach", FRAMES_ATTACHED, sid)))   # not on
                                                         # the thread Chrome's events come on)

    def frame_tab(self, target: str) -> Optional["FrameTab"]:
        """The frame of another site whose target is `target`, in one of its tabs, as the tools act on it -- None if
        it is in none (gone)."""
        with self.lock:
            tab = next((t for t in self.tabs if target in t.frames), None)
            sid = tab.frames.get(target) if tab is not None else None
            owner = self.frame_owner.get(target)
        return FrameTab(tab, target, sid, owner) if tab is not None and sid else None

    def offset(self, cdp: "Cdp", tab: Any) -> Tuple[float, float]:
        """Where a frame of another site's point (0, 0) is on the page as shown -- its iframe element's content box, in
        the frame it is in, as far up as the page; (0, 0) for a tab's own page."""
        x = y = 0.0
        for _ in range(FRAMES_DEEP + 1):
            owner = getattr(tab, "owner", None)
            if owner is None:
                break
            parent = self._tab_of(target=owner[0]) or self.frame_tab(owner[0])
            if parent is None:
                break
            try:
                q = cdp.call("DOM.getContentQuads", {"backendNodeId": owner[1]}, parent.session,
                             timeout=EXPECT_WAIT).get("quads") or []
            except BrowserError:
                q = []
            if not q:
                break
            x, y, tab = x + min(q[0][0::2]), y + min(q[0][1::2]), parent
        return x, y

    def view_of(self, target: str) -> Any:
        """The tab shown, or a frame of another site in it, whose target is `target` -- None for another (a tab not
        shown, or gone)."""
        with self.lock:
            shown = self.tabs[self.active] if self.tabs else None
        if shown is None:
            return None
        if shown.target == target:
            return shown
        ft = self.frame_tab(target)
        return ft if ft is not None and ft.tab is shown else None

    def _target_event(self, method: str, params: dict) -> None:
        info = params.get("targetInfo") or {}
        if method == "Target.targetInfoChanged":
            tab = self._tab_of(target=info.get("targetId"))
            if tab is not None and self._sounds(tab, info):
                self._publish()
            if tab is not None and (tab.title != info.get("title") or tab.url != info.get("url")):
                tab.title, tab.url = info.get("title") or "", info.get("url") or tab.url
                self._publish()
                self._save()
                url, title = tab.url, tab.title          # (its page's own, together: `_retitle` may come too late)
                self.chrome.later(lambda: in_db(lambda conn: visited.retitle(conn, url, title)))
        elif method == "Target.targetDestroyed":
            if params.get("targetId") and params.get("targetId") == self.video.target:
                self.video.gone()
                self.chrome.later(self._recast)
            self._dropped(params.get("targetId"))
        elif method == "Target.targetCreated" and info.get("type") == "page":
            opener = info.get("openerId")
            if opener and self._tab_of(target=opener) is not None and self._tab_of(target=info["targetId"]) is None:
                self.adopt(info, select=True)             # a window its page opened: shown, as Chrome shows it

    def adopt(self, info: dict, select: bool) -> None:
        """A tab Chrome opened for this Browser -- a window its page opened (shown), or a link a click opened in a
        new tab (Cmd+click, a middle click: kept behind, as Chrome keeps it) -- one of its tabs. One its page asked for
        is counted off (`asked`) once it is among them, not before: an action that opened it (`_after`) waits for it
        so, however long Chrome's chores take."""
        with self.lock:                                  # what was asked for, opened by Chrome
            mine = next((e for e in self.pending if e["url"] == info.get("url")), self.pending[0] if self.pending else None)
            if mine is not None:
                self.pending.remove(mine)

        def adopt():
            try:
                cdp = self.chrome.cdp()
                tab = self._open(cdp, info.get("url") or "", select=select, target=info["targetId"])
                with self.lock:                          # in a popup window: no video for it (browser_video.in_popup)
                    if time.time() - self.popup_asked < OPENED_BY_CLICK:
                        tab.windowed, self.popup_asked = True, 0.0
                self._retitle(tab)                       # its page as it is now: it may have moved on unseen
                if not self._acting_now():               # the user's doing, not the agent's
                    self.note(f"a new tab opened{'' if select else ' behind'}: {tab.url or 'blank'}")
                else:
                    tab.agent = True
                self._recast()
                self._publish()
                self._save()
            except BrowserError:
                pass
            finally:
                if mine is not None:
                    with self.lock:
                        self.asked -= 1
        self.chrome.later(adopt)

    def _look(self, tab: Tab, icon: bool = True) -> None:
        """What the tab strip and bar show of the tab that its page says: whether it can go back or forward (its
        history), and, `icon`, its site's icon -- the page's own <link rel=icon>, else its site's /favicon.ico (Chrome
        tells neither: asked of the page once it has loaded, or moved within itself)."""
        cdp = self.chrome.conn
        if cdp is None or not cdp.alive or tab.unloaded:
            return
        changed = False
        try:
            hist = cdp.call("Page.getNavigationHistory", {}, tab.session, timeout=5)
            i, n = int(hist.get("currentIndex", 0)), len(hist.get("entries") or [])
            if (tab.back, tab.fwd) != (i > 0, i < n - 1):
                tab.back, tab.fwd, changed = i > 0, i < n - 1, True
        except (BrowserError, ValueError, TypeError):
            pass
        if icon:
            try:
                got = cdp.call("Runtime.evaluate", {"expression": ICON_JS, "returnByValue": True}, tab.session, timeout=5)
                value = (got.get("result") or {}).get("value")
                found = value if isinstance(value, str) and len(value) <= ICON_MAX \
                    and re.match(r"(?i)(https?:|data:image/)", value) else ""
                if found != tab.icon:
                    tab.icon, changed = found, True
            except BrowserError:
                pass
        if changed:
            self._publish()

    @staticmethod
    def _sounds(tab: Tab, info: dict) -> bool:
        """In the ag app, what its page says of itself beyond Chrome's (frontend/desktop/src/browsers.ts `info`): whether it
        plays sound, is muted, and its zoom. Whether any changed."""
        was = (tab.audible, tab.muted, tab.zoom)
        if isinstance(info.get("audible"), bool):
            tab.audible = info["audible"]
        if isinstance(info.get("muted"), bool):
            tab.muted = info["muted"]
        if isinstance(info.get("zoom"), (int, float)) and 0.1 <= info["zoom"] <= 10:
            tab.zoom = round(float(info["zoom"]), 3)
        return (tab.audible, tab.muted, tab.zoom) != was

    def _retitle(self, tab: Tab) -> None:
        """The tab's title, as its page has it now (Chrome tells no change of it)."""
        cdp = self.chrome.conn
        if cdp is None or not cdp.alive or tab.unloaded:
            return
        try:
            info = cdp.call("Target.getTargetInfo", {"targetId": tab.target}, timeout=5)["targetInfo"]
        except (BrowserError, KeyError):
            return
        url = info.get("url") or tab.url
        if self._sounds(tab, info):
            self._publish()
        if info.get("title") != tab.title or url != tab.url:
            tab.title, tab.url = info.get("title") or "", url
            self._publish()
            self._save()
            title = tab.title
            self.chrome.later(lambda: in_db(lambda conn: visited.retitle(conn, url, title)))

    def _visited(self, tab: Tab, url: str) -> None:
        """`url` opened in `tab` (its page loaded, or moved there itself: history.pushState), kept for the address
        bar's suggestions (visited.py) -- unless it is the page kept last, or a part of it (a reload; #below): typed, if
        the user opened a page from the address bar in that tab in the last TYPED_WAIT seconds. Its title comes once it
        has one (`_retitle`). (Not from tab.url: Target.targetInfoChanged may have set it already.)"""
        if urllib.parse.urldefrag(url)[0] == urllib.parse.urldefrag(tab.visited)[0]:
            return
        tab.visited = url
        with self.lock:
            typed_in = self.typed_in
            typed = bool(typed_in and typed_in[0] == tab.target and time.time() - typed_in[1] < TYPED_WAIT)
            if typed:
                self.typed_in = None
        self.chrome.later(lambda: in_db(lambda conn: visited.visit(conn, url, typed=typed)))

    def _dropped(self, target: Optional[str]) -> None:
        """A tab's page gone, other than put to sleep here (`_unload`: its tab's target "" by then). Closed with its
        tab (`close_tab`: the user's, the agent's), or a popup window a page opened, done (a sign-in's: window.close):
        the tab goes with it, as in Chrome. Any other page that ended by itself -- closed by its own script, by the page
        that opened it, or with that page (Electron's way in the ag app, before frontend/desktop's `outlivesOpener`) --
        its tab kept, asleep as an unloaded one is (`_asleep`), to load again at its address as it is shown or used: a
        tab leaves only when someone closes it. One whose page, opened again so, ends by itself again within ENDED_SOON
        closes itself: let go."""
        now = time.time()
        with self.lock:
            gone = next((t for t in self.tabs if target and t.target == target), None)
            if gone is None:
                return
            again = bool(gone.ended_at) and gone.paged_at >= gone.ended_at and now - gone.paged_at < ENDED_SOON
            kept = not (gone.closing or gone.windowed or again)
            if kept:
                was = self._asleep(gone)
                gone.ended_at = now
                i = self.tabs.index(gone)
        if not kept:
            self._drop(gone)
            return
        self._let_go(gone, *was)
        self.note(f"tab {i + 1}'s page closed by itself, its tab kept, to load again as it is shown: "
                  f"{gone.title or gone.url or 'blank'}")
        self.chrome.later(self._recast)
        self._publish()
        self._save()

    def _drop(self, gone: Tab) -> None:
        """A tab gone from its tabs: its page closed, or the tab closed while unloaded."""
        with self.lock:
            if gone not in self.tabs:
                return
            i = self.tabs.index(gone)
            self.tabs.pop(i)
            if self.active >= len(self.tabs):
                self.active = max(0, len(self.tabs) - 1)
            elif i < self.active:
                self.active -= 1
            if gone.session and self.casting == gone.session:
                self.casting = None
        if gone.target:
            self._forget_refs(gone.target)
        self.chrome.later(self._recast)
        self._publish()
        self._save()

    def chrome_gone(self) -> None:
        """The Chrome stopped: the tabs are gone, their pages kept, to open again on next use."""
        kept = self._kept_tabs()
        with self.lock:
            if self.tabs:
                self.saved = kept
                self.saved_active = self.active
            self.tabs, self.casting, self.refs, self.ref_of = [], None, {}, {}
        self.video.gone()
        self._publish()

    def sleep(self) -> None:
        """Put to sleep, its task closed (backend.py's `sleep`): its pages kept -- written at once -- and its tabs
        closed in the Chrome, as when the Chrome stops (`chrome_gone`): opened again, as they were, on its next use
        (`live`). The Chrome, once no Browser has been used for IDLE_STOP, stops by itself."""
        kept = self._kept_tabs()
        with self.lock:
            tabs = [t for t in self.tabs if not t.unloaded]
            if self.tabs:
                self.saved = kept
                self.saved_active = self.active
            saved, active = list(self.saved), self.saved_active
            self.tabs, self.casting, self.refs, self.ref_of = [], None, {}, {}
        if saved:
            conn = _db()
            try:
                conn.execute("UPDATE browser SET tabs = ?, active = ? WHERE key = ?", (json.dumps(saved), active, self.key))
            finally:
                conn.close()
        cdp = self.chrome.conn
        for t in tabs if cdp is not None else []:
            try:
                cdp.post("Target.closeTarget", {"targetId": t.target})
            except Exception:  # noqa: BLE001 - gone already: closed all the same
                pass
        self.video.gone()
        self._publish()

    # -- what the page sees

    def join(self, video: bool = False, page: str = "", visible: bool = True, native: bool = False) -> Viewer:
        """A page showing it (until `leave`): `video`, the page can decode video (video.py); `page`, its id,
        `visible`, whether it is shown (`watch`); `native`, the ag app's page, which shows the tab's own native page
        over its view and wants no frames."""
        v = Viewer(video, page, visible, native)
        with self.lock:
            self.viewers.append(v)
            frame = self.frame
        v.give(state=self.state(), frame=frame)

        def start():
            try:
                self.live()
                self._recast()
                if video:
                    self.video.key()                     # the capture running already: a key frame to start it on
            except BrowserError as exc:
                with self.lock:
                    self.error = str(exc)
                self._publish()
        self.chrome.later(start)
        return v

    def leave(self, v: Viewer) -> None:
        v.close()
        with self.lock:
            if v in self.viewers:
                self.viewers.remove(v)
        self.chrome.later(self._recast)

    def _recast(self) -> None:
        """While a page watches, the active tab's screen at the view's size: as video where it can be (the platform's
        own Chrome, a page that decodes it: video.py), as the screencast's frames until it comes and for any
        other page; off otherwise."""
        with self.lock:
            wake = bool(self.tabs) and self.tabs[self.active].unloaded and any(v.visible for v in self.viewers)
        if wake:                                         # (the tab in front shown, unloaded: opened again)
            self.chrome.later(self._wake_shown)
        cdp = self.chrome.conn
        if cdp is None or not cdp.alive:
            return
        with self.lock:
            framed = [v for v in self.viewers if not v.native]   # the ag app's pages show the tab itself
            shown = self.tabs[self.active] if framed and self.tabs and not self.tabs[self.active].unloaded else None
            some_video = any(v.video for v in framed)
            all_video = bool(framed) and all(v.video for v in framed)
            w, h, dpr = self.viewport
        if shown is not None and some_video and cdp.mode == "own" and video_on() and self.video.usable(shown):
            self.video.follow(cdp, shown, (w, h, dpr))
        else:
            self.video.stop()
        with self.lock:
            want = shown if not (all_video and self.video.ok and self.video.tab is shown) else None
            w, h, dpr = self.viewport
            if time.time() < self.quick_until:           # the user scrolling or dragging: quick frames, not sharp ones
                dpr = min(dpr, QUICK_SCALE)
            size = (int(w * dpr), int(h * dpr))
            old = None if self.casting is None else self._tab_of(session=self.casting)
            if want is not None and old is want and want.cast == size:
                return
            self.casting = want.session if want is not None else None
        if old is not None and (old is not want or old.cast != size):
            try:
                cdp.call("Page.stopScreencast", {}, old.session)
            except BrowserError:
                pass
            old.cast = None
        if want is not None:
            try:
                cdp.call("Page.startScreencast", {"format": "jpeg", "quality": QUALITY, "maxWidth": size[0],
                                                  "maxHeight": size[1], "everyNthFrame": 1}, want.session)
                want.cast = size
            except BrowserError:
                pass

    def _frame(self, params: dict, session: Optional[str]) -> None:
        cdp = self.chrome.conn
        if cdp is not None:
            cdp.post("Page.screencastFrameAck", {"sessionId": params.get("sessionId")}, session)
        if session != self.casting:
            return
        meta = params.get("metadata") or {}
        with self.lock:
            self.seq += 1
            self.frame = {"data": _bytes(params.get("data")), "w": meta.get("deviceWidth"), "h": meta.get("deviceHeight"),
                          "seq": self.seq}
            viewers, frame = list(self.viewers), self.frame
        for v in viewers:
            v.give(frame=frame)

    def _video_changed(self) -> None:
        """The video came, or stopped: the screencast stopped or started again, the pages told."""
        self._recast()
        self._publish()

    def _chunk(self, chunk: Optional[dict]) -> None:
        if chunk is None:
            return
        with self.lock:
            self.vseq += 1
            chunk["seq"] = self.vseq
            viewers = [v for v in self.viewers if v.video]
        if not all([v.give(chunk=chunk) for v in viewers]):
            self.video.key()                             # a page fell behind: a key frame to start it again

    def watched(self) -> bool:
        with self.lock:
            return bool(self.viewers)

    def state(self) -> dict:
        downloads = self._downloads_shown()
        watches = self.browsers.watches_of(self.key)     # (what the agent waits on the user for: `Browsers._watch`)
        with self.lock:
            acting = {"label": self.doing, "box": self.acting.get("box"), "tool": self.doing_tool, "cue": self.doing_cue} \
                if self.acting and not self.acting_until and self.doing else None   # while it acts (`shown`: after)
            tab = self.tabs[self.active] if self.tabs else None
            return {"tabs": [{"id": t.id, "title": t.title, "url": t.url, "loading": t.loading, "target": t.target,
                              "icon": t.icon,
                              "back": t.back, "fwd": t.fwd, "agent": t.agent, "audible": t.audible, "muted": t.muted,
                              "zoom": t.zoom, "unloaded": t.unloaded} for t in self.tabs],
                    "active": self.active, "closed": len(self.closed), "address": self.address_asked, "picks": [{"id": p["id"], "label": p["label"]} for p in self.picks],
                    "acting": acting, "dialog": tab.dialog if tab else None, "error": self.error,
                    "actions": [{k: a[k] for k in ("i", "at", "ok", "text", "box", "detail")} for a in self.shown],
                    "next": self.next, "playing": bool(self.playing), "halted": self.halt.is_set(),
                    "picking": self.picking,
                    "design": {"on": self.designing, "sent": sum(1 for c in self.design_changes if c["sent"]),
                               "in": max(0, math.ceil(self.design_at - time.time())) if self.design_at else 0,
                               "selected": (tab.design_sel or {}).get("label", "") if tab else "",
                               "pending": [{"id": c["id"], "label": c["label"], "what": browser_design.what(c)}
                                           for c in self.design_changes if not c["sent"]]},
                    "reading": self.doing if self.doing_tool in READS else "",
                    "running": self.chrome.running(), "viewport": list(self.viewport[:2]),
                    "chrome": self.chrome.which(), "allow": self.chrome.status == "allow", "video": self.video.ok,
                    "video_off": "" if self.video.ok else self.video.why,
                    "cursor": tab.cursor if tab else "", "tip": tab.tip if tab else None,
                    "popup": {k: v for k, v in tab.popup.items() if k != "ctx"} if tab and tab.popup else None,
                    "chooser": {k: v for k, v in tab.chooser.items() if k != "node"} if tab and tab.chooser else None,
                    "downloads": downloads, "watches": watches,
                    "asks": [{k: a[k] for k in ("n", "site", "who", "what")} for a in self.asks]}

    def _publish(self) -> None:
        """Its state given each page showing it, and drawn in the ag app's page (`_draw_cues`) whether one does or not:
        the user may come back to it after the agent's action is over. By one thread at a time, each time from the
        state as it is then -- the agent's thread and Chrome's both publish, and a state read earlier, given after a
        later one, would stay: the agent's marks over a page it is done with."""
        with self.publish_lock:
            self.publish_due = True
            if self.publishing:
                return                                   # (the thread publishing reads it again, after)
            self.publishing = True
        while True:
            with self.publish_lock:
                if not self.publish_due:
                    self.publishing = False
                    return
                self.publish_due = False
            try:
                with self.lock:
                    viewers = list(self.viewers)
                cdp = self.chrome.conn
                if viewers or (cdp is not None and cdp.mode == "app"):
                    s = self.state()
                    for v in viewers:
                        v.give(state=s)
                    self._draw_cues(s)
                self._design_push()
                self._say_title()
            except BaseException:
                with self.publish_lock:
                    self.publishing = False
                raise

    def shows(self) -> Tuple[str, str]:
        """What it shows now, in a few words: the page of the tab shown -- (its title, its address: scheme, a leading
        www., what follows ? or #, and a trailing / left out) -- or, its tabs not open (asleep, or not opened again
        since its Chrome stopped), of the one it keeps as shown. A page with no title of its own: (its address, "");
        none, or a blank one: ("", "")."""
        with self.lock:
            if self.tabs:
                tab = self.tabs[self.active] if 0 <= self.active < len(self.tabs) else None
                title, url = (tab.title, tab.url) if tab is not None else ("", "")
            else:
                kept = self.saved[self.saved_active] if 0 <= self.saved_active < len(self.saved) else {}
                title, url = str(kept.get("title") or ""), str(kept.get("url") or "")
        url = "" if url in ("", "about:blank") else url
        address = re.sub(r"^[a-z][a-z0-9+.-]*://(www\.)?", "", re.split(r"[?#]", url)[0], flags=re.I).rstrip("/")
        title = title.strip()
        if not title or title == url or title == address:
            return address, ""
        return title, address

    def _say_title(self) -> None:
        """What it shows told Lighthouse as it changes (`Browsers.titled`: its title and address), on the chores
        thread: a publish never waits for the platform's answer, and the latest is told last (the chores run in
        turn)."""
        say = self.browsers.titled
        if say is None:
            return
        now = self.shows()
        with self.publish_lock:
            if now == self.title_said:
                return
            self.title_said = now
        key = self.key
        self.chrome.later(lambda: say(key, *now))

    def _save(self) -> None:
        """Its tabs' pages kept, for after the Chrome stopped: at most every second."""
        with self.lock:
            if self.saving:
                return
            self.saving = True

        def save():
            time.sleep(1.0)
            tabs = self._kept_tabs()
            with self.lock:
                self.saving = False
                active = self.active
            if not tabs:
                return
            conn = _db()
            try:
                conn.execute("UPDATE browser SET tabs = ?, active = ? WHERE key = ?", (json.dumps(tabs), active, self.key))
            finally:
                conn.close()
        threading.Thread(target=save, name="ag-browser-save", daemon=True).start()

    def resize(self, width: int, height: int, dpr: float) -> None:
        w, h = max(200, min(int(width), 3840)), max(150, min(int(height), 2400))
        dpr = max(1.0, min(float(dpr or 1), 2.0))
        with self.lock:
            if (w, h, dpr) == self.viewport:
                return
            self.viewport = (w, h, dpr)
            tabs = [t for t in self.tabs if not t.unloaded]   # (one unloaded: sized as it opens again, `_ready`)
        cdp = self.chrome.conn
        if cdp is not None and cdp.alive:
            for t in tabs:
                self._size(cdp, t)
        self.chrome.later(self._recast)                  # (its video started again at the size: not on this thread)
        self._publish()

    # -- what Chrome would show itself, the view draws (module doc; UI_JS)

    def _ui(self, tab: Tab, params: dict) -> None:
        """A report of UI_JS's, from a page of `tab`: the pointer's shape; a tooltip shown or gone; a drop-down's list,
        a date or color picker, the right-click menu or the find bar asked for -- its `popup`, numbered (`ui_n`: the
        view opens each once), with the world it came from, to answer in (`choose`)."""
        try:
            m = json.loads(str(params.get("payload") or ""))
        except ValueError:
            return
        if not isinstance(m, dict):
            return
        k = m.get("k")
        with self.lock:
            if k == "cursor":
                c = _cursor(m.get("c"))
                if c == tab.cursor:
                    return
                tab.cursor = c
            elif k == "tip":
                text = str(m.get("text") or "")[:1000]
                tab.tip = {"text": text, "at": _point(m.get("at"))} if text.strip() else None
            elif k in ("select", "picker", "menu", "find", "suggest"):
                self.ui_n += 1
                tab.popup = {"n": self.ui_n, "k": k, "ctx": params.get("executionContextId"), **_popup(k, m)}
            else:
                return
        self._publish()

    @_users
    def choose(self, n: int, index: Optional[int] = None, value: Optional[str] = None) -> None:
        """What the user chose in the drop-down's list or the picker `n` (`_ui`), shown by the view: set in the page,
        its `input` and `change` sent, as if chosen there."""
        with self.lock:
            tab = next((t for t in self.tabs if t.popup and t.popup["n"] == n
                        and t.popup["k"] in ("select", "picker", "suggest")), None)
            p = dict(tab.popup) if tab is not None else None
        if tab is None or p is None:
            raise BrowserError("that list is gone: the page changed", 409)
        name = f' "{p["name"]}"' if p.get("name") else ""
        if p["k"] == "select":
            if index is None or not 0 <= index < len(p["options"]):
                raise BrowserError("no such option")
            what, said = index, f'chose "{p["options"][index]["t"]}" in drop-down{name}'
        elif p["k"] == "suggest":
            if index is None or not 0 <= index < len(p["options"]):
                raise BrowserError("no such suggestion")
            what = p["options"][index]["t"]
            said = f'chose the suggestion "{what}" for field{name}'
        else:
            if value is None:
                raise BrowserError("a value, please")
            what, said = str(value)[:100], f"set {p['type']} field{name} to {str(value)[:100]}"
        got = self.live().call("Runtime.evaluate", {"expression": f"__lighthouseUI.choose({json.dumps(what)})",
                                                    "contextId": p["ctx"], "returnByValue": True}, tab.session)
        if not (got.get("result") or {}).get("value"):
            raise BrowserError("that field is gone from the page", 409)
        self.note(said)

    def find(self, q: str, back: bool = False, again: bool = False) -> dict:
        """`q` found on the page shown, as Chrome's find bar finds it -- the first, else (`again`) the next or the one
        before (`back`), selected and scrolled to: {count, index} (index -1: not found, or not one it can place)."""
        cdp = self.live()
        tab = self.tab()
        if cdp.mode == "app":                            # the native page's own find (Chrome's): none, ends it
            got = cdp.call("App.find", {"targetId": tab.target, "q": str(q)[:500], "back": bool(back),
                                        "again": bool(again)})
            return {"count": int(got.get("count") or 0), "index": int(got.get("index", -1))}
        if tab.ui_ctx is None:
            raise BrowserError("the page is not ready yet", 409)
        args = ", ".join(json.dumps(a) for a in (str(q)[:500], bool(back), bool(again)))
        got = cdp.call("Runtime.evaluate", {"expression": f"__lighthouseUI.find({args})", "contextId": tab.ui_ctx,
                                            "returnByValue": True}, tab.session)
        v = (got.get("result") or {}).get("value")
        v = v if isinstance(v, dict) else {}
        return {"count": int(v.get("count") or 0), "index": int(v.get("index", -1))}

    def _chooser(self, tab: Tab, params: dict) -> None:
        """The page opened a file chooser (Page.fileChooserOpened: Chrome shows none, the platform taking it): for the
        view to open the user's own (`chosen`), and the agent to hear of (`_after`)."""
        node, accept = params.get("backendNodeId"), ""
        if node:
            try:
                attrs = self.chrome.cdp().call("DOM.describeNode", {"backendNodeId": node},
                                               tab.session)["node"].get("attributes") or []
                accept = next((attrs[i + 1] for i in range(0, len(attrs) - 1, 2) if attrs[i] == "accept"), "")
            except (BrowserError, KeyError):
                pass
        with self.lock:
            self.ui_n += 1
            tab.chooser = {"n": self.ui_n, "mode": "multiple" if params.get("mode") == "selectMultiple" else "single",
                           "accept": str(accept)[:500], "node": node}
        self._publish()

    def upload(self, name: str, data: str) -> str:
        """A file the user gives a page -- for its file chooser, or dropped on it -- sent by the view (base64): kept in
        uploads_dir for UPLOAD_KEEP (the page reads it when it sends it) -> its id, for `chosen` and `drop`."""
        raw = base64.b64decode(data or "", validate=True)
        if len(raw) > MAX_UPLOAD:
            raise BrowserError(f"the file is larger than {MAX_UPLOAD // 1_000_000} MB", 413)
        base = re.sub(r"[\x00-\x1f/\\]", "_", os.path.basename(str(name or "").replace("\\", "/")).strip())[:200]
        _sweep_uploads()
        fid = secrets.token_hex(8)
        folder = os.path.join(uploads_dir(), fid)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, base if base not in ("", ".", "..") else "file")
        with open(path, "wb") as f:
            f.write(raw)
        with self.lock:
            self.uploads[fid] = path
        return fid

    def _uploaded(self, ids: list) -> List[str]:
        with self.lock:
            paths = [self.uploads[i] for i in ids if isinstance(i, str) and i in self.uploads]
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            raise BrowserError("those files are gone: give them again", 409)
        return paths

    @_users
    def chosen(self, n: int, ids: Optional[list]) -> int:
        """The files the user chose for the page's file chooser `n` (sent first: `upload`), given to it; none: it is
        closed, unanswered -> how many it got."""
        with self.lock:
            tab = next((t for t in self.tabs if t.chooser and t.chooser["n"] == n), None)
            if tab is None:
                raise BrowserError("the page's file chooser is gone", 409)
            c = tab.chooser
        if not ids:
            with self.lock:
                tab.chooser = None
            self._publish()
            return 0
        paths = self._uploaded(ids)
        if c.get("node") is None:
            raise BrowserError("the page asked for files in a way the platform can't answer")
        paths = paths if c["mode"] == "multiple" else paths[:1]
        self.live().call("DOM.setFileInputFiles", {"files": paths, "backendNodeId": c["node"]}, tab.session)
        with self.lock:
            tab.chooser = None
        self._publish()
        self.note("gave the page " + _files_said(paths))
        return len(paths)

    @_users
    def drop(self, x: float, y: float, ids: list) -> int:
        """Files the user dropped on the view (sent first: `upload`), dropped on the page there, as from the desktop."""
        paths = self._uploaded(ids)
        cdp = self.live()
        tab = self.tab()
        data = {"items": [], "files": paths, "dragOperationsMask": 1}
        for kind in ("dragEnter", "dragOver", "drop"):
            cdp.call("Input.dispatchDragEvent", {"type": kind, "x": x, "y": y, "data": data, "modifiers": 0},
                     tab.session)
        self.note(f"dropped {_files_said(paths)} on the page")
        return len(paths)

    # -- its downloads: the bar's list (`downloads` in its state), kept in the app's database

    def download_begun(self, guid: str, name: str, url: str) -> None:
        """A download begun from one of its tabs (or from none: each Browser is told it): listed, running -- the agent's
        if it came of its action (`_acting_now`), else the user's -- and kept, the latest DOWNLOADS_KEPT."""
        with self.lock:
            if any(d["guid"] == guid for d in self.downloads):
                return
            page = self.tabs[self.active].url if self.tabs else ""
        d = {"guid": guid, "name": name, "path": "", "url": url[:2000], "site": _download_site(url, page),
             "by": "agent" if self._acting_now() else "user", "state": "running", "received": 0, "total": 0,
             "started": time.time(), "ended": None, "seen": 0}
        n = _kept(lambda c: c.execute(
            "INSERT OR IGNORE INTO downloads (key, guid, name, url, site, by, started) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (self.key, guid, name, d["url"], d["site"], d["by"], d["started"])).lastrowid)
        with self.lock:
            d["n"] = max(n or 0, max((x["n"] for x in self.downloads), default=0) + 1)   # (no database: in memory)
            self.downloads.append(d)
            dropped = self.downloads[:-DOWNLOADS_KEPT]
            del self.downloads[:-DOWNLOADS_KEPT]
            first = self.downloads[0]["n"]
        if dropped:
            _kept(lambda c: c.execute("DELETE FROM downloads WHERE key = ? AND n < ?", (self.key, first)))
        self._publish()

    def page_saved(self, path: str, url: str) -> None:
        """A page its agent saved (`save`) listed among its downloads, done: the agent's, the user seeing it there --
        not told the agent again, whose result says it."""
        name, size, now = os.path.basename(path), os.path.getsize(path), time.time()
        with self.lock:
            page = self.tabs[self.active].url if self.tabs else ""
        guid = "saved-" + secrets.token_hex(8)
        d = {"guid": guid, "name": name, "path": path, "url": url[:2000], "site": _download_site(url, page), "by": "agent",
             "state": "done", "received": size, "total": size, "started": now, "ended": now, "seen": 0}
        n = _kept(lambda c: c.execute(
            "INSERT OR IGNORE INTO downloads (key, guid, name, path, url, site, by, state, received, total, started, ended)"
            " VALUES (?, ?, ?, ?, ?, ?, 'agent', 'done', ?, ?, ?, ?)",
            (self.key, guid, name, path, d["url"], d["site"], size, size, now, now)).lastrowid)
        with self.lock:
            d["n"] = max(n or 0, max((x["n"] for x in self.downloads), default=0) + 1)
            self.downloads.append(d)
            del self.downloads[:-DOWNLOADS_KEPT]
            first = self.downloads[0]["n"]
        _kept(lambda c: c.execute("DELETE FROM downloads WHERE key = ? AND n < ?", (self.key, first)))
        self._publish()

    def download_moved(self, guid: str, state: str, received: int = 0, total: int = 0, path: str = "",
                       failed: bool = False, name: str = "") -> None:
        """Chrome's word on one of its downloads: its progress ("inProgress": given its view at most every
        DOWNLOAD_SAID), or its end -- "completed", or "canceled" (`failed`: cut off, by no one) -- kept, told its agent
        with its next message (`_tell`), and its view. One whose beginning it never saw (begun before the app started)
        listed as it ends."""
        if state == "inProgress":
            with self.lock:
                d = next((d for d in self.downloads if d["guid"] == guid), None)
                if d is None or d["state"] != "running":
                    return
                d["received"], d["total"] = max(0, received), max(0, total)
            return self._say_progress()
        if state not in ("completed", "canceled"):
            return
        with self.lock:
            known = any(d["guid"] == guid for d in self.downloads)
        if not known:
            self.download_begun(guid, name or os.path.basename(path) or "download", "")
        end = "done" if state == "completed" else "failed" if failed else "canceled"
        with self.lock:
            d = next((d for d in self.downloads if d["guid"] == guid), None)
            if d is None or d["state"] != "running":
                return
            d["state"], d["ended"] = end, time.time()
            d["path"] = path or d["path"] or (os.path.join(downloads_dir(), d["name"]) if end == "done" else "")
            if end == "done":
                try:
                    d["received"] = d["total"] = os.path.getsize(d["path"])
                except OSError:
                    d["received"] = d["total"] = max(received, d["received"])
            self.dl_told.append(f"{d['name']} finished, saved to {d['path']}" if end == "done" else
                                f"{d['name']} was canceled" if end == "canceled" else f"{d['name']} failed before it finished")
            row = (d["state"], d["ended"], d["path"], d["received"], d["total"], self.key, guid)
        _kept(lambda c: c.execute("UPDATE downloads SET state = ?, ended = ?, path = ?, received = ?, total = ? "
                                  "WHERE key = ? AND guid = ?", row))
        self.tell_soon()
        self._publish()

    def _say_progress(self) -> None:
        """Its state given its view for a download's progress: now, or DOWNLOAD_SAID after it last was."""
        with self.lock:
            wait = self.dl_said + DOWNLOAD_SAID - time.time()
            if wait > 0:
                if self.dl_saying is None:
                    self.dl_saying = threading.Timer(wait, self._said_progress)
                    self.dl_saying.daemon = True
                    self.dl_saying.start()
                return
            self.dl_said = time.time()
        self._publish()

    def _said_progress(self) -> None:
        with self.lock:
            self.dl_saying, self.dl_said = None, time.time()
        self._publish()

    def _downloads_shown(self) -> List[dict]:
        """Its downloads as its view lists them, oldest first: `gone`, a done one's file no longer there."""
        with self.lock:
            shown = [dict(d) for d in self.downloads]
        for d in shown:
            d["gone"] = d["state"] == "done" and not os.path.exists(d["path"])
            del d["guid"], d["url"]
        return shown

    def _download_of(self, n: int) -> dict:
        with self.lock:
            d = next((d for d in self.downloads if d["n"] == n), None)
            if d is None:
                raise BrowserError("no such download", 404)
            return dict(d)

    def reveal(self, n: int) -> None:
        """Download `n` shown in its folder: in the Finder, else the desktop's file manager -- never opened."""
        d = self._download_of(n)
        if d["state"] != "done" or not os.path.exists(d["path"]):
            raise BrowserError("that download's file is gone", 404)
        _shown_in_files(d["path"], True)

    def downloads_folder(self) -> None:
        """The folder its downloads go to, opened in the Finder (the desktop's file manager)."""
        os.makedirs(downloads_dir(), exist_ok=True)
        _shown_in_files(downloads_dir(), False)

    def cancel_download(self, n: int) -> None:
        """Download `n`, running, canceled: Chrome says so after (`download_moved`)."""
        d = self._download_of(n)
        if d["state"] != "running":
            raise BrowserError("that download is over already", 409)
        cdp = self.chrome.conn
        if cdp is None:
            raise BrowserError("its Chrome is not running", 409)
        cdp.call("Browser.cancelDownload", {"guid": d["guid"]})

    def downloads_seen(self) -> None:
        """The user opened the list: the downloads over by then seen (the bar's mark for one done goes)."""
        with self.lock:
            fresh = [d for d in self.downloads if not d["seen"] and d["state"] != "running"]
            for d in fresh:
                d["seen"] = 1
        if fresh:
            _kept(lambda c: c.execute("UPDATE downloads SET seen = 1 WHERE key = ? AND state != 'running'", (self.key,)))
            self._publish()

    def downloads_cleared(self) -> int:
        """The downloads over taken off the list (their files left where they are) -> how many."""
        with self.lock:
            over = [d for d in self.downloads if d["state"] != "running"]
            self.downloads = [d for d in self.downloads if d["state"] == "running"]
        _kept(lambda c: c.execute("DELETE FROM downloads WHERE key = ? AND state != 'running'", (self.key,)))
        self._publish()
        return len(over)

    # -- what the user does

    def note(self, what: str) -> None:
        """Something the user did, for the agent's next message: a run of typing into one field is one note."""
        def again(last: Optional[str]) -> bool:          # (a page opened, then Chrome saying its tab went there)
            went = what[len("the page went to "):] if what.startswith("the page went to ") else None
            return last == what or (went is not None and last in ("opened " + went, "opened a new tab: " + went))
        with self.lock:
            if self.lately and again(self.lately[-1][1]):
                self.lately[-1] = (time.time(), self.lately[-1][1])   # the same, again: when it last went on
            else:
                self.lately.append((time.time(), what))
            if self.log and again(self.log[-1]):
                return
            self.log.append(what)
            del self.log[:-40]
        self.tell_soon()

    def _acting_now(self) -> bool:
        """Whether a change of the page now -- a page loaded, a tab opened -- is the agent's doing: while it acts, and
        for the ACTING_KEEP seconds its action stays marked after (Chrome may tell of the page its action loaded
        after the tool has answered) unless the user pressed, typed or chose something since it began."""
        with self.lock:
            return self.acting is not None and (self.acting_until == 0 or (
                time.time() < self.acting_until and self.user_at < self.acting_since))

    def _quick(self, events: list) -> None:
        """The screen sent at QUICK_SCALE while the user scrolls or drags -- the motion hides the softness -- and at
        full density again QUICK_FOR after the last of it. A click, a key or a bare move of the pointer leaves it sharp:
        a soft frame after each would show."""
        if self.video.ok:                                # video: always sharp, and quick already
            return
        moving = False
        with self.lock:
            for e in events:
                if not isinstance(e, dict) or e.get("type") != "mouse":
                    continue
                kind, x, y = e.get("kind"), float(e.get("x") or 0), float(e.get("y") or 0)
                if kind == "mousePressed":
                    self.pressed_at = (x, y)
                elif kind == "mouseReleased":
                    self.pressed_at = None
                elif kind == "mouseWheel":
                    moving = True
                elif kind == "mouseMoved" and int(e.get("buttons") or 0) and self.pressed_at is not None \
                        and abs(x - self.pressed_at[0]) + abs(y - self.pressed_at[1]) > DRAG_PX:
                    moving = True
        if not moving:
            return
        with self.lock:
            if self.viewport[2] <= QUICK_SCALE:
                return
            was = time.time() < self.quick_until
            self.quick_until = time.time() + QUICK_FOR
            timer = None
            if self.sharpen is None:
                timer = self.sharpen = threading.Timer(QUICK_FOR, self._sharpen)
                timer.daemon = True
        if timer is not None:
            timer.start()
        if not was:
            self._recast()                               # before the input: the frame it makes comes quick

    def _sharpen(self) -> None:
        with self.lock:
            left = self.quick_until - time.time()
            if left > 0:                                 # more since: wait for the last of it
                timer = self.sharpen = threading.Timer(left, self._sharpen)
                timer.daemon = True
            else:
                timer = self.sharpen = None
        if timer is not None:
            timer.start()
        else:
            self.chrome.later(self._recast)

    @_users
    def input(self, events: list) -> dict:
        """The user's input, in order. A copy or cut among it answers what it put on the clipboard (`_copy`), for the
        user's: {"clipboard": {...}}."""
        cdp = self.live()
        tab = self.tab()
        got: dict = {}
        if tab.dialog:                                   # a page under a dialog takes no input: it would wait on it
            return got
        self.chrome.touch()
        self._quick(events)
        if any(isinstance(e, dict) and (e.get("type") in ("key", "text", "paste", "copy") or e.get("kind") == "mousePressed")
               for e in events):
            self.user_at = time.time()
        for e in events[:200]:
            if not isinstance(e, dict):
                continue
            kind = e.get("type")
            mods = _for_chrome(int(e.get("modifiers") or 0))
            if kind == "mouse":
                what = str(e.get("kind") or "")
                if what not in ("mousePressed", "mouseReleased", "mouseMoved", "mouseWheel"):
                    continue
                x, y = float(e.get("x") or 0), float(e.get("y") or 0)
                p = {"type": what, "x": x, "y": y, "modifiers": mods, "button": e.get("button") or "none",
                     "buttons": int(e.get("buttons") or 0), "clickCount": int(e.get("clickCount") or 0),
                     "pointerType": "mouse"}
                if what == "mouseWheel":
                    p.update(deltaX=float(e.get("deltaX") or 0), deltaY=float(e.get("deltaY") or 0))
                if what == "mousePressed":
                    with self.lock:
                        self.clicked, self.behind = time.time(), bool(mods & 6) or p["button"] == "middle"
                cdp.call("Input.dispatchMouseEvent", p, tab.session, until=lambda: tab.dialog is not None)
                if tab.dialog:
                    return got
                if what == "mousePressed" and p["button"] == "left" and not self.designing:   # (design mode: the
                    self.chrome.later(lambda x=x, y=y, t=tab: self._note_click(t, x, y))        # page got no click)
            elif kind == "key":
                p = _key_event(e, bool(e.get("down")), mods)
                if p is not None:
                    cdp.call("Input.dispatchKeyEvent", p, tab.session, until=lambda: tab.dialog is not None)
                    if tab.dialog:
                        return got
                    if e.get("down") and (p.get("text") or e.get("key") in ("Backspace", "Delete")) and not self.designing:
                        self.chrome.later(lambda t=tab: self._note_typing(t))
            elif kind == "copy":
                got = {"clipboard": self._copy(cdp, tab, bool(e.get("cut")), mods)}
                if tab.dialog:
                    return got
            elif kind == "paste":
                text, html = (v[:MAX_PASTE] if isinstance(v, str) else "" for v in (e.get("text"), e.get("html")))
                if text or html:
                    self._paste(cdp, tab, text, html, mods)
                    self.chrome.later(lambda t=tab: self._note_typing(t))
            elif kind == "text" and isinstance(e.get("text"), str) and e["text"]:
                cdp.call("Input.insertText", {"text": e["text"][:100_000]}, tab.session, until=lambda: tab.dialog is not None)
                self.chrome.later(lambda t=tab: self._note_typing(t))
        return got

    # -- copy and paste. The page's own: Chrome's copy, cut and paste commands, so its copy and paste handlers run as
    # they would for the user -- Google Docs and code editors keep no selection a script can read and fill the
    # clipboard themselves. In the platform's own Chrome the clipboard is Chrome's, not the Mac's (headless Chrome
    # keeps its own, in memory): what a copy put there is read back for the user's, and what the user pastes is put
    # there first. In the user's own Chrome it is the Mac's already.

    @_users
    def copy(self, cut: bool = False, mods: int = 4) -> dict:
        """What copying (or cutting) in the page put on the clipboard (`_copy`)."""
        cdp = self.live()
        tab = self.tab()
        return {} if tab.dialog else self._copy(cdp, tab, cut, mods)

    def _copy(self, cdp: Cdp, tab: Tab, cut: bool, mods: int) -> dict:
        """{"text", "html"}: what the page's copy (or cut) put on the clipboard, for the user's; {} if nothing (none
        selected: the user's clipboard stays as it is). Chrome's clipboard is emptied first, so that an empty copy
        isn't taken for the last one. A page that can't have a clipboard (not https or localhost, a blank one):
        what is selected in it. In the user's own Chrome: {"copied": True}, the Mac's clipboard has it."""
        mine = cdp.mode == "mine"
        usable = not mine and self._clipboard(cdp, tab, "navigator.clipboard.writeText('').then(() => 1)", read=False) == 1
        fallback = "" if mine or usable else self.selection()     # (before a cut takes it)
        _press_key(cdp, tab, "x" if cut else "c", mods)
        if mine:
            return {"copied": True}
        if usable:
            got = self._clipboard(cdp, tab, READ_CLIPBOARD_JS, read=True)
            return {k: v for k, v in got.items() if k in ("text", "html") and isinstance(v, str) and v} \
                if isinstance(got, dict) else {}
        return {"text": fallback} if fallback else {}

    def _paste(self, cdp: Cdp, tab: Tab, text: str, html: str, mods: int) -> None:
        """What the user pasted, pasted by the page: put on Chrome's clipboard, then its paste. A page that can't
        have a clipboard: the text typed in."""
        if cdp.mode != "mine":
            items = {"text/plain": text, **({"text/html": html} if html else {})}
            if self._clipboard(cdp, tab, WRITE_CLIPBOARD_JS % json.dumps(items), read=False) != 1:
                if text:
                    cdp.call("Input.insertText", {"text": text}, tab.session, until=lambda: tab.dialog is not None)
                return
        _press_key(cdp, tab, "v", mods)

    def _clipboard(self, cdp: Cdp, tab: Tab, expression: str, read: bool) -> Any:
        """`expression`'s value (it may be a promise), run with Chrome's clipboard open to it: in a world of its own,
        which the page's scripts don't see. Writing a page may do as it is (Chrome lets a page in front); to `read`,
        its origin is let for that moment only -- clipboard-read, never clipboard-write: set back, that one would
        stop the page's own copy handler filling the clipboard. None if the page can't have one (not a secure
        page) or it failed."""
        try:
            world = cdp.call("Page.createIsolatedWorld", {"frameId": tab.target, "worldName": "ag-clipboard"},
                             tab.session)["executionContextId"]

            def run(expr: str) -> Any:
                r = cdp.call("Runtime.evaluate", {"expression": expr, "contextId": world, "returnByValue": True,
                                                  "awaitPromise": True, "userGesture": True}, tab.session)
                return None if "exceptionDetails" in r else (r.get("result") or {}).get("value")

            origin = run("isSecureContext && navigator.clipboard ? location.origin : ''")
            if not origin or origin == "null":
                return None
            if not read:
                return run(expression)
            cdp.call("Browser.setPermission", {"permission": {"name": "clipboard-read"}, "setting": "granted", "origin": origin})
            try:
                return run(expression)
            finally:
                cdp.call("Browser.setPermission", {"permission": {"name": "clipboard-read"}, "setting": "prompt", "origin": origin})
        except CdpError:
            return None

    def _asked_for(self, url: str) -> None:
        """A tab its page means to open, at `url`: Chrome opens it (and `adopt` takes it) -- but not from a tab hidden
        from the user's tab strip, there Chrome says it would and then doesn't. So: opened by the platform if no tab
        did in OPENED_WAIT. Shown, or behind if the click that asked was a Cmd/Ctrl or middle one. Not a blank one:
        what the page puts in it later can't be followed."""
        if not re.match(r"(?i)(https?|file):", url):
            return
        now = time.time()
        with self.lock:                                  # (each way of opening one sends one report)
            asked = {"url": url, "at": now, "behind": self.behind and now - self.clicked < OPENED_BY_CLICK}
            self.pending.append(asked)
            self.asked += 1

        def unless_opened():
            ours = True                                  # whether it is this one's to count off as opened
            try:
                time.sleep(OPENED_WAIT if self.chrome.which() != "app" else APP_OPENED_WAIT)
                with self.lock:
                    if not any(e is asked for e in self.pending):
                        ours = False                     # Chrome opened it: adopted, counted off once among the tabs
                        return
                    self.pending.remove(asked)
                cdp = self.chrome.cdp()
                self._open(cdp, url, select=not asked["behind"])
                if not self._acting_now():
                    self.note(f"a new tab opened{' behind' if asked['behind'] else ''}: {url}")
                self._recast()
                self._publish()
                self._save()
            except BrowserError:
                pass
            finally:
                if ours:
                    with self.lock:
                        self.asked -= 1
        threading.Thread(target=unless_opened, name="ag-browser-open", daemon=True).start()

    def _note_click(self, tab: Tab, x: float, y: float) -> None:
        try:
            label = self._label_at(tab, x, y)
        except BrowserError:
            return
        if label:
            self.note(f"clicked {label}")

    def _note_typing(self, tab: Tab) -> None:
        try:
            got = self.chrome.cdp().call("Runtime.evaluate", {"expression": f"({LABEL_JS})(document.activeElement)",
                                                              "returnByValue": True}, tab.session)
        except BrowserError:
            return
        label = (got.get("result") or {}).get("value")
        if label:
            self.note(f"typed into {label}")

    def _label_at(self, tab: Tab, x: float, y: float) -> str:
        cdp = self.chrome.cdp()
        obj = self._object_at(cdp, tab, x, y)
        if obj is None:
            return ""
        got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "returnByValue": True,
                                                  "functionDeclaration": f"function () {{ return ({LABEL_JS})(this); }}"},
                       tab.session)
        return (got.get("result") or {}).get("value") or ""

    def _object_at(self, cdp: Cdp, tab: Tab, x: float, y: float) -> Optional[str]:
        node = self._node_at(cdp, tab, x, y)
        if node is None:
            return None
        return cdp.call("DOM.resolveNode", {"backendNodeId": node}, tab.session)["object"].get("objectId")

    def _node_at(self, cdp: Cdp, tab: Tab, x: float, y: float) -> Optional[int]:
        """The element at (x, y): even one the pointer passes through (pointer-events: none), as Pick takes one -- but
        in the ag app, only for what the user clicked (their Pick is Chrome's inspector's), which such an element never
        is; and CUES_JS's marks over the page are such elements."""
        try:
            cdp.call("DOM.getDocument", {"depth": 0}, tab.session)
            return cdp.call("DOM.getNodeForLocation", {"x": int(x), "y": int(y), "includeUserAgentShadowDOM": False,
                                                       "ignorePointerEventsNone": cdp.mode != "app"},
                            tab.session).get("backendNodeId")
        except CdpError:
            return None

    @_users
    def navigate(self, url: str = "", action: str = "", by_user: bool = True) -> str:
        cdp = self.live()
        tab = self.tab()
        if action in ("back", "forward"):
            hist = cdp.call("Page.getNavigationHistory", {}, tab.session)
            i = hist.get("currentIndex", 0) + (-1 if action == "back" else 1)
            entries = hist.get("entries") or []
            if not 0 <= i < len(entries):
                raise BrowserError(f"nothing to go {action} to")
            cdp.call("Page.navigateToHistoryEntry", {"entryId": entries[i]["id"]}, tab.session, sent=self.let_go)
        elif action in ("reload", "hard-reload"):         # hard: its files fetched again, not from the cache
            cdp.call("Page.reload", {"ignoreCache": True} if action == "hard-reload" else {}, tab.session, sent=self.let_go)
        elif action == "stop":
            cdp.call("Page.stopLoading", {}, tab.session)
            tab.loading = False
            self._publish()
        elif action:
            raise BrowserError(f"no such action: {action}")
        else:
            url, words = _typed(url)
            if by_user and not words:                    # a search is no address typed (as in Chrome's history)
                with self.lock:
                    self.typed_in = (tab.target, time.time())
            got = self._go(cdp, tab, url, by_user, self.let_go)
            if got.get("isDownload"):                    # a file to download, not a page: listed in the bar as it
                if by_user:                              # goes, the tab staying on its page (Chrome says "aborted")
                    self.note(f"opened {url}, a file to download")
                return Downloading(url)
            if got.get("errorText") == "net::ERR_ABORTED" and not by_user:
                raise BrowserError(f"{url} did not open: the page went elsewhere before it answered")
            if got.get("errorText"):
                raise BrowserError(f"{url} did not open: {got['errorText']}")
            if by_user:
                self.note(f"opened {url}")
        return url or action

    @_users
    def switch(self, index: int, by_user: bool = True) -> None:
        with self.lock:
            if not 0 <= index < len(self.tabs):
                raise BrowserError(f"no tab {index + 1}")
            was, self.active = self.active, index
            tab = self.tabs[index]
        if by_user and was != index:
            self.note(f"switched to tab {index + 1}: {tab.title or tab.url or 'blank'}")
        if tab.unloaded and by_user:                     # shown now: opened again, its loading shown
            self._wake(tab)
        elif tab.unloaded:                               # the agent's, to act on: loaded, and the agent told (`tab`)
            self.tab(index)
        cdp = self.chrome.cdp()
        try:
            if cdp.mode != "mine":                       # the user's Chrome: their window left as it is
                cdp.call("Page.bringToFront", {}, tab.session)
        except CdpError:
            pass
        self._recast()
        self._publish()
        self._save()

    def open_link(self, url: str) -> str:
        """A link the user clicked in the platform (its panel's `open-url` intent): opened in the tab shown when that is
        its only one and blank -- a Browser just opened for the link -- else in a new tab. A page on the web only."""
        url = (url or "").strip()
        if not re.match(r"https?://", url, re.I):
            raise BrowserError(f"not a link a Browser opens: {url}")
        self.live()
        with self.lock:
            blank = len(self.tabs) == 1 and self.tabs[0].url in ("", "about:blank")
        if blank:
            return self.navigate(url)
        return self.new_tab(url).url or url

    @_users
    def new_tab(self, url: str = "", by_user: bool = True) -> Tab:
        cdp = self.live()
        tab = self._open(cdp, _url(url) if url else "about:blank", by_user=by_user, sent=self.let_go)
        tab.agent = not by_user
        if by_user:                                      # the page asked for: Chrome may not have said it is there yet,
            self.note(f"opened a new tab: {_url(url) if url else tab.url or 'blank'}")   # or said "about:blank" first
        self._recast()
        self._publish()
        self._save()
        return tab

    @_users
    def close_tab(self, index: int, by_user: bool = True) -> None:
        tab = self.tab(index, wake=False)
        if not tab.unloaded:                             # (one unloaded has no page to close)
            tab.closing = True                           # (its page's end, told meanwhile: its tab goes, `_dropped`)
            self.chrome.cdp().call("Target.closeTarget", {"targetId": tab.target})
        if by_user:
            self.note(f"closed tab {index + 1}: {tab.title or tab.url or 'blank'}")
        if tab.url and tab.url != "about:blank":         # kept, to reopen (`reopen_tab`)
            with self.lock:
                self.closed = (self.closed + [{"url": tab.url, "title": tab.title, "index": index}])[-CLOSED_KEEP:]
        self._drop(tab)

    @_users
    def reopen_tab(self, by_user: bool = True) -> Tab:
        """The tab closed last opened again, where it was, at the page it had (Chrome's Cmd+Shift+T: its page's history
        isn't kept)."""
        with self.lock:
            if not self.closed:
                raise BrowserError("no tab was closed")
            was = self.closed.pop()
        tab = self._open(self.live(), was["url"], by_user=by_user, sent=self.let_go)
        with self.lock:
            at = self.tabs.index(tab) if tab in self.tabs else -1
        if at >= 0:
            self.move_tab(at, int(was.get("index") or 0), by_user=False)
        if by_user:
            self.note(f"reopened a closed tab: {was['url']}")
        self._recast()
        self._publish()
        self._save()
        return tab

    @_users
    def move_tab(self, index: int, to: int, by_user: bool = True) -> None:
        """Tab `index` moved to `to` (both from 0), as a tab dragged along the strip; the tab shown stays shown."""
        with self.lock:
            n = len(self.tabs)
            if not 0 <= index < n:
                raise BrowserError(f"no tab {index + 1}")
            to = max(0, min(int(to), n - 1))
            if to == index:
                return
            shown = self.tabs[self.active] if self.tabs else None
            tab = self.tabs.pop(index)
            self.tabs.insert(to, tab)
            if shown is not None:
                self.active = self.tabs.index(shown)
        if by_user:
            self.note(f"moved tab {index + 1} to {to + 1}: {tab.title or tab.url or 'blank'}")
        self._publish()
        self._save()

    def _app_page(self, index: Optional[int]) -> Tuple[Cdp, Tab]:
        cdp = self.chrome.cdp()
        if cdp.mode != "app":
            raise BrowserError("only in the ag app: its tabs are its own pages there")
        return cdp, self.tab(index)

    def mute(self, index: Optional[int], muted: bool) -> bool:
        """The tab's sound off (or on again): in the ag app only."""
        cdp, tab = self._app_page(index)
        got = cdp.call("App.mute", {"targetId": tab.target, "muted": bool(muted)})
        tab.muted = bool(got.get("muted", muted))
        self._publish()
        return tab.muted

    def zoom(self, index: Optional[int], step: int) -> float:
        """The tab's page zoomed in a step (1), out (-1), or back to 100% (0), as Chrome's Cmd+= / Cmd+- / Cmd+0 -- for
        every page of its site, as Chrome does: in the ag app only."""
        cdp, tab = self._app_page(index)
        got = cdp.call("App.zoom", {"targetId": tab.target, "step": max(-1, min(1, int(step)))})
        if isinstance(got.get("zoom"), (int, float)):
            tab.zoom = round(float(got["zoom"]), 3)
        self._publish()
        return tab.zoom

    def browser_key(self, key: str, tab: Optional[Tab] = None) -> None:
        """A browser's own key, pressed on a page in the ag app (frontend/desktop/src/keys.ts `browserKey`), done as Chrome
        does it: on the Browser it is a tab of. Its zoom keys the app does itself."""
        try:
            with self.lock:
                at = self.tabs.index(tab) if tab in self.tabs else self.active
                n = len(self.tabs)
            if key == "newTab":
                self.new_tab()
                self.ask_address()
            elif key == "closeTab":
                self.close_tab(at)
            elif key == "reopenTab":
                self.reopen_tab()
            elif key in ("nextTab", "prevTab") and n > 1:
                self.switch((at + (1 if key == "nextTab" else -1)) % n)
            elif key.startswith("tab:") and n:
                k = key[4:]
                i = n - 1 if k == "last" else int(k) - 1
                if 0 <= i < n:
                    self.switch(i)
            elif key in ("back", "forward", "reload", "hard-reload"):
                self.navigate(action=key)
            elif key == "address":
                self.ask_address()
        except (BrowserError, ValueError):
            pass

    def ask_address(self) -> None:
        """The view's address bar given the keys, its text picked (Cmd+L on the ag app's page; a new tab's): the panel
        focuses it each time this counts up. (Not a tab's `popup`, as Cmd+F's find bar is: a new tab's first page
        clears that before the panel sees it.)"""
        with self.lock:
            self.address_asked += 1
        self._publish()

    @_users
    def answer_dialog(self, accept: bool, text: Optional[str] = None, by_user: bool = True) -> str:
        tab = self.tab()
        if not tab.dialog:
            raise BrowserError("no dialog is open")
        d = tab.dialog
        self.chrome.cdp().call("Page.handleJavaScriptDialog", {"accept": bool(accept),
                                                               **({"promptText": text} if text is not None else {})},
                               tab.session)
        tab.dialog = None
        self._publish()
        said = f"the {d.get('type') or 'dialog'} \"{d.get('message', '')[:200]}\" was {'accepted' if accept else 'dismissed'}"
        if by_user:
            self.note(said.replace(" was ", ": ", 1))
        return said

    def selection(self) -> str:
        """What is selected in the page, for the user's clipboard."""
        tab = self.tab()
        got = self.chrome.cdp().call("Runtime.evaluate", {"returnByValue": True, "expression": SELECTION_JS}, tab.session)
        value = (got.get("result") or {}).get("value")
        return value if isinstance(value, str) else ""

    # -- what the user points at

    def hover(self, x: Optional[float], y: Optional[float]) -> None:
        """The element under (x, y) outlined, as DevTools' picker does -- in whichever frame it is (`_deepest`); none:
        the outline gone."""
        cdp = self.chrome.cdp()
        tab = self.tab()
        was = self.hover_session
        if x is None or y is None:
            self.hover_session = None
            for s in {tab.session, was} - {None}:
                _quietly(lambda s=s: cdp.call("Overlay.hideHighlight", {}, s))
            return
        got = self._deepest(cdp, tab, x, y)
        if got is None:
            return
        where, node = got
        if was is not None and was != where.session:
            _quietly(lambda: cdp.call("Overlay.hideHighlight", {}, was))
        self.hover_session = where.session
        self._overlay(cdp, where.session, "Overlay.highlightNode", {"backendNodeId": node, "highlightConfig": HIGHLIGHT})

    @staticmethod
    def _overlay(cdp: Cdp, session: str, method: str, params: dict) -> None:
        """An Overlay call in `session`: a frame of another site's has the domain turned on first, the first time."""
        try:
            cdp.call(method, params, session)
        except CdpError:
            try:
                cdp.call("Overlay.enable", {}, session)
                cdp.call(method, params, session)
            except CdpError:
                pass

    def _deepest(self, cdp: Cdp, tab: Tab, x: float, y: float) -> Optional[Tuple[Any, int]]:
        """The element at the page's point (x, y), in whichever frame it is: (the tab, or the frame of another site it
        is in, as the tools act on it: FrameTab; its node there). Chrome finds it through frames of the page's own
        site; a frame of another site (its own process) is only its iframe element there, so the point is looked up
        again in that frame, moved by where the frame is (`offset`) -- and the iframe kept as the frame's owner."""
        node = self._node_at(cdp, tab, x, y)
        where: Any = tab
        for _ in range(FRAMES_DEEP):
            if node is None:
                return None
            try:
                d = cdp.call("DOM.describeNode", {"backendNodeId": node}, where.session)["node"]
            except CdpError:
                break
            fid = str(d.get("frameId") or "") if d.get("localName") in ("iframe", "frame") else ""
            if not fid or fid not in tab.frames:
                break
            with self.lock:
                self.frame_owner[fid] = (where.target, node)
            ft = self.frame_tab(fid)
            if ft is None:
                break
            fx, fy = self.offset(cdp, ft)
            inner = self._node_at(cdp, ft, x - fx, y - fy)
            if inner is None:
                break
            where, node = ft, inner
        return (where, node) if node is not None else None

    def _page_box(self, cdp: Cdp, where: Any, node: int) -> Optional[List[float]]:
        """An element's box on the page as shown, in whichever frame it is: [x, y, w, h]."""
        try:
            quads = cdp.call("DOM.getContentQuads", {"backendNodeId": node}, where.session).get("quads") or []
        except CdpError:
            return None
        if not quads:
            return None
        xs = [v for q in quads for v in q[0::2]]
        ys = [v for q in quads for v in q[1::2]]
        ox, oy = self.offset(cdp, where) if isinstance(where, FrameTab) else (0.0, 0.0)
        return [min(xs) + ox, min(ys) + oy, max(xs) - min(xs), max(ys) - min(ys)]

    def pick(self, x: Optional[float] = None, y: Optional[float] = None, box: Optional[list] = None,
             node: Optional[int] = None, session: Optional[str] = None, screenshot: bool = False) -> dict:
        cdp = self.live()
        tab = self.tab()
        self.chrome.touch()
        if screenshot:
            w, h, dpr = self.viewport
            image = _save_png(cdp.call("Page.captureScreenshot", {
                "format": "png", "clip": _clip(cdp, tab, 0, 0, w, h, 1 / self._drawn_at(cdp)),
            }, tab.session, timeout=30)["data"])
            pick = {"kind": "screenshot", "image": image, "label": tab.title or "Page screenshot", "url": tab.url}
        elif box is not None:
            bx, by, bw, bh = (float(v) for v in box[:4])
            if bw < 4 or bh < 4:
                raise BrowserError("too small an area")
            got = cdp.call("Runtime.evaluate", {"returnByValue": True,
                                                "expression": f"({AREA_JS})({bx}, {by}, {bw}, {bh})"}, tab.session)
            text = (got.get("result") or {}).get("value") or ""
            image = _save_png(cdp.call("Page.captureScreenshot", {"format": "png", "clip": _clip(
                cdp, tab, bx, by, bw, bh, self.viewport[2] / self._drawn_at(cdp))},
                                       tab.session)["data"])
            pick = {"kind": "area", "box": [round(bx), round(by), round(bw), round(bh)], "text": text, "image": image,
                    "label": f"an area {round(bw)}×{round(bh)}", "url": tab.url}
        else:
            where: Any = tab                             # the tab, or the frame of another site the element is in
            if node is None:
                got_at = self._deepest(cdp, tab, float(x or 0), float(y or 0))
                where, node = got_at if got_at is not None else (tab, None)
            elif session and session != tab.session:     # (the ag app's Pick in a frame of another site: its inspector's)
                fid = next((t for t, s in tab.frames.items() if s == session), "")
                where = self.frame_tab(fid) if fid else None
                if where is None:
                    raise BrowserError("the frame picked in is gone")
            if node is None:
                raise BrowserError("nothing there to pick")
            obj = cdp.call("DOM.resolveNode", {"backendNodeId": node}, where.session)["object"]["objectId"]
            # the element meant: the nearest one a person would name (a button, not the text inside it)
            got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": f"function () {{ return ({MEANT_JS})(this); }}"},
                           where.session)
            meant = (got.get("result") or {}).get("objectId") or obj
            node = cdp.call("DOM.describeNode", {"objectId": meant}, where.session)["node"]["backendNodeId"]
            info = cdp.call("Runtime.callFunctionOn", {"objectId": meant, "returnByValue": True,
                                                       "functionDeclaration": f"function () {{ return ({PICK_JS})(this, {MAX_HTML}); }}"},
                            where.session)["result"]["value"]
            role, name = self._ax(cdp, where, node)
            info["box"] = [round(v) for v in (self._page_box(cdp, where, node) or info["box"])]   # (on the page, as shown)
            x0, y0, w, h = info["box"]
            image = None
            if w > 0 and h > 0:
                try:
                    image = _save_png(cdp.call("Page.captureScreenshot", {"format": "png", "clip": _clip(
                        cdp, tab, max(0, x0 - 6), max(0, y0 - 6), w + 12, h + 12, self.viewport[2] / self._drawn_at(cdp))},
                        tab.session)["data"])
                except BrowserError:
                    pass
            label = _named(role or info["tag"], name or info.get("text", "")[:80])
            pick = {"kind": "element", **info, "role": role, "name": name, "image": image, "label": label,
                    "target": where.target, "node": node, "url": tab.url}
            for s in {tab.session, where.session}:
                _quietly(lambda s=s: cdp.call("Overlay.hideHighlight", {}, s))
        with self.lock:
            self.pick_n += 1
            pick["id"] = f"p{self.pick_n}"
            pick["tab_link"] = tab_link(self.key, tab)
            self.picks.append(pick)
            self.kept_picks[pick["id"]] = pick
        self._publish()
        if not screenshot:
            self.tell_soon(now=True)                     # a pick: context for the Browser's own agent
        return {"id": pick["id"], "label": pick["label"]}

    def send_picks(self, ids: list, send: Callable[[str], None]) -> None:
        with self.sending_selection:
            with self.lock:
                picks = [p for p in self.picks if p["id"] in ids]
            if not picks or len(picks) != len(ids):
                raise BrowserError("The Browser selection changed. Choose what to send again.", 409)
            lines = ["From Browser:"]
            for pick in picks:
                lines.extend(["", f"Page: {pick['url'] or 'about:blank'}", f"Browser tab: {pick['tab_link']}"])
                lines.extend(_pick_lines(pick))
            send("\n".join(lines))
            with self.lock:
                self.picks = [p for p in self.picks if p["id"] not in ids]
            self._publish()

    def unpick(self, pid: str) -> None:
        with self.lock:
            self.picks = [p for p in self.picks if p["id"] != pid]
        self._publish()

    def _ax(self, cdp: Cdp, tab: Tab, node: int) -> Tuple[str, str]:
        try:
            got = cdp.call("Accessibility.getPartialAXTree", {"backendNodeId": node, "fetchRelatives": False},
                           tab.session)["nodes"]
        except CdpError:
            return "", ""
        n = got[0] if got else {}
        return (n.get("role") or {}).get("value") or "", (n.get("name") or {}).get("value") or ""

    # -- the user's message

    def tell_soon(self, now: bool = False) -> None:
        """What the user did, told its agent (`_tell`) TELL_AFTER seconds after they last did something -- a run of
        clicks and typing one message -- or `now` (a pick: they are about to say what they mean by it)."""
        with self.lock:
            if self.telling is not None:
                self.telling.cancel()
            self.telling = threading.Timer(0 if now else TELL_AFTER, self._tell)
            self.telling.daemon = True
            self.telling.start()

    def _tell(self) -> None:
        """The agent told, in its channel (`Browsers.tell`), what the user did since it was last told, the page they
        are on, and the picks it was not told yet -- what <browser_state> said with each of the user's messages before
        -- and the downloads that ended since, whoever began them."""
        with self.lock:
            self.telling = None
            tabs, active, log, downloads = list(self.tabs), self.active, list(self.log), list(self.dl_told)
            picks = [p for p in self.picks if p["kind"] != "screenshot" and p["id"] not in self.told_picks]
            if not log and not picks and not downloads:
                return
            self.log, self.dl_told = [], []
            self.told_picks.update(p["id"] for p in picks)
            if log or picks:
                self.told = max(self.told, time.time())
        lines = ["The browser you share with the user:"]
        if tabs:
            t = tabs[min(active, len(tabs) - 1)]
            lines.append(f"page: {t.title or '(no title)'} — {t.url or 'about:blank'}"
                         + (f"  (tab {active + 1} of {len(tabs)})" if len(tabs) > 1 else ""))
        if log:
            lines.append("the user: " + "; ".join(log))
        if downloads:
            lines.append("downloads: " + "; ".join(downloads))
        if picks:
            lines.append(f"they picked (use these refs in the {TOOL_PREFIX}* tools, as e-refs):")
            for p in picks:
                lines.extend(_pick_lines(p))
        self.browsers.tell(self.key, "\n".join(lines))

    def sent(self) -> None:
        """The user's next message to the agent, seen: what they picked before it is put away (its refs keep working);
        an agent they stopped (`stop`) may act again."""
        with self.lock:
            self.picks = [p for p in self.picks if p["kind"] == "screenshot"]
            self.told = max(self.told, time.time())
        self.halt.clear()
        self._publish()

    def stop(self) -> None:
        """The user's Esc: the agent's action about to be done (`Browsers._lead_in`) is not, nor the rest of its steps,
        and every one after is refused until their next message to it (`sent`). One under way finishes."""
        self.halt.set()
        self.note("pressed Esc to stop you")
        self.browsers.unwatch_all(self.key, "the user stopped you (Esc)")
        self._publish()

    # -- the ag app's native page (frontend/desktop/DESIGN.md, "What the platform draws over the page", "Your input"): the
    # platform can't draw over it, and the user's input goes to it, not through `input`

    def _draw_cues(self, s: dict) -> None:
        """What the platform draws over the screen elsewhere -- what the agent is about to do, does, and did last; the
        user's Pick or Area -- told to the page's CUES_JS to draw, when it changed; and the app told whether the
        user's Esc on the page is ag's (`_escape`): while the agent acts or is about to, and during a Pick or Area.
        Drawn in the active tab's page; the one drawn in before, left, has its marks taken away. The agent's last
        action flashes in the page it was done in, not in one shown since (it was done elsewhere). From `_publish`."""
        cdp = self.chrome.conn
        if cdp is None or cdp.mode != "app" or not cdp.alive:
            return
        with self.lock:
            tab = self.tabs[self.active] if self.tabs and not self.tabs[self.active].unloaded else None
            left = next((t for t in self.tabs if self.cues_on and t.target == self.cues_on), None) \
                if tab is not None and self.cues_on != tab.target else None
        if tab is None:
            return
        nx, a = s.get("next"), s.get("acting")
        c = nx or a or {}
        cue = c.get("cue") or {}
        last = (s.get("actions") or [None])[-1]
        esc = bool(s.get("picking")) or (not s.get("halted") and bool(nx or a or s.get("playing")))
        sent = self.esc_sent
        if sent != (tab.target, esc):
            self.esc_sent = (tab.target, esc)
            if sent[1] and sent[0] != tab.target:
                cdp.notify("App.esc", {"targetId": sent[0], "on": False})
            cdp.notify("App.esc", {"targetId": tab.target, "on": esc})
        said = {"i": last["i"], "ok": last["ok"], "box": None} if last else None   # (CUES_JS flashes none without a box)
        if left is not None:
            self._cues_to(cdp, left, {"next": None, "acting": None, "last": said, "key": None, "scroll": None, "mode": None})
        shown, self.cues_on = self.cues_on == tab.target, tab.target
        self._cues_to(cdp, tab, {"next": {"box": nx["box"], "tool": nx.get("tool")} if nx and nx.get("box") else None,
                                 "acting": {"box": a["box"], "tool": a.get("tool")} if a and a.get("box") else None,
                                 "last": {**said, "box": last.get("box")} if last and shown else said,
                                 "key": cue.get("key") if c.get("tool") == "press" else None,
                                 "scroll": cue.get("direction") if c.get("tool") == "scroll" else None,
                                 "mode": s.get("picking") or ("design" if self.designing else None)})

    @staticmethod
    def _cues_to(cdp: Cdp, tab: Tab, cues: dict) -> None:
        if tab.cue_ctx is None:                          # (no page yet: drawn as its page's world is made)
            return
        js = json.dumps(cues)
        if js == tab.cues_sent:
            return
        tab.cues_sent = js
        cdp.post("Runtime.evaluate", {"expression": f"window.__agCues && window.__agCues.draw({js})",
                                      "contextId": tab.cue_ctx}, tab.session)

    def set_mode(self, mode: Optional[str]) -> None:
        """The user's Pick begun -- Chrome's own inspector: the element under the pointer outlined, the page given no
        input, a click picks (`_picked`) -- or their Area (CUES_JS: the box they drag, `_cue_said`), or either ended
        (None). Where the platform draws the screen, its view does these itself (`pick`)."""
        mode = mode if mode in ("pick", "area") else None
        cdp = self.live()
        tab = self.tab()
        with self.lock:
            self.picking = mode
            if mode:                                     # (one at a time: a Pick or Area ends design mode)
                self.designing = False
        if mode == "pick":
            self._frames_through(cdp, tab)                # (the ag app: its frames of other sites reached too)
        inspect = {"mode": "searchForNode" if mode == "pick" else "none", "highlightConfig": HIGHLIGHT}
        for s in [tab.session, *list(tab.frames.values())]:   # Chrome's inspector in each frame: a frame of another
            if s != tab.session and mode:                      # site has its own (its DOM and Overlay on first)
                for m in ("DOM.enable", "Overlay.enable"):
                    _quietly(lambda s=s, m=m: cdp.call(m, {}, s))
            self._overlay(cdp, s, "Overlay.setInspectMode", inspect)
        self._publish()

    def _picked(self, node: Optional[int] = None, box: Optional[list] = None, session: Optional[str] = None) -> None:
        """The user's Pick or Area done: the pick made (`pick`) -- in the frame whose inspector it was (`session`) --
        the mode ended either way."""
        try:
            if node is not None:
                self.pick(node=int(node), session=session)
            elif box is not None:
                self.pick(box=box)
        except BrowserError:
            pass
        finally:
            try:
                self.set_mode(None)
            except BrowserError:
                pass

    def _escape(self) -> None:
        """The user's Esc on the page, which the app gave ag (`_draw_cues`): their Pick or Area ended, else the agent
        stopped (`stop`)."""
        if self.picking:
            try:
                self.set_mode(None)
            except BrowserError:
                pass
            return
        s = self.state()
        if not s.get("halted") and (s.get("next") or s.get("acting") or s.get("playing")):
            self.stop()

    # -- design mode (design.py): the page's look changed by hand, in the page; the changes handed to the agent. The
    # mode's script runs in every frame of the page -- the page's own and its iframes, each its own world
    # (`Tab.design_frames`: by session and context) -- each frame drawing what is selected in it; one frame's selection
    # at a time (`Tab.design_sel`, which knows its frame). A change is kept by the frame it is in (`_design_fkey`).

    def set_design(self, on: bool) -> dict:
        """Design mode turned on or off, in the tab shown. On: its script put in the tab's frames if it is not there yet
        (`_design_install`) and told to take the user's input -- the page gets none until it is off. Off: the page
        takes it again; what was changed stays drawn over it until it is undone, or sent and taken off."""
        cdp = self.live()
        tab = self.tab()
        if on:
            if self.picking:
                self.set_mode(None)
            self._design_install(cdp, tab)
        else:
            self._design_release(cdp, tab)               # (what was held as hovered: the page's own again)
        with self.lock:
            self.designing = bool(on)
        self._publish()
        return self.state()["design"]

    def _design_event(self, tab: Tab, method: str, params: dict, session: str) -> None:
        """What Chrome tells of the mode in `tab`'s frames, from the tab's session or one of its frames of another site
        (DESIGN_EVENTS): the mode's script's world made or gone in a frame, its binding called, a stylesheet added or
        removed."""
        if method == "Runtime.bindingCalled":
            if params.get("name") == browser_design.DESIGN_BINDING:
                self._design_said(tab, params, session)
        elif method == "CSS.styleSheetAdded":
            header = params.get("header") or {}
            tab.sheets[(session, str(header.get("styleSheetId") or ""))] = header
        elif method == "CSS.styleSheetRemoved":
            tab.sheets.pop((session, str(params.get("styleSheetId") or "")), None)
        elif method == "Runtime.executionContextCreated":
            c = params.get("context") or {}
            if c.get("name") != browser_design.DESIGN_WORLD:
                return
            fid = str((c.get("auxData") or {}).get("frameId") or "")
            main = session == tab.session and fid == tab.target
            f = {"session": session, "ctx": c.get("id"), "frame": fid, "main": main, "url": "", "sent": ""}
            tab.design_frames[(session, f["ctx"])] = f
            if main:
                tab.design_ctx, tab.design_sent, tab.design_sel = f["ctx"], "", None
                self.chrome.later(self._publish)         # a new page: the mode and its changes as they are (`_design_push`)
            else:
                self.chrome.later(lambda: self._design_frame_url(tab, f))
        elif method == "Runtime.executionContextDestroyed":
            gone = tab.design_frames.pop((session, params.get("executionContextId")), None)
            if gone is not None:
                self._design_gone(tab, [gone])
        elif method == "Runtime.executionContextsCleared":
            gone = [f for k, f in list(tab.design_frames.items()) if k[0] == session]
            for f in gone:
                tab.design_frames.pop((f["session"], f["ctx"]), None)
            tab.design_docs.discard(session)
            self._design_gone(tab, gone)

    @staticmethod
    def _design_gone(tab: Tab, gone: List[dict]) -> None:
        """Frames whose page went: the selection in one of them forgotten, the page's own world's id too."""
        for f in gone:
            if f["main"]:
                tab.design_ctx = None
            sel = tab.design_sel
            if sel is not None and (sel["session"], sel["ctx"]) == (f["session"], f["ctx"]):
                tab.design_sel = None

    def _design_frame_url(self, tab: Tab, f: dict) -> None:
        """An iframe's address, which its changes are kept by: read from its frame, then the frame told the mode."""
        cdp = self.chrome.conn
        if cdp is None:
            return
        try:
            got = cdp.call("Runtime.evaluate", {"expression": "location.href", "contextId": f["ctx"], "returnByValue": True},
                           f["session"])
            f["url"] = str((got.get("result") or {}).get("value") or "")
        except BrowserError:
            return
        self._publish()

    def _design_fkey(self, tab: Tab, f: dict) -> Optional[str]:
        """What a frame's changes are kept by: the page's site for the page's own frame (as before it loads again),
        an iframe's address without its fragment for an iframe; None for one whose address is not read yet."""
        if f["main"]:
            return "page " + _origin(tab.url)
        return "frame " + f["url"].split("#")[0] if f.get("url") else None

    def _design_frames_of(self, tab: Tab) -> List[dict]:
        """The frames of `tab` the mode's script runs in now: of its session, and of its frames of other sites."""
        sessions = {tab.session, *tab.frames.values()}
        return [f for f in list(tab.design_frames.values()) if f["session"] in sessions]

    def _design_frame(self, tab: Tab, session: str, ctx: Any) -> Optional[dict]:
        return tab.design_frames.get((session, ctx))

    def _design_force(self, cdp: Cdp, tab: Tab, session: str, node: int, states: List[str]) -> None:
        """The element `node` (of `session`) shown as in `states` (hover, focus, active) whatever the pointer does, as
        DevTools' "force state" does -- none: as it is. Kept by session and node (`design_pins`), to let go of."""
        try:
            self._design_doc(cdp, tab, session)
            ids = cdp.call("DOM.pushNodesByBackendIdsToFrontend", {"backendNodeIds": [node]}, session)["nodeIds"]
            cdp.call("CSS.forcePseudoState", {"nodeId": ids[0], "forcedPseudoClasses": states}, session)
        except (BrowserError, KeyError, IndexError):
            return
        if states:
            tab.design_pins[(session, node)] = states
        else:
            tab.design_pins.pop((session, node), None)

    @staticmethod
    def _design_doc(cdp: Cdp, tab: Tab, session: str) -> None:
        """A session's document asked of Chrome, which its nodes' ids need -- once per page: asked again, Chrome lets go
        of every state held on its elements (`_design_force`)."""
        if session not in tab.design_docs:
            cdp.call("DOM.getDocument", {"depth": 0}, session)
            tab.design_docs.add(session)

    def _design_release(self, cdp: Cdp, tab: Tab) -> None:
        """Every state held on `tab`'s page, in any of its frames, let go."""
        for session, node in list(tab.design_pins):
            self._design_force(cdp, tab, session, node, [])
        tab.design_pins = {}

    def _design_hold(self, cdp: Cdp, tab: Tab, f: dict) -> None:
        """What the pointer is over in frame `f` held as hovered -- the element and all it is in, as a hover is --
        before the mode's cover takes the pointer from the page: a menu that opens on hover stays open, to be changed."""
        s = f["session"]
        try:
            chain = cdp.call("Runtime.evaluate", {"expression": "__agDesignUI.chain()", "contextId": f["ctx"]},
                             s)["result"].get("objectId")
            if not chain:
                return
            for p in cdp.call("Runtime.getProperties", {"objectId": chain, "ownProperties": True}, s)["result"]:
                obj = (p.get("value") or {}).get("objectId")
                if not obj or not str(p.get("name", "")).isdigit():
                    continue
                node = cdp.call("DOM.describeNode", {"objectId": obj}, s)["node"]["backendNodeId"]
                self._design_force(cdp, tab, s, node, sorted({*tab.design_pins.get((s, node), []), "hover"}))
        except (BrowserError, KeyError):
            pass

    def _design_resend(self, tab: Tab) -> None:
        """Every frame of `tab` told the mode's state again at the next `_design_push`."""
        for f in tab.design_frames.values():
            f["sent"] = ""
        tab.design_sent = ""

    def design_later(self, seconds: float = DESIGN_LATER) -> dict:
        """Design mode turned on in `seconds`, holding open whatever the pointer is over then -- for what opens only
        while hovered (a menu, a hover card): the user starts it, hovers it open, and keeps the pointer there. The
        mode's script goes into the page's frames now, to see where the pointer is meanwhile (`_design_due`). Again
        while one is due: called off."""
        cdp = self.live()
        tab = self.tab()
        with self.lock:
            if self.design_at:
                self.design_at = 0.0
                due = False
            else:
                self.design_at = time.time() + max(0.5, min(float(seconds), 10.0))
                due = True
        if due:
            if self.picking:
                self.set_mode(None)
            self._design_install(cdp, tab)
            at = self.design_at
            for left in range(1, int(math.ceil(at - time.time())) + 1):    # (the countdown said each second)
                t = threading.Timer(max(0.0, at - time.time() - left), self._publish)
                t.daemon = True
                t.start()
            t = threading.Timer(max(0.0, at - time.time()), lambda: self.chrome.later(lambda: self._design_due(tab, at)))
            t.daemon = True
            t.start()
        self._publish()
        return self.state()["design"]

    def _design_due(self, tab: Tab, at: float) -> None:
        """A delayed start's time (`design_later`), unless called off: the mode on, and what the pointer is over held as
        hovered -- in the frame the pointer moved in last, whichever it is."""
        with self.lock:
            if self.design_at != at:
                return
            self.design_at = 0.0
        cdp = self.chrome.conn
        if cdp is None:
            return
        latest, where = 0, None
        for f in self._design_frames_of(tab):
            try:
                got = cdp.call("Runtime.evaluate", {"expression": "__agDesignUI.pointerAt()", "contextId": f["ctx"],
                                                    "returnByValue": True}, f["session"])
                t = (got.get("result") or {}).get("value") or 0
            except BrowserError:
                continue
            if isinstance(t, (int, float)) and t > latest:
                latest, where = t, f
        self.set_design(True)
        if where is not None:
            self._design_hold(cdp, tab, where)
            self._design_resend(tab)
        self._publish()

    def _design_toggle(self, tab: Tab, f: dict) -> None:
        """The mode turned on or off by its key, pressed in frame `f`, the pointer where it is: on, what it is over in
        that frame held as hovered."""
        on = not self.designing
        self.set_design(on)
        cdp = self.chrome.conn
        if on and cdp is not None:
            self._design_hold(cdp, tab, f)
            self._design_resend(tab)
            self._publish()

    def _design_pin(self, tab: Tab, f: dict, n: int, state: str) -> None:
        """A state of the selected element held, or let go (the panel's :hover, :focus, :active): its rules are then
        those of that state, told its script again -- a change made now goes to the rule of the state."""
        cdp, sel = self.chrome.conn, tab.design_sel
        if cdp is None or not self._design_is_sel(sel, f, n) or state not in ("hover", "focus", "active"):
            return
        key = (sel["session"], sel["node"])
        states = set(tab.design_pins.get(key, []))
        states.symmetric_difference_update({state})
        self._design_force(cdp, tab, sel["session"], sel["node"], sorted(states))
        self._design_select(tab, f, n)
        self._design_resend(tab)
        self._publish()

    def _design_install(self, cdp: Cdp, tab: Tab) -> None:
        """The mode's script and its binding in `tab`'s frames -- its own session's (the page and its iframes of the
        same site) and each frame of another site's, those it goes to too -- and their stylesheets told as they come
        (CSS.enable: where a rule is from). Once per session."""
        if tab.unloaded:
            return
        self._frames_through(cdp, tab)
        for s in [tab.session, *list(tab.frames.values())]:
            if s in tab.design_in:
                continue
            tab.design_in.add(s)
            steps = ((("DOM.enable", {}), ("Runtime.enable", {})) if s != tab.session else ()) + (
                ("CSS.enable", {}),
                ("Runtime.addBinding", {"name": browser_design.DESIGN_BINDING,
                                        "executionContextName": browser_design.DESIGN_WORLD}),
                ("Page.addScriptToEvaluateOnNewDocument", {"source": browser_design.DESIGN_JS,
                                                           "worldName": browser_design.DESIGN_WORLD,
                                                           "runImmediately": True}))
            for method, params in steps:
                try:
                    cdp.call(method, params, s)
                except CdpError:
                    if method not in ("DOM.enable", "Runtime.enable"):
                        tab.design_in.discard(s)

    @staticmethod
    def _frames_through(cdp: Cdp, tab: Tab) -> None:
        """In the ag app, its page's frames of other sites passed through as sessions of their own from now on, for
        the tools that reach inside them -- design mode, Pick -- asked of the app once per page (frontend/desktop/
        DESIGN.md: `App.frames`). Elsewhere they are already."""
        if cdp.mode == "app" and not tab.frames_through:
            tab.frames_through = True
            cdp.notify("App.frames", {"targetId": tab.target, "on": True})

    def _design_live(self, tab: Tab, fkey: Optional[str]) -> List[dict]:
        """The changes drawn in one of `tab`'s frames (`_design_fkey`): those made in it, in the tab."""
        with self.lock:
            return [c for c in self.design_changes if c["tab"] == tab.id and c["frame"] == fkey]

    def _design_push(self) -> None:
        """The mode, on or off, and the changes live in each frame of the shown tab told that frame's script, when they
        changed (from `_publish`; a new frame's script as its world is made) -- with whether it is the page's own frame
        (the one that says how to begin) and whether the selection is in another frame. A frame of the tab without the
        script yet, while the mode is on or the tab has changes: given it first."""
        cdp = self.chrome.conn
        if cdp is None or not cdp.alive:
            return
        with self.lock:
            tab = self.tabs[self.active] if self.tabs and not self.tabs[self.active].unloaded else None
            on = self.designing
            any_live = tab is not None and any(c["tab"] == tab.id for c in self.design_changes)
        if tab is None:
            return
        if (on or any_live) and not {tab.session, *tab.frames.values()} <= tab.design_in:
            self.chrome.later(lambda: self._design_install(cdp, tab))
        sel = tab.design_sel
        for f in self._design_frames_of(tab):
            fkey = self._design_fkey(tab, f)
            if fkey is None:
                continue
            live = self._design_live(tab, fkey)
            js = json.dumps({"on": on, "held": len(tab.design_pins), "top": f["main"],
                             "elsewhere": sel is not None and (sel["session"], sel["ctx"]) != (f["session"], f["ctx"]),
                             "changes": [{k: c.get(k) for k in DESIGN_PAGE_KEYS} for c in live]})
            if js == f["sent"]:
                continue
            f["sent"] = js
            if f["main"]:
                tab.design_sent = js
            cdp.post("Runtime.evaluate", {"expression": f"window.__agDesignUI && window.__agDesignUI.set({js})",
                                          "contextId": f["ctx"]}, f["session"])

    def _design_left(self, tab: Tab) -> None:
        """`tab` went to another page (or loaded its own again): the changes sent the agent are no longer drawn over it
        -- the page is its source's again -- and are forgotten; those not sent yet are kept, and drawn again."""
        with self.lock:
            self.design_changes = [c for c in self.design_changes if not (c["sent"] and c["tab"] == tab.id)]
        tab.design_sel, tab.design_pins = None, {}

    @staticmethod
    def _design_is_sel(sel: Optional[dict], f: dict, n: Any) -> bool:
        """Whether the script's selection `n` of frame `f` is the one kept."""
        return sel is not None and (sel["session"], sel["ctx"]) == (f["session"], f["ctx"]) and sel["n"] == n

    def _design_said(self, tab: Tab, params: dict, session: str) -> None:
        """What the mode's script told (its binding), from one of the tab's frames: the user left the mode, undid a
        change, selected an element or let go of it, or changed one -- while the mode is on, in the tab shown."""
        try:
            x = json.loads(params.get("payload") or "{}")
        except ValueError:
            return
        f = self._design_frame(tab, session, params.get("executionContextId"))
        with self.lock:
            shown = bool(self.tabs) and self.tabs[self.active] is tab
            on = self.designing
        if f is None or not shown or not isinstance(x, dict):
            return
        t = x.get("t")
        if t == "toggle":                                # its key: also while the mode is off
            return self.chrome.later(lambda: self._design_toggle(tab, f))
        if not on:
            return
        if t == "release":
            def release() -> None:
                self._design_release(self.chrome.conn, tab)
                self._design_resend(tab)
                sel = tab.design_sel
                if sel is not None and (sel["session"], sel["ctx"]) == (f["session"], f["ctx"]):
                    self._design_select(tab, f, sel["n"])
                self._publish()
            self.chrome.later(release)
        elif t == "pin" and isinstance(x.get("n"), int):
            self.chrome.later(lambda: self._design_pin(tab, f, x["n"], str(x.get("state") or "")))
        elif t == "leave":
            self.chrome.later(lambda: self.set_design(False))
        elif t == "undo":
            self.chrome.later(self.design_undo)
        elif t == "select" and isinstance(x.get("n"), int):
            self.chrome.later(lambda: self._design_select(tab, f, x["n"]))
        elif t == "deselect":
            if self._design_is_sel(tab.design_sel, f, x.get("n")):
                tab.design_sel = None
                self.chrome.later(self._publish)
        elif t == "change":
            self.chrome.later(lambda: self._design_change(tab, f, x))
        elif t == "text":
            self.chrome.later(lambda: self._design_text(tab, f, x))
        elif t == "move":
            self.chrome.later(lambda: self._design_move(tab, f, x))

    def _design_select(self, tab: Tab, f: dict, n: int) -> None:
        """The element the user selected (frame `f`'s script's `n`th selection): what it is called, where it is in its
        frame, the components that draw it and the rules that style it, kept for the changes made to it
        (`design_sel`) -- and its script answered which rule each property's change goes to (design.targets). The
        other frames are told the selection is elsewhere (`_design_push`), and drop theirs."""
        cdp, s, ctx = self.chrome.conn, f["session"], f["ctx"]
        if cdp is None:
            return
        try:
            got = cdp.call("Runtime.evaluate", {"expression": f"__agDesignUI.selOf({int(n)})", "contextId": ctx}, s)
            obj = (got.get("result") or {}).get("objectId")
            if not obj:
                return                                   # (another selected since)
            self._design_doc(cdp, tab, s)
            node_id = cdp.call("DOM.requestNode", {"objectId": obj}, s)["nodeId"]
            matched = cdp.call("CSS.getMatchedStylesForNode", {"nodeId": node_id}, s)
            node = cdp.call("DOM.describeNode", {"objectId": obj}, s)["node"]["backendNodeId"]
            info = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "returnByValue": True,
                                                       "functionDeclaration": f"function () {{ return ({PICK_JS})(this, 0); }}"},
                            s)["result"]["value"]
            role, name = self._ax(cdp, _Session(s), node)
        except (BrowserError, KeyError, TypeError):
            return
        if not f["main"] and not f.get("url"):
            self._design_frame_url(tab, f)
        found = browser_design.targets(matched)
        role = role if role not in ("", "generic", "none") else info["tag"]
        label = _named(role, name or info.get("text", "")[:80])
        tab.design_sel = {"n": n, "node": node, "session": s, "ctx": ctx, "main": f["main"],
                          "fkey": self._design_fkey(tab, f), "url": tab.url if f["main"] else f.get("url", ""),
                          "path": info.get("selector") or info["tag"], "label": label,
                          "component": self._design_component(cdp, s, node), "rules": found["rules"]}
        answer = {"n": n, "label": label, "targets": found["targets"], "primary": found["primary"],
                  "pins": tab.design_pins.get((s, node), []),
                  "rules": [{"selector": r["selector"], "wraps": r["wraps"]} for r in found["rules"]]}
        cdp.post("Runtime.evaluate", {"expression": f"window.__agDesignUI && window.__agDesignUI.matched({json.dumps(answer)})",
                                      "contextId": ctx}, s)
        self._publish()

    @staticmethod
    def _design_component(cdp: Cdp, session: str, node: int) -> List[str]:
        """The components that draw the element, innermost first, as its framework names them (design.COMPONENT_JS:
        read in its frame's own world, where its framework's marks are)."""
        try:
            obj = cdp.call("DOM.resolveNode", {"backendNodeId": node}, session)["object"]["objectId"]
            got = cdp.call("Runtime.callFunctionOn", {
                "objectId": obj, "returnByValue": True,
                "functionDeclaration": f"function () {{ return ({browser_design.COMPONENT_JS})(this); }}"}, session)
            value = (got.get("result") or {}).get("value")
            return [str(v)[:200] for v in value[:4]] if isinstance(value, list) else []
        except (BrowserError, KeyError, TypeError):
            return []

    def _design_where(self, cdp: Cdp, tab: Tab, f: dict, rule: dict) -> dict:
        """Where a rule is from (design.where): its sheet as Chrome told of it, the element that holds the sheet, its
        source map -- in frame `f`'s session."""
        s, key = f["session"], (f["session"], rule["sheet"])
        end = time.time() + 0.5
        while key not in tab.sheets and time.time() < end:   # (told as CSS.enable is answered: a moment)
            time.sleep(0.02)
        header = tab.sheets.get(key) or {}
        attrs: Dict[str, str] = {}
        if header.get("ownerNode"):
            try:
                a = cdp.call("DOM.describeNode", {"backendNodeId": header["ownerNode"]}, s)["node"].get("attributes") or []
                attrs = dict(zip(a[0::2], a[1::2]))
            except (BrowserError, KeyError):
                pass
        return browser_design.where(rule, header, attrs, self._design_map(cdp, tab, f, header))

    def _design_map(self, cdp: Cdp, tab: Tab, f: dict, header: dict) -> Optional["browser_design.SourceMap"]:
        """A stylesheet's source map, read once: given in its own address, else fetched by its frame (it is the
        frame's own file); None if it has none or it can't be read."""
        url = str(header.get("sourceMapURL") or "")
        if not url:
            return None
        if url in tab.maps:
            return tab.maps[url]
        base = str(header.get("sourceURL") or (tab.url if f["main"] else f.get("url")) or tab.url)
        text = browser_design.inline_map(url)
        try:
            if text is None:
                full = urllib.parse.urljoin(base, url)
                base = full
                js = (f"fetch({json.dumps(full)}).then((r) => (r.ok ? r.text() : '')).then((t) => "
                      f"(t.length > {browser_design.MAX_MAP} ? '' : t)).catch(() => '')")
                got = cdp.call("Runtime.evaluate", {"expression": js, "contextId": f["ctx"], "awaitPromise": True,
                                                    "returnByValue": True}, f["session"], timeout=5)
                text = (got.get("result") or {}).get("value") or None
            tab.maps[url] = browser_design.SourceMap(text, base) if text else None
        except (BrowserError, ValueError, KeyError, TypeError):
            tab.maps[url] = None
        return tab.maps[url]

    def _design_change(self, tab: Tab, f: dict, x: dict) -> None:
        """A property of the selected element changed (its gesture over): kept as a change in the rule the script was
        told it goes to (`_design_select`), or on the element alone. Only what the mode changes (design.PROPS), a
        value that is one declaration's."""
        cdp, sel = self.chrome.conn, tab.design_sel
        prop = str(x.get("prop") or "")
        after = " ".join(str(x.get("value") or "").split())
        before = " ".join(str(x.get("before") or "").split())[:browser_design.MAX_VALUE]
        if cdp is None or not self._design_is_sel(sel, f, x.get("n")) or prop not in browser_design.PROPS or not after \
                or len(after) > browser_design.MAX_VALUE or re.search(r"[{};<>]", after):
            return
        # its rule: the one the script drew the change in, by its selector and what it is inside -- one of those that
        # style the element (a rule told the script before a state was held may no longer be)
        rule = next((r for r in reversed(sel["rules"]) if r["selector"] == x.get("selector") and r["wraps"] == x.get("wraps")),
                    None) if x.get("scope") == "rule" else None
        if x.get("scope") == "rule" and rule is None:
            return
        if rule is not None:
            if "where" not in rule:
                rule["where"] = self._design_where(cdp, tab, f, rule)
            count = x.get("count")
            place = {"scope": "rule", "selector": rule["selector"], "wraps": rule["wraps"], "mark": None,
                     "declared": rule["declared"].get(prop, ""), "where": rule["where"],
                     "count": count if isinstance(count, int) and not isinstance(count, bool) else None}
            key = ("rule", rule["selector"], tuple(rule["wraps"]), prop)
        else:
            mark = str(x.get("mark") or "")
            if not re.fullmatch(r"m[a-z0-9]{1,12}", mark):
                return
            place = {"scope": "element", "selector": "", "wraps": [], "mark": mark}
            key = ("element", mark, prop)
        self._design_keep(tab, sel, key, {"kind": "style", "prop": prop, "before": before, "after": after, **place})

    def _design_text(self, tab: Tab, f: dict, x: dict) -> None:
        """The selected element's text rewritten -- with its markup before and after where its words have elements of
        their own (bold, a link), for the page to draw it again as it was edited, those kept. Kept by the element's
        identity in its document (`el`, `doc`: DESIGN_JS's `tidOf`), not its path: an element the page put at the same
        path in its place (a tour's next bubble) is another element, its text a change of its own."""
        sel = tab.design_sel
        before, after = (str(x.get(k) or "")[:browser_design.MAX_TEXT] for k in ("before", "after"))
        if not self._design_is_sel(sel, f, x.get("n")):
            return
        if not after.strip():                            # its text deleted
            after = ""
        html = [x.get(k) for k in ("html_before", "html_after")]
        markup = {"html_before": html[0], "html_after": html[1]} \
            if all(isinstance(h, str) and len(h) <= browser_design.MAX_HTML for h in html) else {}
        el, doc = (str(x.get(k) or "") for k in ("el", "doc"))
        who = {"el": el, "doc": doc} if re.fullmatch(r"t[a-z0-9]{1,16}", el) and re.fullmatch(r"d[a-z0-9]{1,16}", doc) else {}
        self._design_keep(tab, sel, ("text", who["el"]) if who else ("text", sel["path"]),
                          {"kind": "text", "prop": "text", "scope": "element", "selector": "", "wraps": [], "mark": None,
                           "before": before, "after": after, **who, **markup})

    def _design_move(self, tab: Tab, f: dict, x: dict) -> None:
        """The selected element dragged to another place among its parent's elements: from `from` to `to` (from 0), of
        `count`, between `prev` and `next` now."""
        sel = tab.design_sel
        mark = str(x.get("mark") or "")
        places = [x.get(k) for k in ("from", "to", "count")]
        if not self._design_is_sel(sel, f, x.get("n")) or not re.fullmatch(r"m[a-z0-9]{1,12}", mark) \
                or any(not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 10_000 for v in places):
            return
        was, to, count = places
        self._design_keep(tab, sel, ("move", mark), {
            "kind": "move", "prop": "place", "scope": "element", "selector": "", "wraps": [], "mark": mark,
            "before": f"{was + 1} of {count}", "after": f"{to + 1} of {count}", "from": was, "to": to,
            **{k: str(x.get(k) or "")[:120] for k in ("prev", "next", "parent")}})

    def _design_keep(self, tab: Tab, sel: dict, key: tuple, change: dict) -> None:
        """A change kept, by the frame it is in: one of the same thing not sent yet takes its new value -- gone if that
        is the value it began with -- else a new one, d1, d2, ... The oldest are dropped past design.KEEP."""
        fkey = sel["fkey"]
        if fkey is None:
            return
        with self.lock:
            had = next((c for c in self.design_changes if not c["sent"] and c["tab"] == tab.id and c["frame"] == fkey
                        and c["key"] == key), None)
            if had is not None:
                if change["after"] == had["before"]:
                    self.design_changes.remove(had)
                else:
                    had.update({k: change[k] for k in ("after", "count", "to", "prev", "next", "html_after") if change.get(k) is not None})
            elif change["after"] != change["before"]:
                self.design_n += 1
                self.design_changes.append({"id": f"d{self.design_n}", "key": key, "tab": tab.id, "frame": fkey,
                                            "url": sel["url"], "page": "" if sel["main"] else tab.url,
                                            "path": sel["path"], "label": sel["label"],
                                            "component": sel["component"], "sent": False, "image": None, **change})
                del self.design_changes[:-browser_design.KEEP]
        self._publish()

    def design_undo(self, cid: str = "") -> dict:
        """A change not sent yet undone: `cid`, else the last made. The page shows it as it was."""
        with self.lock:
            pending = [c for c in self.design_changes if not c["sent"]]
            gone = next((c for c in pending if c["id"] == cid), None) if cid else (pending[-1] if pending else None)
            if gone is not None:
                self.design_changes.remove(gone)
        if gone is None and cid:
            raise BrowserError(f"no change {cid} to undo", 404)
        self._publish()
        return self.state()["design"]

    def design_reset(self) -> dict:
        """Every change not sent yet undone."""
        with self.lock:
            self.design_changes = [c for c in self.design_changes if c["sent"]]
        self._publish()
        return self.state()["design"]

    def design_clear(self) -> int:
        """The changes sent the agent taken off the page, which shows what its source gives: once it has made them
        there (the design tool). -> how many."""
        with self.lock:
            n = sum(1 for c in self.design_changes if c["sent"])
            self.design_changes = [c for c in self.design_changes if not c["sent"]]
        self._publish()
        return n

    def design_send(self, ids: list, send: Callable[[str], None]) -> None:
        """Send the changes shown in the picker. They stay drawn on the page until cleared or reloaded."""
        with self.sending_selection:
            with self.lock:
                pending = [c for c in self.design_changes if not c["sent"] and c["id"] in ids]
                if not pending or len(pending) != len(ids):
                    raise BrowserError("Some design changes are no longer pending. Open Send to agent again.", 409)
                before = [dict(c) for c in pending]
            pictures = [dict(c) for c in before]
            self._design_pictures(pictures)
            send("\n".join([browser_design.SEND_HEAD, *browser_design.lines(pictures), browser_design.SEND_TAIL]))
            with self.lock:
                for current, original, sent in zip(pending, before, pictures):
                    if current == original:
                        current.update(sent, sent=True)
                if not any(not c["sent"] for c in self.design_changes):
                    self.designing = False
            self._publish()

    def _design_pictures(self, pending: List[dict]) -> None:
        """A picture of each changed element as it looks now, with the changes on and the mode's own marks out of the
        way, in whichever frame of the page shown it is (one elsewhere has none): its box from its frame's session --
        the page's coordinates for a frame of the page's own session, its frame's for a frame of another site, moved
        by where that frame is (`offset`)."""
        cdp = self.chrome.conn
        with self.lock:
            tab = self.tabs[self.active] if self.tabs and not self.tabs[self.active].unloaded else None
        if cdp is None or tab is None:
            return
        frames = {self._design_fkey(tab, f): f for f in self._design_frames_of(tab)}
        frames.pop(None, None)
        if not frames:
            return

        def said(f: dict, js: str) -> dict:
            return cdp.call("Runtime.evaluate", {"expression": js, "contextId": f["ctx"]}, f["session"]).get("result") or {}
        for f in frames.values():
            _quietly(lambda f=f: said(f, "__agDesignUI.veil(true)"))
        try:
            m = cdp.call("Page.getLayoutMetrics", {}, tab.session)
            v = m.get("cssLayoutViewport") or m.get("layoutViewport") or {}
            vw, vh = float(v.get("clientWidth") or 1e6), float(v.get("clientHeight") or 1e6)
            done: Dict[tuple, Optional[str]] = {}
            for c in pending:
                f = frames.get(c.get("frame")) if c["tab"] == tab.id else None
                if f is None:
                    continue
                el = c.get("el") if c.get("kind") == "text" else None   # a text change's element: the one rewritten, or none
                k = (c["frame"], c["path"], el)
                if k not in done:
                    done[k] = None
                    at = json.dumps({"mark": c.get("mark"), "path": c["path"], **({"el": el} if el else {})})
                    obj = said(f, f"__agDesignUI.find({at})").get("objectId")
                    quads = cdp.call("DOM.getContentQuads", {"objectId": obj}, f["session"]).get("quads") if obj else None
                    if quads:
                        xs, ys = quads[0][0::2], quads[0][1::2]
                        ox = oy = 0.0
                        if f["session"] != tab.session:
                            ft = self.frame_tab(next((t for t, s in tab.frames.items() if s == f["session"]), ""))
                            ox, oy = self.offset(cdp, ft) if ft is not None else (0.0, 0.0)
                        x0, y0 = max(0.0, min(xs) + ox - 8), max(0.0, min(ys) + oy - 8)
                        x1, y1 = min(vw, max(xs) + ox + 8), min(vh, max(ys) + oy + 8)
                        if x1 - x0 > 1 and y1 - y0 > 1:
                            done[k] = _save_png(cdp.call("Page.captureScreenshot", {
                                "format": "png", "clip": _clip(cdp, tab, x0, y0, x1 - x0, y1 - y0, self.viewport[2] / self._drawn_at(cdp))},
                                tab.session)["data"])
                c["image"] = done[k]
        except (BrowserError, KeyError, ValueError):
            pass
        finally:
            for f in frames.values():
                _quietly(lambda f=f: said(f, "__agDesignUI.veil(false)"))

    def _cue_said(self, tab: Tab, params: dict) -> None:
        """What CUES_JS told: the Area the user drew; or what they did in the page, for the agent (`note`), as `input`
        notes it from the view's -- unless the agent's action is under way, whose own clicks and typing come here too
        (told before its tool answers)."""
        try:
            x = json.loads(params.get("payload") or "{}")
        except ValueError:
            return
        t = x.get("t") if isinstance(x, dict) else None
        if t == "area":
            box = x.get("box")
            if self.picking == "area" and isinstance(box, list) and len(box) == 4:
                self.chrome.later(lambda: self._picked(box=[float(v) for v in box]))
            return
        if t == "find":                                  # the user's Cmd+F: the view's find bar (`find`)
            return self._find_bar(tab)
        with self.lock:                                  # the agent's own click or typing is told while its action
            agents = self.acting is not None and self.acting_until == 0   # is under way (not in its ACTING_KEEP after)
        if t not in ("click", "typed") or agents or self.designing:   # (design mode: the page got no click)
            return
        now = time.time()
        self.user_at = now
        if t == "click":
            mods = _for_chrome(int(x.get("mods") or 0))
            with self.lock:
                self.clicked, self.behind = now, bool(mods & 6)
            at = (float(x.get("x") or 0), float(x.get("y") or 0))
            self.chrome.later(lambda: self._note_click(tab, *at))
        else:
            self.chrome.later(lambda: self._note_typing(tab))

    def _find_bar(self, tab: Tab) -> None:
        """The view's find bar opened, as for a page's own Cmd+F (`_ui`)."""
        with self.lock:
            self.ui_n += 1
            tab.popup = {"n": self.ui_n, "k": "find", "ctx": None}
        self._publish()

    def _hold(self, on: bool) -> None:
        """While the agent's action is checked and done (`acts`), the user's input held off the page: in the ag app it
        goes to the page itself, not through `input` (which `_users` holds), so the app holds it there."""
        cdp = self.chrome.conn
        if cdp is None or cdp.mode != "app":
            self.held = None
            return
        if on:
            with self.lock:
                tab = self.tabs[self.active] if self.tabs and not self.tabs[self.active].unloaded else None
            if tab is not None:
                self.held = tab.target
                cdp.notify("App.hold", {"targetId": tab.target, "on": True})
        elif self.held is not None:
            cdp.notify("App.hold", {"targetId": self.held, "on": False})
            self.held = None

    def watch(self, page: str, visible: bool) -> None:
        """Whether the page `page` shows its view now (its tab in front, or not)."""
        with self.lock:
            for v in self.viewers:
                if v.page == page:
                    v.visible = visible
        if visible:                                      # (its tab in front, unloaded meanwhile: opened again)
            self.chrome.later(self._recast)

    def watching(self) -> bool:
        """Whether someone watches: a page shows its view, in a tab in front -- the agent's actions then shown
        coming, at a pace they can follow (`Browsers._lead_in`)."""
        with self.lock:
            return any(v.visible for v in self.viewers)

    # -- the agent's tools

    def _forget_refs(self, target: str) -> None:
        with self.lock:
            for ref, (t, _) in list(self.refs.items()):
                if t == target:
                    del self.ref_of[self.refs.pop(ref)]
                    self.named.pop(ref, None)
            self.worlds.pop(target, None)
            for k in [k for k in self.worlds if k.startswith(target + " ")]:
                del self.worlds[k]
            for k in [k for k in self.frame_of if k[0] == target]:
                del self.frame_of[k]
            self.seen.pop(target, None)

    def _ref(self, target: str, node: int, named: Optional[Tuple[str, str]] = None) -> str:
        """The element's ref; `named`: its (role, name) as the snapshot showed it, kept for the check an action on it
        makes (`Browsers._act`)."""
        with self.lock:
            ref = self.ref_of.get((target, node))
            if ref is None:
                self.ref_n += 1
                ref = f"e{self.ref_n}"
                self.refs[ref], self.ref_of[(target, node)] = (target, node), ref
            if named is not None:
                self.named[ref] = named
            return ref

    def resolve(self, ref: str, show: bool = True, wait: float = CALL_WAIT) -> Tuple[Tab, int, str]:
        """A ref's tab, node and live object: the tab made the active one, as the agent works there (but not to `show`
        it: a check's, before the action). `wait`: the most Chrome is waited for."""
        ref = _canon(ref)
        with self.lock:
            if ref in self.refs:
                target, node = self.refs[ref]
            elif ref in self.kept_picks and self.kept_picks[ref].get("kind") == "element":
                target, node = self.kept_picks[ref]["target"], self.kept_picks[ref]["node"]
            elif ref in self.kept_picks:
                kind = "a screenshot" if self.kept_picks[ref]["kind"] == "screenshot" else "an area the user picked"
                raise BrowserError(f"{ref} is {kind}, not an element: use its picture, or a snapshot")
            elif re.fullmatch(r"e\d+", ref) and int(ref[1:]) <= self.ref_n:
                raise BrowserError(f"{ref} is gone: its page changed since (by you, the user, or itself) -- take a new "
                                   f"snapshot")
            else:
                raise BrowserError(f"no element {ref}: take a snapshot for the refs of the page as it is")
        tab = self._tab_of(target=target) or self.frame_tab(target)
        if tab is None:
            raise BrowserError(f"{ref} was in a tab that is closed now, or a frame its page no longer has")
        with self.lock:
            i = self.tabs.index(getattr(tab, "tab", tab))
            if self.calling:
                self.tabs[i].used_at = time.time()
        if i != self.active and show:
            self.switch(i, by_user=False)
        cdp = self.chrome.cdp()
        try:
            obj = cdp.call("DOM.resolveNode", {"backendNodeId": node}, tab.session, timeout=wait)["object"]["objectId"]
        except CdpError:
            raise BrowserError(f"{ref} is gone: the page changed since (by you, the user, or itself) -- take a new "
                               f"snapshot") from None
        return tab, node, obj

    def acting_on(self, label: str, box: Optional[list] = None) -> None:
        with self.lock:
            if self.acting is None or self.acting_until:
                self.acting_since = time.time()
            self.acting, self.acting_until = {"label": label, "box": box}, 0
        if not label.startswith("not "):                 # refused: shown as such, and why, once said (`_refused`)
            self._publish()

    def acted(self) -> None:
        with self.lock:
            if self.acting is not None:
                self.acting_until = time.time() + ACTING_KEEP
        self._publish()

        def clear():                                     # (the view shows it no more already: `state`)
            time.sleep(ACTING_KEEP + 0.05)
            with self.lock:
                if self.acting is not None and self.acting_until and time.time() >= self.acting_until:
                    self.acting = None
        threading.Thread(target=clear, name="ag-browser-acted", daemon=True).start()

    # -- what the agent did, as the user is shown it

    def show(self, ok: bool, text: str, box: Optional[list] = None, el: Optional[Tuple[str, int]] = None,
             detail: str = "") -> None:
        """One of the agent's actions, done (`ok`) or not, as the user is told it ("Clicked "Delete" in "Invoice #4411"",
        "Didn't click "Delete": its row reads "Invoice #4413" now") -- for the view to say, outline (`box`: the
        element it was on, or whose check failed, where it was) and list, the latest SHOWN_KEEP; `el` (its target and
        node): where it is now, asked for (`where`). `detail`: what the agent was told, when not done."""
        with self.lock:
            self.shown_n += 1
            self.shown.append({"i": self.shown_n, "at": int(time.time() * 1000), "ok": ok, "text": text, "box": box,
                               "detail": detail, "el": el})

    def where(self, i: int) -> Optional[list]:
        """Where the element of the agent's action `i` (`show`) is on the screen now: None if it is gone, in a tab not
        shown, or out of view."""
        with self.lock:
            a = next((a for a in self.shown if a["i"] == i), None)
            el = a and a.get("el")
            tab = self.tabs[self.active] if self.tabs else None
        if not el or tab is None or tab.target != el[0] or tab.dialog or not self.chrome.running():
            return None
        return self.box_of(self.chrome.cdp(), tab, el[1])

    def box_of(self, cdp: Cdp, tab: Tab, node: int) -> Optional[list]:
        """Where the element is on the screen, as it is scrolled now: [x, y, width, height], None if gone or out of
        view -- a block (a row, a list item) by what it holds, not its whole width (TIGHT_JS)."""
        try:
            quads = cdp.call("DOM.getContentQuads", {"backendNodeId": node}, tab.session, timeout=EXPECT_WAIT).get("quads")
        except BrowserError:
            return None
        if not quads:
            return None
        dx, dy = self.offset(cdp, tab)                   # (a frame of another site's element: where the frame is)
        xs, ys = [x + dx for x in quads[0][0::2]], [y + dy for y in quads[0][1::2]]
        box = [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]
        try:
            obj = cdp.call("DOM.resolveNode", {"backendNodeId": node}, tab.session, timeout=EXPECT_WAIT)["object"]["objectId"]
            got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": TIGHT_JS, "returnByValue": True},
                           tab.session, timeout=EXPECT_WAIT)
            tight = (got.get("result") or {}).get("value")
        except (BrowserError, KeyError):
            tight = None
        if isinstance(tight, list) and len(tight) == 4:  # (from its own corner: so in a frame too)
            box = [box[0] + tight[0], box[1] + tight[1], tight[2], tight[3]]
        w, h = self.viewport[:2]
        return box if box[0] < w and box[1] < h and box[0] + box[2] > 0 and box[1] + box[3] > 0 else None

    def located(self, ref: str) -> Optional[Tuple[str, int]]:
        """A ref's (target, backend node), as last known -- no call to Chrome: None if it names none."""
        ref = _canon(ref)
        with self.lock:
            if ref in self.refs:
                return self.refs[ref]
            p = self.kept_picks.get(ref)
            return (p["target"], p["node"]) if p and p.get("kind") == "element" else None


def _pick_lines(p: dict) -> List[str]:
    if p.get("kind") == "screenshot":
        out = [f"Screenshot [{p['id']}]: {p['label']}"]
    elif p.get("kind") == "area":
        x, y, w, h = p["box"]
        out = [f"[{p['id']}] an area {w}×{h} at ({x}, {y}) of the page"]
        if p.get("text"):
            out.append(f"  text in it: {json.dumps(p['text'][:600], ensure_ascii=False)}")
    else:
        out = [f"[{p['id']}] {p['label']}", f"  where: {p.get('selector') or p.get('tag')}"]
        if p.get("html"):
            out.append(f"  html: {p['html']}")
        if p.get("styles"):
            out.append("  styles: " + "; ".join(f"{k} {v}" for k, v in p["styles"].items()))
    if p.get("image"):
        out.append(f"  image: {p['image']}")
    return out


def _a(word: Optional[str]) -> str:
    word = word or "a"
    return ("An " if word[:1] in "aeiou" else "A ") + word


def _canon(ref) -> str:
    """A ref as the agent may write it ("[e12]", "ref=e12"), as it is: e12."""
    ref = str(ref or "").strip().strip("[]")
    return ref[4:] if ref.startswith("ref=") else ref


#: A ref given as an element's role and name, as a snapshot writes them: button "Save" (`Browsers._by_name`).
NAMED_REF = re.compile(r'([A-Za-z]+)\s+"((?:[^"\\]|\\.)*)"')
#: What `fill` ticks (true or false), and what it chooses in (an option by its text); FIELDS it types into.
TICKS = {"checkbox", "radio", "switch", "menuitemcheckbox", "menuitemradio"}
CHOICES = {"combobox", "listbox", "menu", "menubar", "tree", "radiogroup"}


def _js(text: str) -> str:
    """A JavaScript string of `text`, single-quoted (as checks in JSON read best)."""
    return "'" + str(text).replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"


def _truth(value: Any) -> Optional[bool]:
    """A checkbox's value as `fill` is given it: true or false (or as words); None for anything else."""
    if isinstance(value, bool):
        return value
    v = str(value).strip().lower()
    return True if v in ("true", "on", "yes", "checked", "1") else False if v in ("false", "off", "no", "unchecked", "0") \
        else None


def _held(line: str) -> Tuple[str, frozenset]:
    """What an outline's line (`_entries`) says a field holds: its value, and whether it is checked, selected or
    pressed (`Browsers._as_seen`)."""
    m = re.search(r': ("(?:[^"\\]|\\.)*")$', line)
    try:
        value = json.loads(m.group(1)) if m else ""
    except ValueError:
        value = ""
    st = re.search(r'\] \(([^)]*)\)', line)
    states = frozenset(x.strip() for x in st.group(1).split(",")) & {"checked", "selected", "pressed"} if st else frozenset()
    return value, states


def _option_of(value: str, texts: List[str]) -> Any:
    """Which of a drop-down's options' `texts` is `value`: the one that is it (spaces and case aside), else the one
    that begins with it, else the one holding it -- its index; or why none is, as the agent is told it."""
    v = " ".join(value.split()).lower()
    norm = [" ".join(t.split()).lower() for t in texts]
    for test in (lambda t: t == v, lambda t: t.startswith(v), lambda t: v in t):
        hits = [i for i, t in enumerate(norm) if test(t)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return (f"{len(hits)} options match {_q(value)}: " + ", ".join(_q(texts[i], 50) for i in hits[:10])
                    + " -- give the whole text of the one you mean")
    return (f"no option {_q(value)}: it shows " + ", ".join(_q(t, 50) for t in texts[:30])
            + (f" and {len(texts) - 30} more" if len(texts) > 30 else ""))


def _same(a: Tuple[str, str], b: Tuple[str, str]) -> bool:
    """Whether two (role, name)s are the same, but for how their spaces run."""
    return [" ".join(str(x or "").split()) for x in a] == [" ".join(str(x or "").split()) for x in b]


def _named(role: str, name: str) -> str:
    name = " ".join(str(name or "").split())
    return f"{role} {json.dumps(name[:80], ensure_ascii=False)}" if name else role


def _q(text: str, most: int = 60) -> str:
    """Text as the user is shown it, quoted: its spaces run together, cut to `most` characters."""
    text = " ".join(str(text or "").split())
    return '"' + (text if len(text) <= most else text[:most - 1].rstrip() + "…") + '"'


def _site(url: str) -> str:
    """A URL as the user is told it: no scheme, no www., no / at its end; a file by its name."""
    if url.startswith("file:"):
        return _q(os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(url).path.rstrip("/"))) or url, 60)
    if url == "about:blank":
        return "a blank page"
    short = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    return short if len(short) <= 60 else short[:59] + "…"


#: The tools that only look at the page: shown as they look ("Looking at the page"), with no pause.
READS = frozenset({"snapshot", "find", "text", "screenshot", "console", "network", "save"})
#: The tools whose result tells what they changed on the page (`Browsers._told_changes`).
REPORTS = frozenset({"click", "mouse", "drag", "type", "press", "select", "hover", "scroll", "navigate", "back",
                     "forward", "reload", "tabs", "evaluate", "upload", "dialog", "wait"})


def _with_report(content: list, report: str) -> list:
    """A result refused (or done) for what the page shows, with what changed on it (`Browsers._changes`): told to
    decide again from it, not to take a snapshot. A check refused on a page nothing changed on since the agent saw it
    was not so of that page: told so, the report left out."""
    said = "\n".join(c.get("text", "") for c in content if c.get("type") == "text")
    if report == "The page shows no change." and "the page changed itself" in said:
        return [{**c, "text": re.sub(
            r"\nThe user clicked, typed and navigated nothing since you last saw the page[^\n]*\n"
            r"Take a new snapshot, and decide again\.",
            "\nNothing changed since you last saw the page: the check is not so of the page as you saw it -- write it "
            "from what the page shows (an element that is no field has no `value`).", c["text"])}
            if c.get("type") == "text" else c for c in content]
    return [*[{**c, "text": c["text"].replace("Take a new snapshot, and decide again.",
                                              "Decide again from the page as it is now, below.")}
              if c.get("type") == "text" else c for c in content], {"type": "text", "text": report}]


def _bare(line: str) -> str:
    """An outline's line as compared with what the agent saw (`Browsers._changes`): but for its focus, which moves
    with every click."""
    return line.replace(" (focused)", "").replace("focused, ", "").replace(", focused", "")


def _cue(name: str, args: dict) -> dict:
    """Where an action acts outside the page, for the view to point at it: the address it opens (its address bar), the
    tab it switches to, closes or opens (its tabs), the key it presses on the page as a whole, the way it scrolls it."""
    if name == "navigate":
        try:
            return {"url": _url(str(args.get("url") or ""))}
        except BrowserError:
            return {}
    if name == "tabs" and args.get("action") in ("new", "switch", "close"):
        return {"action": args["action"], "index": args.get("index")}
    if name == "press" and not args.get("ref"):
        return {"key": str(args.get("key") or "")[:30]}
    if name == "scroll" and not args.get("ref"):
        return {"direction": args.get("direction") if args.get("direction") in ("up", "down", "left", "right") else "down"}
    return {}


def _context(b: "Browser", name: str, args: dict) -> dict:
    """What an action's words to the user need from before it: the tab it switches to or closes (its title), the
    dialog it answers."""
    ctx: dict = {}
    try:
        if name == "tabs" and args.get("action") in ("switch", "close"):
            t = b.tab(int(args.get("index") or 0) - 1, wake=False)   # (its title: kept while unloaded)
            ctx["title"] = t.title or t.url
        elif name == "dialog":
            ctx["dialog"] = b.tab().dialog
    except (BrowserError, TypeError, ValueError):
        pass
    return ctx


def _phrases(b: "Browser", name: str, args: dict, on: Optional[dict], ctx: dict) -> Tuple[str, str, str]:
    """An action of the agent's as the user is told it: (while it acts, once done, not done) -- "Clicking "Delete"",
    "Clicked "Delete" in "Invoice #4411"", "Didn't click "Delete"". Its element named as the page names it, else by
    its role; the row or item it is in (`on`: `Browsers._seen`), where its name alone says too little or it is
    clicked; what was typed into a password field never said. Empty ones for a tool that does nothing to the page."""
    it = within = ""
    ref = _canon(args["ref"]) if args.get("ref") else ""
    if ref:
        role, nm = (on["role"], on["name"]) if on and (on["role"] or on["name"]) else b.named.get(ref) or ("", "")
        pick = b.kept_picks.get(ref) or {}
        role, nm = role or pick.get("role") or "", nm or pick.get("name") or ""
        it = _q(nm) if nm.strip() else ("an " if role[:1] in "aeiou" else "a ") + (role if role and role != "generic" else "element")
        if on and on.get("within") and _q(on["within"]) != it and (name in ("click", "hover", "press", "scroll", "evaluate")
                                                                   or not nm.strip()):
            within = f" in {_q(on['within'])}"
    if not ref and ctx.get("point"):                     # a point (`mouse`, `drag`): what is there (`Browsers._spots`)
        it = ctx["point"]
    if name == "mouse":                                  # said as the tool it does at a point
        name = {"hover": "hover", "scroll": "scroll"}.get(str(args.get("action") or "click"), "click")
        if name == "scroll" and not args.get("direction"):
            args = {**args, "direction": "down"}
    if name == "drag":
        to = ctx.get("to") or "another place"
        return f"Dragging {it} to {to}", f"Dragged {it} to {to}", f"Didn't drag {it}"
    if name == "click":
        button, count = args.get("button"), _count(args, quiet=True)
        v = "press and hold" if args.get("hold") else "triple-click" if count == 3 else "double-click" if count == 2 \
            else "right-click" if button == "right" else "middle-click" if button == "middle" else "click"
        ing, ed = {"click": ("Clicking", "Clicked"), "double-click": ("Double-clicking", "Double-clicked"),
                   "triple-click": ("Triple-clicking", "Triple-clicked"),
                   "press and hold": ("Pressing and holding", "Pressed and held"),
                   "right-click": ("Right-clicking", "Right-clicked"), "middle-click": ("Middle-clicking", "Middle-clicked")}[v]
        return f"{ing} {it}{within}", f"{ed} {it}{within}", f"Didn't {v} {it}"
    if name == "type":
        text = str(args.get("text") or "")
        did = (f"Typed into {it}" if on and on.get("pw") else f"Typed {_q(text, 40)} into {it}") if text else f"Cleared {it}"
        return f"Typing into {it}{within}", did + within + (", then pressed Enter" if args.get("submit") else ""), \
            f"Didn't type into {it}"
    if name == "press":
        n = int(_number(args, "repeat", 1, REPEAT_MOST, 1, whole=True, quiet=True))
        key, at = str(args.get("key") or "") + (f" {n} times" if n > 1 else ""), f" in {it}{within}" if it else ""
        return f"Pressing {key}{at}", f"Pressed {key}{at}", f"Didn't press {key}" + (f" in {it}" if it else "")
    if name == "select":
        values = [str(v) for v in args.get("values") or []]
        chose = ", ".join(_q(v, 30) for v in values[:3]) + (f" and {len(values) - 3} more" if len(values) > 3 else "")
        return f"Choosing {chose} in {it}{within}", f"Chose {chose} in {it}{within}", f"Didn't choose {chose} in {it}"
    if name == "hover":
        return f"Pointing at {it}{within}", f"Pointed at {it}{within}", f"Didn't point at {it}"
    if name == "scroll":
        d = args.get("direction")
        if it and not d:
            return f"Bringing {it} into view", f"Brought {it} into view", f"Didn't bring {it} into view"
        at = f" in {it}{within}" if it else ""
        return f"Scrolling {d or 'down'}{at}", f"Scrolled {d or 'down'}{at}", f"Didn't scroll {d or 'down'}" + (f" in {it}" if it else "")
    if name == "navigate":
        try:
            url, words = _typed(str(args.get("url") or ""))
        except BrowserError:
            url, words = "", None
        if words:
            return f"Searching Google for {_q(words, 40)}", f"Searched Google for {_q(words, 40)}", \
                f"Didn't search Google for {_q(words, 40)}"
        site = _site(url) if url else _q(str(args.get("url") or ""))
        return f"Opening {site}", f"Opened {site}", f"Didn't open {site}"
    if name in ("back", "forward", "reload"):
        return {"back": ("Going back", "Went back", "Didn't go back"),
                "forward": ("Going forward", "Went forward", "Didn't go forward"),
                "reload": ("Reloading the page", "Reloaded the page", "Didn't reload the page")}[name]
    if name == "tabs":
        action = args.get("action")
        if action == "new":
            try:
                at = f"{_site(_url(str(args['url'])))} in " if args.get("url") else ""
            except BrowserError:
                at = ""
            return f"Opening {at}a new tab", f"Opened {at}a new tab", f"Didn't open {at}a new tab"
        n = f"tab {args.get('index')}" + (f" {_q(ctx['title'], 40)}" if ctx.get("title") else "")
        if action == "switch":
            return f"Switching to {n}", f"Switched to {n}", f"Didn't switch to {n}"
        if action == "close":
            return f"Closing {n}", f"Closed {n}", f"Didn't close {n}"
        return "", "", ""
    if name == "evaluate" and str(args.get("says") or "").strip():
        says = " ".join(str(args["says"]).split())[:90]
        on_it = f" on {it}{within}" if it else ""
        return f"{says[:1].upper()}{says[1:]}{on_it}", f"Ran a script {says}{on_it}", f"Didn't run the script {says}"
    if name == "evaluate":
        on_it = f" on {it}{within}" if it else ""
        return f"Running a script{on_it}", f"Ran a script{on_it}", "Didn't run a script" + (f" on {it}" if it else "")
    if name == "upload":
        files = [os.path.basename(str(p)) for p in args.get("paths") or []]
        given = (_q(files[0], 40) if files else "files") + (f" and {len(files) - 1} more" if len(files) > 1 else "")
        it = it or "the page's file input"
        return f"Giving {given} to {it}", f"Gave {given} to {it}", f"Didn't give {given} to {it}"
    if name == "dialog":
        d = ctx.get("dialog") or {}
        what = f"the {d.get('type') or 'dialog'}" + (f" {_q(d['message'], 50)}" if d.get("message") else "")
        did = "Closed" if d.get("type") == "alert" else "Accepted" if args.get("accept") else "Dismissed"
        return f"Answering {what}", f"{did} {what}", f"Didn't answer {what}"
    if name == "wait" and args.get("text"):
        return f"Waiting for {_q(str(args['text']), 40)}", "", ""
    if name in ("snapshot", "screenshot"):
        return (f"Looking at {it}" if it else "Looking at the page"), "", ""
    if name == "text":
        return "Reading the page's text", "", ""
    if name == "find":
        what = " ".join(x for x in (str(args.get("role") or "").strip(), _q(str(args["text"]), 40) if args.get("text")
                                    else "") if x)
        return f"Looking for {what or 'elements'}", "", ""
    if name == "console":
        return "Reading the page's console", "", ""
    if name == "network":
        return "Reading the page's requests", "", ""
    if name == "save":
        kind = str(args.get("format") or "mhtml").upper()
        return f"Saving the page as {kind}", f"Saved the page as {kind}", f"Didn't save the page as {kind}"
    return "", "", ""


def _free_id(tabs: List["Tab"], had: str = "") -> str:
    """A tab's id (Tab.id) none of `tabs` has: `had` (the one it had, kept with its pages) where it is free, else a new
    one."""
    taken = {t.id for t in tabs}
    tid = had if had and re.fullmatch(r"[0-9a-f]{1,32}", had) else ""
    while not tid or tid in taken:
        tid = secrets.token_hex(TAB_ID_BYTES)
    return tid


def tab_link(key: str, tab: "Tab") -> str:
    """The link to `tab` of Browser `key` (TAB_FORM): a click shows that Browser at that tab."""
    return f"ag://{APP}/tab/{tab.id}?instance={key}"


def _openable(url: str) -> bool:
    return bool(re.match(r"(https?|file|about|data|chrome):", url or ""))


def _url(url: str) -> str:
    """What the user or agent typed, as the URL it opens (`_typed`)."""
    return _typed(url)[0]


def _typed(text: str) -> Tuple[str, Optional[str]]:
    """What the user or agent typed in the address bar, as Chrome's address bar takes it: the URL it opens, and the
    words searched for when it searches Google for them (else None). An address -- a scheme added to a host, http for
    one on this machine; a path a file -- when it is one; else words: with a space, a host with no dot or of no
    top-level domain there is (numpy.array, but numpy.org a site), an email address. A ? first searches for the rest."""
    text = (text or "").strip()
    if not text:
        raise BrowserError("which page?")
    if text.startswith("?"):
        return _searched(text[1:].strip())
    port = re.match(r"[\w.-]+:\d{1,5}(?:[/?#]|$)", text)   # a host and its port, which looks like a scheme too
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", text) and not port:
        if _openable(text):
            return text, None
        if re.search(r"\s", text):                     # "Attention: is all you need"
            return _searched(text)
        raise BrowserError(f"not a page the browser opens: {text}")
    if text.startswith("/") or text.startswith("~"):
        return "file://" + os.path.abspath(os.path.expanduser(text)), None
    if re.search(r"\s", text):
        return _searched(text)
    if re.match(r"(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])([:/?#]|$)", text, re.I):
        return "http://" + text, None
    host = re.split(r"[/?#]", text, maxsplit=1)[0]
    name = re.sub(r":\d+$", "", host).rstrip(".").lower()
    if "@" in host or not re.fullmatch(r"[\w-]+(\.[\w-]+)*", name):
        return _searched(text)
    if port or re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", name):
        return "https://" + text, None
    tld = name.rpartition(".")[2]
    try:
        tld = tld.encode("idna").decode("ascii")       # .рф as xn--p1ai, as the list has it
    except UnicodeError:
        pass
    return ("https://" + text, None) if "." in name and tld in TLDS else _searched(text)


def _searched(words: str) -> Tuple[str, Optional[str]]:
    if not words:
        raise BrowserError("search for what?")
    return SEARCH + urllib.parse.quote_plus(words), words


def _clip(cdp: "Cdp", tab: "Tab", x: float, y: float, w: float, h: float, scale: float = 1.0) -> dict:
    """A screenshot's clip of what shows at (x, y, w, h) in the viewport: Chrome takes it in the document's
    coordinates, so where it is scrolled to is added."""
    try:
        m = cdp.call("Page.getLayoutMetrics", {}, tab.session)
        v = m.get("cssLayoutViewport") or m.get("layoutViewport") or {}
        px, py = float(v.get("pageX") or 0), float(v.get("pageY") or 0)
    except CdpError:
        px = py = 0.0
    return {"x": x + px, "y": y + py, "width": w, "height": h, "scale": scale}


def _quietly(job: Callable[[], Any]) -> None:
    """`job` done, what Chrome refuses of it let be (a frame gone meanwhile)."""
    try:
        job()
    except BrowserError:
        pass


def _scroll(cdp: "Cdp", tab: "Tab") -> Tuple[float, float]:
    """Where the tab's page is scrolled to: the document's point at the top left of the page as shown."""
    try:
        m = cdp.call("Page.getLayoutMetrics", {}, tab.session)
        v = m.get("cssLayoutViewport") or m.get("layoutViewport") or {}
        return float(v.get("pageX") or 0), float(v.get("pageY") or 0)
    except CdpError:
        return 0.0, 0.0


def _xy(x: Any, y: Any, viewport: Tuple[float, float, float], what: str = "`x` and `y`") -> Tuple[float, float]:
    """A point of the page as shown, given as its pixels from the left and the top (as a screenshot of it has them;
    `what`: the arguments that gave it, to say) -- a BrowserError if it is not one, or not on the page as shown."""
    w, h, _ = viewport
    try:
        if isinstance(x, bool) or isinstance(y, bool):
            raise ValueError
        px, py = float(x), float(y)
    except (TypeError, ValueError):
        raise BrowserError(f"Not done: {what} are a point's pixels from the left and the top of the page as shown (a "
                           "screenshot of it): numbers") from None
    if not (0 <= px < w and 0 <= py < h):
        raise BrowserError(f"Not done: ({px:g}, {py:g}) is not on the page as shown, {w:g} x {h:g} pixels: take a "
                           "screenshot for its points")
    return px, py


def _path(raw: Any, viewport: Tuple[float, float, float]) -> List[Tuple[float, float]]:
    """A drag's `path`: points [x, y] of the page as shown, in order -- a BrowserError if it is not."""
    if raw is None or raw == []:
        return []
    if not isinstance(raw, list) or len(raw) > MOVES_MOST:
        raise BrowserError(f"Not done: `path` is a list of points [x, y], {MOVES_MOST} at most")
    if not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in raw):
        raise BrowserError("Not done: each point of `path` is [x, y]")
    return [_xy(p[0], p[1], viewport, "a point of `path`'s numbers") for p in raw]


def _moves(points: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """The mouse's way through `points`, from the first: a move every MOVE_PX pixels at most -- farther apart on a
    long way, MOVES_MOST moves in all at most -- reaching each point."""
    legs = list(zip(points, points[1:]))
    step = max(MOVE_PX, sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in legs) / MOVES_MOST)
    out: List[Tuple[float, float]] = []
    for (x0, y0), (x1, y1) in legs:
        n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / step))
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(1, n + 1)]
    return out


def _region(raw: Any, viewport: Tuple[float, float, float]) -> Tuple[float, float, float, float]:
    """A screenshot's `region`, [x0, y0, x1, y1] of the page as shown, within it -- a BrowserError if it holds none."""
    w, h, _ = viewport
    try:
        if not isinstance(raw, (list, tuple)):
            raise ValueError
        x0, y0, x1, y1 = (float(v) for v in raw)
    except (TypeError, ValueError):
        raise BrowserError("Not done: `region` is [x0, y0, x1, y1]: its corners, as points of the page as "
                           "shown") from None
    x0, x1 = max(0.0, min(x0, x1)), min(float(w), max(x0, x1))
    y0, y1 = max(0.0, min(y0, y1)), min(float(h), max(y0, y1))
    if x1 - x0 < 1 or y1 - y0 < 1:
        raise BrowserError(f"Not done: `region` holds none of the page as shown, {w:g} x {h:g} pixels")
    return x0, y0, x1, y1


def _number(args: dict, key: str, least: float, most: float, default: float, whole: bool = False,
            quiet: bool = False) -> float:
    """`args[key]` as a number from `least` to `most` (`whole`: a whole one) -- `default` if not given; a BrowserError
    if it is not one (`quiet`: `default` then)."""
    raw = args.get(key)
    if raw is None:
        return default
    try:
        if isinstance(raw, bool):
            raise ValueError
        n = float(raw)
        if not least <= n <= most or (whole and n != int(n)):
            raise ValueError
    except (TypeError, ValueError):
        if quiet:
            return default
        raise BrowserError(f"Not done: `{key}` is {'a whole number' if whole else 'a number'} from {least:g} to "
                           f"{most:g}, not {json.dumps(raw)}") from None
    return int(n) if whole else n


def _count(args: dict, quiet: bool = False) -> int:
    """A click's presses in a row: `count` (1 to 3), else 2 for `double`."""
    return int(_number(args, "count", 1, 3, 2 if args.get("double") else 1, whole=True, quiet=quiet))


def _bytes(data) -> bytes:
    """What Chrome sends as base64 (a screencast's frame), as bytes: the page's stream carries them as they are."""
    try:
        return base64.b64decode(data or "", validate=True)
    except (binascii.Error, ValueError, TypeError):
        return b""


def _save_png(data: str) -> str:
    folder = pictures_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, secrets.token_hex(16) + ".png")
    with open(path, "wb") as fh:
        fh.write(base64.b64decode(data, validate=True))
    return path


def _remote_text(arg: dict) -> str:
    if "value" in arg:
        v = arg["value"]
        return v if isinstance(v, str) else json.dumps(v)
    return arg.get("description") or arg.get("type") or ""


def _press_key(cdp: Cdp, tab: Tab, letter: str, mods: int) -> None:
    """Cmd (or Ctrl) and `letter` pressed and let go, with the editing command it is (EDIT_COMMANDS): Shift and
    Option left out, which would make it another."""
    e = {"key": letter, "code": "Key" + letter.upper(), "keyCode": ord(letter.upper())}
    for down in (True, False):
        cdp.call("Input.dispatchKeyEvent", _key_event(e, down, _for_chrome((mods & 6) or 4)), tab.session,
                 until=lambda: tab.dialog is not None)
        if tab.dialog:
            return


def _key_event(e: dict, down: bool, mods: int) -> Optional[dict]:
    """The page's key (KeyboardEvent's key, code, keyCode) as Chrome's own: text for a printable key, Enter's "\\r";
    the editing commands macOS gives Cmd+A, C, X, V, Z (headless Chrome has no menu to give them).
    No nativeVirtualKeyCode: with one, Chrome on macOS passes a key the page leaves unused (Option or Cmd alone, a
    letter with nothing focused) on to macOS as a key press, and macOS plays the alert sound. Without one the key
    stays in the page, which sees it and acts on it the same; only Chrome's own shortcuts (Cmd+W, Cmd+T) no longer
    act on its window, which no one sees."""
    key, code = str(e.get("key") or ""), str(e.get("code") or "")
    if not key:
        return None
    vk = int(e.get("keyCode") or KEYS.get(key, (None, 0))[1] or 0)
    p = {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "modifiers": mods,
         "location": int(e.get("location") or 0), "autoRepeat": bool(e.get("repeat"))}
    if not down:
        return p
    text = "\r" if key == "Enter" else key if len(key) == 1 and not mods & (2 | 4) else ""
    p["type"] = "keyDown" if text else "rawKeyDown"
    if text:
        p["text"] = p["unmodifiedText"] = text
    command = EDIT_COMMANDS.get((key.lower(), bool(mods & 8))) if mods & (2 | 4) else None
    if command:
        p["commands"] = [command]
    return p


KEYS = {   # a key's name -> (its code, its Windows virtual key code)
    "Enter": ("Enter", 13), "Tab": ("Tab", 9), "Escape": ("Escape", 27), "Backspace": ("Backspace", 8),
    "Delete": ("Delete", 46), "ArrowLeft": ("ArrowLeft", 37), "ArrowUp": ("ArrowUp", 38), "ArrowRight": ("ArrowRight", 39),
    "ArrowDown": ("ArrowDown", 40), "Home": ("Home", 36), "End": ("End", 35), "PageUp": ("PageUp", 33),
    "PageDown": ("PageDown", 34), " ": ("Space", 32), "Space": ("Space", 32),
    **{f"F{n}": (f"F{n}", 111 + n) for n in range(1, 13)},
}
EDIT_COMMANDS = {("a", False): "selectAll", ("c", False): "copy", ("x", False): "cut", ("v", False): "paste",
                 ("z", False): "undo", ("z", True): "redo"}
MODIFIERS = {"alt": 1, "option": 1, "control": 2, "ctrl": 2, "meta": 4, "cmd": 4, "command": 4, "shift": 8}
CHROME_ON_MAC = sys.platform == "darwin"     # where the platform's Chrome runs: this machine, the user's or its own


def _for_chrome(mods: int) -> int:
    """Modifiers (CDP's: Alt 1, Ctrl 2, Meta 4, Shift 8) as Chrome takes them for its shortcuts -- a link opened in a
    tab behind, Find, copy and paste: Cmd on macOS, Ctrl elsewhere. The user may be on a Mac while Chrome runs on
    Linux (the platform over SSH), and the agent names Meta as on a Mac; so where Chrome is not on macOS, Cmd held
    without Ctrl is sent as Ctrl."""
    if CHROME_ON_MAC or not mods & 4 or mods & 2:
        return mods
    return (mods & ~4) | 2
HIGHLIGHT = {"showInfo": True, "showAccessibilityInfo": True, "contentColor": {"r": 80, "g": 140, "b": 255, "a": 0.22},
             "paddingColor": {"r": 80, "g": 200, "b": 120, "a": 0.18}, "borderColor": {"r": 40, "g": 100, "b": 230, "a": 1}}

# The platform's script in each of a tab's pages (and the frames of the page's own origin), in UI_WORLD: a world of
# its own, which the page neither sees nor changes, the DOM shared. It tells the platform (UI_BINDING, `Browser._ui`)
# what Chrome would show itself and a Chrome with no window doesn't: the pointer's shape (CSS's, its "auto" made what
# Chrome makes it); a tooltip, after a hover; a drop-down's list or a date or color picker -- whose opening it
# stops (they open unseen, if at all) -- for the view to show in the user's own Chrome, what they choose set back
# (`choose`); the right-click menu, where the page shows none of its own; Cmd+F, where the page takes it not; text
# found (`find`).
# Places are the page's (a frame's own offset added, where it can be: else none, the view using the pointer's).
UI_JS = r"""(() => {
  if (globalThis.__lighthouseUI) return;
  const say = (m) => { try { globalThis.__lighthouseUISay(JSON.stringify(m)); } catch (e) { /* not bound (yet) */ } };
  const offset = () => {
    let x = 0, y = 0, w = window;
    try {
      while (w !== w.top) {
        const f = w.frameElement;
        if (!f) return null;
        const r = f.getBoundingClientRect();
        x += r.left + f.clientLeft; y += r.top + f.clientTop; w = w.parent;
      }
    } catch (e) { return null; }
    return [x, y];
  };
  const at = (x, y) => { const o = offset(); return o ? [Math.round(x + o[0]), Math.round(y + o[1])] : null; };
  const box = (el) => {
    const r = el.getBoundingClientRect(), o = offset();
    return o ? [r.left + o[0], r.top + o[1], r.width, r.height].map(Math.round) : null;
  };
  const real = (e) => { const n = (e.composedPath && e.composedPath()[0]) || e.target; return n && n.nodeType === 1 ? n : n && n.parentElement; };
  const TEXTY = new Set(['', 'text', 'search', 'email', 'url', 'tel', 'password', 'number']);
  const editable = (el) => !!el && (el.isContentEditable || el.localName === 'textarea'
    || (el.localName === 'input' && TEXTY.has((el.getAttribute('type') || '').toLowerCase())));
  const nameOf = (el) => ((el.labels && el.labels[0] && el.labels[0].textContent) || el.getAttribute('aria-label')
    || el.getAttribute('name') || '').trim().replace(/\s+/g, ' ').slice(0, 80);

  // the pointer's shape
  const overText = (x, y) => {
    const r = document.caretRangeFromPoint && document.caretRangeFromPoint(x, y), t = r && r.startContainer;
    if (!t || t.nodeType !== 3 || !t.data.trim()) return false;
    if (t.parentElement && getComputedStyle(t.parentElement).userSelect === 'none') return false;
    const q = document.createRange(), i = r.startOffset;
    for (const [a, b] of [[i, i + 1], [i - 1, i]]) {
      if (a < 0 || b > t.length) continue;
      q.setStart(t, a); q.setEnd(t, b);
      for (const c of q.getClientRects()) if (x >= c.left - 1 && x <= c.right + 1 && y >= c.top && y <= c.bottom) return true;
    }
    return false;
  };
  const auto = (el, e) => editable(el) ? 'text' : el.closest('a[href]') ? 'pointer'
    : el.closest('button,select,option,summary,input,[role=button]') ? 'default' : overText(e.clientX, e.clientY) ? 'text' : 'default';
  let cursor = '';
  const pointer = (e) => {
    const el = real(e);
    if (!el) return;
    if (el.localName === 'iframe' || el.localName === 'frame') {    // a frame of this origin says its own
      let inside = null;
      try { inside = el.contentDocument; } catch (x) { /* another site's */ }
      if (inside) { cursor = ''; return; }
    }
    let c = getComputedStyle(el).cursor || 'auto';
    if (c === 'auto') c = auto(el, e);
    else if (/,\s*auto$/.test(c)) c = c.replace(/auto$/, auto(el, e));
    if (c !== cursor) { cursor = c; say({ k: 'cursor', c }); }
  };
  for (const t of ['mousemove', 'mousedown', 'mouseup']) addEventListener(t, pointer, { capture: true, passive: true });

  // a tooltip: the nearest title (an SVG element's <title>), after a hover; put away by a click, a key, a scroll
  const SVG = 'http://www.w3.org/2000/svg';
  const titleOf = (el) => {
    for (let n = el; n && n.nodeType === 1; n = n.parentElement || (n.parentNode && n.parentNode.host)) {
      if (n.namespaceURI === SVG) {
        const t = [...n.children].find((c) => c.localName === 'title');
        if (t) return [n, t.textContent || ''];
      }
      if (n.hasAttribute('title')) return [n, n.getAttribute('title') || ''];
    }
    return null;
  };
  let tipOn = null, quiet = null, tipTimer = 0, tipShown = false, last = [0, 0];
  const hideTip = () => {
    clearTimeout(tipTimer); tipOn = null;
    if (tipShown) { tipShown = false; say({ k: 'tip', text: '' }); }
  };
  const putAway = () => { quiet = tipOn; hideTip(); };
  addEventListener('mousemove', (e) => {
    last = [e.clientX, e.clientY];
    const el = real(e), got = el && titleOf(el), on = got && got[1].trim() ? got[0] : null;
    if (on === tipOn || (on && on === quiet)) return;
    hideTip(); quiet = null;
    if (!on) return;
    tipOn = on;
    tipTimer = setTimeout(() => {
      if (tipOn !== on) return;
      tipShown = true;
      say({ k: 'tip', text: got[1].trim().slice(0, 1000), at: at(last[0], last[1]) });
    }, 600);
  }, { capture: true, passive: true });
  for (const t of ['mousedown', 'keydown', 'wheel', 'scroll']) addEventListener(t, putAway, { capture: true, passive: true });
  document.addEventListener('mouseout', (e) => { if (!e.relatedTarget) { cursor = ''; hideTip(); } }, true);

  // a drop-down's list, a date's or color's picker: not opened here, shown by the platform
  const PICKERS = new Set(['date', 'time', 'datetime-local', 'month', 'week']);
  const dropdown = (s) => !!s && s.localName === 'select' && !s.multiple && !(s.size > 1) && !s.disabled
    && getComputedStyle(s).appearance !== 'base-select';
  const choices = (s) => ({ i: s.selectedIndex, options: [...s.options].slice(0, 2000).map((o) => {
    const g = o.parentElement && o.parentElement.localName === 'optgroup' ? o.parentElement : null;
    return { t: (o.label || o.text || '').trim().slice(0, 300), d: o.disabled || !!(g && g.disabled), g: g ? g.label : null };
  }) });
  const values = (i) => ({ type: i.type, value: i.value, min: i.min, max: i.max, step: i.step });
  let open = null, unclick = null;
  const ask = (el, m) => { open = el; el.focus(); say({ ...m, box: box(el), name: nameOf(el) }); };
  addEventListener('mousedown', (e) => {
    unclick = null;
    if (e.button !== 0) return;
    const path = e.composedPath(), s = path.find((n) => n.localName === 'select');
    if (s) {
      if (dropdown(s)) { e.preventDefault(); unclick = s; ask(s, { k: 'select', ...choices(s) }); }
      return;
    }
    const i = path[0];
    if (!i || i.localName !== 'input' || i.disabled || i.readOnly) return;
    const type = (i.type || '').toLowerCase();
    if (type !== 'color' && !PICKERS.has(type)) return;
    if (type !== 'color') {                        // a date's picker opens from its icon, at its end
      const r = i.getBoundingClientRect(), rtl = getComputedStyle(i).direction === 'rtl';
      if (rtl ? e.clientX > r.left + 28 : e.clientX < r.right - 28) return;
    }
    e.preventDefault(); unclick = i;
    ask(i, { k: 'picker', ...values(i) });
  }, true);
  addEventListener('click', (e) => {               // (a color's picker opens on the click)
    if (unclick && e.composedPath().includes(unclick)) e.preventDefault();
    unclick = null;
  }, true);
  addEventListener('keydown', (e) => {
    const el = real(e);
    if (!el || e.metaKey || e.ctrlKey) return;
    if (dropdown(el) && [' ', 'ArrowDown', 'ArrowUp', 'F4'].includes(e.key)) {
      e.preventDefault(); ask(el, { k: 'select', ...choices(el) });
    } else if (el.localName === 'input' && !el.disabled && !el.readOnly) {
      const type = (el.type || '').toLowerCase();
      if ((type === 'color' && (e.key === ' ' || e.key === 'Enter')) || (PICKERS.has(type) && (e.key === 'F4' || (e.altKey && e.key === 'ArrowDown')))) {
        e.preventDefault(); ask(el, { k: 'picker', ...values(el) });
      }
    }
  }, true);

  // a field's suggestions (its <datalist>): those matching what it has, shown by the platform under it, as the
  // user clicks into it or types; none: gone
  let suggesting = null;
  const listed = (el) => !!el && el.localName === 'input' && !!el.list && !el.disabled && !el.readOnly;
  const suggest = (i) => {
    const want = (i.value || '').toLowerCase();
    const options = [...i.list.options].filter((o) => !o.disabled && o.value && o.value !== i.value
      && (o.value.toLowerCase().includes(want) || (o.label || '').toLowerCase().includes(want)))
      .slice(0, 200).map((o) => ({ t: o.value.slice(0, 300), l: o.label && o.label !== o.value ? o.label.slice(0, 300) : '' }));
    if (!options.length && suggesting !== i) return;
    suggesting = options.length ? i : null;
    open = i;
    say({ k: 'suggest', options, box: box(i), name: nameOf(i) });
  };
  const unsuggest = () => { if (suggesting) { suggesting = null; say({ k: 'suggest', options: [] }); } };
  addEventListener('input', (e) => { const i = real(e); if (listed(i)) suggest(i); }, true);
  addEventListener('mousedown', (e) => {
    const i = real(e);
    if (e.button === 0 && listed(i)) setTimeout(() => { if (i.getRootNode().activeElement === i) suggest(i); }, 0);
  }, true);
  addEventListener('focusout', (e) => { if (suggesting && real(e) === suggesting) unsuggest(); }, true);
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && suggesting && real(e) === suggesting) unsuggest(); }, true);

  // the right-click menu, where the page shows none of its own; Cmd+F, where the page takes it not
  addEventListener('contextmenu', (e) => {
    const path = e.composedPath(), el = real(e), p = at(e.clientX, e.clientY);
    const a = path.find((n) => n.localName === 'a' && typeof n.href === 'string' && n.href);
    const img = path.find((n) => n.localName === 'img');
    setTimeout(() => {
      if (e.defaultPrevented) return;
      say({ k: 'menu', at: p, link: a ? a.href : '', linkText: a ? (a.textContent || '').trim().slice(0, 200) : '',
            img: img ? img.currentSrc || img.src || '' : '', sel: String(getSelection() || '').slice(0, 100000), editable: editable(el) });
    }, 0);
  }, true);
  const mac = /Mac/.test(navigator.platform);
  addEventListener('keydown', (e) => {
    if (!(mac ? e.metaKey : e.ctrlKey) || e.altKey || e.shiftKey || (e.key !== 'f' && e.key !== 'F')) return;
    setTimeout(() => { if (!e.defaultPrevented) say({ k: 'find' }); }, 0);
  }, true);

  globalThis.__lighthouseUI = {
    choose(v) {                                    // what the user chose in the platform's list or picker
      const el = open;
      if (!el || !el.isConnected) return false;
      if (el.localName === 'select') { if (el.selectedIndex === v) return true; el.selectedIndex = v; }
      else { if (el.value === v) return true; el.value = v; }
      el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    },
    find(q, back, again) {                         // as Chrome's find bar: the match selected and scrolled to
      const sel = getSelection();
      if (!again) sel.removeAllRanges();
      else if (sel.rangeCount) { if (back) sel.collapseToStart(); else sel.collapseToEnd(); }
      const found = !!q && window.find(q, false, back, true, false, false, false);
      // every match, in the page's order: in its text, and in its text fields' values (Chrome's find looks there too)
      const want = q.toLowerCase(), hits = [];
      const field = (n) => n.localName === 'textarea' || (n.localName === 'input' && TEXTY.has((n.getAttribute('type') || '').toLowerCase()));
      if (want) {
        const walk = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
        for (let n = walk.nextNode(); n && hits.length < 1000; n = walk.nextNode()) {
          const box = n.nodeType === 1 ? n : n.parentElement;
          if (n.nodeType === 1 && !field(n)) continue;
          if (n.nodeType === 3 && box && box.localName === 'textarea') continue;   // (its first value, not its value)
          const s = (n.nodeType === 1 ? n.value || '' : n.data).toLowerCase();
          let i = s.indexOf(want);
          if (i < 0 || (box && box.checkVisibility && !box.checkVisibility())) continue;
          for (; i >= 0 && hits.length < 1000; i = s.indexOf(want, i + want.length)) hits.push([n, i]);
        }
      }
      let index = -1;
      const now = document.activeElement;
      if (found && now && field(now) && now.selectionEnd > now.selectionStart) {
        index = hits.findIndex(([n, i]) => n === now && i === now.selectionStart);
      } else if (found && sel.rangeCount) {
        const r = sel.getRangeAt(0);
        index = hits.findIndex(([n, i]) => n === r.startContainer && i === r.startOffset);
      }
      return { count: hits.length, index };
    },
  };
})()"""


# The ag app's native pages (frontend/desktop/DESIGN.md, "What the platform draws over the page"): the platform can't draw over
# a native page, so what it draws over the screen elsewhere is drawn in the page itself -- by CUES_JS, in a world of its
# own (the page's scripts neither see nor change its variables), its marks in a closed shadow root they can't reach into,
# never taking a pointer event but while the user drags an Area. It tells ag, by its binding, what the user does in the
# page (clicks, typing: for the agent, as `log` tells it from the view's input) and the Area they drew.
CUES_WORLD = "ag-cues"
CUES_BINDING = "__agCue"
CUES_JS = r"""(() => {
  if (window.__agCues) return;
  const say = (o) => { try { window.__agCue(JSON.stringify(o)); } catch (e) { /* the binding gone: a page going away */ } };
  const CSS = `:host { all: initial; }
    [hidden] { display: none !important; }
    .o { position: fixed; --a: #E8590C; border: 2px solid var(--a); border-radius: 4px; box-sizing: border-box;
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--a) 22%, transparent); transition: all .15s ease-out; }
    .o.no { --a: #D97706; border-style: dashed; }
    .o.done, .o.no { animation: f .5s ease-out, fd 3s ease-in forwards; }
    .o.next { border-style: dashed; animation: n 1s ease-in-out infinite alternate; }
    @keyframes n { from { box-shadow: 0 0 0 2px color-mix(in srgb, var(--a) 14%, transparent); }
      to { box-shadow: 0 0 0 6px color-mix(in srgb, var(--a) 26%, transparent); } }
    @keyframes f { from { background: color-mix(in srgb, var(--a) 24%, transparent);
      box-shadow: 0 0 0 9px color-mix(in srgb, var(--a) 30%, transparent); }
      to { background: transparent; box-shadow: 0 0 0 3px color-mix(in srgb, var(--a) 22%, transparent); } }
    @keyframes fd { 0%, 50% { opacity: 1; } 100% { opacity: 0; } }
    .p { position: fixed; left: 0; top: 0; width: 0; height: 0; transition: transform .35s cubic-bezier(.25, .8, .25, 1); }
    .p svg { position: absolute; left: -3px; top: -2px; filter: drop-shadow(0 1px 2px rgba(0, 0, 0, .35)); }
    .p .r { position: absolute; left: -14px; top: -14px; width: 28px; height: 28px; border-radius: 50%;
      border: 2px solid #E8590C; box-sizing: border-box; opacity: 0; }
    .p.press .r { animation: r .55s ease-out; }
    @keyframes r { from { opacity: .9; transform: scale(.3); } to { opacity: 0; transform: scale(1.5); } }
    .k { position: fixed; left: 50%; bottom: 22px; transform: translateX(-50%); padding: 6px 14px; border-radius: 8px;
      border: 1.5px solid #E8590C; border-bottom-width: 3px; background: #fff; color: #18181b;
      font: 600 15px/1.2 system-ui, -apple-system, sans-serif; box-shadow: 0 4px 14px rgba(0, 0, 0, .2); }
    .s { position: fixed; width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center;
      background: #E8590C; color: #fff; font: 700 20px/1 system-ui, sans-serif; box-shadow: 0 4px 14px rgba(0, 0, 0, .25); }
    .s[data-dir=down] { left: calc(50% - 19px); bottom: 16px; } .s[data-dir=down]::before { content: "\\2193"; }
    .s[data-dir=up] { left: calc(50% - 19px); top: 16px; } .s[data-dir=up]::before { content: "\\2191"; }
    .s[data-dir=left] { left: 16px; top: calc(50% - 19px); } .s[data-dir=left]::before { content: "\\2190"; }
    .s[data-dir=right] { right: 16px; top: calc(50% - 19px); } .s[data-dir=right]::before { content: "\\2192"; }
    .h { position: fixed; left: 50%; top: 8px; transform: translateX(-50%); padding: 4px 12px; border-radius: 999px;
      background: #2563EB; color: #fff; font: 12px/1.4 system-ui, -apple-system, sans-serif; white-space: nowrap; }
    .c { position: fixed; inset: 0; cursor: crosshair; pointer-events: auto; }
    .d { position: fixed; border: 1.5px dashed #2563EB; background: color-mix(in srgb, #2563EB 10%, transparent); }
    @media (prefers-reduced-motion: reduce) { .o.done, .o.no { animation: fd 3s ease-in forwards; }
      .o.next, .p.press .r { animation: none; } .p { transition: none; } }`;
  const POINTER = '<svg width="20" height="20" viewBox="0 0 20 20"><path d="M3 2 L3 16 L7 12.2 L9.6 18 L12.2 16.8 L9.7 11.2 L15 11 Z" ' +
    'fill="#E8590C" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg><span class="r"></span>';
  let host, o, p, k, s, h, c, d, kind = "", pressed = "", seen = null, idle = 0, mode = null, drag = null, typed = 0;
  function ensure() {                     // made on first use; put back if the page replaced what held it
    if (host && host.isConnected) return true;
    const at = document.documentElement;
    if (!at) return false;
    host = document.createElement("ag-cues");
    host.style.cssText = "all: initial; position: fixed; inset: 0; z-index: 2147483647; pointer-events: none; display: block;";
    const root = host.attachShadow({ mode: "closed" });
    root.innerHTML = `<style>${CSS}</style><div class="o" hidden></div><div class="p" hidden>${POINTER}</div>` +
      '<kbd class="k" hidden></kbd><div class="s" hidden></div><div class="c" hidden></div><div class="d" hidden></div>' +
      '<div class="h" hidden></div>';
    [o, p, k, s, c, d, h] = [".o", ".p", ".k", ".s", ".c", ".d", ".h"].map((q) => root.querySelector(q));
    c.addEventListener("pointerdown", (ev) => { ev.preventDefault(); drag = { x: ev.clientX, y: ev.clientY }; c.setPointerCapture(ev.pointerId); });
    c.addEventListener("pointermove", (ev) => {
      if (!drag) return;
      d.hidden = false;
      Object.assign(d.style, { left: `${Math.min(drag.x, ev.clientX)}px`, top: `${Math.min(drag.y, ev.clientY)}px`,
        width: `${Math.abs(ev.clientX - drag.x)}px`, height: `${Math.abs(ev.clientY - drag.y)}px` });
    });
    c.addEventListener("pointerup", (ev) => {
      if (!drag) return;
      const box = [Math.min(drag.x, ev.clientX), Math.min(drag.y, ev.clientY), Math.abs(ev.clientX - drag.x), Math.abs(ev.clientY - drag.y)];
      drag = null;
      d.hidden = true;
      if (box[2] >= 4 && box[3] >= 4) say({ t: "area", box });
    });
    at.appendChild(host);
    return true;
  }
  function outline(box, k2) {
    if (!box) { o.hidden = true; o.className = "o"; kind = ""; return; }
    Object.assign(o.style, { left: `${box[0] - 3}px`, top: `${box[1] - 3}px`, width: `${box[2] + 6}px`, height: `${box[3] + 6}px` });
    if (kind !== k2 || k2 === "done" || k2 === "no") { o.className = "o"; void o.offsetWidth; o.className = `o ${k2}`; }
    o.hidden = false;
    kind = k2;
  }
  function point(box) {                   // the agent's pointer, gliding to where it acts: first from the bottom middle
    clearTimeout(idle);
    idle = 0;
    if (p.hidden) {
      p.style.transition = "none";
      p.style.transform = `translate(${innerWidth / 2}px, ${innerHeight - 30}px)`;
      p.hidden = false;
      void p.offsetWidth;
      p.style.transition = "";
    }
    p.style.transform = `translate(${box[0] + box[2] / 2}px, ${box[1] + box[3] / 2}px)`;
  }
  function draw(x) {                      // ag's: what the agent is about to do, does, did last; the user's Pick or Area
    if (!ensure()) return;
    const a = x.next || x.acting;
    if (a && a.box) {
      outline(a.box, x.next ? "next" : "doing");
      point(a.box);
      if (!x.next && a.tool === "click" && pressed !== a.box.join()) {
        pressed = a.box.join();
        p.classList.remove("press"); void p.offsetWidth; p.classList.add("press");
      }
    } else if (kind === "doing" || kind === "next") outline(null);
    if (x.last && seen !== null && x.last.i > seen && x.last.box && !a) outline(x.last.box, x.last.ok ? "done" : "no");
    if (x.last) seen = Math.max(seen === null ? -1 : seen, x.last.i);
    else if (seen === null) seen = -1;
    k.hidden = !x.key; if (x.key) k.textContent = x.key;
    s.hidden = !x.scroll; if (x.scroll) s.dataset.dir = x.scroll;
    if (!a && !p.hidden && !idle) idle = setTimeout(() => { p.hidden = true; idle = 0; }, 2500);
    if (x.mode !== mode) {
      mode = x.mode || null;
      c.hidden = mode !== "area";
      d.hidden = true;
      drag = null;
      h.hidden = !mode;
      h.hidden = !mode || mode === "design";   // (design mode says what it is in its own panel: design.py)
      h.textContent = mode === "pick" ? "Click the element to point the agent at · Esc to stop"
        : mode === "area" ? "Drag a box over the area · Esc to stop" : "";
    }
  }
  // What the user does in the page, for the agent ("clicked button Pay", "typed into textbox Email"): never what was
  // typed. The agent's own clicks come here too: ag leaves out what comes while it acts.
  addEventListener("click", (ev) => {
    if (ev.isTrusted && ev.button === 0 && !mode) say({ t: "click", x: ev.clientX, y: ev.clientY,
      mods: (ev.altKey ? 1 : 0) | (ev.ctrlKey ? 2 : 0) | (ev.metaKey ? 4 : 0) | (ev.shiftKey ? 8 : 0) });
  }, { capture: true, passive: true });
  addEventListener("input", (ev) => {
    if (!ev.isTrusted) return;
    clearTimeout(typed);
    typed = setTimeout(() => say({ t: "typed" }), 400);
  }, { capture: true, passive: true });
  // Cmd+F (Ctrl+F) the page doesn't take itself (Google Docs has its own find): the platform's find bar
  addEventListener("keydown", (ev) => {
    if (!ev.isTrusted || !(ev.metaKey || ev.ctrlKey) || ev.altKey || ev.shiftKey || ev.key.toLowerCase() !== "f") return;
    setTimeout(() => { if (!ev.defaultPrevented) say({ t: "find" }); }, 0);
  }, { capture: true });
  window.__agCues = { draw };
})()"""
PICKER_TYPES = {"date", "time", "datetime-local", "month", "week", "color"}
CURSOR = re.compile(r'(?:url\("(?:https?|data):[^"\\]*"\)(?: -?\d+(?:\.\d+)? -?\d+(?:\.\d+)?)?, )*[a-z-]+')


def _cursor(c) -> str:
    """The pointer's shape UI_JS saw, as CSS has it: keywords, images by an http(s) or data address only -- else the
    arrow."""
    c = str(c or "")
    return c if len(c) <= 20_000 and CURSOR.fullmatch(c) else "default"


def _numbers(v, n: int) -> Optional[List[float]]:
    if not isinstance(v, list) or len(v) != n or not all(isinstance(x, (int, float)) for x in v):
        return None
    return [round(float(x), 1) for x in v]


def _point(v) -> Optional[List[float]]:
    return _numbers(v, 2)


def _link(v) -> str:
    """An address the view may open in a tab, or copy: a web page's or a file's, not a script's; not a long one."""
    v = str(v or "")
    return v if len(v) <= 4000 and re.match(r"(?i)(https?|file):", v) else ""


def _popup(k: str, m: dict) -> dict:
    """What a list, picker, a field's suggestions or a menu UI_JS asked for has, as the view is to be told it,
    cut to size."""
    def s(key: str, n: int) -> str:
        return str(m.get(key) or "")[:n]
    if k == "select":
        options = m.get("options") if isinstance(m.get("options"), list) else []
        return {"box": _numbers(m.get("box"), 4), "name": s("name", 80),
                "i": m["i"] if isinstance(m.get("i"), int) else -1,
                "options": [{"t": str(o.get("t") or "")[:300], "d": bool(o.get("d")),
                             "g": str(o["g"])[:120] if o.get("g") else None}
                            for o in options[:2000] if isinstance(o, dict)]}
    if k == "picker":
        kind = s("type", 20).lower()
        return {"box": _numbers(m.get("box"), 4), "name": s("name", 80),
                "type": kind if kind in PICKER_TYPES else "date", "value": s("value", 100), "min": s("min", 100),
                "max": s("max", 100), "step": s("step", 40)}
    if k == "suggest":
        options = m.get("options") if isinstance(m.get("options"), list) else []
        return {"box": _numbers(m.get("box"), 4), "name": s("name", 80),
                "options": [{"t": str(o.get("t") or "")[:300], "l": str(o.get("l") or "")[:300]}
                            for o in options[:200] if isinstance(o, dict) and o.get("t")]}
    if k == "menu":
        return {"at": _point(m.get("at")), "link": _link(m.get("link")), "linkText": s("linkText", 200),
                "img": _link(m.get("img")), "sel": s("sel", 100_000), "editable": bool(m.get("editable"))}
    return {}


def _files_said(paths: List[str]) -> str:
    names = [json.dumps(os.path.basename(p)) for p in paths]
    return f"the file {names[0]}" if len(names) == 1 else \
        f"{len(names)} files: {', '.join(names[:5])}{', …' if len(names) > 5 else ''}"


def _sweep_uploads() -> None:
    """The files given pages longer ago than UPLOAD_KEEP, deleted."""
    try:
        names = os.listdir(uploads_dir())
    except OSError:
        return
    old = time.time() - UPLOAD_KEEP
    for name in names:
        folder = os.path.join(uploads_dir(), name)
        try:
            if os.path.isdir(folder) and os.path.getmtime(folder) < old:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


# An element's name as a person would say it: its role or tag and its words (a password field's value never).
LABEL_JS = r"""function (el) {
  if (!el || el.nodeType !== 1 || el === document.body || el === document.documentElement) return "";
  el = el.closest('a,button,input,select,textarea,summary,label,[role],[contenteditable=""],[contenteditable=true],[draggable=true]') || el;
  const tag = el.localName, type = (el.getAttribute('type') || '').toLowerCase();
  const role = el.getAttribute('role') || (tag === 'a' ? 'link' : tag === 'button' ? 'button' : tag === 'select' ? 'combobox'
    : tag === 'textarea' ? 'textbox' : tag === 'input' ? ({checkbox: 'checkbox', radio: 'radio', submit: 'button', button: 'button',
      search: 'searchbox', password: 'password field', range: 'slider'}[type] || 'textbox') : el.isContentEditable ? 'textbox' : tag);
  const lab = el.labels && el.labels[0] ? el.labels[0].innerText : '';
  const name = (el.getAttribute('aria-label') || lab || (tag === 'input' || tag === 'textarea' ? '' : el.innerText) ||
    el.getAttribute('placeholder') || el.getAttribute('name') || el.getAttribute('title') || el.getAttribute('alt') || '')
    .replace(/\s+/g, ' ').trim().slice(0, 80);
  return name ? `${role} ${JSON.stringify(name)}` : role;
}"""
# A page's words as it reads (innerText): its one article or main part, if it has one with TEXT_PART characters or
# more -- unless the whole is asked for (`text`'s `whole`) -- else its body's.
TEXT_JS = r"""((whole, least) => {
  const body = document.body ? document.body.innerText : '';
  if (!whole) for (const [sel, said] of [['article', 'article'], ['main', '<main>'], ['[role=main]', 'main part']]) {
    const all = document.querySelectorAll(sel);
    if (all.length === 1 && all[0].innerText.trim().length >= least && all[0].innerText.length < body.length)
      return {text: all[0].innerText, part: said};
  }
  return {text: body, part: ''};
})(%s, %d)"""
# The element a click meant: the nearest named, actionable one around the node under it.
MEANT_JS = r"""function (el) {
  if (el && el.nodeType !== 1) el = el.parentElement;
  return (el && el.closest('a,button,input,select,textarea,summary,label,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=option]')) || el;
}"""
# What a pick tells of an element: its tag, words, a CSS path, its HTML (password values left out), box and styles.
PICK_JS = r"""function (el, max) {
  const css = (e) => { const p = []; for (; e && e.nodeType === 1 && e !== document.body && e !== document.documentElement && p.length < 5; e = e.parentElement) {
      if (e.id && /^[A-Za-z][\w-]*$/.test(e.id)) { p.unshift('#' + e.id); break; }
      let s = e.localName; const t = e.getAttribute('data-testid');
      if (t) s += `[data-testid="${t}"]`;
      else if (e.classList.length) s += '.' + [...e.classList].slice(0, 3).map((c) => CSS.escape(c)).join('.');
      const sib = e.parentElement ? [...e.parentElement.children].filter((x) => x.localName === e.localName) : [];
      if (!t && sib.length > 1) s += `:nth-of-type(${sib.indexOf(e) + 1})`;
      p.unshift(s); } return p.join(' > '); };
  const copy = el.cloneNode(true);
  for (const i of [copy, ...copy.querySelectorAll('input')]) if (i.localName === 'input' && (i.type || '').toLowerCase() === 'password') i.removeAttribute('value');
  let html = copy.outerHTML || '';
  if (html.length > max) html = html.slice(0, max) + '…';
  const r = el.getBoundingClientRect(), st = getComputedStyle(el);
  const styles = {};
  for (const k of ['color', 'background-color', 'font-size', 'font-weight', 'padding', 'margin', 'border-radius', 'display'])
    if (st[k] && !['normal', 'none', '0px', 'rgba(0, 0, 0, 0)'].includes(st[k])) styles[k] = st[k];
  return { tag: el.localName, text: (el.innerText || el.value && el.type !== 'password' && el.value || '').replace(/\s+/g, ' ').trim().slice(0, 300),
           selector: css(el), html, box: [r.x, r.y, r.width, r.height].map(Math.round), styles };
}"""
# The text in an area of the page.
AREA_JS = r"""function (x, y, w, h) {
  const out = [], walk = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  let n = 0;
  for (let t = walk.nextNode(); t && n < 600; t = walk.nextNode()) {
    const s = t.nodeValue.replace(/\s+/g, ' ').trim();
    if (!s) continue;
    const range = document.createRange(); range.selectNodeContents(t);
    const r = range.getBoundingClientRect();
    if (r.width && r.right > x && r.left < x + w && r.bottom > y && r.top < y + h) { out.push(s); n += s.length; }
  }
  return out.join(' ').slice(0, 600);
}"""
READ_CLIPBOARD_JS = r"""(async () => { const out = {};
  for (const item of await navigator.clipboard.read())
    for (const [type, name] of [['text/plain', 'text'], ['text/html', 'html']])
      if (item.types.includes(type) && !(name in out)) out[name] = await (await item.getType(type)).text();
  return out; })()"""
WRITE_CLIPBOARD_JS = r"""(async () => { const items = %s;
  await navigator.clipboard.write([new ClipboardItem(Object.fromEntries(Object.entries(items)
    .map(([type, v]) => [type, new Blob([v], {type})])))]);
  return 1; })()"""
# A tab's site's icon, as its page names it (the first <link rel=icon> that isn't Apple's, else any), else its site's
# /favicon.ico: what Chrome's tab strip shows (`Browser._look`). Its address, or "".
ICON_JS = r"""(() => { const links = [...document.querySelectorAll('link[rel]')].filter((l) => /(^|\s)icon(\s|$)/i.test(l.rel) && l.href);
  const l = links.find((x) => !/apple/i.test(x.rel)) || links[0];
  if (l) return l.href;
  return /^https?:$/.test(location.protocol) ? location.origin + '/favicon.ico' : ''; })()"""

SELECTION_JS = r"""(() => { const a = document.activeElement;
  if (a && (a.localName === 'textarea' || (a.localName === 'input' && a.type !== 'password')) && a.selectionStart !== a.selectionEnd)
    return a.value.slice(a.selectionStart, a.selectionEnd);
  return String(getSelection() || ''); })()"""


# ---- every Browser: made, found, its agent's tools -------------------------------------------------------------

def instructions() -> str:
    """What its agent is told (app.toml's instructions_file: instructions.md, written by make.py)."""
    return (
        "# Browser\n\n"
        "You are the agent of a Browser in Lighthouse: a Chrome tab you share with the user. They see the page "
        "live in the platform and can click, type and navigate in it themselves, at any time -- also while you work. "
        f"For this browser use its tools, named {TOOL_PREFIX}<tool> ({TOOL_PREFIX}snapshot, {TOOL_PREFIX}click, "
        f"{TOOL_PREFIX}type, {TOOL_PREFIX}navigate, {TOOL_PREFIX}screenshot, ...; below each is called by its own name), "
        "not other browser tools: those drive a browser the user does not see.\n\n"
        "## Click only when there is no other way\n\n"
        "Working through the page -- clicking, typing, scrolling, a new snapshot after each step -- is slow and breaks "
        "easily. Before you start, look at the tools you have, and use the first of these that can do the job:\n"
        "1. A dedicated tool for the service: an MCP server or connector for it (Google Docs, Drive, Sheets, Gmail, "
        "Calendar, GitHub, Slack, Notion, Figma, Jira, ...), or its command-line tool or API if one is set up for you "
        "(gh, gcloud, ...). To edit a Google Doc, for example, use a Google Docs or Drive tool, not the document's page.\n"
        "2. To read a page: `snapshot`, `text` for its words alone (an article, a document), or `evaluate` to pull out "
        "what you need in one go, not screenshots and scrolling. A page that draws its data with scripts reads it from "
        "its site: the snapshot's `data:` line names those requests (`network` lists them all), and "
        "`network(request=...)` reads one's response while its page is "
        "shown -- fetch() the same address for other items, in `evaluate`, instead of opening each item's page.\n"
        "3. Clicking and typing in the page, only for what neither of these can do.\n\n"
        "If a dedicated tool could do the task but you don't have it, or it isn't connected or authorized, then before "
        "doing anything for it in the page -- even opening it, even for a small task -- stop and ask. Tell the user "
        "which tool would do it (for example a Google Docs MCP server or connector) and how they can add or connect "
        "it, warn them that without it you will work by clicking through the page, which is much slower, and ask "
        "whether they will add it or want you to go ahead in the page. Then wait for their answer. Only a task that is "
        "itself just to open or read a page needs no asking.\n\n"
        "After you change something through another tool, open or reload its page in the browser if the page does not "
        "update on its own, so the user sees the result there.\n\n"
        "## Using the page\n\n"
        "- `snapshot` shows the page's elements, each with a ref ([e12]); act on an element by its ref. Each action's "
        "result tells what it changed once the page settled -- the elements new (+), changed (~) and gone, with their "
        "refs, also what the user or the page changed meanwhile -- or, for another page, that page (its first "
        f"{MAX_REPORT:,} characters): take a snapshot only for what that leaves out.\n"
        "- A ref that stopped working means the page changed (by you, the user, or the page itself): take a new snapshot.\n"
        "- On a long page, `find` gives the elements holding some words, or of a role, with their refs and what they are "
        "in, instead of a whole snapshot.\n"
        "- Change the page with these tools -- click, type, `fill` (a form's fields, in one call), `select` (an option "
        "of any drop-down, by its text), press -- never with `evaluate` (`.click()`, setting `.value`, dispatching "
        "events): the user doesn't see a script's change coming, and it skips the check that the element is the one "
        "you saw. `evaluate` is for reading.\n"
        "- The tabs are listed in each snapshot, and in an action's result when they changed: no need to list them "
        "with `tabs`. Switch to or close one by its number, or by text its address or title holds (`url`).\n"
        "- An element you have no ref for can be given by its role and name, as a snapshot writes them -- `button "
        "\"Save\"` -- if no other element on the page has both.\n"
        "- To search a site whose search address you know (https://www.google.com/search?q=..., a site's own ?q= "
        "page), `navigate` to that address instead of typing into its search box: one call, and some sites -- Google "
        "among them -- answer a search typed into the page seconds slower than the same search opened by address.\n"
        "- What the user does in the browser is told you as a message from the Browser (the stream \"Browser\"), a "
        "moment after they do it: the page they went to, what they clicked and typed into (never what they typed), "
        "and the elements or areas they picked to point at what they mean (p1, p2, ...: refs the tools take, as "
        "e-refs, each with a picture of it you can read).\n"
        "- For a login, a two-factor code, a captcha or a payment, ask the user to do it in the browser, with a `watch` "
        "for the page they reach once it is done (below). Never ask them for a password.\n"
        "- The first time you act on or look at a site, the user may be asked in the Browser's bar whether agents of "
        "this group may use it (this computer's own pages never ask). Your call waits for their answer, a minute at "
        "most: allowed, it goes on; not allowed, it is refused -- tell the user what you can't do without it, and "
        "don't reach the site another way. With no answer yet, it says so: end your turn, saying you wait for it -- "
        "you are woken when they answer.\n"
        "- Passkeys, Touch ID and security keys can't be used in this browser: a page asking for one just waits. Choose "
        "its other way (\"Other options\", \"Try another way\": a push to the user's phone, a code), or tell the user "
        "to.\n"
        "- A download's end is told you as a message from the Browser, yours or the user's: where it was saved once it "
        "finished, or that it was canceled or failed. The user sees every download in the browser's bar.\n"
        "- To keep a page as a file, `save` it (html: one file with its styles and images), not a script copying its "
        "HTML out.\n"
        "- Some sites sign the user out, or block them, when many inner pages are opened by address in quick "
        "succession (Microsoft CMT does): there, go through the site's own links, or space the visits out, and read "
        "several items' data from one page where it can.\n"
        "- The user can change how a page looks by hand, in the Browser's design mode: drag an element's margins and "
        "padding, type its sizes, font and colors (also as it looks hovered, focused or pressed), rewrite its text, "
        "drag it to another place among its neighbours. The changes are only drawn over the page; when "
        "they send them, you get a message listing each -- the element, the CSS rule it is made in and where that "
        "rule is from as far as the page tells, the value before and after, a picture -- and are asked to make them "
        "in the page's source. Edit the project's files the way it styles things (its own CSS, utility classes, a "
        "component's props); a change in a rule changes every element that rule styles. Then call `design` with "
        "action \"clear\", so the page shows what its source gives, reload it if it does not update itself, and "
        "compare with the pictures. `design` alone lists the changes again.\n\n"
        "## Where there is no element\n\n"
        "Some pages draw what you act on with no element to give a ref for: a canvas, a map, a chart, a drawing or "
        "design app, a game. There, take a `screenshot` and act at its points -- `x`, `y`: pixels from the left and "
        "the top of the page as shown. `mouse` clicks (`count`, `hold`), points at (hover) or scrolls at a point; "
        "`drag` presses on an element or a point and lets go on another (`to`, or `to_x` and `to_y`), through the "
        "points of `path` if given (to draw). A screenshot's `region` shows a small part of the page larger, to read "
        "small text or aim well. Use refs wherever there is an element: a point is right only for the page as it was "
        "when you looked at it, and an action at a point is refused if the page scrolled or went elsewhere since your "
        "last screenshot (or script) of it -- take a new one then. Check in its `expect` what should be at the point, "
        "e.g. `document.elementFromPoint(412, 88).innerText.includes('Save')`. `drag` also moves cards between lists, "
        "reorders rows and moves a slider's handle -- with refs, where they have elements.\n\n"
        "## Assume the user is using the page while you think\n\n"
        "The user may be using the browser at any moment, also while you are thinking and writing your next call: by "
        "the time it runs they may have typed into a field, ticked a box, sorted or filtered a list, scrolled, opened "
        "another tab or gone to another page. So every tool that acts on the page (click, type, fill, press, select, hover, "
        "scroll, mouse, drag, navigate, back, forward, reload, evaluate, upload, and tabs to open, switch or close "
        "one) takes `expect`, and you must always pass it: checks of everything the user could have changed that your "
        "call relies on -- that would make it do the wrong thing, or the right thing to the wrong item, if it were no "
        "longer so. "
        "Each check is a JavaScript expression run in the page right before the action -- about its document, location "
        "and elements, not the page's own script variables -- with `el` the element of its `ref`; the action runs only if every check is true, and otherwise you are told what the page shows now and "
        "what the user did.\n"
        "- Write them from what you saw: the page you are on (`location.href`, the title), the item your action is "
        "for (the row, card or message it is in, by its text), the values of fields you rely on, which option or tab "
        "is selected, what is checked, what is open.\n"
        "- For example, before clicking Delete in a row: `[{\"ref\": \"<the row>\", \"js\": \"el.innerText.includes("
        "'Invoice #4411')\"}, {\"js\": \"location.pathname === '/invoices'\"}]`. Before typing into a field you saw "
        "empty: `[{\"ref\": \"<the field>\", \"js\": \"el.value === ''\"}]`. Before submitting a form: a check of each "
        "value in it that matters. Before an `evaluate` that reads the page: that it is still the page you mean.\n"
        "- A check runs in the tab shown, or in its `ref`'s. To check another tab, give its number as `tab`: before "
        "switching to or closing tab 3, that it is still the tab you mean -- `[{\"tab\": 3, \"js\": \"location.hostname "
        "=== 'www.google.com'\"}]`, as the user may have closed, opened or moved tabs.\n"
        "- A check that is always true, or only says the element exists, protects nothing. Don't weaken or drop a "
        "check to get past it: when one fails, the user changed something -- see what they did, in what its result "
        "tells changed, and decide again (ask them if their change makes the task unclear).\n"
        "- An action is also refused if its element's role or name is not what your snapshot showed: the page put "
        "something else there.\n\n"
        "## Several actions in one call\n\n"
        "Each call you make is a round trip the user waits through. When you know your next few actions without "
        "looking at the page again -- filling in a form's fields, typing a search and pressing Enter, ticking several "
        "boxes, then submitting -- do them in one `steps` call, not one call each. Each step is a tool's call as you "
        "would make it alone, with its own `expect`; in it, also check what the steps before it should have done (the "
        "field you typed into holds your text, the menu you opened is open), so a step that went wrong stops the rest. "
        "The steps run in order and stop at the first that is not done; the result tells what they changed, once, after "
        "them. Steps can act only on elements you have seen: end them "
        "at a step that opens another page, and look at it before going on.\n\n"
        "While the user watches, each action is shown to them a moment before it is done, and they can stop you with "
        "Esc. Then every action on the page is refused until their next message: tell them where you stopped, and "
        "wait for it.\n\n"
        "## Waiting for the page\n\n"
        "Never pause with sleep() or loop over snapshots to see whether something has happened: say what the page "
        "will show, and the Browser waits for it, going on the moment it shows.\n"
        "- After an action whose effect takes a while -- a save, an API being turned on, a click that opens another "
        "page -- give the action `wait`: what the page shows once it has taken effect. E.g. `{\"until\": [{\"js\": "
        "\"document.body.innerText.includes('API enabled')\"}], \"seconds\": 60}`; `{\"loaded\": true}` after a click "
        "that opens another page; `{\"request\": \"/api/save\"}` after one that saves -- its answer is told, and its "
        "ref for `network` --; `{\"new_tab\": true}` or `{\"download\": true}` after one that opens a tab or downloads "
        "a file; `{\"idle\": true}` when all you know is that the page will settle. Its result says what was met, or "
        "what is not so yet.\n"
        "- To wait without acting -- the page is still working, a list still filling -- call `wait` with the same "
        "arguments. In `steps`, a step can be a `wait`, or carry one.\n"
        "- Write `until` from what the page shows once it is DONE: a heading or message (\"API enabled\"), the address, "
        "a button enabled, a row added -- not that what it showed before is gone: many pages show a step in between "
        "(\"Enabling...\") first. Check `document` and `location` rather than a `ref`: what you wait for often replaces "
        "the element.\n"
        f"- A wait lasts {WAIT_DEFAULT:g} s unless you give `seconds`, {WAIT_MOST:g} at most; in a lighthouse_exec "
        "program it counts against the program's time. For anything that may take more than a minute, or waits on a "
        "person or a job: `background: true` -- it returns at once, and a message from the Browser starts your next "
        f"turn once it is met, fails or runs out ({_span(WAIT_AWAY)} unless you give `seconds`, "
        f"{_span(WAIT_AWAY_MOST)} at most). End your turn then, or do other work: never poll for it. `notify` on it "
        "(or a watch) also wakes you while it runs.\n"
        "- Make a wait fail as soon as it is clearly wrong: `fail_if`, checks that hold once the page shows it went "
        "wrong (an error message); `stalled`, seconds with nothing on the page changing. Give `stalled` whenever the "
        "page may never change by itself, or may not be what you think.\n"
        "- What only the user can do -- tick a box that agrees to something in their name, sign in, pay -- `watch` for "
        "instead: its `until`, what the page shows once they have (the box checked and Create clicked: the next "
        "page's heading, its address); its `says`, what they are to do, which they see in the Browser's bar and in a "
        "notification Lighthouse shows them, opening this Browser at that tab. Then tell them what to do, linking the tab "
        "(its answer gives the link) and end your turn. You are woken by a message from the Browser the moment the "
        "page shows it -- they need not tell you -- or if it fails or runs out. Never poll or wait in a program for "
        "the user. The page's own long work (a build, an upload, a report) is a background `wait`, not a watch: it "
        "notifies no one.\n"
        "- To point the user to one of this Browser's tabs, link it: `[its name](ag://browser/tab/<its id>?instance="
        "<this Browser's>)` -- the link the tabs tool gives each tab, ready.\n\n"
        "## Calling from a program\n\n"
        "Pass a script its values as `args` (`args={\"id\": 755}`, read as `args.id`), not written into its text; "
        "write it as a raw string, r\"\"\"...\"\"\". A script that reads much -- fetching every item's data -- is "
        "one call with `seconds` (it counts against the program's time), not batches; `whole: true` returns a long "
        "value (a page's HTML) uncut, for the program to keep, not print. `network(request=\"r41\", body=True)` is "
        "that response's body alone, parsed when it is JSON.\n\n"
        "In a lighthouse_exec program, `b = lighthouse.app(\"browser\")` gives each tool as a function: its required "
        "arguments by position, in this order, the rest by name (and `instance=`, where you may use several "
        "Browsers) -- no need for help():\n" + _calls()).strip()


def _calls() -> str:
    """Each tool as a lighthouse_exec program calls it (Lighthouse's exec/lighthouse.py `_function`: its required arguments
    first, then the rest, each in its schema's order), one line each, for `instructions`."""
    lines = []
    for t in TOOLS:
        props, required = t["inputSchema"].get("properties") or {}, set(t["inputSchema"].get("required") or [])
        named = [k for k in props if k in required] + [f"{k}=" for k in props if k not in required]
        lines.append(f"- {t['name']}({', '.join(named)})")
    return "\n".join(lines)


def _tool(name: str, description: str, properties: Optional[dict] = None, required: Optional[list] = None) -> dict:
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or {}, **({"required": required} if required else {})}}


REF = {"type": "string", "description": "the element's ref: e12, p1 (the user's pick), or its role and name: button "
                                         "\"Save\""}
#: The tools that act on the page: each run only with its checks (`expect`) true -- `tabs` but to list them. Not
#: `dialog`: a page showing one runs no script, so there is nothing to check in it (the dialog is what is there).
ACTS = frozenset({"click", "type", "press", "select", "hover", "scroll", "mouse", "drag", "navigate", "back", "forward",
                  "reload", "tabs", "evaluate", "upload"})
MAX_CHECKS = 20
SAYS = {"type": "string", "description": "What the script does, in a few words for the user, who sees them as it runs, "
                                         "beginning with a verb in -ing: 'reading the result links', 'clearing the cart'"}
#: The agent told, when the user stopped it with Esc: the action about to be done (STOPPED), and each after (HALTED).
STOPPED = ("Not done: the user pressed Esc to stop you, before this was done.\n"
           "Act on the page again only after their next message: tell them where you stopped, and wait.")
HALTED = ("Not done: the user stopped you (Esc).\n"
          "Act on the page again only after their next message: tell them where you stopped, and wait.")
#: The agent told, when the platform cancelled its call -- its harness gave it up (the user's Esc there, a task stopped):
#: what the call waited on, given up too (`Browsers._wait`). Its harness reads it no more.
CANCELLED = "Not done: the call was cancelled (your harness stopped waiting for it), so the wait ended."
#: The call the thread answers (`Browsers.call`): `cancelled`, an Event set once the platform cancels it, where it says.
_calling = threading.local()
#: What a step of `steps` may be: a tool that acts, `wait` for what one brings about, `dialog` for one it opens.
STEP_TOOLS = ACTS | {"wait", "dialog"}
MAX_STEPS = 20
#: An acting tool's `expect`, in each acting tool's schema: kept short there, as every agent is given every tool's schema
#: in each request -- the instructions ("Assume the user is using the page while you think") say how to write one.
EXPECT = {"type": "array", "minItems": 1, "maxItems": MAX_CHECKS,
          "description": "Required: checks of what this relies on that the user could have changed, run right before "
                         "it (your instructions say how), e.g. [{\"ref\": \"e7\", \"js\": \"el.innerText.includes("
                         "'#4411')\"}]",
          "items": {"type": "object", "properties": {"js": {"type": "string"}, "ref": {"type": "string"},
                                                     "tab": {"type": "integer", "minimum": 1}},
                    "required": ["js"]}}
#: A check that is a bare value -- `true`, `1`, a string -- the same whatever the page shows: refused.
LITERAL = re.compile(r"\s*!*\s*(?:true|false|null|undefined|\d+(?:\.\d+)?|'[^']*'|\"[^\"]*\"|`[^`$]*`)\s*;?\s*")
#: Run in a check's world, on its `ref`'s element: kept for the check to have as `el`.
EXPECT_EL_JS = "function () { globalThis.__agExpectEl = this; }"
#: In the checks' world: when the page's elements last changed, and how many times (`globalThis.__agQuiet`: {at, n}),
#: kept from the first check on -- so that once an action is done it is known when the page settled (`_settle`), and
#: whether a script changed anything (`_t_evaluate`). Its elements, their text, and the attributes that change what
#: they are or show; not style, which animations change all the time.
QUIET_WATCHED = ("{subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['class', "
                 "'hidden', 'disabled', 'open', 'value', 'checked', 'selected', 'aria-expanded', 'aria-selected', "
                 "'aria-checked', 'aria-pressed', 'aria-hidden', 'aria-disabled', 'aria-busy']}")
QUIET_ON_JS = (r"""if (!globalThis.__agQuiet) { const q = globalThis.__agQuiet = {at: performance.now(), n: 0};
  new MutationObserver(() => { q.at = performance.now(); q.n++; }).observe(document, """ + QUIET_WATCHED + "); }")
#: {quiet: ms since the page's elements last changed, n: changes so far} (QUIET_ON_JS).
QUIET_JS = "(() => { " + QUIET_ON_JS + " const q = globalThis.__agQuiet; return {quiet: performance.now() - q.at, n: q.n}; })()"
#: What shows whether the page changed (`Browsers._sig`: `stalled`, `notify`): [its document (an id the checks' world
#: gives it: a new document's world is a new one), its elements' changes so far (QUIET_ON_JS), its address, its title].
SIG_JS = ("(() => { " + QUIET_ON_JS + " const q = globalThis.__agQuiet; q.id = q.id || Math.random().toString(36).slice(2);"
          # (2026-12-10) its frames of its own site too, FRAMES_DEEP deep: each document watched once it is seen (a new one
          # -- a frame gone to another page -- a change), its changes counted with the page's: a course's slide playing in
          # a frame is the page changing. Another site's frames: their own (`Browsers._sig`).
          " const seen = globalThis.__agQuietDocs || (globalThis.__agQuietDocs = new WeakSet());"
          " const look = (doc, deep) => { for (const f of doc.querySelectorAll('iframe, frame')) { let d = null;"
          " try { d = f.contentDocument; } catch (e) {} if (!d || !d.documentElement) continue;"
          " if (!seen.has(d)) { seen.add(d); q.n++; q.at = performance.now();"
          " new MutationObserver(() => { q.at = performance.now(); q.n++; }).observe(d, " + QUIET_WATCHED + "); }"
          f" if (deep < {FRAMES_DEEP}) look(d, deep + 1); }} }};"
          " look(document, 1);"
          " return [q.id, q.n, location.href, document.title]; })()")
#: ... of one element (`stalled`'s `ref`), run on it in the checks' world: [its changes since it was first looked at --
#: its descendants, its text, any attribute (a progress bar's style too) --, the length of its text].
EL_CHANGES_JS = """function () { const m = globalThis.__agStill || (globalThis.__agStill = new WeakMap()); let q = m.get(this);
  if (!q) { q = {n: 0}; m.set(this, q); new MutationObserver(() => { q.n++; }).observe(this, {subtree: true,
    childList: true, characterData: true, attributes: true}); }
  return [q.n, (this.innerText || this.textContent || '').length]; }"""
#: A check (%s: its expression, as JSON): {ok, now -- what its `el` reads, never a password}. No waiting in it.
EXPECT_JS = r"""(() => {
  """ + QUIET_ON_JS.replace("%", "%%") + r"""
  const el = globalThis.__agExpectEl; globalThis.__agExpectEl = undefined;
  const v = eval(%s);
  if (v && typeof v.then === 'function') throw new Error('it gave a promise: a check may not wait (no await, no promise)');
  const now = !el || el.type === 'password' ? '' :
    String((typeof el.value === 'string' && el.value) || el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
  return {ok: !!v, now: now.slice(0, 300)};
})()"""


#: What a wait's checks other than `until` are for, as a slip in them is told: (what, an example).
CHECKS_FOR = {"fail_if": ("that hold once the page shows the wait went wrong",
                          "[{\"js\": \"document.body.innerText.includes('failed')\"}]"),
              "milestones": ("that hold once the page shows a step on the way, each told you once it does",
                             "[{\"js\": \"document.body.innerText.includes('2 of 3')\"}]")}


def _checks(name: str, raw, word: str = "expect") -> List[dict]:
    """An action's `expect` as the agent gave it (`word`: or a wait's `until`): [{js, ref?, tab?}] -- a check alone, or
    a bare expression, taken as one; `tab` numbered from 1, as `tabs` lists them.
    A BrowserError if there is none, or one checks nothing."""
    if isinstance(raw, (str, dict)):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        if word in CHECKS_FOR:
            what, e_g = CHECKS_FOR[word]
            raise BrowserError(f"Not done: `{word}` needs checks {what} -- [{{\"js\": ...}}]. E.g. {e_g}.")
        if word != "expect":
            raise BrowserError(f"Not done: `{word}` needs checks of what you wait for -- [{{\"js\": ...}}], each true "
                               "once the page is so. E.g. [{\"js\": \"location.pathname.endsWith('/metrics')\"}].")
        raise BrowserError(f"Not done: {name} needs `expect` -- checks of what it relies on that the user could have "
                           "changed, as they may be using the page while you think. E.g. [{\"ref\": \"e7\", \"js\": "
                           "\"el.innerText.includes('Invoice #4411')\"}]. Call it again with them.")
    if len(raw) > MAX_CHECKS:
        raise BrowserError(f"Not done: at most {MAX_CHECKS} checks in `{word}`")
    out = []
    for i, c in enumerate(raw, 1):
        c = {"js": c} if isinstance(c, str) else c
        js = c.get("js") if isinstance(c, dict) else None
        if not isinstance(js, str) or not js.strip():
            raise BrowserError(f"Not done: {word} {i} has no `js`: a JavaScript expression, " + (
                f"one of the checks {CHECKS_FOR[word][0]}" if word in CHECKS_FOR else "true if the page is as "
                + ("this action needs it" if word == "expect" else "you wait for")))
        if LITERAL.fullmatch(js):
            raise BrowserError(f"Not done: {word} {i} ({js.strip()}) is the same whatever the page shows: "
                               + ("check what this action relies on that the user could have changed" if word == "expect"
                                  else "check for something the page changes" if word in CHECKS_FOR
                                  else "wait for something the page changes"))
        ref, tab = c.get("ref"), c.get("tab")
        if not ref and re.search(r"(?<![\w$.])el(?![\w$])", js):
            raise BrowserError(f"Not done: {word} {i} uses `el` but gives no `ref`: `el` is the element of the check's "
                               f"`ref` -- {{\"ref\": \"e7\", \"js\": {json.dumps(js)}}}")
        if tab is not None and not (isinstance(tab, int) and not isinstance(tab, bool) and tab >= 1
                                    or isinstance(tab, str) and tab.strip().isdigit() and int(tab) >= 1):
            raise BrowserError(f"Not done: {word} {i}'s `tab` ({json.dumps(tab)}) is not a tab's number: 1 for the "
                               "first, as `tabs` lists them")
        out.append({"js": js, **({"ref": str(ref)} if ref else {}), **({"tab": int(tab)} if tab is not None else {})})
    return out


#: What a wait waits for (the wait tool's arguments, and an action's `wait`): any of these, all of them true at once.
UNTIL = {"type": "array", "minItems": 1, "maxItems": MAX_CHECKS,
         "description": "Checks of what you wait for, in expect's form ({js, ref?, tab?}): JavaScript about the page, "
                        "looked at again every quarter second until every one is true -- e.g. [{\"js\": "
                        "\"location.pathname.endsWith('/metrics')\"}], [{\"js\": \"!document.querySelector("
                        "'[role=progressbar]')\"}], [{\"js\": \"document.body.innerText.includes('API enabled')\"}]. "
                        "Prefer document and location to a `ref`: what you wait for often replaces the element.",
         "items": EXPECT["items"]}
WAITS = {
    "until": UNTIL,
    "text": {"type": "string", "description": "until this text shows in the page"},
    "loaded": {"type": "boolean", "description": "until the page has loaded"},
    "idle": {"type": "boolean", "description": "until the page has loaded and no request of its has run for "
                                               f"{QUIET:g} s (but long-lived ones: a long poll, a WebSocket)"},
    "request": {"type": "string", "description": "until a request whose address holds this has finished, begun since "
                                                 "the action (or the wait): `/api/save`"},
    "new_tab": {"type": "boolean", "description": "until a new tab has opened"},
    "download": {"type": "boolean", "description": "until a download begun since the action (or the wait) has ended"},
    "seconds": {"type": "number", "description": f"the most to wait: {WAIT_DEFAULT:g} by default, {WAIT_MOST:g} at "
                                                 f"most ({WAIT_AWAY:g} and {WAIT_AWAY_MOST:g} in the background)"},
    "says": {"type": "string", "description": "what you wait for, in a few words the user sees: 'the API to be "
                                              "enabled'"},
    "background": {"type": "boolean", "description": "return at once; a message from the Browser starts your next "
                                                     "turn once it is met, fails or runs out"},
    "fail_if": {**UNTIL, "description": "checks that hold once the page shows it went wrong: it fails then"},
    "stalled": {"type": ["number", "object"], "description": "fail once nothing on the page changed for so many "
                "seconds: its elements, text, address, title, not animations. {\"seconds\": 30, \"ref\": \"e7\"}: "
                "that element's (an animated page never stalls)"},
    "notify": {"type": "object", "description": "background: notes that wake you while it runs -- {\"every\": seconds, "
                                                f"\"on\": {json.dumps(list(NOTIFY_ON))}, \"milestones\": [checks]}}"},
}
#: What a background wait's or a watch's id drops (`cancel`).
CANCEL = {"type": "string", "description": "a background wait's or watch's id (w1): dropped"}
#: An action's `wait`: what it waits for after the action, as the wait tool would -- its arguments not spelled out
#: again in each tool's schema (the wait tool's has them): every agent is given every tool's schema.
THEN_WAIT = {"type": "object",
             "description": "After the action, wait as the wait tool does (its arguments) for what shows it took "
                            "effect, not a pause: {\"until\": [checks]}, {\"loaded\": true}, ..."}


def _wait_spec(raw, alone: bool) -> dict:
    """What a wait waits for, as the agent gave it (the wait tool's arguments, `alone`; else an action's `wait`):
    {until, text, loaded, idle, request, new_tab, download, seconds, says, background, fail_if, stalled, notify} (`_ends`)
    -- or, the wait tool's with none of these but `seconds`, {pause}. A BrowserError if it is not one."""
    if isinstance(raw, str):                             # (as some harnesses pass an object: its JSON)
        try:
            raw = json.loads(raw)
        except ValueError:
            pass
    if not isinstance(raw, dict):
        raise BrowserError("Not done: `wait` is what to wait for after the action -- {\"until\": [checks]}, "
                           "{\"text\": ...}, {\"loaded\": true} or {\"idle\": true}, and `seconds`")
    seconds = raw.get("seconds")
    if seconds is not None and (isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds < 0):
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            raise BrowserError(f"Not done: `seconds` ({json.dumps(seconds)}) is not a number of seconds") from None
    text = raw.get("text")
    spec = {"until": _checks("wait", raw["until"], "until") if raw.get("until") is not None else [],
            "text": str(text) if text not in (None, "") else "", "loaded": raw.get("loaded") in (True, "true"),
            "idle": raw.get("idle") in (True, "true"), "says": str(raw.get("says") or "").strip(),
            "request": str(raw.get("request") or "").strip(), "new_tab": raw.get("new_tab") in (True, "true"),
            "download": raw.get("download") in (True, "true"), "background": raw.get("background") in (True, "true")}
    if not (spec["until"] or spec["text"] or spec["loaded"] or spec["idle"] or spec["request"] or spec["new_tab"]
            or spec["download"]):
        if alone and not spec["background"] and all(raw.get(k) in (None, [], {}) for k in ("fail_if", "stalled", "notify")):
            return {"pause": max(0.0, min(float(seconds if seconds is not None else 1), WAIT_MOST))}
        raise BrowserError("Not done: `wait` names nothing to wait for: give `until` (checks), `text`, `loaded`, "
                           "`idle`, `request`, `new_tab` or `download`")
    spec.update(_ends(raw, spec["background"]))
    if spec["background"]:
        spec["seconds"] = max(1.0, min(float(seconds if seconds is not None else WAIT_AWAY), WAIT_AWAY_MOST))
    else:
        spec["seconds"] = max(0.0, min(float(seconds if seconds is not None else WAIT_DEFAULT), WAIT_MOST))
    return spec


def _ends(raw: dict, away: bool) -> dict:
    """What ends a wait unsuccessful before its time, and what it tells while it runs -- `away`, a background wait's or
    a watch's, alone told anything before it ends: {fail_if: [checks], stalled: {seconds, ref?} or None, notify:
    {every, on, milestones} or None}. A BrowserError if one is not so."""
    def given(v: Any) -> Any:                            # (an object or list as JSON, as some harnesses pass them)
        if isinstance(v, str) and v.strip()[:1] in ("{", "["):
            try:
                return json.loads(v)
            except ValueError:
                pass
        return v
    fail_if = given(raw.get("fail_if"))
    fail_if = _checks("wait", fail_if, "fail_if") if fail_if not in (None, []) else []
    st, stalled = given(raw.get("stalled")), None
    if st not in (None, False, 0, "", {}):
        secs, ref = (st.get("seconds"), st.get("ref")) if isinstance(st, dict) else (st, None)
        try:
            if isinstance(secs, bool):
                raise ValueError
            secs = float(secs)
        except (TypeError, ValueError):
            raise BrowserError("Not done: `stalled` is the seconds with nothing changing on the page before the wait "
                               "fails -- 30, or {\"seconds\": 30, \"ref\": \"e7\"} for one element") from None
        stalled = {"seconds": max(STALLED_LEAST, secs), **({"ref": _canon(ref)} if ref else {})}
    n, notify = given(raw.get("notify")), None
    if n not in (None, False, "", {}):
        if not away:
            raise BrowserError("Not done: `notify` needs `background: true` -- a call that waits tells you nothing until "
                               "it returns. Give `background`, then end your turn: its notes wake you.")
        shape = f"{{\"every\": seconds, \"on\": {json.dumps(list(NOTIFY_ON))}, \"milestones\": [checks]}}"
        if not isinstance(n, dict):
            raise BrowserError(f"Not done: `notify` is {shape}")
        every, on = n.get("every"), given(n.get("on")) or []
        on = [on] if isinstance(on, str) else on
        if every is not None:
            try:
                every = max(NOTIFY_LEAST, float(every))
            except (TypeError, ValueError):
                raise BrowserError(f"Not done: `notify`'s `every` ({json.dumps(every)}) is not a number of seconds") from None
        bad = [x for x in on if x not in NOTIFY_ON] if isinstance(on, list) else [on]
        if bad:
            raise BrowserError(f"Not done: `notify`'s `on`: {json.dumps(bad[0])} is not one of {json.dumps(list(NOTIFY_ON))}")
        ms = given(n.get("milestones"))
        milestones = _checks("wait", ms, "milestones") if ms not in (None, []) else []
        if not (every or on or milestones):
            raise BrowserError(f"Not done: `notify` names nothing to tell: {shape}")
        notify = {"every": every, "on": list(on), "milestones": milestones}
    return {"fail_if": fail_if, "stalled": stalled, "notify": notify}


def _span(seconds: float) -> str:
    """How long, as the agent is told it: 40 s, 12 min, 1.5 h."""
    s = max(0.0, float(seconds))
    return f"{s:.0f} s" if s < 60 else f"{s / 60:.0f} min" if s < 5400 else f"{s / 3600:.1f} h".replace(".0 h", " h")


def _stalled(st: dict) -> str:
    """What a wait's `stalled` ended it with."""
    return f"nothing changed {'in ' + st['ref'] if st.get('ref') else 'on the page'} for {st['seconds']:g} s"


def _waiting_for(spec: dict) -> str:
    """What a wait waits for, as the agent and the user are told it: its `says`, else its conditions'."""
    if spec.get("says"):
        return spec["says"]
    out = []
    if spec["until"]:
        out.append("its check" if len(spec["until"]) == 1 else f"its {len(spec['until'])} checks")
    if spec["text"]:
        out.append(f"{_q(spec['text'])} to show")
    if spec["idle"]:
        out.append("the page to be idle")
    elif spec["loaded"]:
        out.append("the page to load")
    if spec.get("request"):
        out.append(f"a request to {_q(spec['request'])} to finish")
    if spec.get("new_tab"):
        out.append("a new tab to open")
    if spec.get("download"):
        out.append("a download to end")
    return " and ".join(out)


#: A page as one HTML file (`save`'s html), from its document as it is now: its elements cloned, the values typed into
#: its fields written in (never a password's), its scripts and their handlers taken out, a <base> for its addresses.
#: Its stylesheets and images left as placeholders (args.mark + n) for what Python reads of them (`_t_save`): their
#: addresses returned -- a sheet it can read (its own site's) put in whole here, its url()s made absolute.
SAVE_JS = """(() => {
  const doc = document, root = doc.documentElement.cloneNode(true), sheets = [], imgs = [];
  const abs = (css, base) => css.replace(/url\\(\\s*(['"]?)([^'")]+)\\1\\s*\\)/g, (m, q, u) =>
    /^(data:|#|[a-z][\\w+.-]*:)/i.test(u) ? m : 'url("' + new URL(u, base).href + '")');
  const rules = (sheet) => { let list; try { list = sheet.cssRules; } catch (e) { return null; }
    return [...list].map((r) => { if (r instanceof CSSImportRule && r.styleSheet) { const t = rules(r.styleSheet);
      return t === null ? '@import url("' + r.styleSheet.href + '");' : abs(t, r.styleSheet.href || doc.baseURI); }
      return r.cssText; }).join('\\n'); };
  const pairs = (sel) => { const a = [...doc.querySelectorAll(sel)], b = [...root.querySelectorAll(sel)];
    return a.length === b.length ? a.map((x, i) => [x, b[i]]) : []; };
  for (const [el, c] of pairs('input, textarea, select')) {
    if (el.localName === 'textarea') c.textContent = el.value;
    else if (el.localName === 'select') [...el.options].forEach((o, j) => c.options[j] && c.options[j].toggleAttribute('selected', o.selected));
    else if (el.type === 'checkbox' || el.type === 'radio') c.toggleAttribute('checked', el.checked);
    else if (el.type !== 'password' && el.type !== 'file') c.setAttribute('value', el.value);
    if (el.type === 'password') c.removeAttribute('value');
  }
  for (const [s, c] of pairs('style')) { const t = s.sheet && rules(s.sheet);
    if (t && !s.textContent.trim()) c.textContent = t; }   // a framework's rules, put in by script
  for (const [l, c] of pairs('link[rel~="stylesheet"]')) {
    const style = doc.createElement('style'), t = l.sheet ? rules(l.sheet) : null;
    if (l.media) style.media = l.media;
    if (t !== null) style.textContent = abs(t, l.href);
    else { style.textContent = '/*' + args.mark + 'sheet:' + sheets.length + '*/'; sheets.push(l.href); }
    c.replaceWith(style);
  }
  for (const [im, c] of pairs('img')) { const src = im.currentSrc || im.src;
    if (!src || src.startsWith('data:')) continue;
    c.setAttribute('src', args.mark + 'img:' + imgs.length); imgs.push(src);
    for (const a of ['srcset', 'sizes', 'loading']) c.removeAttribute(a); }
  root.querySelectorAll('script, noscript, picture > source, base, meta[charset], meta[http-equiv], ' +
    'link[rel~="preload"], link[rel~="modulepreload"], link[rel~="prefetch"]').forEach((e) => e.remove());
  for (const el of root.querySelectorAll('*')) for (const a of [...el.attributes])
    if (/^on/i.test(a.name) || /^\\s*javascript:/i.test(a.value)) el.removeAttribute(a.name);
  const head = root.querySelector('head') || root.insertBefore(doc.createElement('head'), root.firstChild);
  const adopted = (doc.adoptedStyleSheets || []).map(rules).filter((t) => t);
  if (adopted.length) head.append(Object.assign(doc.createElement('style'), {textContent: adopted.join('\\n')}));
  const base = doc.createElement('base'); base.href = doc.baseURI;
  const meta = doc.createElement('meta'); meta.setAttribute('charset', 'utf-8');
  head.prepend(meta, base);
  return {html: '<!doctype html>\\n<!-- saved from ' + location.href.replace(/--/g, '%2D%2D') + ' -->\\n' + root.outerHTML,
          sheets, imgs, title: doc.title};
})()"""


#: What `network` lists by its `type`: Chrome's resource types, lowercased -- `data`, a page's own data requests.
NET_TYPES = ["data", "document", "fetch", "xhr", "script", "stylesheet", "image", "font", "media", "other"]
NET_NAMED = {"document", "fetch", "xhr", "script", "stylesheet", "image", "font", "media", "eventsource"}
HIDDEN = "(hidden)"
#: A name (a JSON key, a form field's, a query parameter's) whose value `network` hides: a secret's, as sites name
#: them -- access_token, client_secret, password, api_key, sessionid, csrf_token ... (camelCase as snake_case) -- but
#: not words a site's data uses too (tokens, key, author, session as a term's).
SECRET_NAME = re.compile(r"^(?:.*_)?(?:token|secret|password|passwd|pwd|pass|passcode|passphrase|api_?key|apikey|"
                         r"private_?key|secret_?key|access_?key|session_?id|sessid|sid|csrf(?:_?token)?|"
                         r"xsrf(?:_?token)?|credentials?|otp|cookie|jwt|bearer|signature)$")
#: ... and in an address, also these: an OAuth code, a signed address's parts.
SECRET_QUERY = re.compile(r"^(?:code|key|sig|auth|session|ticket|nonce|state)$")
#: The headers the Browser's Chrome sends with every request, the same each time: `request` leaves them out.
SAME_HEADER = re.compile(r"(?i)user-agent$|sec-ch-|sec-fetch-|upgrade-insecure-requests$")
#: A header whose value `network` hides: its cookies, authorization, and any naming a token, key or session.
SECRET_HEADER = re.compile(r"(?i)auth|cookie|session|token|secret|csrf|xsrf|key|signature|password")


def _snake(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name)).lower()).strip("_")


def _secret(name: str, query: bool = False) -> bool:
    n = _snake(name)
    return bool(SECRET_NAME.match(n) or query and SECRET_QUERY.match(n))


def _hide_pairs(text: str, query: bool) -> str:
    """`a=1&b=2` with each secret's value hidden (`_secret`), the rest as written."""
    out = []
    for part in text.split("&"):
        name, eq, _ = part.partition("=")
        out.append(f"{name}={HIDDEN}" if eq and _secret(urllib.parse.unquote_plus(name), query) else part)
    return "&".join(out)


def _hide_url(url: str) -> str:
    """An address with the values of its secrets' parameters hidden -- in its query and in a fragment of them (an
    OAuth answer's #access_token=)."""
    if url.startswith("data:"):
        return url
    base, hashed, fragment = url.partition("#")
    path, asked, query = base.partition("?")
    if asked:
        base = path + "?" + _hide_pairs(query, True)
    if hashed and "=" in fragment:
        fragment = _hide_pairs(fragment, True)
    return base + (hashed + fragment if hashed else "")


def _hide_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: HIDDEN if _secret(k) and value[k] not in (None, "", [], {}) else _hide_json(value[k]) for k in value}
    if isinstance(value, list):
        return [_hide_json(v) for v in value]
    return value


#: A body that is a form's fields, URL-encoded: a=1&b=2 (a page's text, its own: <p>a=1</p> is not).
FORM = re.compile(r"[\w.\-\[\]%+]+=[^\s&<>\"']*(?:&[\w.\-\[\]%+]+=[^\s&<>\"']*)*")


def _hide_body(text: str, form: bool = False) -> str:
    """A body (sent or received) with its secrets hidden: JSON's by their keys, a form's by its fields' names."""
    t = text.strip()
    if t[:1] in "{[":
        try:
            parsed = json.loads(t)
        except ValueError:
            pass
        else:
            hidden = _hide_json(parsed)
            return text if hidden == parsed else json.dumps(hidden, ensure_ascii=False)
    if form or re.fullmatch(FORM, t):
        return _hide_pairs(t, False)
    return text


def _sized(n: Any) -> str:
    if not isinstance(n, (int, float)) or n < 0:
        return ""
    return f"{n:.0f} B" if n < 1024 else f"{n / 1024:.1f} kB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def _ago(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s} s ago" if s < 120 else f"{s // 60} min ago" if s < 7200 else f"{s // 3600} h ago"


def _origin(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""


def _net_kind(e: dict) -> str:
    t = str(e.get("type") or "other").lower()
    return t if t in NET_NAMED else "other"


def _net_status(e: dict) -> str:
    if e.get("failed"):
        return f"failed ({e['failed']})"
    if e.get("status") is not None:
        return str(e["status"]) + (" redirect" if e.get("moved") else "")
    return "pending"


def _net_line(e: dict, now: float) -> str:
    """One request as `network` lists it: r41 GET 200 fetch application/json 3.4 kB /api/... (2 s ago)."""
    url = _hide_url(e["url"])
    if _origin(url) and _origin(url) == _origin(e.get("page") or ""):
        url = url[len(_origin(url)):] or "/"
    url = url if len(url) <= 200 else url[:199] + "…"
    bits = [f"r{e['n']}", e["method"], _net_status(e), _net_kind(e), e.get("mime") or "", _sized(e.get("size")), url,
            f"({_ago(now - e['at'])})"]
    return " ".join(b for b in bits if b)


def _save_path(name: str, ending: str, given: bool) -> str:
    """Where `save` writes: `name` -- the agent's, a file's name only, or the page's title made one -- in the downloads
    folder, ending as its format does, " (1)" ... before it if taken."""
    if given and (re.search(r"[/\\\x00]", name) or name.strip().startswith(".") or ".." in name):
        raise BrowserError(f"Not saved: `name` is a file's name, no folder: not {name!r}.")
    name = re.sub(r'(\s|[\\/:*?"<>|\x00-\x1f])+', " ", name).strip(" .")[:100] or "page"
    if name.lower().endswith(ending):
        name = name[:-len(ending)]
    folder = downloads_dir()
    os.makedirs(folder, exist_ok=True)
    path, n = os.path.join(folder, name + ending), 0
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, f"{name} ({n}){ending}")
    return path


def _absolute_css(css: str, base: str) -> str:
    """A stylesheet's url()s made absolute, against its own address: put in a page, they'd be read against the page's."""
    def one(m: "re.Match") -> str:
        u = m.group(2).strip()
        return m.group(0) if re.match(r"(data:|#|[a-z][\w+.-]*:)", u, re.I) else f'url("{urllib.parse.urljoin(base, u)}")'
    return re.sub(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""", one, css)


def _fed_by(tab: Tab) -> str:
    """Where the page shown read its data from -- its own fetch/XHR requests answered with JSON (`Tab.log`), the
    latest DATA_SHOWN addresses -- for a snapshot's first lines: the API a page that draws itself reads, seen without
    looking for it (`network` reads one's response)."""
    here = tab.url.split("#")[0]
    with tab.net_lock:
        mine = [e for e in tab.log if str(e.get("page") or "").split("#")[0] == here and _net_kind(e) in ("fetch", "xhr")
                and "json" in str(e.get("mime") or "") and 200 <= (e.get("status") or 0) < 300]
    picked: List[dict] = []
    for e in reversed(mine):
        if all(x["url"].split("?")[0] != e["url"].split("?")[0] for x in picked):
            picked.append(e)
    if not picked:
        return ""
    shown = []
    for e in reversed(picked[:DATA_SHOWN]):
        url = _hide_url(e["url"])
        url = url[len(_origin(url)):] if _origin(url) and _origin(url) == _origin(here) else url
        shown.append(f"{e['method']} {url if len(url) <= 150 else url[:149] + '…'} [r{e['n']}]")
    more = len(picked) - DATA_SHOWN
    return ("data: its scripts read " + "; ".join(shown) + (f"; {more} more" if more > 0 else "") +
            " -- network(request=<ref>) reads a response")


def _script_seconds(given: Any) -> float:
    """How long `evaluate`'s script is waited for: `seconds`, CALL_WAIT unless given, WAIT_MOST at most."""
    try:
        return max(1.0, min(float(given), WAIT_MOST)) if given is not None else CALL_WAIT
    except (TypeError, ValueError):
        raise BrowserError(f"Not done: `seconds` is a number of seconds, {WAIT_MOST:g} at most: not {given!r}.") from None


def _acting(name: str, description: str, properties: Optional[dict] = None, required: Optional[list] = None) -> dict:
    """A tool that acts on the page (ACTS): its `expect` required; `wait`, what to wait for after it (THEN_WAIT)."""
    return _tool(name, description, {**(properties or {}), "expect": EXPECT, "wait": THEN_WAIT},
                 [*(required or []), "expect"])


POINT_X = {"type": "number", "description": "a point's pixels from the left of the page as shown (in a screenshot)"}
POINT_Y = {"type": "number", "description": "... and from its top"}
COUNT = {"type": "integer", "minimum": 1, "maximum": 3, "description": "clicks in a row: 2 a double click, 3 a triple "
                                                                       "click"}
HOLD = {"type": "number", "description": f"seconds the button is held down: a long press ({HOLD_MOST:g} at most)"}


TOOLS = [
    _tool("snapshot", "The page as an outline of its elements -- role, name, value, state -- each with a ref to act on "
          "it by, and the page's address, title and tabs. With `ref`: that element's part of the page only.",
          {"ref": {"type": "string", "description": "only this element and what is inside it"}}),
    _tool("find", "The elements of the page whose words -- shown, or their name -- hold `text` (case aside), and/or whose "
          "role is `role`: each with its ref, what it holds (a row's buttons) and the row or section it is in, instead "
          f"of a whole snapshot. {FOUND_MOST} at most.",
          {"text": {"type": "string"},
           "role": {"type": "string", "description": "button, link, textbox, checkbox, row, heading, ... as a snapshot "
                                                     "names them"}}),
    _tool("text", "The page's words as it reads, without its outline: its main part (an article, a <main>) if it has "
          f"one, else the whole page; `whole`: the whole page always. Cut at {MAX_SNAPSHOT:,} characters.",
          {"whole": {"type": "boolean"}}),
    _acting("click", "Click an element; `count` 2 or 3 for a double or triple click, `hold` for a long press.",
            {"ref": REF, "double": {"type": "boolean"}, "count": COUNT, "hold": HOLD,
                                         "button": {"type": "string", "enum": ["left", "right", "middle"]},
                                         "modifiers": {"type": "array", "items": {"type": "string",
                                                       "enum": ["Alt", "Control", "Meta", "Shift"]}}}, ["ref"]),
    _acting("type", "Type text into a field (its text replaced, unless `append`); `submit`: press Enter after.",
          {"ref": REF, "text": {"type": "string"}, "submit": {"type": "boolean"}, "append": {"type": "boolean"}},
          ["ref", "text"]),
    _acting("press", "Press a key in the page, or in an element: Enter, Tab, Escape, Backspace, ArrowDown, PageDown, "
          "a letter, or a combination such as Meta+a or Shift+Tab.",
          {"key": {"type": "string"}, "ref": REF, "repeat": {"type": "integer", "minimum": 1, "maximum": REPEAT_MOST,
                                                            "description": "times to press it, one after another"}},
          ["key"]),
    _acting("select", "Choose options in a drop-down by their text: a <select>, or one a page made itself (a combobox, "
          "a menu button), opened and its option clicked as the user would.",
          {"ref": REF, "values": {"type": "array", "items": {"type": "string"}}}, ["ref", "values"]),
    _acting("hover", "Move the mouse over an element.", {"ref": REF}, ["ref"]),
    _acting("scroll", "Scroll the page, or an element, by about a screen (`amount`: pixels instead); or, with only "
          "`ref`, bring the element into view.",
          {"direction": {"type": "string", "enum": ["up", "down", "left", "right"]}, "amount": {"type": "number"},
           "ref": REF}),
    _acting("mouse", "Click, point at or scroll at a point of the page as shown -- `x`, `y`: its pixels in a "
            "screenshot of it -- where there is no element to give: a canvas, a map, a chart, a drawing.",
            {"x": POINT_X, "y": POINT_Y,
             "action": {"type": "string", "enum": ["click", "hover", "scroll"], "description": "click by default"},
             "count": COUNT, "hold": HOLD, "button": {"type": "string", "enum": ["left", "right", "middle"]},
             "modifiers": {"type": "array", "items": {"type": "string", "enum": ["Alt", "Control", "Meta", "Shift"]}},
             "direction": {"type": "string", "enum": ["up", "down", "left", "right"], "description": "to scroll"},
             "amount": {"type": "number", "description": "pixels to scroll: about a screen by default"}},
            ["x", "y"]),
    _acting("drag", "Press the mouse on an element (`ref`) or a point (`x`, `y`), move it -- through `path`, if given "
            "-- to another (`to`, or `to_x`, `to_y`), and let go there: a card moved to another list, a row reordered, "
            "a slider's handle moved, a line drawn on a canvas.",
            {"ref": REF, "x": POINT_X, "y": POINT_Y,
             "to": {"type": "string", "description": "the element to let go on: its ref, or its role and name"},
             "to_x": POINT_X, "to_y": POINT_Y,
             "path": {"type": "array", "maxItems": MOVES_MOST, "description": "points [x, y] it passes through, in "
                      "order; without `to`, its last is where it ends",
                      "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}},
             "modifiers": {"type": "array", "items": {"type": "string", "enum": ["Alt", "Control", "Meta", "Shift"]}}}),
    _acting("navigate", "Open a page in the tab shown: a URL, or a host (https://, or http:// for localhost); words "
          "that are no address are searched for on Google, as in Chrome's address bar.",
          {"url": {"type": "string"}}, ["url"]),
    _acting("back", "Go back a page."),
    _acting("forward", "Go forward a page."),
    _acting("reload", "Load the page again."),
    _tool("tabs", "The tabs: list them, open a new one (`url`), switch to one or close one (`index`, from 1, or `url`: "
          "text its address or title holds). A tab not shown for a while may be unloaded, as Chrome discards tabs "
          "(listed so): it loads again, fresh, as it is used.",
          {"action": {"type": "string", "enum": ["list", "new", "switch", "close"]}, "index": {"type": "integer"},
           "url": {"type": "string"}, "expect": {**EXPECT, "description": "To open, switch or close"
                                                         + EXPECT["description"][len("Required"):]}, "wait": THEN_WAIT}),
    _tool("screenshot", "A picture of the page as shown (the user's view), or of an element; `full`: the whole page; "
          "`region`: a part of the page as shown, enlarged, to look closer. Its points are the ones `mouse` and `drag` "
          "take.",
          {"ref": REF, "full": {"type": "boolean"},
           "region": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4,
                      "description": "[x0, y0, x1, y1]: its corners, as points of the page as shown"},
           "scale": {"type": "number", "description": "the picture's size, 0.1 to 1 of the page's (1 by default): "
                                                      "smaller costs less"}}),
    _tool("design", "The changes the user made to a page's look by hand, in the Browser's design mode: each with its "
          "element, the CSS rule it is made in and where that rule is from, the value before and after. They are only "
          "drawn over the page -- its source is unchanged -- and are sent to you to make in the source. `action` "
          "\"clear\": those sent to you taken off the page, so it shows what its source gives -- call it once you have "
          "edited the source, before you look at the result.",
          {"action": {"type": "string", "enum": ["list", "clear"]}}),
    _tool("console", "The page's console: its messages, errors and failed loads, latest last; `clear`: then forgotten.",
          {"clear": {"type": "boolean"}}),
    _tool("network", "The requests the tab's pages made, newest last, each with a ref (r41) -- e.g. the API a page "
          "reads its data from; `request`: one's headers and response body. Secrets in them are hidden.",
          {"url": {"type": "string", "description": "only those whose address holds this"},
           "type": {"type": "string", "enum": NET_TYPES, "description": "only these: data is fetch, xhr and eventsource"},
           "failed": {"type": "boolean", "description": "only those that failed or got 4xx/5xx"},
           "limit": {"type": "integer", "description": f"the most listed, {NET_LIST} by default"},
           "tab": {"type": "integer", "description": "a tab's number, if not the one shown"},
           "request": {"type": "string", "description": "a ref: that request in full"},
           "body": {"type": "boolean", "description": "with `request`: its response body alone"},
           "whole": {"type": "boolean", "description": f"its body uncut (else cut at {MAX_EVAL:,}): in a program only"}}),
    _tool("save", "Save the page as a file in the Browser's downloads, where the user sees it: mhtml, the whole page as "
          "Chrome saves it; pdf; html, one file a browser opens anywhere, its styles and images in it, no scripts.",
          {"format": {"type": "string", "enum": list(SAVED_AS)}, "name": {"type": "string", "description": "its file's "
           "name (no folder), else the page's title"}, "tab": {"type": "integer", "description": "a tab's number, if "
           "not the one shown"}}),
    _acting("evaluate", "Run a JavaScript expression in the page (awaited), its value as JSON; with `ref`, the element "
          "is `el`.", {"expression": {"type": "string"}, "ref": REF, "says": SAYS,
                       "args": {"type": "object", "description": "values the script reads as `args` (args.id, ...), "
                                "instead of writing them into its text"},
                       "seconds": {"type": "number", "description": f"the most it may run: {CALL_WAIT:g} by default, "
                                   f"{WAIT_MOST:g} at most"},
                       "whole": {"type": "boolean", "description": f"its value uncut (else cut at {MAX_EVAL:,} "
                                 "characters): in a program only"}}, ["expression", "says"]),
    _tool("wait", "Wait until the page is as you need it, instead of a pause or a loop of snapshots: until every check "
          "in `until` is true, `text` shows, it has `loaded`, or it is `idle` -- all you give, at once. It looks again "
          f"every {WAIT_EVERY:g} s, returns as soon as they hold, and fails after `seconds` ({WAIT_DEFAULT:g} by default, "
          f"{WAIT_MOST:g} at most), saying what is not so yet -- or at once on `fail_if` or `stalled`. The user may use "
          "the page meanwhile; what they did is told. `background`: for anything that may take over a minute. "
          "`seconds` alone: a fixed pause, only when nothing on the page will show it is time.",
          {**WAITS, "cancel": CANCEL}),
    _tool("watch", "Be woken once the user has done what only they can do in the page -- ticked a box, signed in, paid: "
          "`until`, checks of what the page shows once they have (as wait's), in the tab shown or `tab`; `says`, what "
          "they are to do, in a few words they see in the Browser's bar ('you tick I agree and click Create'). It "
          "NOTIFIES THE USER: a notification saying who asks and what, which opens this Browser at that tab, cleared "
          "once it ends. Then tell them what to do, linking the tab (the answer gives its link), and END YOUR TURN: once "
          "every check holds, a message from the Browser starts your next turn -- don't wait or poll for it. It lasts "
          f"`minutes` ({WATCH_DEFAULT:g} by default, {WATCH_MOST:g} at most), and ends unmet, telling you, if its tab "
          "closes or the user cancels it or stops you (Esc); `fail_if`, `stalled` and `notify` as wait's. Only for the "
          "user: what the page does by itself, however long, is a background `wait`, which notifies no one. No "
          "arguments: the waits and watches set.",
          {"until": UNTIL,
           "says": {"type": "string", "description": "what the user is to do, as they read it in the Browser's bar"},
           "minutes": {"type": "number"},
           "tab": {"type": "integer", "minimum": 1, "description": "the tab it watches (as `tabs` lists them): the "
                                                                   "one shown, by default"},
           "fail_if": {"type": "array", "items": EXPECT["items"]}, "stalled": {"type": ["number", "object"]},
           "notify": {"type": "object"}, "cancel": CANCEL}),
    _tool("dialog", "Answer the page's alert, confirm or prompt: accept (with `text` for a prompt) or dismiss it.",
          {"accept": {"type": "boolean"}, "text": {"type": "string"}}, ["accept"]),
    _acting("fill", "Fill in several fields in one call, each as the user would: a text field's text replaced, a "
          "drop-down's option chosen by its text, a checkbox, radio or switch set true or false. `expect` runs before "
          "the first. A field not holding what you last saw is refused: the user may have typed into it.",
          {"fields": {"type": "array", "minItems": 1, "maxItems": MAX_STEPS,
                      "items": {"type": "object", "properties": {"ref": {"type": "string"},
                                                                 "value": {"type": ["string", "boolean"]}},
                                "required": ["ref", "value"]}}}, ["fields"]),
    _acting("upload", "Give files from this machine to a file input, or to the button or label a page opens its file "
          "chooser from; with no `ref`, to the page's only file input (even hidden).",
          {"ref": REF, "paths": {"type": "array", "items": {"type": "string"}}}, ["paths"]),
    _tool("steps", "Several actions in one call, done in order: each step a call of one of these tools, as you would "
          "make it alone -- {\"tool\": \"type\", \"ref\": \"e3\", \"text\": \"Jane\", \"expect\": [...]} -- its own "
          "`expect` run right before it, which may also check what the steps before it should have done (the field "
          "now holds the text typed). It stops at the first step not done: the steps after it are not run. Its "
          "result tells what they changed on the page, once, after them.",
          {"steps": {"type": "array", "minItems": 1, "maxItems": MAX_STEPS,
                     "items": {"type": "object", "required": ["tool"],
                               "properties": {"tool": {"type": "string", "enum": sorted(STEP_TOOLS)}}}},
           "snapshot": {"type": "boolean", "description": "the whole page after them instead of what they changed: "
                                                         "only if you need all of it"}}, ["steps"]),
]


class Browsers:
    """Every Browser the platform serves (module doc)."""

    def __init__(self, tell: Optional[Callable[[str, str], None]] = None,
                 open_agent: Optional[Callable[[str, str], Optional[bool]]] = None,
                 agent_name: Optional[Callable[[str, str], str]] = None,
                 agent_busy: Optional[Callable[[str], Optional[bool]]] = None,
                 notice: Optional[Callable[..., None]] = None,
                 notification: Optional[Callable[[dict, bool], None]] = None,
                 titled: Optional[Callable[[str, str, str], None]] = None):
        self.tell_fn = tell                              # (key, text): what its agent is told (backend.py's)
        # (key, title, address): what the Browser shows now, said to Lighthouse as it changes (instances.retitle, 1.28:
        # the Dock's menu and the list name it by its page, its address under it) -- on the Chrome's chores thread,
        # never one that publishes
        self.titled = titled
        self.agent_busy = agent_busy                     # (key): whether an agent attached to it is in a turn now -- None,
                                                         # not known (backend.py's): its tabs are kept loaded meanwhile
        # (key, notice key, title, text, where) -> the user notified (Lighthouse's notices.send: the page's pop-up, its
        # list); (key, notice key) -> that notification settled (notices.clear) -- a watch's (`_noticed_user`)
        self.notice_fn = notice
        self.notification = notification
        self.open_agent = open_agent                     # (key, channel): whether that agent is open -- False closed by
                                                         # the user, None not known (backend.py's): a watch's ends
        self.agent_name = agent_name                     # (key, channel): the agent's name, as the user knows it, or ""
        self.lock = threading.Lock()
        self.open: Dict[str, Browser] = {}
        self.owner: Dict[str, str] = {}                  # a tab's target id, and its session id -> its Browser's key
        self.begun: Dict[str, dict] = {}                 # a download under way, by its guid: {keys (the Browsers told
                                                         # it), name} (`_download`)
        self.chrome = Chrome(self)
        self.logins_lock = threading.Lock()
        self.logins: Optional[Tuple[float, list]] = None   # the user's Chrome's cookies, read to pick from (`login_sites`)
        self.scheme: Optional[str] = None                # "light" or "dark": the platform's theme (`set_scheme`)
        self.watches: Dict[str, Dict[str, dict]] = {}    # key -> id -> a watch set (`_watch`), as its table keeps it
        self.watcher: Optional[threading.Thread] = None  # what looks at them (`_watching`), while one is set
        self.closed = False
        self._load_watches()
        threading.Thread(target=self._unloading, name="ag-browser-unload", daemon=True).start()

    def close(self) -> None:
        self.closed = True                               # (its watches kept in its table: looked at again on its start)
        self.chrome.close()

    def remove(self, key: str) -> None:
        """Browser `key` closed for good -- its instance closed by the user, or its group gone (backend.py's `closed`),
        not put to sleep: its watches end, and its tabs' pages are closed in the Chrome (the ag app's included), none
        left running out of sight, holding what it held; and it is let go of. Its row is kept, its tabs with it."""
        self.unwatch_all(key, "its Browser was closed")
        with self.lock:
            b = self.open.pop(key, None)
        if b is None:
            return
        with b.lock:
            viewers = list(b.viewers)
        b.sleep()
        for v in viewers:
            b.leave(v)

    # -- which Browser

    def keep(self, key: str, root: str, gatherer: str) -> dict:
        """A Browser of the app's (an instance the host opened, or adopted: backend.py), its row made if it has none
        yet -- one the platform made before keeps its own, its tabs with it: its settings (`config`)."""
        if not KEY.fullmatch(key or ""):
            raise BrowserError("not a Browser's key")
        conn = _db()
        try:
            conn.execute("INSERT OR IGNORE INTO browser (key, gatherer, root, session_id, created_at) VALUES (?, ?, ?, '', ?)",
                         (key, gatherer, os.path.realpath(root) if root else "", time.time()))
        finally:
            conn.close()
        return self.config(key)

    def row(self, key: str) -> dict:
        if not KEY.fullmatch(key or ""):
            raise BrowserError("no such Browser", 404)
        conn = _db()
        try:
            r = conn.execute("SELECT * FROM browser WHERE key = ?", (key,)).fetchone()
        finally:
            conn.close()
        if r is None:
            raise BrowserError("no such Browser", 404)
        return dict(r)

    def get(self, key: str) -> Browser:
        with self.lock:
            b = self.open.get(key)
        if b is not None:
            return b
        row = self.row(key)
        with self.lock:
            return self.open.setdefault(key, Browser(self, key, row))

    def config(self, key: str) -> dict:
        r = self.row(key)
        return {"key": key, "root": r["root"], "gatherer": r["gatherer"]}

    def tell(self, key: str, text: str, channel: Optional[str] = None, kind: Optional[str] = None,
             fields: Optional[dict] = None) -> bool:
        """`text` told the agent of Browser `key` (`Browser._tell`): by the backend, into its channel -- or, with a
        `kind` of its [[messages]] (a watch's: WATCH_MET, which wakes it), to the agent `channel`, with its data."""
        if self.tell_fn is None:
            return False
        try:
            if kind is None:
                self.tell_fn(key, text)
                return True
            return self.tell_fn(key, text, channel, kind, fields or {}) is not False   # (False: no agent to tell)
        except Exception:  # noqa: BLE001 - not told: the Browser goes on
            return False

    def watched(self) -> bool:
        with self.lock:
            return any(b.watched() for b in self.open.values())

    def publish(self) -> None:
        """Every open Browser's state to its pages: the Chrome waits on the user, or no longer does."""
        for b in list(self.open.values()):
            b._publish()

    def set_scheme(self, scheme: str) -> dict:
        """The platform's theme as its page shows it, light or dark (SCHEMES): every Browser's pages shown in it, as
        the user's own Chrome shows them in their system's -- each tab open now at once, each opened later as it opens
        (`Browser._open`). Told by the platform's page at its start, on each change of its theme, and when it is looked
        at again (two pages in different themes: the one looked at last). Until one tells, a page has its Chrome's
        own: light in the platform's (headless), the system's in the user's or the ag app's."""
        if scheme not in SCHEMES:
            raise BrowserError(f"scheme: one of {', '.join(SCHEMES)}")
        with self.lock:
            if scheme == self.scheme:
                return {"scheme": scheme}
            self.scheme = scheme
            browsers = list(self.open.values())
        cdp = self.chrome.conn
        if cdp is not None and cdp.alive:                # (none running: its tabs, opened, are told then)
            for b in browsers:
                with b.lock:
                    tabs = [t for t in b.tabs if not t.unloaded]   # (one unloaded: told as it opens again, `_ready`)
                for t in tabs:
                    try:
                        cdp.call(SCHEME_CALL, scheme_params(scheme), t.session)
                    except BrowserError:                 # (a tab closing meanwhile)
                        pass
        return {"scheme": scheme}

    # -- logins: the user's Chrome's, copied into the platform's own, for every Browser of the platform

    def _their_cookies(self) -> list:
        """The user's Chrome's cookies -- over its remote debugging, a connection of its own (Chrome asks the user to
        allow it), closed after."""
        found = devtools_port()
        if found is None:
            raise BrowserError(MINE_OFF, 409)
        conn = WsCdp(found[0], found[1], lambda *a: None, lambda c: None, wait=ALLOW_WAIT)
        try:
            return conn.call("Storage.getCookies", {}, timeout=30).get("cookies") or []
        finally:
            conn.stop()

    def login_sites(self) -> dict:
        """The sites the user's Chrome has cookies for: their names and how many -- never a cookie. The cookies are
        kept (in memory, LOGINS_KEEP) for `import_logins`, so the user allows Chrome once."""
        if mode() == "mine":
            raise BrowserError("Browsers here run in your own Chrome: they have its logins already", 409)
        cookies = self._their_cookies()
        at = time.time()
        with self.logins_lock:
            self.logins = (at, cookies)

        def drop():
            with self.logins_lock:
                if self.logins is not None and self.logins[0] == at:
                    self.logins = None
        timer = threading.Timer(LOGINS_KEEP, drop)
        timer.daemon = True
        timer.start()
        sites = collections.Counter(site_of(c.get("domain", "")) for c in cookies)
        return {"sites": [{"site": s, "cookies": n} for s, n in sorted(sites.items()) if s]}

    def import_logins(self, sites: list) -> dict:
        """The cookies of `sites` (figma.com: www.figma.com's too), from the user's Chrome into the platform's own --
        its profile every Browser of the platform uses; then dropped from memory. Tabs on them loaded again."""
        want = {str(s).strip().strip(".").lower() for s in sites or [] if str(s).strip()}
        if not want:
            raise BrowserError("no site picked")
        if mode() == "mine":
            raise BrowserError("Browsers here run in your own Chrome: they have its logins already", 409)
        with self.logins_lock:
            kept, self.logins = self.logins, None
        cookies = kept[1] if kept is not None and time.time() - kept[0] < LOGINS_KEEP else self._their_cookies()
        picked = [c for c in cookies if site_of(c.get("domain", "")) in want]
        cdp = self.chrome.cdp()
        if picked:
            cdp.call("Storage.setCookies", {"cookies": [cookie_param(c) for c in picked]})
        counts = collections.Counter(site_of(c.get("domain", "")) for c in picked)
        reloaded = 0
        for b in list(self.open.values()):
            for t in list(b.tabs):
                host = (urllib.parse.urlsplit(t.url).hostname or "").lower()
                if not t.unloaded and any(host == s or host.endswith("." + s) for s in counts):
                    cdp.post("Page.reload", {}, t.session)
                    reloaded += 1
        return {"imported": [{"site": s, "cookies": counts.get(s, 0)} for s in sorted(want)], "reloaded": reloaded}

    # -- Chrome's events, to the Browser whose tab each is of

    def event(self, method: str, params: dict, session: Optional[str]) -> None:
        if method.startswith("Browser.download"):
            return self._download(method, params)
        if session is None:                              # the Chrome's own: its targets
            info = params.get("targetInfo") or {}
            key = self.owner.get(params.get("targetId") or info.get("targetId")) or self.owner.get(info.get("openerId"))
            if key is None and method == "Target.targetCreated" and info.get("type") == "page" \
                    and not info.get("openerId") and info.get("url") not in ("", "about:blank"):
                now = time.time()                        # a link a click opened in a new tab (Cmd+click): no opener
                clicked = max(list(self.open.values()), key=lambda b: b.clicked, default=None)
                if clicked is not None and now - clicked.clicked < OPENED_BY_CLICK:
                    clicked.adopt(info, select=False)
            return self._route(key, method, params, session)
        else:
            key = self.owner.get(session)
        self._route(key, method, params, session)

    def _route(self, key: Optional[str], method: str, params: dict, session: Optional[str]) -> None:
        b = self.open.get(key) if key else None
        if b is not None:
            b.event(method, params, session)

    def _download(self, method: str, params: dict) -> None:
        """A download begun, or moved on, as Chrome tells it (the desktop app's as Chrome would): told to the Browser of
        the tab it came from -- to each open, if it came from no tab's own frame, or began before the app started --
        for its list and its agent (`Browser.download_begun`, `download_moved`)."""
        guid = str(params.get("guid") or "")
        if not guid:
            return
        if method == "Browser.downloadWillBegin":
            key = self.owner.get(params.get("frameId") or "")
            name = os.path.basename(str(params.get("suggestedFilename") or "")) or "download"
            with self.lock:
                keys = [key] if key in self.open else list(self.open)
                self.begun[guid] = {"keys": keys, "name": name}
                while len(self.begun) > 200:
                    self.begun.pop(next(iter(self.begun)))
                told = [self.open[k] for k in keys if k in self.open]
            for b in told:
                b.download_begun(guid, name, str(params.get("url") or ""))
        elif method == "Browser.downloadProgress":
            state = str(params.get("state") or "")
            with self.lock:
                d = self.begun.get(guid) if state == "inProgress" else self.begun.pop(guid, None)
                told = [self.open[k] for k in (d["keys"] if d else self.open) if k in self.open]
            if d is None and state == "inProgress":
                return
            for b in told:
                b.download_moved(guid, state, _whole(params.get("receivedBytes")), _whole(params.get("totalBytes")),
                                 str(params.get("filePath") or ""), bool(params.get("interrupted")),
                                 d["name"] if d else "")

    def chrome_gone(self) -> None:
        with self.lock:
            going, self.begun = self.begun, {}
        for guid, d in going.items():                    # its downloads cut off with it: none will say they ended
            for k in d["keys"]:
                b = self.open.get(k)
                if b is not None:
                    b.download_moved(guid, "canceled", failed=True)
        self.owner.clear()
        with self.lock:                                  # its tabs opened again in the next: each watch's by its place
            for w in (w for by in self.watches.values() for w in by.values()):
                w["target"] = None
        for b in list(self.open.values()):
            b.chrome_gone()

    def sleep(self, key: str) -> None:
        """Browser `key` put to sleep (Browser.sleep); one not open now: asleep already. Its watches end: the pages
        they watch are closed."""
        self.unwatch_all(key, "its task was closed, its tabs with it")
        with self.lock:
            b = self.open.get(key)
        if b is not None:
            b.sleep()

    def revive(self) -> None:
        """Each Browser a page shows, its tabs opened again now (the ag app connected) -- or its view told why they
        can't be (the app closed: PAUSED), as the error its view shows."""
        for b in list(self.open.values()):
            if not b.watched():
                continue

            def again(b: "Browser" = b) -> None:
                try:
                    b.live()
                except BrowserError:
                    pass                                 # (its error, set and shown by `live`)
            self.chrome.later(again)

    # -- waiting with the agent's turn over: a background wait (`wait`'s `background`) for what the page will show, a
    # watch for what only the user can do -- the agent woken once it is met, fails or runs out, and while it runs as
    # its `notify` asks (`_away`)

    def _load_watches(self) -> None:
        """The waits and watches its table keeps (set before the app's process started): looked at again."""
        rows = in_db(lambda conn: [dict(r) for r in conn.execute("SELECT * FROM watches ORDER BY set_at")])
        now = time.time()
        for r in rows:
            try:
                checks, more = json.loads(r["checks"]), json.loads(r.get("more") or "{}")
            except ValueError:
                continue
            r["kind"] = r.get("kind") or "watch"
            r["spec"] = {"until": checks, "text": "", "loaded": False, "idle": False,
                         **(more if isinstance(more, dict) else {})}
            r["target"] = None                           # (its tab's, in a Chrome of this process: bound by `tab`)
            r["minutes"] = round((r["until"] - r["set_at"]) / 60)
            self.watches.setdefault(r["key"], {})[r["id"]] = self._fresh(r, now)
        if self.watches:
            for watches in self.watches.values():
                for w in watches.values():
                    if w["until"] > now:
                        self._publish_notification(w, True)
            self._start_watching()

    def _publish_notification(self, watch: dict, pending: bool) -> None:
        if self.notification is not None:
            self.notification(watch, pending)

    @staticmethod
    def _fresh(w: dict, since: float) -> dict:
        """A wait's or watch's state as it is looked at (none of it kept in its table), from `since`: when the page last
        changed (`stalled`), what it noticed and told (`notify`), and what is not so yet."""
        w.update(changed_at=since, sig=None, noted_at=0.0, notes=0, pending=[], url_seen=None, user_seen=since,
                 dl_seen=since, dialog_seen=None, reached=set(), unmet=[], note_sig=None)
        return w

    def _start_watching(self) -> None:
        with self.lock:
            if self.watcher is not None:
                return
            self.watcher = threading.Thread(target=self._watching, name="ag-browser-watches", daemon=True)
        self.watcher.start()

    def waits(self) -> bool:
        """Whether a wait or watch is set: its Browser's Chrome is kept running (`Chrome._idle`)."""
        with self.lock:
            return any(self.watches.values())

    def watched_tabs(self, key: str) -> set:
        """The tabs of Browser `key` a watch waits on: their targets, and the places of those not yet seen in this
        Chrome (`_look_at`) -- kept loaded (`Browser.due`)."""
        with self.lock:
            ws = list(self.watches.get(key, {}).values())
        return {w["target"] for w in ws if w.get("target")} | {w["tab"] for w in ws if not w.get("target")}

    # -- tabs unloaded while no one shows them (`Browser._unload`), as Chrome discards tabs

    def _unloading(self) -> None:
        """Each open Browser's tabs unshown for the setting `unload`'s minutes unloaded (`unload_after`, `Browser.due`):
        looked at every UNLOAD_EVERY seconds, or a quarter of that time if less (1 s at least), a change of the setting
        taken within a second -- but not a Browser whose agent is in a turn now (`agent_busy`), nor while its Chrome is
        not running."""
        last = 0.0
        while not self.closed:
            time.sleep(1.0)
            after = unload_after()
            if not after or time.time() - last < max(1.0, min(UNLOAD_EVERY, after / 4)):
                continue
            last = now = time.time()
            cdp = self.chrome.conn
            if cdp is None or not cdp.alive:
                continue
            for b in list(self.open.values()):
                try:
                    due = b.due(after, now)
                    if due and not self._busy(b.key):
                        for t in due:
                            b._unload(t, cdp)
                except Exception:  # noqa: BLE001 - one Browser's trouble stops no other: looked at again next time
                    pass

    def _busy(self, key: str) -> bool:
        """Whether an agent attached to Browser `key` is in a turn now, or that can't be told: its tabs kept loaded."""
        if self.agent_busy is None:
            return False
        try:
            return self.agent_busy(key) is not False
        except Exception:  # noqa: BLE001 - not known: kept
            return True

    def watches_of(self, key: str) -> List[dict]:
        """Browser `key`'s waits and watches as its view lists them: {id, kind (wait, watch), says, tab (from 1)}."""
        with self.lock:
            return [{"id": w["id"], "kind": w["kind"], "says": w["says"], "tab": w["tab"] + 1}
                    for w in self.watches.get(key, {}).values()]

    def _listed(self, key: str) -> dict:
        """The waits and watches set (the watch tool with no arguments): each one's id, tab, what it waits for, time left
        -- and a wait's, what is not so yet."""
        with self.lock:
            ws = list(self.watches.get(key, {}).values())
        if not ws:
            return _result("No background wait or watch is set.")
        now = time.time()
        return _result("\n".join(f"{w['id']} ({'' if w['kind'] == 'watch' else 'wait, '}tab {w['tab'] + 1}): {w['says']} -- "
                                 f"{max(0, int((w['until'] - now) / 60))} min left"
                                 + (f"; not yet: {'; '.join(w['unmet'])}" if w["kind"] == "wait" and w["unmet"] else "")
                                 for w in ws))

    def _cancel(self, key: str, wid: str) -> dict:
        """`cancel`: the agent's own wait or watch dropped, telling it nothing."""
        with self.lock:
            mine = dict(self.watches.get(key, {}))
        w = mine.get(wid)
        if w is None or not self.unwatch(key, wid, None):
            return _result(f"Not done: no background wait or watch {wid}" + (f" (set: {', '.join(mine)})" if mine else ""),
                           error=True)
        return _result(f"{'Watch' if w['kind'] == 'watch' else 'Wait'} {wid} dropped.")

    def _watch(self, key: str, args: dict, channel: Optional[str]) -> dict:
        """The watch tool: one set (`_away`), dropped (`cancel`), or those set listed."""
        if args.get("cancel"):
            return self._cancel(key, str(args["cancel"]).strip())
        if args.get("until") is None:
            return self._listed(key)
        if not channel:
            return _result("Not done: a watch tells the agent that set it once it holds: only an agent sets one.",
                           error=True)
        checks = _checks("watch", args["until"], "until")
        says = " ".join(str(args.get("says") or "").split())[:200]
        if not says:
            return _result("Not done: `says` -- what the user is to do, in a few words they see in the Browser's bar "
                           "('you tick I agree and click Create').", error=True)
        minutes = args.get("minutes")
        try:
            minutes = max(1.0, min(float(minutes if minutes is not None else WATCH_DEFAULT), WATCH_MOST))
        except (TypeError, ValueError):
            return _result(f"Not done: `minutes` ({json.dumps(minutes)}) is not a number", error=True)
        spec = {"until": checks, "text": "", "loaded": False, "idle": False, **_ends(args, away=True)}
        return self._away(key, "watch", spec, says, args.get("tab"), minutes * 60, channel)

    def _wait_away(self, key: str, args: dict, channel: Optional[str]) -> dict:
        """The wait tool with `background` (`_away`), or its `cancel`."""
        if args.get("cancel"):
            return self._cancel(key, str(args["cancel"]).strip())
        spec = _wait_spec(args, alone=True)
        if self.get(key).halt.is_set():                   # the user stopped the agent (Esc): until their next message
            return _result(HALTED, error=True)
        return self._away(key, "wait", spec, " ".join(spec["says"].split())[:200] or _waiting_for(spec), None,
                          spec["seconds"], channel)

    def _away(self, key: str, kind: str, spec: dict, says: str, tab_n: Any, seconds: float,
              channel: Optional[str]) -> dict:
        """A background wait (`kind` "wait") or a watch set, for the agent `channel`, in the tab shown or `tab_n`: looked
        at once first -- met already, or failing already, none set -- then every WATCH_EVERY seconds (`_look_at`)
        until it is met or ends, `seconds` from now at most."""
        b = self.get(key)
        word = "watch" if kind == "watch" else "wait"
        if not channel:
            return _result(f"Not done: a {'watch' if kind == 'watch' else 'background wait'} tells the agent that set it "
                           "once it holds: only an agent sets one.", error=True)
        with self.lock:
            n = len(self.watches.get(key, {}))
        if n >= WATCH_KEEP:
            return _result(f"Not done: {WATCH_KEEP} waits and watches are set already: drop one (`cancel`) first.",
                           error=True)
        b.live(loaded=True)
        tab = b.tab(int(tab_n) - 1) if tab_n is not None else b.tab()
        now = time.time()
        spec.setdefault("since", now)                    # (an action's: from the action, `_then`)
        with b.lock:
            spec.setdefault("tabs", len(b.tabs))
        cdp = self.chrome.cdp()
        failed = self._failing(cdp, b, tab, spec.get("fail_if") or [])
        if failed:
            b._retitle(tab)
            return _result(f"Failed already: {failed} -- no {word} set. The page is {json.dumps(tab.title or '')} — "
                           f"{tab.url}.", error=True)
        unmet = self._unmet(cdp, b, tab, spec)
        if not unmet:
            if kind == "watch":
                return _result("Met already: every check is true now -- no watch set. Go on.")
            return _result(f"Met already: {_waiting_for(spec)}.{self._met(b, tab, spec)} No wait set: go on."
                           + self._wait_said(b, now))
        with b.lock:
            index = b.tabs.index(tab) if tab in b.tabs else 0
        spec["tab_id"] = tab.id                          # (its tab after the app's start: by its own id, `_look_at`)
        sig = self._sig(cdp, b, tab, None) if spec.get("notify") else None
        with self.lock:
            taken = set(self.watches.get(key, {}))
            wid = next(f"w{n}" for n in range(1, WATCH_KEEP + 2) if f"w{n}" not in taken)
            w = self._fresh({"key": key, "id": wid, "channel": channel, "kind": kind, "spec": spec, "says": says,
                             "tab": index, "set_at": now, "until": now + seconds, "target": tab.target,
                             "minutes": seconds / 60}, now)
            w.update(url_seen=tab.url, unmet=unmet, note_sig=sig)
            more = {k: v for k, v in spec.items() if k != "until"}
            in_db(lambda conn: conn.execute(
                "INSERT OR REPLACE INTO watches (key, id, channel, checks, says, tab, set_at, until, kind, more) VALUES (?, ?, "
                "?, ?, ?, ?, ?, ?, ?, ?)", (key, wid, channel, json.dumps(spec["until"]), says, index, now, w["until"], kind,
                                            json.dumps(more))))
            self._publish_notification(w, True)
            self.watches.setdefault(key, {})[wid] = w
        self._start_watching()
        b._publish()
        if kind == "watch":
            self._noticed_user(w, b, tab, index)
        n = spec.get("notify")
        told = "" if not n else " Meanwhile its notes wake you: " + "; ".join(
            ([f"every {_span(n['every'])}"] if n.get("every") else []) + ([f"on {', '.join(n['on'])}"] if n["on"] else [])
            + ([f"{len(n['milestones'])} milestones"] if n["milestones"] else [])) + "."
        if kind == "watch":
            return _result(f"Watch {wid} set, on tab {index + 1}: once every check holds, a message from the Browser "
                           f"starts your next turn. The user is notified ({says}); now tell them what to do, linking the "
                           f"tab -- [this Browser's tab]({tab_link(key, tab)}) -- and end your turn: don't wait or poll. "
                           f"It lasts {w['minutes']:g} min; it ends unmet, telling you, if its tab closes or the user "
                           "cancels it or stops you (Esc)." + told)
        return _result(f"Wait {wid} set, on tab {index + 1}: {says}. A message from the Browser starts your next turn "
                       f"once it is met, fails or runs out ({_span(seconds)}) -- end your turn, or do other work; don't "
                       f"wait or poll for it. Not so yet: {'; '.join(unmet)}." + told)

    def _watching(self) -> None:
        """Each wait and watch looked at every WATCH_EVERY seconds (`_look_at`) while one is set; the thread gone once
        none is."""
        while not self.closed:
            time.sleep(WATCH_EVERY)
            with self.lock:
                ws = [w for by in self.watches.values() for w in by.values()]
                if not ws:
                    self.watcher = None
                    return
            for w in ws:
                try:
                    self._look_at(w)
                except Exception:  # noqa: BLE001 - looked at again next time
                    pass

    def _look_at(self, w: dict) -> None:
        """A wait or watch: ended once its time is up or its tab was closed (a wait's, too, once its page shows a
        dialog); failed once a check of its `fail_if` holds, or nothing changed on its page for its `stalled`; met once
        all it waits for holds in its tab -- what its `notify` asks for told on the way (`_note`). Looked at only in a
        Browser in use, its Chrome running and its tabs open (one asleep, or before its first use after the app's start,
        waits, as nothing can change in it), holding nothing."""
        key, now, spec = w["key"], time.time(), w["spec"]
        if now >= w["until"]:
            return self._end(w, f"it lasted its {_span(w['minutes'] * 60)} and the page never showed it", wake=True)
        if now - w.get("agent_at", 0) >= WATCH_AGENT_EVERY:
            w["agent_at"] = now
            if self._closed_agent(w):
                return self._end(w, "its agent was closed")
        with self.lock:
            b = self.open.get(key)
        tabs: List[Tab] = []
        if b is not None and self.chrome.running():
            with b.lock:
                tabs = list(b.tabs)
        if not tabs:
            w["changed_at"] = now                        # (nothing seen: nothing counted as unchanged)
            return
        tab = next((t for t in tabs if w["target"] and t.target == w["target"]), None)
        if tab is None:
            if w["target"]:                              # (seen in this Chrome, gone from it: the user closed it)
                return self._end(w, "its tab was closed", wake=True)
            tab = next((t for t in tabs if t.id == spec.get("tab_id")), None)   # (after the app's start: its tab,
            if tab is None and w["tab"] >= len(tabs):                          # by its own id, else by its place)
                w["changed_at"] = now
                return
            tab = tab or tabs[w["tab"]]
            if tab.unloaded:                             # (opened lazily: opened now, for the user to act in)
                b._wake(tab)
                return
            w["target"] = tab.target
        self._noticed(w, b, tab, now)
        if tab.dialog:
            w["changed_at"] = now                        # (its page runs no script until it is answered)
            if w["kind"] == "wait":
                d = tab.dialog
                return self._end(w, f"the page shows {_a(d.get('type')).lower()} dialog: "
                                    f"{json.dumps(d.get('message', ''))[:200]} -- answer it with the dialog tool, then "
                                    "wait again", wake=True)
            return self._note(w, b, tab, None, now)
        cdp = self.chrome.cdp()
        failed = self._failing(cdp, b, tab, spec.get("fail_if") or [])
        if failed:
            return self._end(w, failed, wake=True, failed=True, at=(b, tab))
        unmet = self._unmet(cdp, b, tab, spec)
        if not unmet:
            return self._met_away(w, b, tab)
        w["unmet"] = unmet
        stall = spec.get("stalled")
        if stall:
            sig = self._sig(cdp, b, tab, stall.get("ref"))
            if sig is not None and sig != w["sig"]:
                w["sig"], w["changed_at"] = sig, now
            elif sig is not None and now - w["changed_at"] >= stall["seconds"]:
                return self._end(w, _stalled(stall), wake=True, at=(b, tab))
        for i, c in enumerate((spec.get("notify") or {}).get("milestones") or [], 1):
            if i not in w["reached"] and self._holds(cdp, b, tab, c):
                w["reached"].add(i)
                w["pending"].append(f"milestone {i} holds: {c['js']}")
        self._note(w, b, tab, cdp, now)

    def _noticed(self, w: dict, b: "Browser", tab: Tab, now: float) -> None:
        """What a wait's or watch's `notify` is to tell `on`, since it last looked: the tab gone to another address,
        what the user did (once they paused, TELL_AFTER), a dialog opened, a download begun -- kept for its next note."""
        on = (w["spec"].get("notify") or {}).get("on") or ()
        pend = w["pending"]
        if "navigated" in on and w["url_seen"] is not None and tab.url != w["url_seen"]:
            pend.append(f"the tab went to {tab.url}")
        w["url_seen"] = tab.url
        if "user" in on:
            with b.lock:
                did = [(t, x) for t, x in b.lately if t > w["user_seen"]]
            if did and now - did[-1][0] >= TELL_AFTER:
                pend.append("the user: " + "; ".join(x for _, x in did[-SINCE_TOLD:]))
                w["user_seen"] = did[-1][0]
        if "dialog" in on and tab.dialog is not None and tab.dialog is not w["dialog_seen"]:
            pend.append(f"the page shows {_a(tab.dialog.get('type')).lower()} dialog: "
                        f"{json.dumps(tab.dialog.get('message', ''))[:200]}")
        w["dialog_seen"] = tab.dialog
        if "download" in on:
            with b.lock:
                new = [d for d in b.downloads if d["started"] > w["dl_seen"] and not str(d["guid"]).startswith("saved-")]
            if new:
                pend.extend(f"a download began: {_q(d['name'])}" for d in new)
                w["dl_seen"] = max(d["started"] for d in new)

    def _note(self, w: dict, b: "Browser", tab: Tab, cdp: Optional[Cdp], now: float) -> None:
        """A wait's or watch's note while it runs (`notify`: WAIT_NOTE, which wakes its agent), if one is due: what it
        noticed since its last, or its `every` come -- NOTE_GAP seconds after its last at least (what came meanwhile
        told together), NOTES_MOST at most: how long, what it still waits for, the page, what changed on it since."""
        n = w["spec"].get("notify")
        if not n or w["notes"] >= NOTES_MOST:
            return
        due = bool(n.get("every")) and now - max(w["set_at"], w["noted_at"]) >= n["every"]
        if not (w["pending"] or due) or now - w["noted_at"] < NOTE_GAP:
            return
        events, w["pending"] = w["pending"], []
        w["noted_at"], w["notes"] = now, w["notes"] + 1
        word = "watch" if w["kind"] == "watch" else "wait"
        try:
            b._retitle(tab)
        except BrowserError:
            pass
        said = "; ".join(events)
        text = f"(From the Browser: {word} {w['id']}, {_span(now - w['set_at'])} in)" + (
            f" {said[:1].upper()}{said[1:]}." if said else "")
        text += (f" Still waiting for you: {w['says']}." if w["kind"] == "watch" else
                 f" Still waiting for {w['says']}" + (": " + "; ".join(w["unmet"]) if w["unmet"] else "") + ".")
        text += f" The page is {json.dumps(tab.title or '')} — {tab.url}"
        sig = self._sig(cdp, b, tab, None) if cdp is not None else None
        before, w["note_sig"] = w["note_sig"], sig or w["note_sig"]
        since = "since the last note" if w["notes"] > 1 else "since you set it"
        if sig is not None and before is not None:
            if sig[0] != before[0] or sig[2] != before[2]:
                text += f"; {since}, it is another page"
            else:
                d = max(0, sig[1] - before[1])
                text += f"; {since}, " + (f"its elements changed {d} time{'s' if d != 1 else ''}" if d
                                          else "nothing on it changed")
        text += "."
        if w["notes"] >= NOTES_MOST:
            text += f" That is {w['id']}'s last note before it ends."
        what = f"{w['id']}: " + (said or f"still waiting, {_span(now - w['set_at'])} in")
        self.tell(w["key"], text, w["channel"], WAIT_NOTE, {"id": w["id"], "says": w["says"], "what": what[:200]})

    def _met_away(self, w: dict, b: "Browser", tab: Tab) -> None:
        """A wait or watch met: dropped, and its agent told (WATCH_MET, which wakes it) -- unless the user closed that
        agent, which is never woken by it (`_closed_agent`)."""
        if self._closed_agent(w):                        # (closed since it was last looked at: never woken by this)
            return self._end(w, "its agent was closed")
        if self._drop(w) is None:                        # (dropped meanwhile: cancelled, ended)
            return
        b._retitle(tab)
        with b.lock:
            did = [x for t, x in b.lately if w["set_at"] < t][-SINCE_TOLD:]
        page = f"The page is {json.dumps(tab.title or '')} — {tab.url}." + (
            " Since you set it, the user: " + "; ".join(did) + "." if did else "")
        if w["kind"] == "watch":
            text = f"(From the Browser: watch met) Your watch {w['id']} is met: {w['says']}. {page}"
        else:
            text = (f"(From the Browser: wait met) Your wait {w['id']} is met after {_span(time.time() - w['set_at'])}: "
                    f"{w['says']}.{self._met(b, tab, w['spec'])} {page}")
        self.tell(w["key"], text, w["channel"], WATCH_MET, {"id": w["id"], "says": w["says"], "page": tab.title or "",
                                                           "url": tab.url})

    def _closed_agent(self, w: dict) -> bool:
        """Whether the agent that set wait or watch `w` was closed by the user: it is told nothing that would wake it
        (Lighthouse never opens a closed agent for a note -- it ends, WATCH_ENDED, a note it reads only if opened again)."""
        if self.open_agent is None:
            return False
        try:
            return self.open_agent(w["key"], w["channel"]) is False
        except Exception:  # noqa: BLE001 - not known: looked at again
            return False

    def _end(self, w: dict, why: str, wake: bool = False, failed: bool = False,
             at: Optional[Tuple["Browser", Tab]] = None) -> None:
        """A wait or watch ended unmet -- `failed` (its `fail_if`) -- its agent told why: WAIT_UNMET, which wakes it
        (`wake`: it failed, stalled, ran out, its tab closed, the user's x), with what is not so yet and the page (`at`:
        its Browser and tab); else WATCH_ENDED, a note its next model call carries (the user's Esc, its task or agent
        closed)."""
        if self._drop(w) is None:
            return
        word = "watch" if w["kind"] == "watch" else "wait"
        text = (f"(From the Browser: {word} {'failed' if failed else 'ended'}) Your {word} {w['id']} ({w['says']}) "
                + (f"failed: {why}." if failed else f"ended unmet: {why}."))
        if wake and at is not None:
            b, tab = at
            try:
                b._retitle(tab)
            except BrowserError:
                pass
            if w["unmet"] and not failed:
                text += " Still not so: " + "; ".join(w["unmet"]) + "."
            text += f" The page is {json.dumps(tab.title or '')} — {tab.url}."
        self.tell(w["key"], text, w["channel"], WAIT_UNMET if wake else WATCH_ENDED,
                  {"id": w["id"], "says": w["says"], "why": why[:160]})

    def _drop(self, w: dict) -> Optional[dict]:
        """A wait or watch taken away, from its table too, its Browser's view told -> it; None: it was not set (any
        more)."""
        with self.lock:
            got = self.watches.get(w["key"], {}).pop(w["id"], None)
            if got is not w and got is not None:         # (another of the same id, set since: kept)
                self.watches[w["key"]][w["id"]] = got
                got = None
            b = self.open.get(w["key"])
        if got is None:
            return None
        in_db(lambda conn: conn.execute("DELETE FROM watches WHERE key = ? AND id = ? AND set_at = ?",
                                        (w["key"], w["id"], w["set_at"])))
        self._publish_notification(got, False)
        if b is not None:
            b._publish()
        if got["kind"] == "watch":
            self._settle_notice(got)
        return got

    @staticmethod
    def notice_key(w: dict) -> str:
        """The key of watch `w`'s notification (notices.send's): its id and when it was set -- the same after the app's
        restart (`_load_watches`), so a watch kept across it still settles its own, and a later watch of the same id
        never takes it."""
        return f"watch:{w['id']}:{int(w['set_at'] * 1000)}"

    def _noticed_user(self, w: dict, b: "Browser", tab: Tab, index: int) -> None:
        """Watch `w`, just set, said to the user as a notification (Lighthouse's notices.send; the Browser's bar shows it
        too): which agent asks, what they are to do (its `says`) and in which tab -- its `where` the tab's id, so its
        click shows this Browser at that tab (the panel's notices.onOpen), as a link to the tab does (TAB_FORM). Settled
        once the watch ends, however (`_drop`). Only a watch: a background wait is the agent's, never the user's."""
        if self.notice_fn is None:
            return
        who = ""
        try:
            who = self.agent_name(w["key"], w["channel"]) if self.agent_name is not None else ""
        except Exception:  # noqa: BLE001 - named as an agent
            pass
        b._retitle(tab)
        page = tab.title or tab.url or "a blank page"
        try:
            self.notice_fn(w["key"], self.notice_key(w), f"{who or 'An agent'} needs you in the Browser",
                           f"{w['says']} -- tab {index + 1}, {page}", {"tab": tab.id, "watch": w["id"]})
        except Exception:  # noqa: BLE001 - the watch stands: the Browser's bar still shows it
            pass

    def _settle_notice(self, w: dict) -> None:
        """Watch `w`'s notification settled (notices.clear): it ended -- met, cancelled, run out, its tab closed, Esc."""
        if self.notice_fn is None:
            return
        try:
            self.notice_fn(w["key"], self.notice_key(w))
        except Exception:  # noqa: BLE001 - a notification already gone: nothing to settle
            pass

    def unwatch(self, key: str, wid: str, why: Optional[str]) -> bool:
        """Wait or watch `wid` of Browser `key` dropped -- its agent told `why`, waking it (the user's x); none: it
        dropped it itself, told nothing -> whether it was set."""
        with self.lock:
            w = self.watches.get(key, {}).get(wid)
        if w is None:
            return False
        if why is None:
            return self._drop(w) is not None
        self._end(w, why, wake=True)
        return True

    def unwatch_all(self, key: str, why: str) -> None:
        """Every wait and watch of Browser `key` ended, its agent told `why` without waking it (the user's Esc; its task
        closed)."""
        with self.lock:
            ws = list(self.watches.get(key, {}).values())
        for w in ws:
            self._end(w, why)

    # -- the agent's tools

    def call(self, key: str, name: str, args: dict, channel: Optional[str] = None,
             cancelled: Optional[threading.Event] = None) -> dict:
        """A tool's result (`_call`), with what it had to open again said (`Browser.woken`: a tab unloaded meanwhile) --
        said once, after a `steps` call's steps. While it runs, the tabs it acts on are kept loaded (`Browser.due`).
        `cancelled`: set once the platform cancels the call (its harness gave it up), so that what it waits on ends then
        (`_wait`) -- where the platform says so (the SDK's caller's `cancelled`)."""
        b = self.get(key)
        with b.lock:
            b.calling += 1
            outer = b.calling == 1
            if outer:
                b.woken = []
        own = cancelled is not None and getattr(_calling, "cancelled", None) is None
        if own:
            _calling.cancelled = cancelled
        try:
            got = self._call(key, name, args, channel)
        finally:
            if own:
                _calling.cancelled = None
            with b.lock:
                b.calling -= 1
                woken, b.woken = (b.woken, []) if outer else ([], b.woken)
        if woken:
            got = {**got, "content": [*(got.get("content") or []), {"type": "text", "text": " ".join(woken)}]}
        return got

    def _call(self, key: str, name: str, args: dict, channel: Optional[str] = None) -> dict:
        """A tool's result (`_result`, or with a picture): what went wrong said as an error the agent reads.
        A tool that acts (ACTS) is run only with its checks (`expect`) all true, run twice: first as they are -- one
        false refused then, the user's input never held up for it -- then again right before the action, holding the
        Browser's `acts` from them until it has acted: the user's input waits those few milliseconds, as theirs is not
        to land between a check and the action (`_users`). What the user did since the agent last looked is told.
        The user is shown what it does, and once done or not, what it did, or didn't and why (`_done`, `_refused`)."""
        if name == "steps":
            return self._steps(key, args, channel=channel)
        away = name == "wait" and (args.get("background") in (True, "true") or bool(args.get("cancel")))
        if name == "watch" or away:
            try:
                if args.get("until") is not None or away and not args.get("cancel"):   # (it reads the page, as a
                    b = self.get(key)                                                    # check does)
                    self._gate(b, self._gated(b, name, args), name, channel)
                return self._watch(key, args, channel) if name == "watch" else self._wait_away(key, args, channel)
            except BrowserError as exc:
                return _result(str(exc), error=True)
        if name == "fill":
            return self._fill(key, args)
        b = self.get(key)
        try:
            args = self._by_names(b, args, name)
        except BrowserError as exc:
            return _result(str(exc), error=True)
        begun = time.time()
        acts = name in ACTS and not (name == "tabs" and (args.get("action") or "list") == "list")
        listed, formed = acts or name == "dialog", name not in ACTS     # shown done or not; its call as it should be
        ctx = _context(b, name, args)
        then: Optional[dict] = None                      # what it waits for after the action (its `wait`)
        with b.lock:
            b.doing, b.doing_tool, b.on, b.checked = _phrases(b, name, args, None, ctx)[0], name, None, []
            b.doing_cue = _cue(name, args)
        if name in READS and b.doing:                    # shown as it looks (no pause)
            b._publish()
        try:
            b.live(loaded=True)
            self.chrome.touch()
            tab = b.tab()
            if acts:
                try:
                    checks = _checks(name, args.get("expect"))
                except BrowserError as exc:              # (its slip: what to write, from what it saw)
                    raise BrowserError(str(exc) + self._example(b, name, args)) from None
                if name == "evaluate" and not str(args.get("says") or "").strip():
                    raise BrowserError("Not done: evaluate needs `says` -- what the script does, in a few words for "
                                       "the user, who sees them as it runs: 'reading the result links'. Call it again "
                                       "with it.")
                b.checked, formed = checks, True
                if args.get("wait") is not None:
                    then = _wait_spec(args["wait"], alone=False)
                    then["since"] = begun                # (what it waits for may come of the action itself)
                    with b.lock:
                        then["tabs"] = len(b.tabs)
            self._gate(b, self._gated(b, name, args), name, channel)   # the site's use: the user asked first
            if name in ("mouse", "drag"):                # what is at its points, to say what it does
                ctx.update(self._spots(b, tab, args))
                with b.lock:
                    b.doing = _phrases(b, name, args, None, ctx)[0]
            if tab.dialog and name not in ("dialog", "tabs", "console", "network"):
                d = tab.dialog
                return _result(f"The page shows {_a(d.get('type')).lower()} dialog: {json.dumps(d.get('message', ''))}"
                                  f"{' (default answer ' + json.dumps(d['default']) + ')' if d.get('default') else ''}. "
                                  "Answer it with the dialog tool first.", error=True)
            if listed and b.halt.is_set():               # the user stopped it (Esc): until their next message
                raise BrowserError(HALTED)
            if acts:
                self._expect(b, checks, begun)               # as the page is: a false one refused, holding nothing
            if listed:
                self._lead_in(b, name, args)
            if acts:
                b.acts.acquire()
                b.acts_by = threading.get_ident()
                b._hold(True)                                # (in the ag app, held there: `_hold`)
                self._expect(b, checks, begun)               # as the action will find it: the user's input held
            got = getattr(self, f"_t_{name}")(b, args)
            self._reread(b)
            gone = self._gone_to(b, name, got, channel) if acts else None
            if gone is not None:                         # (a site the agent may not use: none of its page told)
                if listed:
                    self._done(b, name, args, ctx, got, begun)
                return gone
            if listed:
                self._done(b, name, args, ctx, got, begun)
            got = self._meanwhile(b, got, begun) if acts else got
            got = self._then(b, got, then, channel) if then is not None and not got.get("isError") else got
            return self._told_changes(b, name, args, got)
        except BrowserError as exc:
            if listed and formed:                        # (a call missing its checks: the agent's slip, not shown)
                self._refused(b, name, args, ctx, str(exc))
            return self._told_changes(b, name, args, _result(str(exc), error=True))
        finally:
            b.acted_on = None
            self._let_go(b)
            b.doing = ""
            b.acted()

    # -- the sites agents may use: SETTINGS["sites"] "any" (default), or "ask" in the Browser's bar

    def _gated(self, b: Browser, name: str, args: dict) -> str:
        """The address of the site a call needs the user's leave for: where `navigate` (or a new tab) goes, the tab a
        `network` or `save` reads, else the tab shown; "" for none (tabs listed, switched to or closed)."""
        try:
            if name == "navigate":
                url, words = _typed(str(args.get("url") or ""))
                return SEARCH if words else url
            if name == "tabs":
                return _url(str(args["url"])) if args.get("action") == "new" and args.get("url") else ""
            if name in ("network", "save") and args.get("tab"):
                return b.tab(int(args["tab"]) - 1, wake=False).url   # (its address: kept while unloaded)
            return b.tab(wake=False).url
        except (BrowserError, TypeError, ValueError):
            return ""

    def _rule(self, group: str, site: str) -> str:
        """What the user said of agents of `group` using `site`, while it lasts: "allow", "deny", or "" (not said)."""
        row = in_db(lambda c: c.execute("SELECT rule, until FROM sites WHERE gatherer = ? AND site = ?",
                                        (group, site)).fetchone())
        if row is None or (row["until"] is not None and row["until"] <= time.time()):
            return ""
        return row["rule"]

    def _gate(self, b: Browser, url: str, name: str, channel: Optional[str]) -> None:
        """Honor the group's active rule for the site. Ask about an undecided site only in "ask" mode.
        Raise BrowserError if the user denies access or has not answered in ASK_WAIT seconds."""
        site = _site_key(url)
        if site is None:
            return
        rule = self._rule(b.gatherer, site)
        if not rule:
            if SETTINGS.get("sites") != "ask":
                return
            rule = self._ask(b, site, name, channel)
        if rule == "allow":
            return
        if rule == "deny":
            raise BrowserError(f"Not done: the user did not allow agents to use {site}. Tell them what you can't do "
                               "without it, and don't reach it another way (another tool, a script, a command).")
        raise BrowserError(f"Not done yet: agents may use {site} once the user allows it, and they are asked in the "
                           f"Browser's bar -- no answer in {ASK_WAIT:g} s. End your turn now, saying you wait for it: "
                           "you are woken when they answer. (A question left unanswered goes from the bar after "
                           f"{ASK_LASTS / 3600:g} hours, waking no one; your next call on {site} asks again.)")

    def _ask(self, b: Browser, site: str, name: str, channel: Optional[str]) -> str:
        """The user asked in the Browser's bar whether agents of its group may use `site` -- one question a site,
        whichever agent asks; the agent named (`agent_name`) -- and waited for, ASK_WAIT seconds at most: "allow" or
        "deny", their answer; "" none yet (the question kept, the agent woken once answered: `answer_site`). The
        user's Esc stops the wait."""
        who = ""
        if channel and self.agent_name is not None:
            try:
                who = str(self.agent_name(b.key, channel) or "")
            except Exception:  # noqa: BLE001 - not named: the question asked all the same
                who = ""
        with b.lock:
            now = time.time()
            b.asks = [a for a in b.asks if now - a["at"] < ASK_LASTS]
            ask = next((a for a in b.asks if a["site"] == site), None)
            if ask is None:
                b.ask_n += 1
                ask = {"n": b.ask_n, "site": site, "who": who or "An agent", "what": b.doing or name, "at": now,
                       "channels": [], "done": threading.Event(), "rule": "", "late": False}
                b.asks.append(ask)
            if channel and channel not in ask["channels"]:
                ask["channels"].append(channel)
        b.acting_on(f"asking you whether agents may use {site}")
        b._publish()
        end = time.time() + ASK_WAIT
        while not ask["done"].is_set() and time.time() < end:
            if b.halt.is_set():
                raise BrowserError(HALTED)
            ask["done"].wait(0.25)
        if not ask["done"].is_set():
            ask["late"] = True
        return ask["rule"]

    def answer_site(self, key: str, n: int, answer: str) -> bool:
        """The user's answer to Browser `key`'s question `n` -- "hour" (allowed FOR_NOW), "always", or "deny" (refused
        FOR_NOW) -- kept for its group; every question of the group's Browsers about that site answered with it, and
        each agent whose call stopped waiting for it woken with it (SITE_ANSWERED). -> whether there was such a
        question."""
        b = self.get(key)
        with b.lock:
            ask = next((a for a in b.asks if a["n"] == n), None)
        if ask is None or answer not in ("hour", "always", "deny"):
            return False
        site, group, now = ask["site"], b.gatherer, time.time()
        rule = "deny" if answer == "deny" else "allow"
        until = None if answer == "always" else now + FOR_NOW
        in_db(lambda c: c.execute("INSERT OR REPLACE INTO sites (gatherer, site, rule, until, at) VALUES (?, ?, ?, ?, ?)",
                                  (group, site, rule, until, now)))
        said = (f"The user allowed agents to use {site} " + ("from now on" if answer == "always" else "for an hour")
                + ": go on with what you were doing there.") if rule == "allow" else \
            f"The user did not allow agents to use {site}: tell them what you can't do without it."
        with self.lock:
            same = [x for x in self.open.values() if x.gatherer == group]
        for x in same:
            with x.lock:
                hit = [a for a in x.asks if a["site"] == site]
                x.asks = [a for a in x.asks if a["site"] != site]
            for a in hit:
                a["rule"] = rule
                a["done"].set()
                for ch in a["channels"] if a["late"] else []:
                    self.tell(x.key, said, ch, SITE_ANSWERED, {"says": said})
            x._publish()
        return True

    def sites(self, key: str) -> List[dict]:
        """The sites the user said agents of Browser `key`'s group may, or may not, use, while it lasts: [{site, rule,
        until}], the latest said first."""
        group, now = self.get(key).gatherer, time.time()
        rows = in_db(lambda c: c.execute("SELECT site, rule, until FROM sites WHERE gatherer = ? ORDER BY at DESC",
                                         (group,)).fetchall())
        return [dict(r) for r in rows if r["until"] is None or r["until"] > now]

    def forget_site(self, key: str, site: str) -> bool:
        """What the user said of agents of Browser `key`'s group using `site`, taken back: asked again next time."""
        group = self.get(key).gatherer
        return bool(in_db(lambda c: c.execute("DELETE FROM sites WHERE gatherer = ? AND site = ?",
                                              (group, site)).rowcount))

    def _gone_to(self, b: Browser, name: str, got: dict, channel: Optional[str]) -> Optional[dict]:
        """An action that took the tab shown to a site the agent may not use (a link clicked, a form sent, back,
        a redirect): the user asked (`_gate`); not allowed, the action's result without the page's words -> it; None
        if the agent may see it."""
        try:
            self._gate(b, b.tab().url, name, channel)
            return None
        except BrowserError as exc:
            if str(exc) == HALTED:
                raise
            first = next((c.get("text", "") for c in got.get("content") or [] if c.get("type") == "text"), "")
            done = first.split(" The page is now")[0].split("\n")[0]
            return _result(f"{done} It went to {_site_key(b.tab().url)}.\n{exc}", error=True)

    def _steps(self, key: str, args: dict, word: str = "Step", channel: Optional[str] = None) -> dict:
        """`steps`: each step run as its own tool's call would be (`call`: its checks, what the user is shown), in
        order, until one is not done -- the rest not run. Its result: each step's, numbered; with `snapshot`, the page
        after them."""
        steps = args.get("steps")
        if isinstance(steps, str):                       # (the list as JSON, as some harnesses pass one)
            try:
                steps = json.loads(steps)
            except ValueError:
                pass
        if not isinstance(steps, list) or not steps:
            return _result("Not done: `steps` needs a list of steps, each {\"tool\": ..., then that tool's own "
                              "arguments, with its `expect`}", error=True)
        if len(steps) > MAX_STEPS:
            return _result(f"Not done: at most {MAX_STEPS} steps in one call", error=True)
        b = self.get(key)
        with b.lock:
            b.playing += 1
        b._publish()
        try:
            return self._play(key, steps, bool(args.get("snapshot")), word, channel)
        finally:
            with b.lock:
                b.playing -= 1
            b._publish()

    def _play(self, key: str, steps: list, snapshot: bool, word: str = "Step", channel: Optional[str] = None) -> dict:
        out, failed = [], False
        for i, step in enumerate(steps, 1):
            tool = step.get("tool") if isinstance(step, dict) else None
            if tool not in STEP_TOOLS:
                got = _result(f"Not done: a step is a call of one of {', '.join(sorted(STEP_TOOLS))} "
                                 f"(\"tool\"), not {json.dumps(tool)}", error=True)
            else:
                given = step.get("args") if isinstance(step.get("args"), dict) else {}
                got = self.call(key, tool, {**given, **{k: v for k, v in step.items() if k not in ("tool", "args")}},
                                channel)
            said = "\n".join(c.get("text", "") for c in got.get("content") or [] if c.get("type") == "text")
            out.append({"type": "text", "text": f"{word} {i} of {len(steps)}, {tool}: {said}"})
            out.extend(c for c in got.get("content") or [] if c.get("type") != "text")
            if got.get("isError"):
                failed = True
                left = len(steps) - i
                if left:
                    w = word.lower()
                    out.append({"type": "text", "text": f"Stopped there: {w} {i + 1} not run." if left == 1 else
                                f"Stopped there: {w}s {i + 1}-{len(steps)} not run."})
                break
        if snapshot:
            snap = self.call(key, "snapshot", {})
            out = [{**c, "text": c["text"].replace("Take a new snapshot, and decide again.",
                                                   "Decide again from the page after them, below.")}
                   if c.get("type") == "text" else c for c in out]
            out.append({"type": "text", "text": "The page after them:\n" + "\n".join(
                c.get("text", "") for c in snap.get("content") or [] if c.get("type") == "text")})
        else:                                            # what they changed, told once (`_told_changes`)
            b = self.get(key)
            report = self._changes(b, b.tab())
            if report:
                out = _with_report(out, report)
        return {"content": out, **({"isError": True} if failed else {})}

    def _fill(self, key: str, args: dict) -> dict:
        """`fill`: each field as typing into it, choosing in it or ticking it would do, a step of its own (`_steps`:
        shown the user first, its role and name checked) -- the call's `expect` run before the first, each field
        refused if what it holds is not what the agent last saw (`_as_seen`)."""
        fields = args.get("fields")
        if isinstance(fields, str):                      # (as JSON, as some harnesses pass a list)
            try:
                fields = json.loads(fields)
            except ValueError:
                pass
        if isinstance(fields, dict):                     # (as {ref: value}, as a program may write them)
            fields = [{"ref": k, "value": v} for k, v in fields.items()]
        if not isinstance(fields, list) or not fields or not all(isinstance(f, dict) and f.get("ref") and "value" in f
                                                                   for f in fields):
            return _result("Not done: `fields` is a list of {\"ref\": ..., \"value\": ...}: a text field's text, a "
                           "drop-down's option, true or false for a checkbox, radio or switch", error=True)
        if len(fields) > MAX_STEPS:
            return _result(f"Not done: at most {MAX_STEPS} fields in one call", error=True)
        b = self.get(key)
        try:
            b.live(loaded=True)
            checks = _checks("fill", args.get("expect"))
            fields = [{**f, "ref": self._by_name(b, f["ref"])} for f in fields]
            steps, already = [], []
            for f in fields:
                ref, value = _canon(f["ref"]), f["value"]
                role = self._role_of(b, ref)
                if role in TICKS:
                    want = _truth(value)
                    if want is None:
                        raise BrowserError(f"Not done: {ref} is a {role}: its value is true or false, not {json.dumps(value)}")
                    if want == self._ticked(b, ref):
                        already.append(f"{ref} ({role}) is already {'on' if want else 'off'}.")
                        continue
                    if role in ("radio", "menuitemradio") and not want:
                        raise BrowserError(f"Not done: {ref} is a radio button: it is turned off by choosing another")
                    steps.append({"tool": "click", "ref": ref})
                elif role in CHOICES:
                    steps.append({"tool": "select", "ref": ref, "values": [str(value)]})
                elif role in FIELDS - {"slider"} or role in ("textarea", "generic", "paragraph", "document"):
                    steps.append({"tool": "type", "ref": ref, "text": "" if value is None else str(value)})
                else:
                    raise BrowserError(f"Not done: {ref} is a {role or 'element'}, not a field: fill takes text fields, "
                                       "drop-downs, checkboxes, radio buttons and switches")
        except BrowserError as exc:
            return _result(str(exc), error=True)
        if not steps:
            return _result("Nothing to do: " + " ".join(already))
        for i, step in enumerate(steps):                 # the call's checks before its first field; each after, that
            step["expect"] = checks if i == 0 else [{"ref": step["ref"], "js": "el.isConnected"}]   # it is still there
            step["_seen"] = True
        if args.get("wait") is not None:
            steps[-1]["wait"] = args["wait"]
        got = self._steps(key, {"steps": steps}, word="Field")
        if already:
            got = {**got, "content": [{"type": "text", "text": " ".join(already)}, *got.get("content", [])]}
        return got

    def _role_of(self, b: Browser, ref: str) -> str:
        """The role of the element a ref names: as the agent's snapshot showed it, else as the page has it now."""
        with b.lock:
            seen = b.named.get(ref) or (b.kept_picks.get(ref) or {}).get("role")
        if isinstance(seen, tuple) and seen[0]:
            return seen[0]
        if isinstance(seen, str) and seen:
            return seen
        tab, node, _ = b.resolve(ref, show=False)
        return b._ax(self.chrome.cdp(), tab, node)[0]

    def _ticked(self, b: Browser, ref: str) -> bool:
        """Whether a checkbox, radio or switch is on now."""
        tab, node, _ = b.resolve(ref, show=False)
        return "checked" in _held(self._line_of(b, tab, node))[1]

    def _line_of(self, b: Browser, tab: Tab, node: int) -> str:
        """An element's line of the outline (`_entries`), as it is now."""
        try:
            nodes = self.chrome.cdp().call("Accessibility.getPartialAXTree", {"backendNodeId": node, "fetchRelatives": False},
                                           tab.session).get("nodes") or []
        except CdpError:
            return ""
        got = _entries(nodes, lambda n: b._ref(tab.target, n), start=node)
        return got[0][2] if got else ""

    def _as_seen(self, b: Browser, args: dict) -> None:
        """For a field `fill` fills (`_seen`): refused if what it holds is not what the agent last saw of it -- the user
        typed into it, ticked it, or the page changed it -- so what they did is never written over unseen. Once told
        the page as it is now (`_told_changes`), filling it again does it."""
        if not args.get("_seen"):
            return
        ref = _canon(args.get("ref"))
        at = b.located(ref)
        tab = b._tab_of(target=at[0]) if at else None
        with b.lock:
            was = ((b.seen.get(at[0]) or {}).get("lines") or {}).get(str(at[1])) if at else None
        if tab is None or was is None:                   # (never seen: nothing to hold it to)
            return
        now = self._line_of(b, tab, at[1])
        (v0, s0), (v1, s1) = _held(was[0]), _held(now)
        if not now or (v0, s0) == (v1, s1):
            return
        role = (b.named.get(ref) or ("field", ""))[0] or "field"

        def said(v: str, st: set) -> str:
            if role in TICKS:
                return "on" if "checked" in st else "off"
            return _q(v, 80) if v else "empty"
        raise BrowserError(f"Not done: {ref} ({role}) is {said(v1, s1)} now; you last saw it {said(v0, s0)} -- the user, "
                           "or the page, changed it. Decide again from the page as it is now, below: ask the user, or, "
                           "to fill it anyway, fill it again (what it holds now counts as seen).")

    def _by_names(self, b: Browser, args: dict, name: str = "") -> dict:
        """A call's arguments, each ref given as a role and name (`button "Save"`) made the ref of the one element
        so named (`_by_name`) -- its own `ref`, its checks', its wait's -- and each the page took away and drew again
        found again (`_found_again`); a tab to switch to or close given by text its address or title holds (`url`),
        its number."""
        out = dict(args)
        if name == "tabs" and out.get("action") in ("switch", "close") and not out.get("index") and out.get("url"):
            out["index"] = self._tab_by_text(b, str(out["url"]))
        for k in ("ref", "to"):
            if out.get(k) is not None:
                out[k] = self._by_name(b, out[k])
        for k in ("expect", "until"):
            if isinstance(out.get(k), list):
                out[k] = [{**c, "ref": self._by_name(b, c["ref"])} if isinstance(c, dict) and c.get("ref") else c
                          for c in out[k]]
        if isinstance(out.get("wait"), dict) and isinstance(out["wait"].get("until"), list):
            out["wait"] = {**out["wait"], "until": [{**c, "ref": self._by_name(b, c["ref"])} if isinstance(c, dict)
                                                    and c.get("ref") else c for c in out["wait"]["until"]]}
        with b.lock:
            b.found_again = []
        if name in ACTS:
            for ref in {out.get("ref"), out.get("to"),
                        *[c.get("ref") for c in out.get("expect") or [] if isinstance(c, dict)]} - {None}:
                self._found_again(b, ref)
        return out

    def _tab_by_text(self, b: Browser, text: str) -> int:
        """The number of the one tab whose address or title holds `text` (case aside) -- a BrowserError if none does,
        or several."""
        t = text.strip().lower()
        with b.lock:
            hits = [i for i, tab in enumerate(b.tabs) if t and (t in tab.url.lower() or t in (tab.title or "").lower())]
            listed = [f"{i + 1} {tab.title or tab.url}" for i, tab in enumerate(b.tabs)]
        if len(hits) == 1:
            return hits[0] + 1
        raise BrowserError(f"Not done: {'no tab' if not hits else f'{len(hits)} tabs'} hold{'s' if len(hits) == 1 else ''} "
                           f"{_q(text)} in their address or title -- the tabs: {'; '.join(listed)}. Give `index`.")

    def _found_again(self, b: Browser, ref: Any) -> None:
        """A ref whose element the page took away and drew again since the agent saw it (a list drawn anew): made the
        ref of the one element of that page with the role and name it had -- none, or more than one, and it stays as
        it is (the action told it is gone). Told the agent with the action's result (`_meanwhile`)."""
        r = _canon(ref)
        if not re.fullmatch(r"e\d+", r):
            return
        with b.lock:
            at, named = b.refs.get(r), b.named.get(r)
        if at is None or not named or not named[1].strip() or (at[0], at[1]) in b.frame_of:
            return
        tab = b._tab_of(target=at[0])
        if tab is None or tab.dialog:
            return
        cdp = self.chrome.cdp()
        try:
            obj = cdp.call("DOM.resolveNode", {"backendNodeId": at[1]}, tab.session, timeout=EXPECT_WAIT)["object"]["objectId"]
            if self._fn(cdp, tab, obj, "function () { return this.isConnected; }") is not False:
                return
        except Unanswered:
            return
        except (CdpError, KeyError):
            pass                                         # (gone already)
        try:
            doc = cdp.call("DOM.getDocument", {"depth": 0}, tab.session, timeout=EXPECT_WAIT)["root"]["backendNodeId"]
            got = cdp.call("Accessibility.queryAXTree", {"backendNodeId": doc, "accessibleName": named[1], "role": named[0]},
                           tab.session, timeout=EXPECT_WAIT).get("nodes") or []
        except BrowserError:
            return
        nodes = list(dict.fromkeys(n["backendDOMNodeId"] for n in got if n.get("backendDOMNodeId") and not n.get("ignored")))
        if len(nodes) != 1:
            return
        with b.lock:
            b.refs[r] = (at[0], nodes[0])
            b.ref_of[(at[0], nodes[0])] = r
            b.found_again.append(f"{r} ({_named(*named)}) was taken away and drawn again by the page: it is the one "
                                 f"{_named(*named)} there now.")

    def _example(self, b: Browser, name: str, args: dict) -> str:
        """Checks an action could have, from what the agent last saw -- its element's text or value as its snapshot
        showed it, the page's address then -- to say with a call missing them, or one checking nothing."""
        out = []
        ref = _canon(args.get("ref")) if args.get("ref") else ""
        with b.lock:
            at, (role, nm) = b.refs.get(ref), b.named.get(ref) or ("", "")
            line = ((b.seen.get(at[0]) or {}).get("lines") or {}).get(str(at[1]), ("", ""))[0] if at else ""
        if ref and at:
            value, states = _held(line)
            if role in FIELDS - {"combobox"}:
                out.append({"ref": ref, "js": f"el.value === {_js(value)}"})
            elif role in TICKS:
                out.append({"ref": ref, "js": f"el.checked === {'true' if 'checked' in states else 'false'}"})
            elif nm.strip():
                out.append({"ref": ref, "js": f"el.innerText.includes({_js(nm.strip()[:40])})"})
        if name == "tabs" and args.get("index"):
            try:
                t = b.tab(int(args["index"]) - 1)
                out.append({"tab": int(args["index"]), "js": f"location.href === {_js(t.url)}"})
            except (BrowserError, TypeError, ValueError):
                pass
        else:
            try:
                tab = b.tab()
                url = (b.seen.get(tab.target) or {}).get("url") or tab.url
                if url:
                    out.append({"js": f"location.href === {_js(url)}"})
            except BrowserError:
                pass
        return ("\nFrom what you last saw, e.g.: " + json.dumps(out, ensure_ascii=False)
                + " -- and what else it relies on that the user could change.") if out else ""

    def _by_name(self, b: Browser, ref: Any) -> Any:
        """A ref given as a role and name (`button "Save"`, as a snapshot writes them): the ref of the one element of
        the tab's page with that role and name (Accessibility.queryAXTree) -- a BrowserError if there is none, or more
        than one (their refs said). Any other ref as it is."""
        m = NAMED_REF.fullmatch(str(ref).strip())
        if not m:
            return ref
        role, name = m.group(1), json.loads('"' + m.group(2) + '"')
        b.live(loaded=True)
        tab, cdp = b.tab(), self.chrome.cdp()
        doc = cdp.call("DOM.getDocument", {"depth": 0}, tab.session)["root"]["backendNodeId"]
        got = cdp.call("Accessibility.queryAXTree", {"backendNodeId": doc, "accessibleName": name, "role": role},
                       tab.session).get("nodes") or []
        nodes = list(dict.fromkeys(n["backendDOMNodeId"] for n in got if n.get("backendDOMNodeId") and not n.get("ignored")))
        if len(nodes) == 1:
            return b._ref(tab.target, nodes[0], (role, name))
        if not nodes:
            raise BrowserError(f"Not done: no {_named(role, name)} on the page shown: take a snapshot for its elements' "
                               "roles, names and refs")
        refs = [b._ref(tab.target, n, (role, name)) for n in nodes[:10]]
        raise BrowserError(f"Not done: {len(nodes)} elements are {_named(role, name)}: {', '.join(refs)} -- give the "
                           "ref of the one you mean (a snapshot shows which is which)")

    def _lead_in(self, b: Browser, name: str, args: dict) -> None:
        """While the user watches (`Browser.watching`): what the agent is about to do, shown PACE seconds before it
        is done -- its element brought into view and outlined, the agent's pointer moved to it (the view's) -- for them
        to follow, and to stop (Esc: `Browser.stop`) before it is done: a BrowserError (STOPPED) then."""
        if not b.watching():
            return
        box, at = None, b.located(str(args["ref"])) if args.get("ref") else None
        if at is None and name in ("mouse", "drag") and args.get("x") is not None:
            try:
                px, py = _xy(args.get("x"), args.get("y"), b.viewport)
                box = [px - 8, py - 8, 16, 16]
            except BrowserError:
                pass
        with b.lock:
            shown = b.tabs[b.active] if b.tabs else None
        tab = b.view_of(at[0]) if at and shown is not None and not shown.dialog else None   # (or a frame in it)
        if at and tab is not None:
            cdp = self.chrome.cdp()
            try:
                cdp.call("DOM.scrollIntoViewIfNeeded", {"backendNodeId": at[1]}, tab.session, timeout=EXPECT_WAIT)
            except BrowserError:
                pass
            box = b.box_of(cdp, tab, at[1])
        with b.lock:
            b.next = {"label": b.doing, "box": box, "tool": name, "cue": _cue(name, args)}
        b._publish()
        try:
            if b.halt.wait(PACE):
                raise BrowserError(STOPPED)
        finally:
            with b.lock:
                b.next = None

    def _done(self, b: Browser, name: str, args: dict, ctx: dict, got: dict, begun: float) -> None:
        """An action done, shown the user (`Browser.show`): what it did, and the element it was on (marked by this
        action, begun at `begun`, not one before), outlined where it is now -- not at all if it is gone (a row its click
        deleted) or out of view (scrolled away)."""
        if got.get("isError"):
            return self._refused(b, name, args, ctx, "\n".join(c.get("text", "") for c in got.get("content") or []))
        with b.lock:
            marked = b.acting_since >= begun and bool((b.acting or {}).get("box"))
            on = b.on
            tab = b.tabs[b.active] if b.tabs else None
        box = None                                       # where it is now, if still there: what it did may have moved
        view = b.view_of(on["el"][0]) if marked and on and tab is not None and not tab.dialog else None   # it, or taken
        if view is not None:                                                                          # it away
            box = b.box_of(self.chrome.cdp(), view, on["el"][1])
        b.show(True, _phrases(b, name, args, on, ctx)[1], box, on and on["el"])

    def _refused(self, b: Browser, name: str, args: dict, ctx: dict, said: str) -> None:
        """An action not done, shown the user (`Browser.show`): what it was to do, and why not, from what the agent was
        told (`said`) -- for a check that failed, what its element reads now (its row, if it holds the action's) and
        what the user did since the agent last looked, that may have changed it; that element outlined where it is."""
        first = said.strip().split("\n", 1)[0]
        target = b.located(str(args["ref"])) if args.get("ref") else None
        el, why = None, first[:160]
        checked = re.match(r"Not done: expect (\d+) (is false|failed|could not be checked)", first)
        renamed = re.match(r"Not done: \S+ was .+ in your snapshot; it is \S+ (\".*\") now", first)
        if checked:
            n = int(checked.group(1))
            c = b.checked[n - 1] if 0 < n <= len(b.checked) else {}
            ref = _canon(c["ref"]) if c.get("ref") else ""
            seen = self._look(b, ref, target) if ref else {}
            el, moved = seen.get("el"), re.search(r" is in (tab \d+) now", first)
            if checked.group(2) == "could not be checked":
                why = "the page did not answer" if "answered nothing" in first else \
                    "what it checked is gone" if " is gone" in first or " is closed" in first else "its check could not run"
            elif moved:
                why = f"it is in {moved.group(1)} now"
            elif checked.group(2) == "failed" or not ref:
                why = "the page is not as it expected"
            else:
                named = b.named.get(ref) or ("", "")
                what = "it" if seen.get("same") else f"its {seen.get('kind') or 'row'}" if seen.get("holds") else \
                    _q(named[1]) if named[1].strip() else "what it checked"
                why = f"{what} now reads {_q(seen['now'])}" if seen.get("now") else f"{what} changed"
        elif renamed:
            el, why = target, f"it reads {renamed.group(1)} now"
        elif first in (STOPPED.split("\n")[0], HALTED.split("\n")[0]):
            why = "you stopped it (Esc)"
        elif first.startswith("Not opened: "):
            why = first[len("Not opened: "):].rstrip(".")
        elif " is gone" in first or first.startswith("no element "):
            why = "it is gone from the page"
        elif "is not shown on the page" in first:
            why = "it is not shown on the page"
        elif "closed now" in first:
            why = "its tab is closed"
        if checked or renamed:                           # what the user did that may have changed it
            with b.lock:
                did = [w for t, w in b.lately if t > b.snapped]
            why += f" (you {did[-1]})" if did else " (the page changed by itself)"
        tab, box = (b._tab_of(target=el[0]) if el else None), None
        with b.lock:
            shown = bool(b.tabs) and tab is b.tabs[b.active]
        if tab is not None and shown and not tab.dialog:
            box = b.box_of(self.chrome.cdp(), tab, el[1])
        b.show(False, f"{_phrases(b, name, args, b.on, ctx)[2]}: {why}", box, el, said.strip())

    def _seen(self, b: Browser, cdp: Cdp, tab: Tab, node: int, obj: str, role: str, name: str) -> dict:
        """What the agent's action is on, to tell the user (`_phrases`): its role and name; whether it is a password
        field; the row, item or card it is in -- the smallest its checks were of that holds it, else the nearest."""
        args = []
        for at in [b.located(c["ref"]) for c in list(b.checked) if c.get("ref")]:
            if at and at[0] == tab.target and at[1] != node:
                try:
                    args.append({"objectId": cdp.call("DOM.resolveNode", {"backendNodeId": at[1]}, tab.session,
                                                      timeout=EXPECT_WAIT)["object"]["objectId"]})
                except (BrowserError, KeyError):
                    pass
        try:
            got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": SEEN_JS, "arguments": args,
                                                      "returnByValue": True}, tab.session, timeout=EXPECT_WAIT)
            v = (got.get("result") or {}).get("value") or {}
        except BrowserError:
            v = {}
        return {"role": role, "name": name, "pw": bool(v.get("pw")), "within": str(v.get("within") or ""),
                "el": (tab.target, node)}

    def _look(self, b: Browser, ref: str, target: Optional[Tuple[str, int]]) -> dict:
        """The element a check that failed was of, as it is now (LOOK_JS), `target` the action's element: {el, now, same,
        holds, kind} -- {el} alone if it can't be read, {} if `ref` names none."""
        el = b.located(ref)
        tab = b._tab_of(target=el[0]) if el else None
        if tab is None or tab.dialog:
            return {"el": el} if el else {}
        cdp = self.chrome.cdp()
        args = []
        try:
            obj = cdp.call("DOM.resolveNode", {"backendNodeId": el[1]}, tab.session, timeout=EXPECT_WAIT)["object"]["objectId"]
            if target and target[0] == el[0]:
                try:
                    args = [{"objectId": cdp.call("DOM.resolveNode", {"backendNodeId": target[1]}, tab.session,
                                                  timeout=EXPECT_WAIT)["object"]["objectId"]}]
                except (BrowserError, KeyError):
                    pass
            got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": LOOK_JS, "arguments": args,
                                                      "returnByValue": True}, tab.session, timeout=EXPECT_WAIT)
        except (BrowserError, KeyError):
            return {"el": el}
        return {"el": el, **((got.get("result") or {}).get("value") or {})}

    def _let_go(self, b: Browser) -> None:
        """The Browser's `acts`, let go if this thread's action holds it (`Browser.let_go`)."""
        b.let_go()

    def _expect(self, b: Browser, checks: List[dict], begun: float) -> None:
        """Each check run in its page (`_check`), in order: a BrowserError for the first that is not true, saying what
        is there now and what the user did since the agent's last snapshot -- `acts`, if held, let go first: saying it
        is no part of the action, nor is the user's input to wait on it."""
        cdp = self.chrome.cdp()
        for i, c in enumerate(checks, 1):
            tab, node, ref, n = b.tab(), None, _canon(c.get("ref")) if c.get("ref") else None, c.get("tab")
            try:
                if ref:
                    tab, node, _ = b.resolve(ref, show=False, wait=EXPECT_WAIT)
                    with b.lock:
                        at = b.tabs.index(tab) + 1 if tab in b.tabs else 0
                    if n is not None and at != n:
                        self._let_go(b)
                        b.acting_on("not done: the page changed")
                        raise BrowserError(f"Not done: expect {i} is false: {ref} is in tab {at} now, not tab {n}."
                                           + self._since(b, begun) + "\nTake a new snapshot, and decide again.")
                elif n is not None:
                    tab = b.tab(n - 1)
                if tab.dialog:
                    raise BrowserError("its page shows a dialog, and runs no script until it is answered: answer it "
                                       "with the dialog tool first")
                ok, now = self._check(cdp, b, tab, c["js"], node)
            except Unanswered:
                self._let_go(b)
                b.acting_on("not done: the page is busy")
                raise BrowserError(f"Not done: expect {i} could not be checked: its page answered nothing in "
                                   f"{EXPECT_WAIT:.0f} s -- it is busy, or still opening another page whose site is slow "
                                   "to answer. Wait, then take a new snapshot." + self._since(b, begun)) from None
            except BrowserError as exc:
                if str(exc).startswith("Not done: "):
                    raise
                self._let_go(b)
                b.acting_on("not done: the page changed")
                raise BrowserError(f"Not done: expect {i} could not be checked: {exc}." + self._since(b, begun)) from None
            if ok is not True:
                self._let_go(b)
                b.acting_on("not done: the page changed")
                if ref:
                    role, name = b._ax(cdp, tab, node)
                    there = f"{ref} is {_named(role or 'element', name)} now" + \
                            (f", reading {json.dumps(now[:300], ensure_ascii=False)}" if now else "")
                else:
                    b._retitle(tab)
                    there = (f"Tab {n} is" if n is not None else "The page is") + f" {json.dumps(tab.title or '')} — {tab.url}"
                why = f"is false: {c['js']}" if ok is False else f"failed: {ok}"
                raise BrowserError(f"Not done: expect {i} {why}\n{there}." + self._since(b, begun)
                                   + "\nTake a new snapshot, and decide again.")

    def _check(self, cdp: Cdp, b: Browser, tab: Tab, js: str, node: Optional[int]) -> Tuple[Any, str]:
        """One check, `js`, run in the tab's page in a world of its own (the page's scripts neither see nor change
        it), `el` the element `node` if one: (True or False, or why it could not be run; what `el` reads now --
        never a password's value)."""
        frame = b.frame_of.get((tab.target, node)) if node is not None else None   # (an element in a frame: run
        world = f"{tab.target} {frame}" if frame else tab.target                  # in that frame's document)
        for again in (False, True):
            ctx = b.worlds.get(world)
            try:
                if ctx is None:
                    ctx = cdp.call("Page.createIsolatedWorld", {"frameId": frame or tab.target, "worldName": EXPECT_WORLD},
                                   tab.session, timeout=EXPECT_WAIT)["executionContextId"]
                    b.worlds[world] = ctx
                if node is not None:
                    obj = cdp.call("DOM.resolveNode", {"backendNodeId": node, "executionContextId": ctx},
                                   tab.session, timeout=EXPECT_WAIT)["object"]["objectId"]
                    cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": EXPECT_EL_JS},
                             tab.session, timeout=EXPECT_WAIT)
                got = cdp.call("Runtime.evaluate", {"expression": EXPECT_JS % json.dumps(js), "contextId": ctx,
                                                    "returnByValue": True, "timeout": EXPECT_TIME},
                               tab.session, timeout=EXPECT_WAIT)
            except CdpError as exc:
                if "terminated" in str(exc):             # Chrome stopped it at EXPECT_TIME
                    return f"it ran longer than {EXPECT_TIME} ms -- a check must be quick", ""
                b.worlds.pop(world, None)                # its world gone with the page it was made in: made again
                if again:
                    raise BrowserError(str(exc)) from None
                continue
            if got.get("exceptionDetails"):
                d = got["exceptionDetails"]
                said = (d.get("exception") or {}).get("description") or d.get("text") or "it threw"
                return said.split("\n", 1)[0][:300] or "it threw", ""
            value = (got.get("result") or {}).get("value") or {}
            return bool(value.get("ok")), str(value.get("now") or "")
        return "it could not be run", ""

    def _quiet(self, cdp: Cdp, b: Browser, tab: Tab) -> Optional[dict]:
        """{quiet: ms since the page's elements last changed, n: how many times they have} (QUIET_JS, in the checks'
        world) -- None if the page can't say: a dialog open, the page busy or gone."""
        if tab.dialog:
            return None
        for again in (False, True):
            ctx = b.worlds.get(tab.target)
            try:
                if ctx is None:
                    ctx = cdp.call("Page.createIsolatedWorld", {"frameId": tab.target, "worldName": EXPECT_WORLD},
                                   tab.session, timeout=EXPECT_WAIT)["executionContextId"]
                    b.worlds[tab.target] = ctx
                got = cdp.call("Runtime.evaluate", {"expression": QUIET_JS, "contextId": ctx, "returnByValue": True,
                                                    "timeout": EXPECT_TIME}, tab.session, timeout=EXPECT_WAIT)
            except Unanswered:
                return None
            except CdpError:
                b.worlds.pop(tab.target, None)           # its world gone with the page it was made in: made again
                if again:
                    return None
                continue
            v = (got.get("result") or {}).get("value")
            return v if isinstance(v, dict) else None
        return None

    def _settle(self, b: Browser, tab: Tab, begun: Optional[float] = None, least: float = SETTLE) -> bool:
        """After an action (done at `begun`), until its page has settled: at least `least` seconds, then until none of
        its elements has changed for QUIET_DOM seconds, nor since the action that long (`_quiet`), it is not loading
        and no request of its is running (but long-lived ones) -- at most SETTLE_MOST seconds from the action. False
        if it was still changing then."""
        begun = begun or time.time()
        end = begun + SETTLE_MOST
        if least > 0:
            time.sleep(least)
        cdp = self.chrome.cdp()
        while True:
            if tab.dialog or b.halt.is_set():
                return True
            q = self._quiet(cdp, b, tab)
            now = time.time()
            quiet = min(q.get("quiet", 0), (now - begun) * 1000) if q is not None else QUIET_DOM * 1000
            if quiet >= QUIET_DOM * 1000 and not tab.loading and not tab.running(now):   # (its page not saying:
                return True                              # by its requests alone)
            if now >= end:
                return False
            time.sleep(min(0.1, max(0.0, end - now)))

    def _outline_of(self, b: Browser, tab: Tab, start: Optional[int] = None) -> List[Tuple[str, int, str, str]]:
        """The tab's page as the snapshot's outline (`_entries`), each element given a ref, its role and name kept
        for the check an action on it makes (`Browser._ref`); `start`: only that element's part."""
        cdp = self.chrome.cdp()
        frame = b.frame_of.get((tab.target, start)) if start is not None else None   # (a part of a frame: its own)
        nodes = cdp.call("Accessibility.getFullAXTree", {"frameId": frame} if frame else {}, tab.session).get("nodes") or []
        return self._framed(b, tab, cdp, nodes, start, frame, 0)

    def _framed(self, b: Browser, tab: Tab, cdp: Cdp, nodes: list, start: Optional[int], frame: Optional[str],
                deep: int) -> List[Tuple[str, int, str, str]]:
        """A document's outline (`_entries`) -- the page's, or a frame's in it (`frame`) -- with each frame of the
        same site in it (one Chrome runs in the page's process) outlined under its Iframe line, its elements' refs
        working as any other's -- and each of another site, which Chrome runs in a process of its own, through its
        own session (`Browser.frame_tab`), its keys its own: `<its frame's id>:<node>`."""
        shown = {n["backendDOMNodeId"]: ((n.get("role") or {}).get("value") or "", (n.get("name") or {}).get("value") or "")
                 for n in nodes if n.get("backendDOMNodeId")}
        if frame:
            with b.lock:
                for node in shown:
                    b.frame_of[(tab.target, node)] = frame
        entries = _entries(nodes, lambda node: b._ref(tab.target, node, shown.get(node)), start)
        if deep >= FRAMES_DEEP or not any(t.startswith("- Iframe") for _, _, t, _ in entries):
            return entries
        out = []
        for key, depth, text, parent in entries:
            out.append((key, depth, text, parent))
            if not text.startswith("- Iframe") or not key.isdigit():
                continue
            try:
                child = cdp.call("DOM.describeNode", {"backendNodeId": int(key)}, tab.session, timeout=EXPECT_WAIT)["node"]
                fid = child.get("frameId")
                with b.lock:
                    other = getattr(tab, "tab", tab).frames.get(fid) if fid else None
                if other:                                # a frame of another site: through its own session, its
                    with b.lock:                         # elements' keys its own (their nodes are its process's)
                        b.frame_owner[fid] = (tab.target, int(key))
                    ft = FrameTab(getattr(tab, "tab", tab), fid, other, (tab.target, int(key)))
                    inner = cdp.call("Accessibility.getFullAXTree", {}, other, timeout=EXPECT_WAIT).get("nodes") or []
                    for k, d, t, p in self._framed(b, ft, cdp, inner, None, None, deep + 1):
                        out.append((f"{fid}:{k}", depth + 1 + d, t, f"{fid}:{p}" if p else key))
                    continue
                inner = cdp.call("Accessibility.getFullAXTree", {"frameId": fid}, tab.session,
                                 timeout=EXPECT_WAIT).get("nodes") or [] if fid else []
            except BrowserError:                         # (gone, or a frame of another site not yet attached)
                continue
            for k, d, t, p in self._framed(b, tab, cdp, inner, None, fid, deep + 1):
                out.append((k, depth + 1 + d, t, p or key))
        return out

    def _head(self, b: Browser, tab: Tab) -> List[str]:
        """A snapshot's first lines: the page's title and address, the tabs (if more than one), where it is scrolled."""
        try:
            pos = self.chrome.cdp().call("Runtime.evaluate", {"returnByValue": True, "expression":
                                         "[scrollX, scrollY, innerWidth, innerHeight, document.documentElement.scrollWidth, "
                                         "document.documentElement.scrollHeight]"}, tab.session,
                                         timeout=EXPECT_WAIT)["result"]["value"]
        except (BrowserError, KeyError, TypeError):
            pos = None
        b._retitle(tab)                                  # its title as the page has it now (Chrome tells no change)
        head = [f"page: {tab.title or '(no title)'} — {tab.url}" + (" (loading)" if tab.loading else "")]
        tabs = self._tabs_line(b)
        if tabs:
            head.append(tabs)
        if pos:
            head.append(f"viewport {pos[2]}×{pos[3]}, scrolled to ({pos[0]}, {pos[1]}) of {pos[4]}×{pos[5]}")
        fed = _fed_by(tab)
        if fed:
            head.append(fed)
        return head

    def _tabs_line(self, b: Browser) -> str:
        with b.lock:
            tabs, active = list(b.tabs), b.active
        if len(tabs) < 2:
            return ""
        return "tabs: " + "; ".join(f"{i + 1}{'*' if i == active else ''} {t.title or t.url}"
                                    f"{' (unloaded)' if t.unloaded else ''}" for i, t in enumerate(tabs))

    def _saw(self, b: Browser, tab: Tab, entries: list, whole: bool = True) -> None:
        """What the agent was shown of the tab's page: all of it (`whole`), or a part, taken in with what it saw before
        -- what the next action's changes are told against (`_changes`)."""
        lines = {k: (t, p) for k, _, t, p in entries}
        with b.lock:
            b.snapped = time.time()
            was = b.seen.get(tab.target)
            if whole or was is None:
                b.seen[tab.target] = {"lines": lines, "url": tab.url, "tabs": self._tabs_line(b)}
            else:
                was["lines"].update(lines)

    def _page(self, b: Browser, tab: Tab, entries: list, most: int) -> str:
        """The page as a snapshot shows it -- its first lines (`_head`), then its outline -- cut at `most` characters."""
        text = "\n".join(self._head(b, tab) + [""] + ["  " * d + t for _, d, t, _ in entries])
        if len(text) > most:
            cut = text[:most].rsplit("\n", 1)[0]
            text = cut + f"\n… {text[len(cut):].count(chr(10))} more lines: snapshot for the rest, or a part (`ref`)"
        return text

    def _changes(self, b: Browser, tab: Tab, quiet: bool = False) -> str:
        """What changed on the tab's page since the agent last saw it (`Browser.seen`: its snapshot, and the changes it
        was told since), element by element: those new (+) or changed (~), each under the unchanged element they are
        in, and those gone -- cut at MAX_REPORT characters. The whole page (`_page`), cut so, if the agent never saw it,
        or most of it is new: a page another opened in its place. Nothing changed: so said, or nothing (`quiet`).
        Taken as what the agent has seen now (`_saw`)."""
        if tab.dialog:
            return ""
        try:
            entries = self._outline_of(b, tab)
        except BrowserError:
            return ""
        with b.lock:
            base = b.seen.get(tab.target)
        lines = base["lines"] if base else {}
        marks = [("+" if k not in lines else "~" if _bare(lines[k][0]) != _bare(t) else " ") for k, _, t, _ in entries]
        changed = sum(m != " " for m in marks)
        if not lines or (changed > NEW_PAGE_SHARE * len(entries) and len(entries) > 5):
            self._saw(b, tab, entries)
            return "The page now:\n" + self._page(b, tab, entries, MAX_REPORT)
        now = {k for k, _, _, _ in entries}
        gone = [k for k in lines if k not in now]
        url_was, tabs_was = base.get("url"), base.get("tabs")
        self._saw(b, tab, entries)
        out = []
        if tab.url != url_was:
            out.append(f"The address is now {tab.url}.")
        tabs = self._tabs_line(b)
        if tabs != tabs_was and tabs:
            out.append(tabs[0].upper() + tabs[1:] + ".")
        if changed:
            out.append("What changed on the page since you last saw it (+ new, ~ changed; a line unmarked: the "
                       "unchanged element they are in):")
            at = {k: (d, t) for k, d, t, _ in entries}
            mark_of = {k: m for (k, _, _, _), m in zip(entries, marks)}
            put = set()
            for (k, d, t, parent), m in zip(entries, marks):
                if m == " ":
                    continue
                if parent and mark_of.get(parent) == " " and parent not in put:
                    put.add(parent)
                    out.append("  " + "  " * at[parent][0] + at[parent][1])
                out.append(f"{m} " + "  " * d + t)
        if gone:
            gone_set = set(gone)
            tops = [k for k in gone if lines[k][1] not in gone_set]
            kids: Dict[str, List[str]] = {}
            for k in gone:
                kids.setdefault(lines[k][1], []).append(k)

            def words(k: str, depth: int = 0) -> str:  # a gone element's first text, to say which it was
                for c in kids.get(k, []) if depth < 6 else []:
                    t = lines[c][0]
                    if t.startswith("- text: "):
                        return t[len("- text: "):]
                    t = words(c, depth + 1)
                    if t:
                        return t
                return ""

            said = []
            for k in tops[:5]:
                t = lines[k][0][2:] if lines[k][0].startswith("- ") else lines[k][0]
                w = "" if '"' in t.split("[", 1)[0] else words(k)
                said.append(t + (f" {w}" if w else ""))
            more = len(tops) - len(said)
            inner = len(gone) - len(tops)
            out.append("Gone: " + "; ".join(said) + (f"; and {more} more" if more else "")
                       + (f" (and {inner} element{'s' if inner != 1 else ''} inside {'them' if len(tops) > 1 else 'it'})"
                          if inner else "") + ".")
        if not out:
            return "" if quiet else "The page shows no change."
        text = "\n".join(out)
        if len(text) > MAX_REPORT:
            cut = text[:MAX_REPORT].rsplit("\n", 1)[0]
            text = cut + f"\n… {text[len(cut):].count(chr(10))} more lines: take a snapshot for them"
        return text

    def _told_changes(self, b: Browser, name: str, args: dict, got: dict) -> dict:
        """A tool's result, with what it changed on the page (`_changes`), once settled -- an action's (REPORTS), done
        or refused for what the page shows (told it so: no snapshot needed to decide again); a wait's; a script's
        only if it changed the page's elements. Not within `steps`, whose result tells it once, after them (`_play`)."""
        if b.playing or name not in REPORTS:
            return got
        if name == "wait" and not any(args.get(k) for k in ("until", "text", "loaded", "idle")):
            return got                                   # (a pause)
        if name == "tabs" and ((args.get("action") or "list") == "list" or b.tab().target not in b.seen):
            return got                                   # (a tab opened, or never looked at: as now)
        said = "\n".join(c.get("text", "") for c in got.get("content") or [] if c.get("type") == "text")
        if got.get("isError"):
            if "new snapshot" not in said and "take a snapshot" not in said or "Wait, then take" in said:
                return got                               # (a page too busy to answer: not asked again now)
            report = self._changes(b, b.tab())
            return {**got, "content": _with_report(got.get("content") or [], report)} if report else got
        if name == "evaluate":
            if not b.mutated:
                return got
            self._settle(b, b.tab(), least=0)
        elif name == "dialog":                           # what answering it did: settled first, as an action's is
            self._settle(b, b.tab())
        report = self._changes(b, b.tab(), quiet=name in ("evaluate", "wait"))
        return {**got, "content": [*(got.get("content") or []), {"type": "text", "text": report}]} if report else got

    def _since(self, b: Browser, begun: float) -> str:
        """What the user did since the agent's last snapshot, to tell it: the latest SINCE_TOLD things."""
        with b.lock:
            after = b.snapped
            did = [w for t, w in b.lately if after < t <= begun][-SINCE_TOLD:]
            b.told = max(b.told, begun)
        ago = "" if not after else " (just now)" if begun - after < 1 else f" ({int(begun - after)} s ago)"
        if did:
            return f"\nSince you last saw the page{ago}, the user: " + "; ".join(did) + "."
        return f"\nThe user clicked, typed and navigated nothing since you last saw the page{ago}: the page changed itself."

    def _meanwhile(self, b: Browser, got: dict, begun: float) -> dict:
        """An action's result, with what the user did before it, since the agent last looked, not yet told it."""
        with b.lock:
            after = max(b.snapped, b.told)
            did = [w for t, w in b.lately if after < t <= begun][-SINCE_TOLD:]
            b.told = max(b.told, begun)
        if did:                                          # its own text: the result's (an evaluation's value) as it is
            got = {**got, "content": [*(got.get("content") or []),
                                      {"type": "text", "text": "Meanwhile, the user: " + "; ".join(did) + "."}]}
        with b.lock:
            again, b.found_again = b.found_again, []
        if again:
            got = {**got, "content": [*(got.get("content") or []), {"type": "text", "text": " ".join(again)}]}
        return got

    def _reread(self, b: Browser) -> None:
        """The element the agent's action was on, its role and name as they are after it: what the agent did to it
        is not taken for a change by someone else (`_act`)."""
        if b.acted_on is None:
            return
        ref, tab, node = b.acted_on
        if ref in b.named and not tab.dialog:            # (a page showing a dialog answers nothing)
            role, name = b._ax(self.chrome.cdp(), tab, node)
            if role or name:
                with b.lock:
                    b.named[ref] = (role, name)

    def _unchanged(self, b: Browser, cdp: Cdp, tab: Tab, node: int, ref: str) -> Tuple[str, str]:
        """The element's role and name now -- a BrowserError if they are not what the agent's snapshot showed (a list
        re-sorted under its ref, an element the page reused for another thing). It is then what the action is on."""
        role, name = b._ax(cdp, tab, node)
        with b.lock:
            seen = b.named.get(ref)
        if seen is not None and (role or name) and not _same(seen, (role, name)):
            self._let_go(b)
            b.acting_on("not done: the page changed")
            raise BrowserError(f"Not done: {ref} was {_named(seen[0] or 'element', seen[1])} in your snapshot; it is "
                               f"{_named(role or 'element', name)} now -- the page changed (by the user, or itself)."
                               + self._since(b, time.time()) + "\nTake a new snapshot, and decide again.")
        b.acted_on = (ref, tab, node)
        return role, name

    def _act(self, b: Browser, ref: str, verb: str) -> Tuple[Cdp, Tab, int, str, str, List[float]]:
        """The element `ref` names, brought into view, and where its middle is; marked on the user's screen as what
        the agent does now ("clicking button "Pay""). Refused if it is not what the agent's snapshot showed: another
        role or name (a list re-sorted under it, an element reused for another thing)."""
        tab, node, obj = b.resolve(ref)
        ref = _canon(ref)
        cdp = self.chrome.cdp()
        role, name = self._unchanged(b, cdp, tab, node, ref)
        try:
            cdp.call("DOM.scrollIntoViewIfNeeded", {"backendNodeId": node}, tab.session)
        except CdpError:
            pass
        label = _named(role or "element", name) + f" [{ref}]"
        try:
            quads = cdp.call("DOM.getContentQuads", {"backendNodeId": node}, tab.session).get("quads") or []
        except CdpError:
            quads = []
        if not quads:
            b.acting_on(f"{verb} {label}")
            raise BrowserError(f"{label} is not shown on the page (hidden, or of no size): nothing to {verb.split()[0]}")
        q = quads[0]
        xs, ys = q[0::2], q[1::2]                        # (a frame of another site's: the frame's own points, which
        dx, dy = b.offset(cdp, tab)                      # input to its session takes -- on the screen, moved by it)
        box = [min(xs) + dx, min(ys) + dy, max(xs) - min(xs), max(ys) - min(ys)]
        b.on = self._seen(b, cdp, tab, node, obj, role, name)
        b.acting_on(f"{verb} {label}", box)
        return cdp, tab, node, obj, label, [sum(xs) / 4, sum(ys) / 4]

    def _after(self, b: Browser, tab: Tab, starts: int, tabs: int, did: str, ui: Optional[int] = None) -> dict:
        """What an action did, told: the page it went to, a tab it opened, a dialog it brought up -- and (`ui`: the
        Browser's `ui_n` before it) a file chooser it opened, or a drop-down or picker, whose list doesn't open."""
        tab = getattr(tab, "tab", tab)                   # (an action in a frame of another site: its page's)
        self._let_go(b)
        begun = time.time()
        time.sleep(SETTLE)
        if tab.starts > starts:
            end = time.time() + LOAD_WAIT
            while tab.loading and time.time() < end and not tab.dialog:
                time.sleep(0.1)
            b._retitle(tab)
        settled = self._settle(b, tab, begun, least=0)
        out = [did]
        end = time.time() + OPENED_WAIT + 3              # a tab its page asked for, opened by the platform
        while b.asked and time.time() < end:
            time.sleep(0.05)
        with b.lock:
            now = len(b.tabs)
        if now > tabs:
            with b.lock:
                new, shown = b.tabs[-1], b.tabs[b.active] is b.tabs[-1]
            end = time.time() + 2                        # its address: a tab opened for it starts blank
            while new.url in ("", "about:blank") and time.time() < end:
                time.sleep(0.05)
            out.append(f"It opened a new tab ({now}), {'shown now' if shown else 'behind this one'}: {new.url or 'blank'}.")
            if shown:                                    # what it shows, settled: told whole (`_told_changes`)
                end = time.time() + LOAD_WAIT
                while new.loading and time.time() < end and not new.dialog:
                    time.sleep(0.1)
                settled = self._settle(b, new, least=0)
        if tab.starts > starts:
            out.append(f"The page is now {json.dumps(tab.title)} — {tab.url}" + (" (still loading)." if tab.loading else "."))
        if tab.dialog:
            out.append(f"{_a(tab.dialog.get('type'))} dialog opened: {json.dumps(tab.dialog.get('message', ''))} -- "
                       "answer it with the dialog tool.")
        elif not settled:
            out.append(f"(The page was still changing {SETTLE_MOST:g} s after it.)")
        with b.lock:
            chooser, popup = tab.chooser, tab.popup
        if ui is not None and chooser and chooser["n"] > ui:
            out.append("It opened the page's file chooser: give it files with the upload tool, on the file input (its "
                       "ref from a snapshot). The user is shown a bar to choose them too.")
        if ui is not None and popup and popup["n"] > ui and popup["k"] == "select":
            out.append("It is a drop-down, whose list doesn't open for you: choose an option with the select tool.")
        elif ui is not None and popup and popup["n"] > ui and popup["k"] == "picker":
            out.append(f"It is a {popup.get('type')} field, whose picker doesn't open for you: type its value into it, "
                       "or set it with evaluate.")
        return _result(" ".join(out))

    def _t_snapshot(self, b: Browser, args: dict) -> dict:
        tab, start = b.tab(), None
        if args.get("ref"):
            try:
                tab, start, _ = b.resolve(str(args["ref"]))
            except BrowserError as exc:                  # what it was part of: changed since -- told what did
                if " is gone" not in str(exc):
                    raise
                return _result(f"{_canon(args['ref'])} is gone: the page changed since you saw it.\n"
                               + (self._changes(b, b.tab(), quiet=True) or "The page shows no other change."))
        entries = self._outline_of(b, tab, start)
        if start is not None and not entries:            # taken away, or hidden, since: told what changed
            return _result(f"{_canon(args['ref'])} is not on the page now (taken away, or hidden).\n"
                           + (self._changes(b, tab, quiet=True) or "The page shows no other change."))
        self._saw(b, tab, entries, whole=start is None)
        return _result(self._page(b, tab, entries, MAX_SNAPSHOT).replace(
            "snapshot for the rest, or a part (`ref`)", "snapshot a part (`ref`), or scroll"))

    def _t_click(self, b: Browser, args: dict) -> dict:
        self._as_seen(b, args)
        _count(args), _number(args, "hold", 0, HOLD_MOST, 0)    # (a slip refused before the element is marked)
        cdp, tab, _, _, label, (x, y) = self._act(b, str(args.get("ref") or ""), "clicking")
        return self._press_at(b, cdp, tab, x, y, label, args)

    def _press_at(self, b: Browser, cdp: Cdp, tab: Tab, x: float, y: float, label: str, args: dict) -> dict:
        """A click at (x, y) of the page as shown, on what `label` says is there: `count` presses in a row (2 a double
        click, `double` too; 3 a triple), its button held `hold` seconds before it is let go (a long press), with
        `modifiers` held -- then what it did (`_after`)."""
        mods = _for_chrome(_mods(args.get("modifiers")))
        button = args.get("button") if args.get("button") in ("left", "right", "middle") else "left"
        count, hold = _count(args), _number(args, "hold", 0, HOLD_MOST, 0)
        starts, tabs = tab.starts, len(b.tabs)
        with b.lock:
            b.clicked, b.behind = time.time(), bool(mods & 6) or button == "middle"
            ui = b.ui_n
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "modifiers": mods}, tab.session)
        for n in range(1, count + 1):
            for kind in ("mousePressed", "mouseReleased"):
                if kind == "mouseReleased" and hold:
                    b.halt.wait(hold)                    # (the user's Esc lets go of it at once)
                cdp.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": button, "clickCount": n,
                                                      "modifiers": mods,
                                                      "buttons": 0 if kind == "mouseReleased" else BUTTONS[button]},
                         tab.session, until=lambda: tab.dialog is not None)
                if tab.dialog:
                    break
            if tab.dialog:
                break
        did = (f"Pressed and held {label} for {hold:g} s." if hold else
               f"{({2: 'Double-clicked', 3: 'Triple-clicked'}).get(count, 'Clicked')} {label}.")
        return self._after(b, tab, starts, tabs, did, ui)

    def _t_type(self, b: Browser, args: dict) -> dict:
        self._as_seen(b, args)
        text = str(args.get("text") or "")
        cdp, tab, node, obj, label, _ = self._act(b, str(args.get("ref") or ""), "typing into")
        starts, tabs = tab.starts, len(b.tabs)
        cdp.call("DOM.focus", {"backendNodeId": node}, tab.session)
        if not args.get("append"):                     # what is there selected: the text typed takes its place
            had = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": CLEAR_JS,
                                                      "returnByValue": True}, tab.session).get("result", {}).get("value")
            if had and not text:
                _press(cdp, tab, "Backspace")
        else:                    # the caret at its end: focus may leave it at the start, or on a selection it replaces
            cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": END_JS}, tab.session)
        if text and b.watching() and len(text) > 1:      # seen typed, a character at a time, TYPE_SHOWN at most
            wait = min(0.035, TYPE_SHOWN / len(text))
            for ch in text:
                cdp.call("Input.insertText", {"text": ch}, tab.session, until=lambda: tab.dialog is not None)
                if tab.dialog:
                    break
                time.sleep(wait)
        elif text:
            cdp.call("Input.insertText", {"text": text}, tab.session, until=lambda: tab.dialog is not None)
        if args.get("submit") and not tab.dialog:
            _press(cdp, tab, "Enter")
        return self._after(b, tab, starts, tabs, f"Typed {len(text)} characters into {label}"
                           + (", then pressed Enter." if args.get("submit") else "."))

    def _t_press(self, b: Browser, args: dict) -> dict:
        times = int(_number(args, "repeat", 1, REPEAT_MOST, 1, whole=True))
        tab = b.tab()
        cdp = self.chrome.cdp()
        if args.get("ref"):
            cdp, tab, node, _, label, _ = self._act(b, str(args["ref"]), f"pressing {args.get('key')} in")
            cdp.call("DOM.focus", {"backendNodeId": node}, tab.session)
        else:
            b.acting_on(f"pressing {args.get('key')}")
        starts, tabs = tab.starts, len(b.tabs)
        for i in range(times):
            if i:
                time.sleep(KEY_EVERY)
            _press(cdp, tab, str(args.get("key") or ""))
            if tab.dialog or b.halt.is_set():
                break
        return self._after(b, tab, starts, tabs,
                           f"Pressed {args.get('key')}" + (f" {times} times." if times > 1 else "."))

    def _t_select(self, b: Browser, args: dict) -> dict:
        values = [str(v) for v in args.get("values") or []]
        if not values:
            raise BrowserError("Not done: `values` names no option to choose: [\"United States\"]")
        self._as_seen(b, args)
        cdp, tab, _, obj, label, at = self._act(b, str(args.get("ref") or ""), "choosing in")
        kind = self._fn(cdp, tab, obj, KIND_JS)
        if kind == "select":
            got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "returnByValue": True, "functionDeclaration": SELECT_JS,
                                                      "arguments": [{"value": values}]}, tab.session)["result"].get("value")
            if isinstance(got, str):
                raise BrowserError(f"{label}: {got}")
        else:
            got = self._choose(b, cdp, tab, obj, label, at, values, kind)
        self._let_go(b)
        self._settle(b, tab)
        return _result(f"Chose {', '.join(json.dumps(v, ensure_ascii=False) for v in got)} in {label}.")

    def _fn(self, cdp: Cdp, tab: Tab, obj: str, js: str, *args) -> Any:
        """A function run on an element (`obj`), its value."""
        return cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": js, "returnByValue": True,
                                                   "arguments": [{"value": a} for a in args]},
                        tab.session)["result"].get("value")

    def _choose(self, b: Browser, cdp: Cdp, tab: Tab, obj: str, label: str, at: List[float], values: List[str],
                kind: str) -> List[str]:
        """Each of `values` chosen in a drop-down that is not a <select> -- a combobox, a menu button, a listbox -- as
        the user would: it opened (clicked; an editable one typed into), its options looked for (OPTIONS_JS) until they
        show, the one whose text is the value clicked, shown the user first (`_shown_first`). Its options' texts said
        when none is the value."""
        chosen = []
        for v in values:
            if kind == "editable":                       # its text the value: its options, if any, filtered by it
                self._fn(cdp, tab, obj, "function () { this.focus(); }")
                self._fn(cdp, tab, obj, CLEAR_JS)
                cdp.call("Input.insertText", {"text": v}, tab.session)
            elif kind == "opener" and not self._options(cdp, tab, obj):
                for t in ("mousePressed", "mouseReleased"):
                    cdp.call("Input.dispatchMouseEvent", {"type": t, "x": at[0], "y": at[1], "button": "left",
                                                          "clickCount": 1, "buttons": 1 if t == "mousePressed" else 0},
                             tab.session, until=lambda: tab.dialog is not None)
            texts = self._options(cdp, tab, obj, wait=OPTIONS_WAIT)
            if not texts:
                if kind == "editable":                   # a field that offers nothing to choose: its text is it
                    chosen.append(v)
                    continue
                raise BrowserError(f"{label} shows no options to choose from, once clicked: take a snapshot to see "
                                   "what it opened")
            i = _option_of(v, texts)
            if isinstance(i, str):
                _press(cdp, tab, "Escape")               # its list closed again, as it was
                raise BrowserError(f"{label}: {i}")
            arr = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": OPTIONS_JS,
                                                      "arguments": [{"value": True}]}, tab.session)["result"]["objectId"]
            el = cdp.call("Runtime.callFunctionOn", {"objectId": arr, "functionDeclaration": "function (i) { return this[i]; }",
                                                     "arguments": [{"value": i}]}, tab.session)["result"]["objectId"]
            node = cdp.call("DOM.describeNode", {"objectId": el}, tab.session)["node"]["backendNodeId"]
            box = b.box_of(cdp, tab, node)
            if box is None:
                cdp.call("DOM.scrollIntoViewIfNeeded", {"backendNodeId": node}, tab.session)
                box = b.box_of(cdp, tab, node)
            if box is None:
                raise BrowserError(f"{label}: its option {_q(texts[i])} is not shown on the page")
            self._shown_first(b, f"choosing {_q(texts[i])} in {label}", box)
            if self._fn(cdp, tab, el, "function () { return this.isConnected; }") is not True:
                raise BrowserError(f"{label}: its list closed while you were shown it (the user, or the page): take a "
                                   "snapshot")
            x, y = box[0] + box[2] / 2, box[1] + box[3] / 2
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}, tab.session)
            for t in ("mousePressed", "mouseReleased"):
                cdp.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1,
                                                      "buttons": 1 if t == "mousePressed" else 0},
                         tab.session, until=lambda: tab.dialog is not None)
            chosen.append(texts[i])
            time.sleep(0.15)
        return chosen

    def _options(self, cdp: Cdp, tab: Tab, obj: str, wait: float = 0) -> List[str]:
        """The texts of the options a drop-down shows (OPTIONS_JS), looked for until some show or `wait` seconds
        pass."""
        end = time.time() + wait
        while True:
            got = self._fn(cdp, tab, obj, OPTIONS_JS, False)
            if got or time.time() >= end:
                return got if isinstance(got, list) else []
            time.sleep(0.1)

    def _shown_first(self, b: Browser, label: str, box: Optional[list]) -> None:
        """A further element an action acts on (a drop-down's option, once open) shown the user before it is, while
        they watch: outlined for PACE / 2 seconds, their input not held meanwhile; Esc stops it (STOPPED)."""
        b.acting_on(label, box)
        if not b.watching():
            return
        self._let_go(b)
        with b.lock:
            b.next = {"label": label[:1].upper() + label[1:], "box": box, "tool": "click", "cue": {}}
        b._publish()
        try:
            if b.halt.wait(PACE / 2):
                raise BrowserError(STOPPED)
        finally:
            with b.lock:
                b.next = None
        b.acts.acquire()
        b.acts_by = threading.get_ident()
        b._hold(True)

    def _t_hover(self, b: Browser, args: dict) -> dict:
        cdp, tab, _, _, label, (x, y) = self._act(b, str(args.get("ref") or ""), "hovering over")
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}, tab.session)
        self._let_go(b)
        self._settle(b, tab)
        return _result(f"The mouse is over {label}.")

    def _t_scroll(self, b: Browser, args: dict) -> dict:
        tab = b.tab()
        cdp = self.chrome.cdp()
        direction = args.get("direction")
        if args.get("ref") and not direction:
            _, _, _, _, label, _ = self._act(b, str(args["ref"]), "showing")
            return _result(f"{label} is in view.")
        w, h, _ = b.viewport
        x, y = w / 2, h / 2
        if args.get("ref"):
            cdp, tab, _, _, _, (x, y) = self._act(b, str(args["ref"]), "scrolling")
        else:
            b.acting_on(f"scrolling {direction or 'down'}")
        return self._wheel(b, cdp, tab, x, y, direction, args.get("amount"))

    def _wheel(self, b: Browser, cdp: Cdp, tab: Tab, x: float, y: float, direction: Optional[str], amount: Any,
               at: str = "") -> dict:
        """The mouse's wheel turned at (x, y) -- what is under it scrolled, else the page -- `direction` (down by
        default), by `amount` pixels (about a screen), then where the page is."""
        w, h, _ = b.viewport
        if direction not in (None, "up", "down", "left", "right"):
            raise BrowserError(f"Not done: `direction` is up, down, left or right, not {json.dumps(direction)}")
        amount = float(amount or (h if direction in (None, "up", "down") else w) * 0.8)
        dx, dy = {"up": (0, -amount), "down": (0, amount), "left": (-amount, 0),
                  "right": (amount, 0)}[direction or "down"]
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": dx, "deltaY": dy}, tab.session)
        self._let_go(b)
        self._settle(b, tab, least=SETTLE + 0.2)
        pos = cdp.call("Runtime.evaluate", {"returnByValue": True, "expression":
                       "[scrollX, scrollY, document.documentElement.scrollHeight]"}, tab.session)["result"].get("value")
        return _result(f"Scrolled {direction or 'down'}{at}"
                       + (f": the page is at ({pos[0]}, {pos[1]}) of height {pos[2]}." if pos else "."))

    def _t_mouse(self, b: Browser, args: dict) -> dict:
        action = str(args.get("action") or "click")
        if action not in ("click", "hover", "scroll"):
            raise BrowserError(f"Not done: `action` is click, hover or scroll, not {_q(action)}")
        if action == "click":
            _count(args), _number(args, "hold", 0, HOLD_MOST, 0)
        verb = {"click": "clicking", "hover": "pointing at",
                "scroll": f"scrolling {args.get('direction') or 'down'} at"}
        cdp, tab, label, (x, y) = self._at(b, args.get("x"), args.get("y"), verb[action])
        if action == "hover":
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}, tab.session)
            self._let_go(b)
            self._settle(b, tab)
            return _result(f"The mouse is over {label}.")
        if action == "scroll":
            return self._wheel(b, cdp, tab, x, y, args.get("direction"), args.get("amount"), f" at {label}")
        return self._press_at(b, cdp, tab, x, y, label, args)

    def _at(self, b: Browser, x: Any, y: Any, verb: str) -> Tuple[Cdp, Tab, str, List[float]]:
        """The point (x, y) of the page as shown -- its pixels in a screenshot of it -- and what is there, marked on the
        user's screen as what the agent does now ("clicking button "Pay" at (412, 88)"). Refused if it is not on the
        page as shown, or if the page moved since the agent last looked at it in pixels (`_still_where`)."""
        tab, cdp = b.tab(), self.chrome.cdp()
        px, py = _xy(x, y, b.viewport)
        self._still_where(b, cdp, tab)
        label = self._said_at(b, tab, px, py)
        b.acting_on(f"{verb} {label}", [px - 8, py - 8, 16, 16])
        return cdp, tab, label, [px, py]

    def _said_at(self, b: Browser, tab: Tab, x: float, y: float) -> str:
        """What is at (x, y) of the page as shown, as the user and the agent are told it: `button "Pay" at (412, 88)` --
        the nearest named element around what is there (`Browser._label_at`) -- else the point alone."""
        try:
            found = b._label_at(tab, x, y)
        except BrowserError:
            found = ""
        return f"{found} at ({x:g}, {y:g})" if found else f"the page at ({x:g}, {y:g})"

    def _spots(self, b: Browser, tab: Tab, args: dict) -> dict:
        """Where a `mouse` or a `drag` acts, for its words (`_phrases`): what is at its point, {point}, and where a drag
        ends, {to} -- from the page as it is; nothing for what it can't tell (a point not on the page)."""
        out = {}
        try:
            if not args.get("ref") and args.get("x") is not None:
                out["point"] = self._said_at(b, tab, *_xy(args.get("x"), args.get("y"), b.viewport))
            if args.get("to"):
                ref = _canon(args["to"])
                role, nm = b.named.get(ref) or ("", "")
                out["to"] = _named(role or "element", nm) if role or nm else ref
            elif args.get("to_x") is not None:
                out["to"] = self._said_at(b, tab, *_xy(args.get("to_x"), args.get("to_y"), b.viewport))
            elif isinstance(args.get("path"), list) and args["path"]:
                last = args["path"][-1]
                out["to"] = self._said_at(b, tab, *_xy(last[0], last[1], b.viewport))
        except (BrowserError, TypeError, IndexError, KeyError):
            pass
        return out

    def _still_where(self, b: Browser, cdp: Cdp, tab: Tab) -> None:
        """Refused if the page went to another, or scrolled, since the agent last looked at it in pixels (a screenshot
        of what shows, a script: `Browser.shots`): the points it then saw are elsewhere now. Never looked at so:
        nothing to hold them to."""
        with b.lock:
            shot = b.shots.get(tab.target)
        if shot is None:
            return
        url, sx, sy = shot
        nx, ny = _scroll(cdp, tab)
        if url == tab.url and abs(nx - sx) <= 1 and abs(ny - sy) <= 1:
            return
        self._let_go(b)
        b.acting_on("not done: the page moved")
        moved = "went to another page" if url != tab.url else f"scrolled (by {nx - sx:+g}, {ny - sy:+g})"
        raise BrowserError(f"Not done: the page {moved} since you last looked at it in pixels (a screenshot, or a "
                           "script), so what was at those points is elsewhere now. Take a new screenshot, and use its "
                           "points." + self._since(b, time.time()))

    def _target(self, b: Browser, cdp: Cdp, tab: Tab, ref: str) -> Tuple[float, float, str]:
        """Where a drag ends on the element `ref` names: its middle, as it shows now -- not scrolled to, which would
        move where the drag begins. Refused if it is in another tab, out of view, or not what the agent's snapshot
        showed."""
        at, node, _ = b.resolve(ref)
        ref = _canon(ref)
        if at.target != tab.target:
            raise BrowserError("Not done: `to` is in another tab, or another frame, than what is dragged")
        role, name = b._ax(cdp, tab, node)
        with b.lock:
            seen = b.named.get(ref)
        label = _named(role or "element", name) + f" [{ref}]"
        if seen is not None and (role or name) and not _same(seen, (role, name)):
            raise BrowserError(f"Not done: {ref} was {_named(seen[0] or 'element', seen[1])} in your snapshot; it is "
                               f"{_named(role or 'element', name)} now -- the page changed (by the user, or itself)."
                               "\nTake a new snapshot, and decide again.")
        try:
            quads = cdp.call("DOM.getContentQuads", {"backendNodeId": node}, tab.session).get("quads") or []
        except CdpError:
            quads = []
        if not quads:
            raise BrowserError(f"Not done: {label} is not shown on the page (hidden, or of no size): nothing to drag "
                               "to")
        q = quads[0]
        x, y = sum(q[0::2]) / 4, sum(q[1::2]) / 4
        w, h, _ = b.viewport
        if not (0 <= x < w and 0 <= y < h):
            raise BrowserError(f"Not done: {label} is out of view: scroll so it and what you drag both show, then drag "
                               "again")
        return x, y, label

    def _t_drag(self, b: Browser, args: dict) -> dict:
        """The mouse pressed on an element or a point, moved -- through `path`, if given -- to another, and let go
        there, `modifiers` held: plain mouse events, as the user's -- a page's own drag-and-drop (draggable) takes them
        too, as a slider, a list's reordering, a canvas do."""
        path = _path(args.get("path"), b.viewport)
        if args.get("ref"):
            cdp, tab, _, _, label, (x0, y0) = self._act(b, str(args["ref"]), "dragging")
        elif args.get("x") is not None or args.get("y") is not None:
            cdp, tab, label, (x0, y0) = self._at(b, args.get("x"), args.get("y"), "dragging")
        else:
            raise BrowserError("Not done: drag what? Give `ref` (an element), or `x` and `y` (a point)")
        if args.get("to"):
            x1, y1, to = self._target(b, cdp, tab, str(args["to"]))
        elif args.get("to_x") is not None or args.get("to_y") is not None:
            x1, y1 = _xy(args.get("to_x"), args.get("to_y"), b.viewport, "`to_x` and `to_y`")
            to = self._said_at(b, tab, x1, y1)
        elif path:
            (x1, y1), path = path[-1], path[:-1]
            to = self._said_at(b, tab, x1, y1)
        else:
            raise BrowserError("Not done: drag it where? Give `to` (an element), `to_x` and `to_y` (a point), or "
                               "`path`")
        mods = _for_chrome(_mods(args.get("modifiers")))
        b.acting_on(f"dragging {label} to {to}",
                    [min(x0, x1) - 8, min(y0, y1) - 8, abs(x1 - x0) + 16, abs(y1 - y0) + 16])
        starts, tabs = tab.starts, len(b.tabs)

        def mouse(kind: str, x: float, y: float, buttons: int) -> None:
            cdp.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "modifiers": mods, "buttons": buttons,
                                                  "button": "left" if buttons or kind != "mouseMoved" else "none",
                                                  "clickCount": 0 if kind == "mouseMoved" else 1},
                     tab.session, until=lambda: tab.dialog is not None)
        mouse("mouseMoved", x0, y0, 0)
        mouse("mousePressed", x0, y0, 1)
        time.sleep(DRAG_PAUSE)
        for x, y in _moves([(x0, y0), *path, (x1, y1)]):
            if tab.dialog or b.halt.is_set():
                break
            mouse("mouseMoved", x, y, 1)
            time.sleep(MOVE_PAUSE)
        time.sleep(DRAG_PAUSE)
        if not tab.dialog:                               # (let go even if stopped: never left held)
            mouse("mouseReleased", x1, y1, 0)
        return self._after(b, tab, starts, tabs, f"Dragged {label} to {to}"
                           + (f", through {len(path)} points" if path else "") + ".")

    def _t_navigate(self, b: Browser, args: dict) -> dict:
        tab = b.tab()
        url = _url(str(args.get("url") or ""))
        b.acting_on(f"opening {url}")
        starts, tabs = tab.starts, len(b.tabs)
        self._let_go(b)               # until the site answers, the page it leaves still takes the user's input
        begun = time.time()
        try:
            went = b.navigate(url, by_user=False)
        except BrowserError as exc:
            raise BrowserError(self._not_opened(b, tab, str(exc), begun)) from None
        if isinstance(went, Downloading):
            self._let_go(b)
            return _result(f"{url} is a file to download, not a page: it is downloading now, and the tab stays on its "
                           "page. Its end is told you as a message from the Browser, with where it was saved.")
        return self._after(b, tab, starts, tabs, f"Opened {url}.")

    def _not_opened(self, b: Browser, tab: Tab, why: str, begun: float) -> str:
        """The agent's navigation (from `begun`), not done: why, what the user did since its last snapshot (a page
        they went to first cuts it short), and the page the tab shows instead."""
        b.acting_on("not opened")
        end = time.time() + 1.0
        while time.time() < end:                         # their click that cut it short: noted a moment after it
            with b.lock:                                 # (`_note_click`)
                if b.user_at <= begun or any(t > begun for t, _ in b.lately):
                    break
            time.sleep(0.05)
        with b.lock:
            after = b.snapped
            did = [w for t, w in b.lately if t > after][-SINCE_TOLD:]
            if b.user_at > begun and not any(t > begun for t, _ in b.lately):
                did.append("clicked or typed in the page")
            b.told = max(b.told, time.time())
        b._retitle(tab)
        return (f"Not opened: {why}." + (f"\nSince you last saw the page, the user: {'; '.join(did)}." if did else "")
                + f"\nThe tab shows {json.dumps(tab.title or '')} — {tab.url}" + (" (loading)." if tab.loading else "."))

    def _history(self, b: Browser, action: str) -> dict:
        tab = b.tab()
        b.acting_on({"back": "going back", "forward": "going forward", "reload": "reloading"}[action])
        starts, tabs = tab.starts, len(b.tabs)
        self._let_go(b)
        b.navigate(action=action, by_user=False)
        return self._after(b, tab, starts, tabs, {"back": "Went back.", "forward": "Went forward.", "reload": "Reloaded."}[action])

    def _t_back(self, b: Browser, args: dict) -> dict:
        return self._history(b, "back")

    def _t_forward(self, b: Browser, args: dict) -> dict:
        return self._history(b, "forward")

    def _t_reload(self, b: Browser, args: dict) -> dict:
        return self._history(b, "reload")

    def _t_tabs(self, b: Browser, args: dict) -> dict:
        action = args.get("action") or "list"
        i = int(args.get("index") or 0) - 1
        if action == "new":
            b.acting_on("opening a new tab")
            try:
                tab = b.new_tab(str(args.get("url") or ""), by_user=False)
            except Unanswered as exc:                    # the tab opened, its page not
                raise BrowserError(f"Opened a new tab ({len(b.tabs)}), shown now, but {exc}.") from None
            if not args.get("url"):
                return _result("Opened a new tab, blank, shown now.")
            return self._after(b, tab, -1, len(b.tabs), "Opened a new tab, shown now.")
        if action == "switch":
            b.switch(i, by_user=False)
        elif action == "close":
            b.close_tab(i, by_user=False)
        with b.lock:
            tabs, active = list(b.tabs), b.active
        listed = "\n".join(f"{n + 1}{' (shown)' if n == active else ''}: {t.title or '(no title)'} — {t.url}"
                           f"{' (unloaded: not shown for a while, it loads again as it is used)' if t.unloaded else ''}"
                           f" · link {tab_link(b.key, t)}" for n, t in enumerate(tabs)) or "no tab is open"
        return _result(listed + ("\nTo point the user to a tab, link it in your reply: [its name](its link) -- a click "
                                 "shows this Browser at that tab." if tabs else ""))

    def _t_screenshot(self, b: Browser, args: dict) -> dict:
        tab = b.tab()
        cdp = self.chrome.cdp()
        w, h, _ = b.viewport
        dpr = b._drawn_at(cdp)                           # (the picture's scale: of the page as it is drawn)
        scale = _number(args, "scale", 0.1, 1, 1)
        params = {"format": "png", "clip": _clip(cdp, tab, 0, 0, w, h, scale / dpr)}
        what = (f"the page as shown, {w:g} x {h:g} pixels: the points `mouse` and `drag` take"
                + (f" (this picture is {scale:g} of its size: divide a point of it by {scale:g})"
                   if scale != 1 else ""))
        points = True                                    # its points the page's as shown: kept as looked at
        if args.get("ref"):
            _, tab, _, _, label, _ = self._act(b, str(args["ref"]), "looking at")
            tab = getattr(tab, "tab", tab)               # (an element of a frame of another site: its page's picture)
            box = b.acting["box"] if b.acting else None
            if box:
                params["clip"] = _clip(cdp, tab, box[0], box[1], max(box[2], 1), max(box[3], 1), scale / dpr)
            what, points = label, False
        elif args.get("full"):
            size = cdp.call("Page.getLayoutMetrics", {}, tab.session).get("cssContentSize") or {}
            params = {"format": "png", "captureBeyondViewport": True, "clip": {
                "x": 0, "y": 0, "width": size.get("width", w), "height": min(size.get("height", h), 12000),
                "scale": scale / dpr}}
            what, points = "the whole page", False
        elif args.get("region") is not None:
            x0, y0, x1, y1 = _region(args["region"], b.viewport)
            zoom = round(min(ZOOM_MOST, max(1.0, ZOOM_TO / max(x1 - x0, y1 - y0))) * scale, 2)
            params["clip"] = _clip(cdp, tab, x0, y0, x1 - x0, y1 - y0, zoom / dpr)
            what = (f"the part ({x0:g}, {y0:g}) to ({x1:g}, {y1:g}) of the page as shown, {zoom:g} times its size: a "
                    f"point (px, py) of this picture is ({x0:g} + px / {zoom:g}, {y0:g} + py / {zoom:g}) on the page")
        data = cdp.call("Page.captureScreenshot", params, tab.session, timeout=30)["data"]
        if points:
            where = (tab.url, *_scroll(cdp, tab))
            with b.lock:
                b.shots[tab.target] = where
        if len(data) > 4_000_000:                        # too large a picture for a model: as a JPEG
            params["format"], params["quality"] = "jpeg", 70
            data = cdp.call("Page.captureScreenshot", params, tab.session, timeout=30)["data"]
        kind = "image/jpeg" if params["format"] == "jpeg" else "image/png"
        return {"content": [{"type": "text", "text": f"{what} — {tab.url}"},
                            {"type": "image", "data": data, "mimeType": kind}]}

    def _t_find(self, b: Browser, args: dict) -> dict:
        """The page's elements whose line in the outline (role, name, value) holds `text` -- or whose own text does: a
        paragraph, a card -- and/or whose role is `role`, as the snapshot would show them, each with its ref and the
        nearest named element it is in; taken as seen (`_saw`), their refs working as a snapshot's."""
        text = " ".join(str(args.get("text") or "").split()).lower()
        role = str(args.get("role") or "").strip().lower()
        if not text and not role:
            raise BrowserError("Not done: find what? Give `text` (words an element shows, or is named by), `role` (button, "
                               "link, textbox, ...), or both")
        tab = b.tab()
        entries = self._outline_of(b, tab)
        by_key = {k: (d, t, p) for k, d, t, p in entries}

        def role_of(line: str) -> str:
            return line[2:].split(" ", 1)[0].rstrip(":").lower()

        hits: List[str] = []
        words: Dict[str, str] = {}                       # an element found by its own text: that text
        for k, _, t, p in entries:
            at, said = k, ""
            if t.startswith("- text: "):                 # its text: the element it is in
                if not text or text not in t[8:].lower() or p not in by_key:
                    continue
                at, said = p, t[8:]
            elif text and text not in (t[2:].split(" ", 1)[1] if " " in t[2:] else "").lower():
                continue                                 # (its name, value and state: not its role's word)
            if role and role_of(by_key[at][1]) != role:
                continue
            if at not in hits:
                hits.append(at)
                if said:
                    words[at] = said
        b._retitle(tab)
        what = " ".join(x for x in (role, _q(text) if text else "") if x)
        if not hits:
            said = " and ".join(x for x in ((f"holding {_q(text)}" if text else ""),
                                            (f"with the role {role}" if role else "")) if x)
            return _result(f"No element {said} on the page {json.dumps(tab.title or '')} — {tab.url}.")

        first: Dict[str, str] = {}                       # an element's first words of its own (`- text:`)
        for k, _, t, p in entries:
            if t.startswith("- text: ") and p not in first:
                first[p] = t[8:]

        def within(k: str) -> str:
            """The nearest element it is in that says which it is: named, or, nameless (a row, a list's item), by its
            first words."""
            p = by_key[k][2]
            while p in by_key:
                line = _bare(by_key[p][1])
                if not line.startswith("- text: ") and " [" in line:
                    named, ref = line[2:].split(" [", 1)
                    ref = "[" + ref.split("]", 1)[0] + "]"
                    if '"' in named:
                        return f" -- in {named} {ref}"
                    if p in first:
                        return f" -- in {named} {first[p]} {ref}"
                p = by_key[p][2]
            return ""
        index = {e[0]: i for i, e in enumerate(entries)}
        seen = set()

        def inside(k: str) -> List[str]:
            """What the element holds, as the snapshot's lines under it -- a row's buttons, a card's links: their refs
            to act on -- FOUND_INSIDE at most; but the words it was found by, said already."""
            i, out = index[k], []
            for k2, d2, t2, _ in entries[i + 1:]:
                if d2 <= entries[i][1]:
                    break
                if k in words and t2 == f"- text: {words[k]}":
                    continue
                if len(out) == FOUND_INSIDE:
                    out.append("  " * (d2 - entries[i][1]) + "…")
                    break
                out.append("  " * (d2 - entries[i][1]) + _bare(t2))
                seen.add(k2)
            return out
        shown = hits[:FOUND_MOST]
        lines = [x for k in shown for x in [_bare(by_key[k][1]) + (f": {words[k]}" if k in words else "") + within(k),
                                            *inside(k)]]
        seen |= {k for k in shown} | {by_key[k][2] for k in shown if by_key[k][2] in by_key}
        self._saw(b, tab, [e for e in entries if e[0] in seen], whole=False)
        more = f"\n… and {len(hits) - len(shown)} more: give more of their words, or a role" if len(hits) > len(shown) else ""
        return _result(f"{len(hits)} element{'s' if len(hits) != 1 else ''} ({what}) on the page "
                       f"{json.dumps(tab.title or '')} — {tab.url}:\n" + "\n".join(lines) + more)

    def _t_text(self, b: Browser, args: dict) -> dict:
        tab = b.tab()
        expression = TEXT_JS % ("true" if args.get("whole") else "false", TEXT_PART)
        got = self.chrome.cdp().call("Runtime.evaluate", {"expression": expression, "returnByValue": True},
                                     tab.session, timeout=CALL_WAIT)
        v = (got.get("result") or {}).get("value") or {}
        text = re.sub(r"\n{3,}", "\n\n", str(v.get("text") or "")).strip()
        b._retitle(tab)
        head = f"{json.dumps(tab.title or '')} — {tab.url}"
        if v.get("part"):
            head += f": its {v['part']} only (`whole: true` for the whole page)"
        if len(text) > MAX_SNAPSHOT:
            text = text[:MAX_SNAPSHOT] + f"\n… ({len(text) - MAX_SNAPSHOT:,} characters more: `evaluate` for a part)"
        return _result(head + "\n\n" + (text or "(no text)"))

    def _t_design(self, b: Browser, args: dict) -> dict:
        """The user's design changes (design.py), as the agent was sent them and those not sent yet; `clear`: the
        sent ones taken off the page, once its source has them."""
        action = str(args.get("action") or "list")
        if action == "clear":
            n = b.design_clear()
            return _result(f"Took the {n} design change{'s' if n != 1 else ''} sent to you off the page: it shows what "
                           "its source gives now. Reload it if it does not update itself, and compare." if n else
                           "No design changes sent to you are drawn over the page: it shows what its source gives.")
        if action != "list":
            raise BrowserError('design: `action` is "list" or "clear"')
        with b.lock:
            sent = [c for c in b.design_changes if c["sent"]]
            pending = [c for c in b.design_changes if not c["sent"]]
        if not sent and not pending:
            return _result("The user has made no design changes that are still drawn over a page.")
        out: List[str] = []
        if sent:
            out += ["Sent to you, still drawn over the page (design with action \"clear\" takes them off):",
                    *browser_design.lines(sent)]
        if pending:
            out += ["Not sent to you yet (the user is still changing them; they may undo them):",
                    *browser_design.lines(pending)]
        return _result("\n".join(out))

    def _t_console(self, b: Browser, args: dict) -> dict:
        tab = b.tab()
        lines = list(tab.console)
        if args.get("clear"):
            tab.console.clear()
        return _result("\n".join(lines[-100:]) if lines else "(the console is empty)")

    def _t_network(self, b: Browser, args: dict) -> dict:
        """The tab's pages' requests (its log: `Tab.logged`), filtered, newest last; or one (`request`) in full: what
        it sent, its response, its body (Chrome's, while it keeps it) -- every secret in them hidden (`_hide_*`), as
        whatever is returned reaches the log."""
        tab = b.tab(int(args["tab"]) - 1) if args.get("tab") is not None else b.tab()
        n = b.tabs.index(tab) + 1 if tab in b.tabs else 0
        if args.get("request"):
            return self._request(b, tab, args)
        with tab.net_lock:
            entries = list(tab.log)
        has = str(args.get("url") or "").lower()
        kind = str(args.get("type") or "").lower()
        if kind and kind not in NET_TYPES:
            raise BrowserError(f"Not listed: `type` is one of {', '.join(NET_TYPES)}, not {kind!r}.")
        picked = [e for e in entries
                  if (not has or has in e["url"].lower())
                  and (not kind or (_net_kind(e) in ("fetch", "xhr", "eventsource") if kind == "data" else _net_kind(e) == kind))
                  and (not args.get("failed") or e.get("failed") or (e.get("status") or 0) >= 400)]
        try:
            limit = max(1, min(int(args.get("limit") or NET_LIST), NET_KEEP))
        except (TypeError, ValueError):
            limit = NET_LIST
        how = ", ".join(w for w in (f"address holding {has!r}" if has else "", f"type {kind}" if kind else "",
                                    "failed" if args.get("failed") else "") if w)
        if not picked:
            return _result(f"No request{' with ' + how if how else ''} in tab {n}'s log, of {len(entries)} kept (the "
                           f"latest {NET_KEEP} its pages made since the Browser opened it). Its page's requests before "
                           "then aren't known: reload it to see them.")
        shown, now = picked[-limit:], time.time()
        lines = [f"{len(picked)} request{'s' if len(picked) != 1 else ''}{' with ' + how if how else ''} in tab {n}'s "
                 f"log" + (f", the latest {len(shown)}" if len(shown) < len(picked) else "") +
                 ", newest last; `request` with a ref for its headers and body:"]
        page = None
        for e in shown:
            if e.get("page") != page:
                page = e.get("page")
                lines.append(f"By {_hide_url(page) if page else 'the browser'}:")
            lines.append(_net_line(e, now))
        return _result("\n".join(lines))

    def _request(self, b: Browser, tab: Tab, args: dict) -> dict:
        ref = str(args.get("request") or "").strip()
        m = re.fullmatch(r"r?(\d+)", ref)
        with tab.net_lock:
            e = next((x for x in tab.log if m and x["n"] == int(m.group(1))), None)
            e = dict(e) if e else None
        if e is None:
            raise BrowserError(f"No request {ref} in this tab's log: take its refs from `network` (in the same tab); "
                               f"it keeps the latest {NET_KEEP}.")
        body, why = self._body(tab, e)
        limit = MAX_WHOLE if args.get("whole") else MAX_EVAL
        if body is not None and len(body) > limit:
            if args.get("whole"):
                raise BrowserError(f"Not returned: its body is {len(body):,} characters, more than {MAX_WHOLE:,}.")
            body = body[:limit] + f"… ({len(body):,} characters; in a program, `whole: true` returns all of it)"
        if args.get("body"):
            if body is None:
                raise BrowserError(f"r{e['n']}: {why}")
            return _result(body)
        lines = [f"r{e['n']} {e['method']} {_hide_url(e['url'])}",
                 f"By {_hide_url(e.get('page') or '') or 'the browser'}, {_ago(time.time() - e['at'])}; {_net_kind(e)}",
                 "Status: " + " ".join(x for x in (_net_status(e), e.get("mime") or "", _sized(e.get("size")),
                                                     f"in {(e['done'] - e['at']) * 1000:.0f} ms" if e.get("done") else "")
                                         if x)]
        for title, headers in (("Request headers", e.get("headers")), ("Response headers", e.get("rheaders"))):
            if headers:
                lines.append(title + ":")
                lines += [f"  {k}: {HIDDEN if SECRET_HEADER.search(k) else v}" for k, v in sorted(headers.items())
                          if not SAME_HEADER.match(k)]
        if e.get("sent") or e.get("unsent"):
            sent = e.get("sent") or ""
            kind = next((v for k, v in (e.get("headers") or {}).items() if k.lower() == "content-type"), "")
            if not sent or "multipart/" in kind:
                lines.append("Body sent: (not shown: " + ("a multipart form" if sent else "not given by Chrome") + ")")
            else:
                sent = _hide_body(sent, form="urlencoded" in kind)
                lines.append(f"Body sent: {sent[:MAX_SENT]}" + (f"… ({len(sent):,} characters)" if len(sent) > MAX_SENT else ""))
        lines.append(f"Response body ({len(body):,} characters):\n{body}" if body is not None else f"Response body: {why}")
        return _result("\n".join(lines))

    def _body(self, tab: Tab, e: dict) -> Tuple[Optional[str], str]:
        """A request's response body, its secrets hidden -- or None, and why not."""
        if e.get("failed"):
            return None, "none: it failed"
        if e.get("moved"):
            return None, "none: it was redirected (the request after it has the body)"
        if not e.get("done"):
            return None, "not yet: it is still loading"
        try:
            got = self.chrome.cdp().call("Network.getResponseBody", {"requestId": e["id"]}, tab.session)
        except CdpError:
            if e.get("doc") != tab.starts:               # Chrome lets go of a page's responses as its tab leaves it
                return None, (f"gone: the tab has opened or reloaded a page since, and Chrome keeps a page's responses "
                              f"only while it is shown (this one's: {_hide_url(e.get('page') or '') or 'unknown'}). "
                              "fetch() its address in a script (evaluate, with `args`) to read it -- or open that "
                              "page again.")
            return None, (f"gone: Chrome keeps only the latest {NETWORK_BUFFER >> 20} MB of a tab's responses, and none "
                          f"over {NETWORK_RESPONSE >> 20} MB. Reload the page, or fetch it again in a script "
                          "(evaluate), to read it.")
        text = got.get("body") or ""
        if got.get("base64Encoded"):
            raw = base64.b64decode(text)
            mime = str(e.get("mime") or "")
            if not (mime.startswith("text/") or "json" in mime or "xml" in mime or "javascript" in mime):
                return None, f"not shown: {mime or 'binary'}, {_sized(len(raw))}"
            text = raw.decode("utf-8", "replace")
        return _hide_body(text), ""

    def _t_save(self, b: Browser, args: dict) -> dict:
        """The tab's page saved in the downloads folder (`downloads_dir`), listed among its downloads (`Browser.page_saved`):
        as Chrome saves it (mhtml), printed (pdf), or one HTML file (SAVE_JS, its stylesheets and images read from
        Chrome's own copies of them, Page.getResourceContent)."""
        tab = b.tab(int(args["tab"]) - 1) if args.get("tab") is not None else b.tab()
        kind = str(args.get("format") or "mhtml").lower()
        if kind not in SAVED_AS:
            raise BrowserError(f"Not saved: `format` is one of {', '.join(SAVED_AS)}, not {kind!r}.")
        path = _save_path(str(args.get("name") or "") or tab.title or "page", SAVED_AS[kind], bool(args.get("name")))
        cdp, said = self.chrome.cdp(), ""
        if kind == "mhtml":
            data = cdp.call("Page.captureSnapshot", {"format": "mhtml"}, tab.session, timeout=60)["data"].encode("utf-8")
        elif kind == "pdf":
            try:
                got = cdp.call("Page.printToPDF", {"printBackground": True}, tab.session, timeout=60)
            except CdpError:
                raise BrowserError("Not saved: this Chrome can't print the page to PDF. Save it as mhtml or html.") from None
            data = base64.b64decode(got["data"])
        else:
            data, said = self._as_html(cdp, tab)
        try:
            with open(path, "xb") as fh:
                fh.write(data)
        except FileExistsError:                          # (taken meanwhile)
            raise BrowserError("Not saved: a file of that name appeared meanwhile: save it again.") from None
        b.page_saved(path, tab.url)
        return _result(f"Saved {_q(tab.title or tab.url, 60)} as {kind.upper()} to {path} ({_sized(len(data))})"
                       f"{said}. The user sees it in the Browser's downloads; copy or move it with your own file tools.")

    def _as_html(self, cdp: Cdp, tab: Tab) -> Tuple[bytes, str]:
        mark = "lighthouse-" + secrets.token_hex(6) + ":"
        got = cdp.call("Runtime.evaluate", {"expression": "{ const args = " + json.dumps({"mark": mark}) + ";\n"
                                            + SAVE_JS + "\n}", "returnByValue": True}, tab.session, timeout=60)
        if got.get("exceptionDetails"):
            raise BrowserError("Not saved: the page could not be read as HTML. Save it as mhtml instead.")
        page = (got.get("result") or {}).get("value") or {}
        html, sheets, imgs = str(page.get("html") or ""), list(page.get("sheets") or []), list(page.get("imgs") or [])
        mimes: Dict[str, str] = {}
        try:
            stack = [cdp.call("Page.getResourceTree", {}, tab.session).get("frameTree") or {}]
            while stack:
                f = stack.pop()
                mimes.update({r.get("url"): r.get("mimeType") or "" for r in f.get("resources") or []})
                stack += f.get("childFrames") or []
        except CdpError:
            pass

        def read(url: str) -> Optional[bytes]:
            try:
                r = cdp.call("Page.getResourceContent", {"frameId": tab.target, "url": url}, tab.session)
            except (CdpError, Unanswered):
                return None
            text = r.get("content") or ""
            return base64.b64decode(text) if r.get("base64Encoded") else text.encode("utf-8")
        missed = 0
        for i, href in enumerate(sheets):
            css = read(href)
            text = (_absolute_css(css.decode("utf-8", "replace"), href) if css is not None
                    else f'@import url("{href}");').replace("</style", "<\\/style")
            missed += css is None
            html = html.replace(f"/*{mark}sheet:{i}*/", text, 1)
        inlined, left, room = 0, 0, MAX_INLINE
        for i, src in enumerate(imgs):
            raw = read(src) if src.startswith(("http:", "https:", "file:", "blob:")) else None
            uri = ""
            if raw is not None:
                mime = mimes.get(src) or ("image/svg+xml" if raw.lstrip()[:5] in (b"<svg ", b"<?xml") else "image/png")
                uri = f"data:{mime};base64," + base64.b64encode(raw).decode()
            if uri and len(uri) <= room:
                room -= len(uri)
                inlined += 1
            else:
                left += 1
                uri = src.replace("&", "&amp;").replace('"', "&quot;")
            html = html.replace(f'"{mark}img:{i}"', f'"{uri}"', 1)
        bits = [f"{inlined} image{'s' if inlined != 1 else ''} in it"]
        if left:
            bits.append(f"{left} left as links ({'past ' + _sized(MAX_INLINE) if room < MAX_INLINE else 'not read'})")
        if missed:
            bits.append(f"{missed} stylesheet{'s' if missed != 1 else ''} Chrome no longer had, linked")
        return html.encode("utf-8"), ": its styles and " + ", ".join(bits) + ", no scripts"

    def _t_evaluate(self, b: Browser, args: dict) -> dict:
        expression = str(args.get("expression") or "")
        tab = b.tab()
        cdp = self.chrome.cdp()
        b.acting_on("running a script")
        if args.get("ref"):
            tab, node, obj = b.resolve(str(args["ref"]))
            self._unchanged(b, cdp, tab, node, _canon(args["ref"]))
            b.acting_on("running a script", b.box_of(cdp, tab, node))   # its element outlined
        seconds = _script_seconds(args.get("seconds"))
        self._let_go(b)                                  # it may run a while: the user's input not held up by it
        before = self._quiet(cdp, b, tab)                # whether it changes the page's elements (`_told_changes`)
        b.mutated = False
        try:
            got = self._script(cdp, tab, expression, obj if args.get("ref") else None, args.get("args"), seconds,
                               b.halt.is_set)
        except Unanswered:
            raise BrowserError(f"Not done: the script did not finish in {seconds:g} s. A script that reads much (many "
                               f"fetches) may take longer: give `seconds`, up to {WAIT_MOST:g}. To wait for the page, "
                               "don't wait in a script: give the action before `wait`, or call `wait`, with what the page "
                               "will show (until: [checks]) -- the Browser waits for it. What the script did meanwhile, if "
                               "anything, is not known: look at the page.") from None
        if got is None:                                  # the user's Esc, while it ran: not waited for further
            raise BrowserError("Not done: the user stopped you (Esc) while your script ran; it may still be running in "
                               "the page, its value not waited for.\nAct on the page again only after their next "
                               "message: tell them where you stopped, and wait.")
        after = self._quiet(cdp, b, tab)
        b.mutated = after is None or before is None or after.get("n") != before.get("n")
        where = (tab.url, *_scroll(cdp, tab))           # the points a script reads are of the page as it is now
        with b.lock:
            b.shots[tab.target] = where
        if got.get("exceptionDetails"):
            d = got["exceptionDetails"]
            raise BrowserError(((d.get("exception") or {}).get("description") or d.get("text") or "it threw")[:MAX_EVAL])
        r = got.get("result") or {}
        value = r.get("value") if "value" in r else r.get("description", r.get("type"))
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
        if args.get("whole"):
            if len(text) > MAX_WHOLE:
                raise BrowserError(f"Not returned: its value is {len(text):,} characters, more than {MAX_WHOLE:,} even "
                                   "with `whole`. Return less: only the parts you need, or a slice at a time "
                                   "(args={\"from\": 0}).")
            return _result(text)
        return _result(text if len(text) <= MAX_EVAL else text[:MAX_EVAL] + f"… ({len(text):,} characters; in a "
                       "program, `whole: true` returns all of it)")

    def _script(self, cdp: Cdp, tab: Tab, expression: str, obj: Optional[str], given: Any = None,
                seconds: float = CALL_WAIT, stop: Optional[Callable[[], bool]] = None) -> Optional[dict]:
        """`evaluate`'s script run: on its element (`obj`, as `el`), or as the console runs it -- with `given` (its
        `args`), where it has them, as `args`: a value of its own, never its text's, and nothing of it left in the
        page after (a page's own `args` untouched). Waited for `seconds` (Unanswered past them); None once `stop`
        holds (the user's Esc), its value not waited for. (Chrome's own `timeout` ends a script's synchronous part
        after 15 s: a loop that long holds the user's page.)"""
        end = time.time() + seconds

        def call(method: str, params: dict) -> Optional[dict]:
            got = cdp.call(method, params, tab.session, timeout=max(0.1, end - time.time()), until=stop)
            return None if not got and stop is not None and stop() else got
        if obj:
            return call("Runtime.callFunctionOn", {"objectId": obj, "returnByValue": True, "awaitPromise": True,
                                                   "arguments": [{"value": given}],
                                                   "functionDeclaration": "async function (args) { const el = this; "
                                                   f"return await eval({json.dumps(expression)}); }}"})
        if given is not None:                            # in a block of its own: `args` its, and gone after it
            expression = f"{{ const args = {json.dumps(given)};\n{expression}\n}}"
        got = call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "replMode": True,
                                        "timeout": 15000})  # as the console runs it: `await`, `let` again
        r = (got or {}).get("result") or {}
        if got and not got.get("exceptionDetails") and r.get("objectId"):
            got = call("Runtime.awaitPromise", {"promiseObjectId": r["objectId"], "returnByValue": True}) \
                if r.get("subtype") == "promise" else call("Runtime.callFunctionOn", {
                    "objectId": r["objectId"], "functionDeclaration": "function () { return this; }", "returnByValue": True})
        return got

    def _t_wait(self, b: Browser, args: dict) -> dict:
        spec = _wait_spec(args, alone=True)
        if "pause" in spec:
            if b.halt.is_set():
                raise BrowserError(HALTED)
            cancelled = getattr(_calling, "cancelled", None)
            if cancelled is not None and cancelled.wait(spec["pause"]):
                raise BrowserError(CANCELLED)
            if cancelled is None:
                time.sleep(spec["pause"])
            return _result(f"Waited {spec['pause']:g} s (a fixed pause: wait for what the page will show instead -- "
                           "`until`, `text`, `loaded` or `idle` -- and you go on as soon as it does).")
        begun = time.time()
        said = self._wait(b, spec, begun)
        return _result(said[0].upper() + said[1:] + self._wait_said(b, begun))

    def _wait(self, b: Browser, spec: dict, begun: float) -> str:
        """`spec` waited for (`_wait_spec`) in the tab shown as it begins -- its conditions looked at every WAIT_EVERY
        seconds (`_unmet`), holding nothing: the user's input never waits on it -> "met after 3.2 s: ...". A
        BrowserError once `seconds` pass with one not so yet, saying which; once a check of its `fail_if` holds, or
        nothing changed on the page for its `stalled`; and at once if the user stops the agent (Esc), its tab is closed
        or a dialog opens in it, or the platform cancels the call (`_calling`)."""
        cdp = self.chrome.cdp()
        self._let_go(b)                                  # (an action's, before: the user's input never held up)
        tab = b.tab()
        spec.setdefault("since", begun)                  # (an action's: from the action, `call`)
        with b.lock:
            spec.setdefault("tabs", len(b.tabs))
        b.acting_on(f"waiting for {_waiting_for(spec)}")
        end = begun + spec["seconds"]
        cancelled: Optional[threading.Event] = getattr(_calling, "cancelled", None)
        stall, sig, changed = spec.get("stalled"), None, begun
        while True:
            if b.halt.is_set():
                raise BrowserError(HALTED)
            if cancelled is not None and cancelled.is_set():
                raise BrowserError(CANCELLED)
            with b.lock:
                gone = tab not in b.tabs
            if gone:
                raise BrowserError("Not met: its tab was closed while you waited." + self._since(b, begun))
            if tab.dialog:
                d = tab.dialog
                raise BrowserError(f"Not met: the page shows {_a(d.get('type')).lower()} dialog: "
                                   f"{json.dumps(d.get('message', ''))} -- answer it with the dialog tool first.")
            failed = self._failing(cdp, b, tab, spec.get("fail_if") or [])
            if failed:
                b._retitle(tab)
                raise BrowserError(f"Failed after {time.time() - begun:.1f} s ({_waiting_for(spec)}): {failed}.\nThe page "
                                   f"is {json.dumps(tab.title or '')} — {tab.url}." + self._since(b, begun))
            unmet = self._unmet(cdp, b, tab, spec)
            now = time.time()
            if not unmet:
                return f"met after {now - begun:.1f} s: {_waiting_for(spec)}." + self._met(b, tab, spec)
            if stall:
                seen = self._sig(cdp, b, tab, stall.get("ref"))
                if seen is not None and seen != sig:
                    sig, changed = seen, now
                elif seen is not None and now - changed >= stall["seconds"]:
                    b._retitle(tab)
                    raise BrowserError(f"Not met: {_stalled(stall)} ({_waiting_for(spec)}): " + "; ".join(unmet)
                                       + f".\nThe page is {json.dumps(tab.title or '')} — {tab.url}."
                                       + self._since(b, begun))
            if now >= end:
                b._retitle(tab)
                raise BrowserError(f"Not met in {spec['seconds']:g} s ({_waiting_for(spec)}): " + "; ".join(unmet)
                                   + f".\nThe page is {json.dumps(tab.title or '')} — {tab.url}"
                                   + (" (still loading)." if tab.loading else ".") + self._since(b, begun))
            if cancelled is not None:
                cancelled.wait(min(WAIT_EVERY, max(0.0, end - now)))
            else:
                time.sleep(min(WAIT_EVERY, max(0.0, end - now)))

    def _holds(self, cdp: Cdp, b: Browser, tab: Tab, c: dict) -> bool:
        """Whether check `c` ({js, ref?, tab?}) is true now -- in its `ref`'s page, its `tab`, else `tab`; one that
        can't be run (its ref gone, its page busy) is not."""
        try:
            at, node = tab, None
            if c.get("ref"):
                at, node, _ = b.resolve(c["ref"], show=False, wait=EXPECT_WAIT)
            elif c.get("tab") is not None:
                at = b.tab(c["tab"] - 1)
            return self._check(cdp, b, at, c["js"], node)[0] is True
        except BrowserError:
            return False

    def _failing(self, cdp: Cdp, b: Browser, tab: Tab, checks: List[dict]) -> str:
        """The first check of a wait's `fail_if` that holds, as the agent is told it -- "" if none does."""
        for i, c in enumerate(checks, 1):
            if self._holds(cdp, b, tab, c):
                return f"fail_if {i} holds: {c['js']}"
        return ""

    def _sig(self, cdp: Cdp, b: Browser, tab: Tab, ref: Optional[str]) -> Optional[tuple]:
        """What shows whether the page changed (`stalled`, `notify`): its document, how many times its elements changed
        (SIG_JS: QUIET_ON_JS's count, in the checks' world -- counted afresh in a new document's), its address and
        title -- or, `ref`, how many times that element changed (EL_CHANGES_JS: from its first look), and once it is
        gone, the page's. None if the page can't say: a dialog open, the page busy or gone. Never the page re-read."""
        if tab.dialog:
            return None
        if ref:
            try:
                at, node, _ = b.resolve(ref, show=False, wait=EXPECT_WAIT)
                got = self._in_world(cdp, b, at, node, function=EL_CHANGES_JS)
            except BrowserError:
                got = None
            if isinstance(got, list):
                return ("el", *got)
            page = self._in_world(cdp, b, tab, None, expression=SIG_JS)
            return ("gone", *page) if isinstance(page, list) else None
        got = self._in_world(cdp, b, tab, None, expression=SIG_JS)
        if not isinstance(got, list):
            return None
        # (2026-12-10) its frames of other sites, each in Chrome's process of its own (`Tab.frames`): their changes
        # counted with the page's, and each one's document said, so one going to another page is a change too
        frames = [self._in_world(cdp, b, FrameTab(tab, fid, sid, None), None, expression=SIG_JS)
                  for fid, sid in sorted(getattr(tab, "frames", {}).items())]
        frames = [f for f in frames if isinstance(f, list)]
        return (got[0], got[1] + sum(int(f[1] or 0) for f in frames), got[2], got[3], tuple(str(f[0]) for f in frames))

    def _in_world(self, cdp: Cdp, b: Browser, tab: Tab, node: Optional[int], expression: str = "",
                  function: str = "") -> Any:
        """`expression` run in the checks' world of the tab's page -- or `function` on the element `node` there (in its
        frame's document, if in one) -- its value; None if it could not be run."""
        frame = b.frame_of.get((tab.target, node)) if node is not None else None
        world = f"{tab.target} {frame}" if frame else tab.target
        for again in (False, True):
            ctx = b.worlds.get(world)
            try:
                if ctx is None:
                    ctx = cdp.call("Page.createIsolatedWorld", {"frameId": frame or tab.target, "worldName": EXPECT_WORLD},
                                   tab.session, timeout=EXPECT_WAIT)["executionContextId"]
                    b.worlds[world] = ctx
                if function:
                    obj = cdp.call("DOM.resolveNode", {"backendNodeId": node, "executionContextId": ctx},
                                   tab.session, timeout=EXPECT_WAIT)["object"]["objectId"]
                    got = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": function,
                                                              "returnByValue": True}, tab.session, timeout=EXPECT_WAIT)
                else:
                    got = cdp.call("Runtime.evaluate", {"expression": expression, "contextId": ctx, "returnByValue": True,
                                                        "timeout": EXPECT_TIME}, tab.session, timeout=EXPECT_WAIT)
            except Unanswered:
                return None
            except CdpError:
                b.worlds.pop(world, None)                # its world gone with the page it was made in: made again
                if again:
                    return None
                continue
            if got.get("exceptionDetails"):
                return None
            return (got.get("result") or {}).get("value")
        return None

    def _unmet(self, cdp: Cdp, b: Browser, tab: Tab, spec: dict) -> List[str]:
        """What a wait waits for that is not so yet, each as the agent is told it: none, all of it holds."""
        out, now = [], time.time()
        if (spec["loaded"] or spec["idle"]) and tab.loading:
            out.append("the page is still loading")
        elif spec["idle"] and not tab.idle(now):
            running = tab.running(now)
            if running:
                out.append(f"{len(running)} of its requests still running ({running[0][:120]}"
                           + (", ..." if len(running) > 1 else "") + ")")
            else:
                out.append(f"a request of its ended under {QUIET:g} s ago")
        if spec.get("request"):
            hit = self._requested(tab, spec)
            if hit is None:
                out.append(f"no request to an address holding {_q(spec['request'])} yet")
            elif not hit.get("done"):
                out.append(f"its request to {hit['url'][:120]} is still running")
        if spec.get("new_tab"):
            with b.lock:
                n = len(b.tabs)
            if n <= spec.get("tabs", n):
                out.append("no new tab has opened")
        if spec.get("download"):
            d = self._downloaded(b, spec)
            if d is None:
                out.append("no download has begun")
            elif d["state"] == "running":
                out.append(f"{_q(d['name'])} is still downloading")
        checks = list(spec["until"])
        if spec["text"]:
            checks.append({"js": f"document.body !== null && document.body.innerText.includes({json.dumps(spec['text'])})",
                           "text": spec["text"]})
        for i, c in enumerate(checks, 1):
            what = f"{_q(c['text'])} does not show" if "text" in c else f"until {i}"
            try:
                at, node = tab, None
                if c.get("ref"):
                    at, node, _ = b.resolve(c["ref"], show=False, wait=EXPECT_WAIT)
                elif c.get("tab") is not None:
                    at = b.tab(c["tab"] - 1)
                ok, _ = self._check(cdp, b, at, c["js"], node)
            except Unanswered:
                out.append(f"{what}: its page answers nothing (busy, or opening another)" if "text" not in c else what)
                continue
            except BrowserError as exc:
                out.append(f"{what}: {exc}" if "text" not in c else what)
                continue
            if ok is not True:
                out.append(what if "text" in c else f"{what} is still false: {c['js']}" if ok is False
                           else f"{what} failed: {ok}")
        return out

    def _requested(self, tab: Tab, spec: dict) -> Optional[dict]:
        """The latest request of the tab's pages begun since the wait's action (or the wait) whose address holds what
        its `request` names -- the latest finished, if one has: None if none."""
        since, part = spec.get("since", 0) - 0.05, spec["request"]
        with tab.net_lock:
            hits = [dict(e) for e in tab.log if e["at"] >= since and part in e["url"]]
        done = [e for e in hits if e.get("done")]
        return (done or hits or [None])[-1]

    def _downloaded(self, b: Browser, spec: dict) -> Optional[dict]:
        """The first download begun since the wait's action (or the wait) -- a page `save`d is none -- the first ended,
        if one has: None if none."""
        since = spec.get("since", 0) - 0.05
        with b.lock:
            hits = [dict(d) for d in b.downloads if d["started"] >= since and not str(d["guid"]).startswith("saved-")]
        ended = [d for d in hits if d["state"] != "running"]
        return (ended or hits or [None])[0]

    def _met(self, b: Browser, tab: Tab, spec: dict) -> str:
        """What a wait met says beyond its conditions: the request's answer (and its ref, for `network`), the tab
        opened, the file downloaded and where."""
        out = []
        if spec.get("request"):
            e = self._requested(tab, spec)
            if e:
                out.append(f"{e['method']} {_hide_url(e['url'])[:200]} [r{e['n']}]: "
                           + (f"failed ({e['failed']})" if e.get("failed") else f"{e.get('status')}"))
        if spec.get("new_tab"):
            with b.lock:
                n = len(b.tabs)
                new = b.tabs[-1] if n > spec.get("tabs", n) else None
            if new is not None:
                out.append(f"tab {n} opened: {new.url or 'blank'}")
        if spec.get("download"):
            d = self._downloaded(b, spec)
            if d:
                out.append(f"{_q(d['name'])} "
                           + (f"finished, saved to {d['path']}" if d["state"] == "done" else d["state"]))
        return (" " + "; ".join(out) + ".") if out else ""

    def _then(self, b: Browser, got: dict, spec: dict, channel: Optional[str] = None) -> dict:
        """An action's result, then its `wait` waited for (`_wait`): what it met, or -- the action done all the same --
        what is not so yet, an error (so `steps` stops there). In the `background`: set (`_away`), for the agent
        `channel`, from the action on."""
        if spec.get("background"):
            self._let_go(b)
            set_ = self._away(b.key, "wait", spec, " ".join(spec["says"].split())[:200] or _waiting_for(spec), None,
                              spec["seconds"], channel)
            said = "\n".join(c["text"] for c in set_["content"] if c.get("type") == "text")
            return {**got, "content": [*(got.get("content") or []), {"type": "text", "text": "Then: " + said}],
                    **({"isError": True} if set_.get("isError") else {})}
        begun = time.time()
        try:
            said = "Then " + self._wait(b, spec, begun) + self._wait_said(b, begun)
        except BrowserError as exc:
            text = str(exc)
            said = ("It was done; then the user stopped you (Esc) while you waited for " + _waiting_for(spec) + ".\n"
                    + text.split("\n", 1)[-1]) if text == HALTED else \
                "It was done, but then not met: " + text[len("Not met: "):] if text.startswith("Not met: ") else \
                "It was done, but then " + text[0].lower() + text[1:]
            return {**got, "content": [*(got.get("content") or []), {"type": "text", "text": said}], "isError": True}
        return {**got, "content": [*(got.get("content") or []), {"type": "text", "text": said}]}

    def _wait_said(self, b: Browser, begun: float) -> str:
        """After a wait (begun at `begun`): the page it ended on, and what the user did meanwhile."""
        tab = b.tab()
        b._retitle(tab)
        with b.lock:
            did = [w for t, w in b.lately if begun < t][-SINCE_TOLD:]
            b.told = max(b.told, time.time())
        return (f" The page is {json.dumps(tab.title or '')} — {tab.url}" + (" (still loading)." if tab.loading else ".")
                + (" Meanwhile, the user: " + "; ".join(did) + "." if did else ""))

    def _t_dialog(self, b: Browser, args: dict) -> dict:
        done = b.answer_dialog(bool(args.get("accept")), args.get("text") if isinstance(args.get("text"), str) else None,
                               by_user=False)
        return _result(done[:1].upper() + done[1:] + ".")

    def _t_upload(self, b: Browser, args: dict) -> dict:
        paths = [os.path.abspath(os.path.expanduser(str(p))) for p in args.get("paths") or []]
        missing = [p for p in paths if not os.path.isfile(p)]
        if missing:
            raise BrowserError(f"no file {missing[0]}")
        if not args.get("ref"):                          # the page's one file input, shown or not (a label's, hidden)
            tab, cdp = b.tab(), self.chrome.cdp()
            b.acting_on("giving files to the page's file input")
            found = cdp.call("Runtime.evaluate", {"expression": ONE_FILE_INPUT_JS}, tab.session).get("result") or {}
            if not found.get("objectId"):
                raise BrowserError(f"Not done: the page has {found.get('value') or 'no'} file inputs: give `ref`, the "
                                   "one you mean or the button or label that opens its file chooser")
            node = cdp.call("DOM.describeNode", {"objectId": found["objectId"]}, tab.session)["node"]["backendNodeId"]
            label = "the page's file input"
            found = {"objectId": found["objectId"]}
        else:
            cdp, tab, node, obj, label, (x, y) = self._act(b, str(args.get("ref") or ""), "giving files to")
            found = cdp.call("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": FILE_INPUT_JS},
                             tab.session).get("result") or {}
        if found.get("objectId"):                        # the file input: it, its label's, the one inside it
            node = cdp.call("DOM.describeNode", {"objectId": found["objectId"]}, tab.session)["node"]["backendNodeId"]
        else:                                            # a button its page opens a file chooser from: clicked, as
            with b.lock:                                 # the user would, the chooser it opens given the files
                ui = b.ui_n
            for t in ("mousePressed", "mouseReleased"):
                cdp.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1,
                                                      "buttons": 1 if t == "mousePressed" else 0},
                         tab.session, until=lambda: tab.dialog is not None)
            end = time.time() + CHOOSER_WAIT
            while time.time() < end and not (tab.chooser and tab.chooser["n"] > ui and tab.chooser.get("node")):
                time.sleep(0.05)
            with b.lock:
                chooser = tab.chooser if tab.chooser and tab.chooser["n"] > ui else None
            if not chooser or not chooser.get("node"):
                raise BrowserError(f"{label} is no file input, and clicking it opened no file chooser: give the files to "
                                   "the page's file input -- with no `ref`, the page's only one, even hidden")
            node = chooser["node"]
        cdp.call("DOM.setFileInputFiles", {"files": paths, "backendNodeId": node}, tab.session)
        with b.lock:                                     # the file chooser it opened, answered
            answered = tab.chooser is not None and tab.chooser.get("node") == node
            if answered:
                tab.chooser = None
        if answered:
            b._publish()
        self._let_go(b)
        self._settle(b, tab)
        return _result(f"Gave {label} {len(paths)} file{'s' if len(paths) != 1 else ''}.")


BUTTONS = {"left": 1, "right": 2, "middle": 4}
#: The text of an element as shown, but for the controls in it (their words are not what it is about): a row's
#: "Invoice #4411 — $120.00", not "... Delete Remove". Part of SEEN_JS and LOOK_JS.
WORDS_JS = r"""
  const SKIP = "button, select, textarea, input, script, style, svg, [role=button], [aria-hidden=true]";
  const ROW = "tr, li, [role=row], [role=listitem], [role=option], [role=article], article";
  const words = (e) => {
    const out = [], w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const p = n.parentElement, x = p && p.closest(SKIP);
      if (!p || (x && x !== e && e.contains(x)) || (p.checkVisibility && !p.checkVisibility())) continue;
      out.push(n.data);
    }
    return out.join(" ").replace(/\s+/g, " ").trim();
  };"""
#: On the element an action is on, the elements its checks were of its arguments: whether it is a password field,
#: and what it is in -- the smallest of those holding it, else the row, list item or card nearest around it.
SEEN_JS = r"""function (...checked) {
  const t = this;""" + WORDS_JS + r"""
  const own = (t.innerText || "").replace(/\s+/g, " ").trim();
  const about = (e) => { let s = words(e); if (own && s.includes(own)) s = s.replace(own, " ").replace(/\s+/g, " ").trim();
                         return s.length <= 200 ? s : ""; };
  const pw = t instanceof HTMLInputElement && t.type === "password";
  const holding = checked.filter((e) => e && e.nodeType === 1 && e !== t && e.contains(t))
    .sort((a, b) => (a.contains(b) ? 1 : b.contains(a) ? -1 : 0));
  for (const e of holding) { const s = about(e); if (s) return { pw, within: s }; }
  const row = t.parentElement && t.parentElement.closest(ROW);
  return { pw, within: row ? about(row) : "" };
}"""
#: A block's box by what it holds -- a row, a list item: its text and controls, not its whole width -- from its own
#: corner, [x, y, width, height]; null for an element not a block (a button: its box is what it shows).
TIGHT_JS = r"""function () {
  if (!/^(block|list-item|flex|grid|table|table-row|flow-root)$/.test(getComputedStyle(this).display)) return null;
  const b = this.getBoundingClientRect(), r = document.createRange();
  r.selectNodeContents(this);
  const c = r.getBoundingClientRect();
  const x = Math.max(b.left, c.left), y = Math.max(b.top, c.top), x2 = Math.min(b.right, c.right), y2 = Math.min(b.bottom, c.bottom);
  return c.width && c.height && x2 > x && y2 > y ? [x - b.left, y - b.top, x2 - x, y2 - y] : null;
}"""
#: On the element a check that failed was of (the action's element its argument, if one): what it reads now, but for
#: its controls -- never a field's value -- and whether it holds that element, is it, and is a row or card.
LOOK_JS = r"""function (t) {
  const e = this;""" + WORDS_JS + r"""
  const now = words(e) || (e.innerText || "").replace(/\s+/g, " ").trim();
  return { now: now.slice(0, 300), same: !!t && t === e, holds: !!t && t !== e && e.contains(t),
           kind: e.matches("tr, li, [role=row], [role=listitem], [role=option]") ? "row"
               : e.matches("article, [role=article]") ? "card" : "" };
}"""
CLEAR_JS = r"""function () {
  if (typeof this.select === 'function') return this.select(), !!this.value;
  if (this.isContentEditable) { const r = document.createRange(); r.selectNodeContents(this);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r); return !!this.textContent; }
  return false;
}"""
#: The caret at the end of a field's text (or an editable element's), nothing selected: what is typed then goes after.
END_JS = r"""function () {
  if (typeof this.value === 'string' && typeof this.setSelectionRange === 'function') {
    try { this.setSelectionRange(this.value.length, this.value.length); return; } catch (e) { /* email, number: none */ }
  }
  if (this.isContentEditable) { const r = document.createRange(); r.selectNodeContents(this); r.collapse(false);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
}"""
#: The file input `upload` gives files to, from the element the agent named (`Browsers._t_upload`): itself, the one a
#: label is for, the one inside it -- null for any other (a styled button: clicked, its page's file chooser answered).
FILE_INPUT_JS = r"""function () {
  const file = (e) => e && e.localName === 'input' && e.type === 'file' ? e : null;
  const inside = this.querySelectorAll ? [...this.querySelectorAll('input[type=file]')] : [];
  return file(this) || file(this.control) || file(this.closest && this.closest('label') && this.closest('label').control)
    || (inside.length === 1 ? inside[0] : null);
}"""
#: The page's one file input, shown or not: itself, else how many it has.
ONE_FILE_INPUT_JS = "(() => { const all = document.querySelectorAll('input[type=file]'); return all.length === 1 ? all[0] : all.length; })()"
#: What a drop-down is, to choose in it (`Browsers._t_select`): a <select>; a field one types into (a combobox's
#: input: its options filtered by the text); a list holding its options; or else an element opening them when clicked.
KIND_JS = r"""function () {
  if (this.localName === 'select') return 'select';
  if ((this.localName === 'input' && !/^(button|checkbox|radio|submit|reset|file|image|range|color)$/.test(this.type))
      || this.localName === 'textarea' || this.isContentEditable) return 'editable';
  if (this.matches('[role=listbox], [role=menu], [role=tree], [role=radiogroup], [role=grid]')) return 'list';
  return 'opener';
}"""
#: The options a drop-down shows (`Browsers._options`): those in the popup it names (aria-controls, aria-owns) -- there
#: only -- else inside it, else anywhere on the page; shown, and not hidden from the user. Their texts; `elements`:
#: themselves.
OPTIONS_JS = r"""function (elements) {
  const ROLES = '[role=option], [role=menuitem], [role=menuitemradio], [role=menuitemcheckbox], [role=treeitem]';
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0
    && (!e.checkVisibility || e.checkVisibility({visibilityProperty: true})) && !e.closest('[aria-hidden=true]'); };
  const of = (scope) => scope.flatMap((s) => [...(s.matches(ROLES) ? [s] : []), ...s.querySelectorAll(ROLES)]).filter(shown);
  const ids = ((this.getAttribute('aria-controls') || '') + ' ' + (this.getAttribute('aria-owns') || '')).split(/\s+/).filter(Boolean);
  const named = ids.map((id) => document.getElementById(id)).filter(Boolean);
  let found = named.length ? of(named) : of([this]);         // its own popup, named: there only
  if (!found.length && !named.length) found = of([document.documentElement]);
  return elements ? found : found.map((e) => (e.innerText || e.textContent || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim());
}"""
SELECT_JS = r"""function (values) {
  if (this.localName !== 'select') return 'not a <select>';
  const chosen = [];
  for (const o of this.options) {
    const on = values.includes(o.value) || values.includes(o.label) || values.includes(o.text.trim());
    if (on) chosen.push(o.label || o.value);
    if (this.multiple) o.selected = on; else if (on && !chosen.slice(1).length) o.selected = true;
  }
  if (!chosen.length) return 'no option ' + JSON.stringify(values) + ': it has ' + JSON.stringify([...this.options].map((o) => o.label || o.value).slice(0, 30));
  this.dispatchEvent(new Event('input', { bubbles: true })); this.dispatchEvent(new Event('change', { bubbles: true }));
  return chosen;
}"""


def _mods(names) -> int:
    return sum({1: 1, 2: 2, 4: 4, 8: 8}.get(MODIFIERS.get(str(n).lower(), 0), 0) for n in (names or []))


def _press(cdp: Cdp, tab: Tab, combo: str) -> None:
    """A key, or a combination ("Meta+a", "Shift+Tab"), pressed and let go."""
    parts = [p for p in re.split(r"\+(?!$)", combo.strip()) if p]
    if not parts:
        raise BrowserError("which key?")
    *held, key = parts
    mods = 0
    for m in held:
        if m.lower() not in MODIFIERS:
            raise BrowserError(f"no modifier {m}: one of Alt, Control, Meta, Shift")
        mods |= MODIFIERS[m.lower()]
    mods = _for_chrome(mods)
    if key in ("Space", "space"):
        key = " "
    if key not in KEYS and len(key) != 1:
        found = next((k for k in KEYS if k.lower() == key.lower()), None)
        if found is None:
            raise BrowserError(f"no key {key}")
        key = found
    code, vk = KEYS.get(key, (None, 0))
    if len(key) == 1:
        up = key.upper()
        code = code or (f"Key{up}" if up.isalpha() else f"Digit{key}" if key.isdigit() else "")
        vk = vk or (ord(up) if up.isalnum() else 0)
    if mods & 8 and len(key) == 1:
        key = key.upper()
    e = {"key": key, "code": code or "", "keyCode": vk}
    for down in (True, False):
        p = _key_event(e, down, mods)
        if p is not None:
            cdp.call("Input.dispatchKeyEvent", p, tab.session, until=lambda: tab.dialog is not None)
            if tab.dialog:
                return


SKIP_ROLES = {"generic", "none", "presentation", "InlineTextBox", "LineBreak", "LayoutTable", "LayoutTableRow",
              "LayoutTableCell", "group", "LabelText", "MenuListPopup"}
FIELDS = {"textbox", "searchbox", "combobox", "spinbutton", "slider"}   # their text is their value, said once
STATES = ("checked", "selected", "expanded", "pressed", "disabled", "required", "focused", "invalid", "readonly",
          "level", "modal", "multiselectable")


def _outline(nodes: list, ref: Callable[[int], str], start: Optional[int] = None) -> List[str]:
    """Chrome's accessibility tree as an outline: one line per element worth naming (its role, name, value and state,
    and a ref), the text of the page as text lines; nameless wrappers and what Chrome ignores left out, their insides
    kept."""
    return ["  " * depth + text for _, depth, text, _ in _entries(nodes, ref, start)]


def _entries(nodes: list, ref: Callable[[int], str], start: Optional[int] = None) -> List[Tuple[str, int, str, str]]:
    """The outline's lines (`_outline`), each (its key, its depth, its text, its parent's key): the key its element's
    node (its backend node: a ref's too), so what the agent saw is compared with the page now element by element
    (`Browsers._changes`)."""
    by_id = {n["nodeId"]: n for n in nodes if "nodeId" in n}
    root = None
    if start is not None:
        root = next((n for n in nodes if n.get("backendDOMNodeId") == start), None)
        if root is None:                                 # not on the page now: taken away, or hidden
            return []
    if root is None:
        root = next((n for n in nodes if not n.get("parentId")), nodes[0] if nodes else None)
    out: List[Tuple[str, int, str, str]] = []
    if root is None:
        return out

    def val(x):
        return (x or {}).get("value")

    def key(n: dict) -> str:
        return str(n["backendDOMNodeId"]) if n.get("backendDOMNodeId") else "ax" + str(n.get("nodeId"))

    def flat(n: dict) -> List[dict]:
        """The nodes shown in n's place: n, or -- a wrapper -- what it holds."""
        role, name = val(n.get("role")) or "", (val(n.get("name")) or "").strip()
        if n.get("ignored") or (role in SKIP_ROLES and not name) or role == "RootWebArea":
            return [x for c in n.get("childIds") or [] if c in by_id for x in flat(by_id[c])]
        return [n]

    def walk(n: dict, depth: int, parent_name: str, near: frozenset, parent: str) -> None:
        role, name = val(n.get("role")) or "", (val(n.get("name")) or "").strip()
        if role == "StaticText":
            text = " ".join(name.split())
            if text and text not in parent_name and text not in near:
                out.append((key(n), depth, f"- text: {json.dumps(text[:300], ensure_ascii=False)}", parent))
            return
        line = f"- {role}"
        if name:
            line += " " + json.dumps(" ".join(name.split())[:200], ensure_ascii=False)
        node = n.get("backendDOMNodeId")
        if node:
            line += f" [{ref(node)}]"
        props = {p["name"]: val(p.get("value")) for p in n.get("properties") or [] if "name" in p}
        states = [f"{k}={props[k]}" if k == "level" else k for k in STATES if props.get(k) not in (None, False, "false", "")]
        if states:
            line += " (" + ", ".join(states) + ")"
        v = val(n.get("value"))
        if v not in (None, "") and role not in ("link",):
            line += f": {json.dumps(str(v)[:200], ensure_ascii=False)}"
        out.append((key(n), depth, line, parent))
        if role not in FIELDS:
            shown = [x for c in n.get("childIds") or [] if c in by_id for x in flat(by_id[c])]
            names = frozenset(" ".join((val(x.get("name")) or "").split()) for x in shown if val(x.get("role")) != "StaticText")
            for k in shown:
                walk(k, depth + 1, name, names, key(n))

    shown = flat(root)
    names = frozenset(" ".join((val(x.get("name")) or "").split()) for x in shown if val(x.get("role")) != "StaticText")
    for k in shown:
        walk(k, 0, "", names, "")
    return out
