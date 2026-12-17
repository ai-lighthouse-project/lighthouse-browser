// The Browser's panel (panel/panel.js), above its actor: what the agent did on the page, said in a line under it
// (bwFeed) and outlined on it (bwOutline) -- from a Browser's stream, scripted here: the test home has no Browser, nor a
// Chrome to run one. The panel is the real one, served on the app's own origin, on the panel kit (Lighthouse.connect());
// its requests to its backend are the routes here.
import type { Page } from "@playwright/test";
import * as lighthouse from "./lighthouse/test";
import { appFrame, desktopApp, engine, expect, test } from "./lighthouse/test";
import { CODEX, NOW } from "./lighthouse/home";
import { KEY, answer, browserActors, events, openOwn, panel, screen } from "./browser-home";

// The apps' frames in one process in Chrome (Lighthouse's oneProcess): the pointer leaves the list (openOwn) from the
// Sidebar's frame -- the list, where Lighthouse draws it -- whose hover card, a popup over the page, Playwright's pointer
// does not otherwise put away (it carries no leave across processes): over the panel, it covers the Browser's page. A
// Lighthouse from before the Sidebar ships none, and needs none: its list is the page's own.
(lighthouse as { oneProcess?: () => void }).oneProcess?.();

const DELETE = [40, 60, 120, 30]; // where the agent's click was
const ROW = [30, 50, 400, 50]; // the row whose check failed
const NOW_BOX = [30, 200, 400, 50]; // where the clicked element is when hovered in the list (`where`)

type Action = { i: number; at: number; ok: boolean; text: string; box: number[] | null; detail: string };
const act = (i: number, ago: number, ok: boolean, text: string, box: number[] | null, detail = ""): Action => ({
  i,
  at: (NOW - ago) * 1000,
  ok,
  text,
  box,
  detail,
});
const OLD = act(1, 90, true, "Opened example.com/invoices", null);
const DONE = act(2, 2, true, 'Clicked "Delete" in "Invoice #4411"', DELETE);
const REFUSED = act(
  3,
  1,
  false,
  `Didn't click "Delete": its row now reads "Invoice #4413" (you clicked button "Sort by amount")`,
  ROW,
  "Not done: expect 1 is false: el.innerText.includes('#4411')",
);

test("what the agent did is said under the page and flashed on it; what it didn't, and why, in amber", async ({
  page,
}) => {
  const frame = await page.evaluate(() => {
    const c = document.createElement("canvas");
    [c.width, c.height] = [800, 600];
    const x = c.getContext("2d")!;
    x.fillStyle = "#fff";
    x.fillRect(0, 0, 800, 600);
    return c.toDataURL("image/jpeg").split(",")[1];
  });
  await browserActors(page);
  // joined with one action done before (listed, not flashed); then a click, as it is done and once done; then, joined
  // again, a click refused
  let joins = 0;
  let joinAgain = () => {};
  const joinedAgain = new Promise<void>((go) => (joinAgain = go)); // the second join held until the first's end is seen
  await answer(page, "stream", async (route) => {
    joins += 1;
    if (joins > 1) await joinedAgain;
    const states =
      joins === 1
        ? [
            { actions: [OLD] },
            { actions: [OLD], acting: { label: 'Clicking "Delete"', box: DELETE } },
            { actions: [OLD, DONE] },
          ]
        : [{ actions: [OLD, DONE, REFUSED] }];
    return route.fulfill(screen(events(states, frame, 1500)));
  });
  const asked: number[] = [];
  await answer(page, "where", async (route) => {
    asked.push(route.request().postDataJSON().i);
    await route.fulfill({ json: { box: NOW_BOX } });
  });
  await openOwn(page);

  const feed = panel(page).locator(".bw-feed"),
    line = feed.locator(".line"),
    outline = panel(page).locator(".bw-stage .acting");
  // the click: said in the past tense, the element it was on flashed where it was, then fading
  await expect(line.locator(".tx")).toHaveText(DONE.text);
  await expect(line.locator(".tm")).toHaveText("2s ago");
  joinAgain();
  // then the refusal, joined again: amber, the row whose check failed outlined, what the agent was told on hover
  await expect(line.locator(".tx")).toHaveText(REFUSED.text);
  await expect(feed).toHaveClass(/\bno\b/);
  await expect(outline).toHaveClass(/\bno\b/);
  await expect(outline).toHaveCSS("left", `${ROW[0] - 3}px`);
  await expect(line).toHaveAttribute("title", new RegExp("What the agent was told:\\nNot done: expect 1 is false"));
  // gone after its fade
  await expect(outline).toBeHidden({ timeout: 5000 });
  // the line opens to the last ones, the latest first; one hovered, outlined where its element is now
  await line.click();
  const items = feed.locator(".list li");
  await expect(items.locator(".tx")).toHaveText([REFUSED.text, DONE.text, OLD.text]);
  await expect(items.first()).toHaveClass(/\bno\b/);
  await items.nth(1).hover();
  await expect.poll(() => asked).toEqual([2]);
  await expect(outline).toBeVisible();
  await expect(outline).toHaveClass(/\bhover\b/);
  await expect(outline).toHaveCSS("top", `${NOW_BOX[1] - 3}px`);
  // the user scrolling the page: the outline is no longer where its element is
  await panel(page)
    .locator(".bw-stage")
    .hover({ position: { x: 300, y: 100 } });
  await page.mouse.wheel(0, 200);
  await expect(outline).toBeHidden();
  // Esc closes the list
  await line.focus();
  await page.keyboard.press("Escape");
  await expect(feed.locator(".list")).toBeHidden();
  await expect(line).toHaveAttribute("aria-expanded", "false");
});

test("the first action done is flashed: an outline drawn as the agent acts, then flashed in place", async ({
  page,
}) => {
  await browserActors(page);
  // the click under way, held there until the test lets it end
  let ended = false;
  await answer(page, "stream", (route) =>
    route.fulfill(
      screen(
        events(
          ended
            ? [{ actions: [DONE] }]
            : [{ actions: [] }, { actions: [], acting: { label: 'Clicking "Delete"', box: DELETE } }],
          "",
        ),
      ),
    ),
  );
  await openOwn(page);
  const line = panel(page).locator(".bw-feed .line"),
    outline = panel(page).locator(".bw-stage .acting");
  await expect(line.locator(".tx")).toHaveText('Clicking "Delete"…');
  await expect(panel(page).locator(".bw-feed")).toHaveClass(/\bdoing\b/);
  await expect(outline).toHaveClass(/\bdoing\b/);
  await expect(outline).toHaveCSS("left", `${DELETE[0] - 3}px`);
  ended = true;
  await expect(line.locator(".tx")).toHaveText(DONE.text);
  await expect(outline).toHaveClass(/\bdone\b/);
  await expect(outline).toHaveCSS("left", `${DELETE[0] - 3}px`);
});

test("before the agent has acted the line says so, and does not open", async ({ page }) => {
  await browserActors(page);
  await answer(page, "stream", (route) => route.fulfill(screen(events([{ actions: [] }], ""))));
  await openOwn(page);
  const line = panel(page).locator(".bw-feed .line");
  await expect(line.locator(".tx")).toHaveText("No agent actions yet");
  await expect(line).toBeDisabled();
});

test("an action done while the view was away is listed when it comes back, not flashed", async ({ page }) => {
  await browserActors(page);
  let joins = 0;
  await answer(page, "stream", (route) => {
    joins += 1;
    const actions = joins === 1 ? [] : [act(4, 30, true, 'Clicked "Archive"', DELETE)];
    return route.fulfill(screen(events([{ actions }], "")));
  });
  await openOwn(page);
  const line = panel(page).locator(".bw-feed .line");
  await expect(line.locator(".tx")).toHaveText('Clicked "Archive"');
  await expect(line.locator(".tm")).toHaveText("30s ago");
  await expect(panel(page).locator(".bw-stage .acting")).toBeHidden({ timeout: 500 }); // a flash would last 3 s
});

test("an action shown coming: the agent's pointer moves to it, Next is said, and Esc or Stop stops it", async ({
  page,
}) => {
  await browserActors(page);
  const coming = { label: 'Clicking "Delete"', box: DELETE, tool: "click" };
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ actions: [OLD] }, { actions: [OLD], next: coming, playing: true }], "", 60000))),
  );
  const stops: number[] = [],
    keys: string[] = [];
  await answer(page, "stop", async (route) => {
    stops.push(Date.now());
    await route.fulfill({ json: {} });
  });
  await answer(page, "input", async (route) => {
    for (const e of route.request().postDataJSON().events || []) if (e.type === "key") keys.push(e.key);
    await route.fulfill({ json: {} });
  });
  await openOwn(page);
  const feed = panel(page).locator(".bw-feed"),
    outline = panel(page).locator(".bw-stage .acting"),
    pointer = panel(page).locator(".bw-stage .agent-pointer");
  await expect(feed.locator(".line .tx")).toHaveText('Next: Clicking "Delete"…');
  await expect(outline).toHaveClass(/\bnext\b/);
  await expect(outline).toHaveCSS("left", `${DELETE[0] - 3}px`);
  await expect(pointer.locator("svg")).toBeVisible(); // (the pointer itself: a point, of no size)
  // glided to the middle of what it is about to click
  await expect(pointer).toHaveCSS(
    "transform",
    `matrix(1, 0, 0, 1, ${DELETE[0] + DELETE[2] / 2}, ${DELETE[1] + DELETE[3] / 2})`,
  );
  const stop = feed.locator(".stop");
  await expect(stop).toBeVisible();
  // Esc on the page stops the agent, and is not the page's
  await panel(page).locator(".bw-stage").focus();
  await page.keyboard.press("Escape");
  await expect.poll(() => stops.length).toBe(1);
  await stop.click();
  await expect.poll(() => stops.length).toBe(2);
  await page.waitForTimeout(300);
  expect(keys).toEqual([]);
});

test("stopped: the line says the agent waits for the user's message, and Esc is the page's again", async ({ page }) => {
  await browserActors(page);
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ actions: [DONE], halted: true }], "", 60000))),
  );
  const keys: string[] = [];
  await answer(page, "input", async (route) => {
    for (const e of route.request().postDataJSON().events || []) if (e.type === "key") keys.push(e.key);
    await route.fulfill({ json: {} });
  });
  await openOwn(page);
  const feed = panel(page).locator(".bw-feed");
  await expect(feed.locator(".line .tx")).toHaveText("Agent stopped until your next message");
  await expect(feed).toHaveClass(/\bhalted\b/);
  await expect(feed.locator(".stop")).toBeHidden();
  await panel(page).locator(".bw-stage").focus();
  await page.keyboard.press("Escape");
  await expect.poll(() => keys).toContain("Escape");
});

test("the page says whether it shows the view: when it joins, and as its tab is hidden or shown", async ({ page }) => {
  await browserActors(page);
  const joined: string[] = [],
    watched: { page: string; visible: boolean }[] = [];
  await answer(page, "stream", (route) => {
    joined.push(route.request().url());
    return route.fulfill(screen(events([{ actions: [] }], "", 60000)));
  });
  await answer(page, "watch", async (route) => {
    watched.push(route.request().postDataJSON());
    await route.fulfill({ json: {} });
  });
  await openOwn(page);
  await expect.poll(() => joined.length).toBe(1);
  const id = new URL(joined[0]).searchParams.get("page");
  expect(id).toBeTruthy();
  expect(new URL(joined[0]).searchParams.get("hidden")).toBeNull();
  const frame = appFrame(page, "browser")!;
  await frame.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(() => watched.at(-1)).toEqual({ page: id, visible: false }); // (its frame coming into sight: said too)
});

// Each action that acts outside the page, held coming: what the view points at
const CUES: { name: string; next: object; check: (page: Page) => Promise<void> }[] = [
  {
    name: "opening a page fills the address bar with the address, lit",
    next: { label: "Opening ballotpedia.org", box: null, tool: "navigate", cue: { url: "https://ballotpedia.org/" } },
    check: async (page) => {
      const addr = panel(page).locator(".bw-bar .omni input");
      await expect(addr).toHaveClass(/\bcoming\b/);
      await expect(addr).toHaveValue("https://ballotpedia.org/");
    },
  },
  {
    name: "going back lights Back",
    next: { label: "Going back", box: null, tool: "back", cue: {} },
    check: async (page) => {
      await expect(panel(page).locator(".bw-bar button[aria-label=Back]")).toHaveClass(/\bcoming\b/);
      await expect(panel(page).locator(".bw-bar button[aria-label=Reload]")).not.toHaveClass(/\bcoming\b/);
    },
  },
  {
    name: "a key pressed on the page as a whole shows as a key cap",
    next: { label: "Pressing Enter", box: null, tool: "press", cue: { key: "Enter" } },
    check: async (page) => {
      await expect(panel(page).locator(".bw-stage .keycap")).toBeVisible();
      await expect(panel(page).locator(".bw-stage .keycap")).toHaveText("Enter");
    },
  },
  {
    name: "a scroll of the whole page shows an arrow its way",
    next: { label: "Scrolling up", box: null, tool: "scroll", cue: { direction: "up" } },
    check: async (page) => {
      await expect(panel(page).locator(".bw-stage .scroll-cue")).toBeVisible();
      await expect(panel(page).locator(".bw-stage .scroll-cue")).toHaveAttribute("data-dir", "up");
    },
  },
];
for (const c of CUES)
  test(`shown coming: ${c.name}`, async ({ page }) => {
    await browserActors(page);
    await answer(page, "stream", (route) =>
      route.fulfill(screen(events([{ actions: [OLD], next: c.next }], "", 60000))),
    );
    await openOwn(page);
    await expect(panel(page).locator(".bw-feed .line .tx")).toHaveText(`Next: ${(c.next as { label: string }).label}…`);
    await c.check(page);
  });

test("the agent looking at the page is said in the line, a moment, however quick", async ({ page }) => {
  await browserActors(page);
  let joins = 0;
  await answer(page, "stream", (route) => {
    joins += 1;
    const states =
      joins === 1
        ? [
            { actions: [OLD], reading: "Looking at the page" },
            { actions: [OLD], reading: "" },
          ]
        : [{ actions: [OLD] }];
    return route.fulfill(screen(events(states, "", 60000)));
  });
  await openOwn(page);
  const tx = panel(page).locator(".bw-feed .line .tx");
  await expect(tx).toHaveText("Looking at the page…");
  await expect(panel(page).locator(".bw-feed")).toHaveClass(/\breading\b/);
  await expect(tx).toHaveText(OLD.text); // then the latest action again
});

test("in the desktop app the page's own native page is placed over the panel's screen, a still picture while covered", async ({
  page,
}) => {
  // the desktop app, played here by Lighthouse's helper: where the page asks its pages placed, its stills
  const desktop = await desktopApp(page);
  await browserActors(page);
  const tab = { title: "Invoices", url: "https://example.com/invoices", loading: false, target: "T1" };
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ actions: [], tabs: [tab] }], "", 60000))),
  );
  const joined: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.pathname === "/api/stream" && url.searchParams.get("instance") === KEY) joined.push(r.url());
  });
  await openOwn(page);
  const stage = panel(page).locator(".bw-stage");
  await expect(stage).toBeVisible();
  const last = async () => (await desktop.stages())[0] || null;
  await expect.poll(async () => (await last())?.target).toBe("T1");
  expect(new URL(joined[0]).searchParams.get("native")).toBe("1"); // its stream sends it no screen
  const box = (await stage.boundingBox())!;
  const placed = (await last())!;
  expect([placed.app, placed.key, placed.covered]).toEqual(["browser", KEY, false]);
  expect([placed.x, placed.y, placed.w, placed.h].map(Math.round)).toEqual(
    [box.x, box.y, box.width, box.height].map(Math.round),
  );
  // something of the platform's over it: covered, and the still picture the app sends drawn in the panel's screen
  await page.evaluate(() => {
    const d = document.createElement("div");
    d.id = "over";
    d.style.cssText = "position:fixed;inset:0;z-index:99999";
    document.body.append(d);
  });
  await expect.poll(async () => (await last())?.covered).toBe(true);
  const url = await page.evaluate(() => {
    const c = document.createElement("canvas");
    [c.width, c.height] = [4, 4];
    return c.toDataURL("image/png");
  });
  await desktop.still("T1", url);
  await expect(stage.locator(":scope > img")).toHaveAttribute("src", url);
  await expect.poll(() => desktop.drawn()).toEqual(["T1"]);
  await page.evaluate(() => document.getElementById("over")!.remove());
  await expect.poll(async () => (await last())?.covered).toBe(false);
});

test("the address bar suggests pages opened before: Down to one puts it in the box, Enter or a click opens it, x or Shift+Delete forgets it", async ({
  page,
}) => {
  await browserActors(page);
  await answer(page, "stream", (route) => route.fulfill(screen(events([{}], "", 60_000))));
  const PAGES = [
    { url: "https://github.com/", title: "GitHub" },
    { url: "https://github.com/acme/widgets/pulls", title: "Pull requests" },
    { url: "https://gitlab.com/", title: "" },
  ];
  const asked: string[] = [],
    forgot: string[] = [],
    opened: string[] = [];
  await answer(page, "visited", async (route) => {
    if (route.request().method() === "POST") {
      forgot.push(route.request().postDataJSON().forget);
      return route.fulfill({ json: {} });
    }
    asked.push(new URL(route.request().url()).searchParams.get("q") || "");
    await route.fulfill({ json: { pages: PAGES.filter((p) => !forgot.includes(p.url)) } });
  });
  await answer(page, "nav", async (route) => {
    opened.push(route.request().postDataJSON().url);
    await route.fulfill({ json: { done: "" } });
  });
  await openOwn(page);
  const p = panel(page),
    addr = p.getByRole("combobox", { name: "Address" }),
    list = p.locator(".bw-menu.hist"),
    rows = list.locator(".row");
  await expect(addr).toHaveValue("https://example.com/invoices");
  await addr.click();
  await addr.press("ControlOrMeta+a");
  await addr.pressSequentially("git");
  await expect.poll(() => asked.at(-1)).toBe("git");
  // each its address as typed (no scheme, "www." or end slash), then its title, dimmer
  await expect(rows.locator(".u")).toHaveText(["github.com", "github.com/acme/widgets/pulls", "gitlab.com"]);
  await expect(rows.locator(".tt")).toHaveText(["GitHub", "Pull requests"]);
  await expect(addr).toHaveAttribute("aria-expanded", "true");
  // Down to one: the box has its address; Up past the first: what was typed again
  await addr.press("ArrowDown");
  await addr.press("ArrowDown");
  await expect(rows.nth(1)).toHaveClass(/\bon\b/);
  await expect(addr).toHaveValue(PAGES[1].url);
  await expect(addr).toHaveAttribute("aria-activedescendant", "bw-hist-1");
  await addr.press("ArrowUp");
  await addr.press("ArrowUp");
  await expect(addr).toHaveValue("git");
  // Esc closes them, what was typed kept; Down opens them again
  await addr.press("ArrowDown");
  await addr.press("Escape");
  await expect(list).toBeHidden();
  await expect(addr).toHaveValue("git");
  await addr.press("ArrowDown");
  await expect(rows).toHaveCount(3);
  // Shift+Delete on the one picked forgets it: the next takes its place, in the box too
  await addr.press("ArrowDown");
  await addr.press("Shift+Delete");
  await expect.poll(() => forgot).toEqual([PAGES[0].url]);
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toHaveClass(/\bon\b/);
  await expect(addr).toHaveValue(PAGES[1].url);
  // its x forgets one too, the box keeping the focus
  await rows.nth(1).hover();
  await rows.nth(1).locator(".x").click();
  await expect.poll(() => forgot).toEqual([PAGES[0].url, PAGES[2].url]);
  await expect(rows).toHaveCount(1);
  await expect(addr).toBeFocused();
  // Enter opens the one picked, and closes them
  await addr.press("Enter");
  await expect.poll(() => opened).toEqual([PAGES[1].url]);
  await expect(list).toBeHidden();
  // a click on one opens it
  await addr.click();
  await addr.fill("wid");
  await expect(rows).toHaveCount(1);
  await rows.first().click();
  await expect.poll(() => opened).toEqual([PAGES[1].url, PAGES[1].url]);
  await expect(list).toBeHidden();
  // lines pasted run together with a space, as in Chrome's address bar (a text box drops the breaks); Enter sends
  // them as typed, for the Browser to search for -- but in Firefox, which gives a page's own paste event an empty
  // clipboard (SYNTHETIC_PASTE), so a test can't paste there
  if (engine() === "firefox") return;
  await addr.fill("");
  await addr.evaluate((box) => {
    const d = new DataTransfer();
    d.setData("text/plain", "  τ²-Bench: Evaluating\r\nConversational Agents\n");
    box.dispatchEvent(new ClipboardEvent("paste", { clipboardData: d, bubbles: true, cancelable: true }));
  });
  await expect(addr).toHaveValue("τ²-Bench: Evaluating Conversational Agents");
  await addr.press("Enter");
  await expect.poll(() => opened.at(-1)).toBe("τ²-Bench: Evaluating Conversational Agents");
});

/** A download as the Browser's state lists it (core.py's `_downloads_shown`): done two minutes ago, seen, the user's. */
const download = (n: number, over: object = {}) => ({
  n,
  name: `file${n}.pdf`,
  path: `/data/downloads/file${n}.pdf`,
  site: "example.com",
  by: "user",
  state: "done",
  received: 60_000,
  total: 60_000,
  started: NOW - 125,
  ended: NOW - 120,
  seen: 1,
  gone: false,
  ...over,
});

test("its downloads: a button once there is one, its list under it newest first, and what each one can do", async ({
  page,
}) => {
  await browserActors(page);
  let joins = 0;
  await answer(page, "stream", (route) => {
    joins += 1;
    const downloads =
      joins === 1
        ? []
        : [
            download(1, { name: "gone.pdf", gone: true }),
            download(2, { name: "report (2).pdf", path: "/data/downloads/report (2).pdf", by: "agent", seen: 0 }),
            download(3, { name: "data.zip", state: "running", received: 2_500_000, total: 10_000_000, ended: null, seen: 0 }),
            download(4, { name: "old.txt", state: "canceled", site: "files.example.org" }),
          ];
    return route.fulfill(screen(events([{ downloads }], "", joins === 1 ? 300 : 60_000)));
  });
  const asked: object[] = [];
  await answer(page, "download", async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({ json: {} });
  });
  await openOwn(page);
  const p = panel(page),
    button = p.locator(".bw-bar .dl-btn");
  // none yet: no button; then one running and one done unseen -- its ring a quarter filled, its dot (for the one
  // unseen) left for once none runs: the ring says enough meanwhile
  await expect(p.locator(".bw-feed .line")).toBeVisible();
  await expect(button).toBeHidden();
  await expect(button).toBeVisible();
  await expect(button).toHaveAttribute("title", "Downloads: 1 running");
  await expect(button).toHaveClass(/\brunning\b/);
  await expect(button.locator(".dot")).not.toHaveAttribute("hidden");
  await expect(button.locator(".dot")).toBeHidden();
  await expect(button.locator(".arc")).toHaveAttribute("stroke-dashoffset", (2 * Math.PI * 13 * 0.75).toFixed(2));
  // its list: newest first, each its size or how far it got, its site, when, whose; opened, what ended is seen
  await button.click();
  const list = p.getByRole("dialog", { name: "Downloads" }),
    rows = list.locator(".row");
  await expect(rows.locator(".nm")).toHaveText(["old.txt", "data.zip", "report (2).pdf", "gone.pdf"]);
  await expect(rows.locator(".meta")).toHaveText([
    "Canceled · files.example.org · 2m ago · by you",
    "2.5 MB of 10.0 MB · example.com · by you",
    "60 KB · example.com · 2m ago · by the agent",
    "File deleted · example.com · 2m ago · by you",
  ]);
  await expect(rows.nth(1).locator(".bar i")).toHaveAttribute("style", /width: 25(\.0)?%/);
  await expect.poll(() => asked).toContainEqual({ action: "seen" });
  await expect(button.locator(".dot")).toHaveAttribute("hidden", "");
  // what each can do: one running canceled; one done shown in its folder; none for one canceled or deleted
  await expect(rows.nth(0).locator(".acts button")).toHaveCount(0);
  await expect(rows.nth(3).locator(".acts button")).toHaveCount(0);
  await expect(rows.nth(2).locator(".acts button")).toHaveText([/^Show in (Finder|folder)$/, "Open in Files", "Copy path"]);
  await rows.nth(1).getByRole("button", { name: "Cancel" }).click();
  await rows.nth(2).getByRole("button", { name: /^Show in/ }).click();
  await list.getByRole("button", { name: "Open downloads folder" }).click();
  await list.getByRole("button", { name: "Clear list" }).click();
  await expect
    .poll(() => asked.filter((a) => (a as { action: string }).action !== "seen"))
    .toEqual([{ action: "cancel", n: 3 }, { action: "reveal", n: 2 }, { action: "folder" }, { action: "clear" }]);
  // Esc puts it away, as the button again does
  await list.press("Escape");
  await expect(list).toBeHidden();
  await expect(button).toHaveAttribute("aria-expanded", "false");
  await button.click();
  await expect(list).toBeVisible();
  await button.click();
  await expect(list).toBeHidden();
});

test("in the desktop app the downloads list covers the native page -- its still picture under it -- and a click there closes it", async ({
  page,
}) => {
  const desktop = await desktopApp(page);
  await browserActors(page);
  const tab = { title: "Invoices", url: "https://example.com/invoices", loading: false, target: "T1" };
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ actions: [], tabs: [tab], downloads: [download(1)] }], "", 60000))),
  );
  await openOwn(page);
  const last = async () => (await desktop.stages())[0] || null;
  await expect.poll(async () => (await last())?.covered).toBe(false);
  const p = panel(page),
    list = p.getByRole("dialog", { name: "Downloads" });
  await p.locator(".bw-bar .dl-btn").click();
  await expect(list).toBeVisible();
  await expect.poll(async () => (await last())?.covered).toBe(true);
  await p.locator(".bw-stage .dl-shade").click({ position: { x: 40, y: 200 } });
  await expect(list).toBeHidden();
  await expect.poll(async () => (await last())?.covered).toBe(false);
});

test("what the agent waits for the user to do, or the page to show, is said under the bar, which tab, and the x stops it", async ({ page }) => {
  await browserActors(page);
  const waits = [
    { id: "w1", kind: "watch", says: "you tick I agree and click Create", tab: 1 },
    { id: "w2", kind: "watch", says: "you sign in", tab: 2 },
    { id: "w3", kind: "wait", says: "the API to be enabled", tab: 1 }, // the agent's background wait: nothing asked of the user
  ];
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ actions: [], watches: waits }], "", 60000))),
  );
  const asked: string[] = [];
  await answer(page, "unwatch", async (route) => {
    asked.push(route.request().postDataJSON().id);
    await route.fulfill({ json: { done: true } });
  });
  await openOwn(page);
  const rows = panel(page).locator(".bw-waits .wt");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toHaveText(/Waiting for you:\s*you tick I agree and click Create/);
  await expect(rows.nth(0).locator(".tb")).toHaveCount(0); // its tab is the one shown
  await expect(rows.nth(1).locator(".tb")).toHaveText("tab 2");
  await expect(rows.nth(2)).toHaveText(/Agent waits for:\s*the API to be enabled/);
  await rows.nth(1).getByRole("button", { name: "Stop waiting: you sign in" }).click();
  await rows.nth(2).getByRole("button", { name: "Stop waiting: the API to be enabled" }).click();
  await expect.poll(() => asked).toEqual(["w2", "w3"]);
});

test("design mode: its button turns it on, the changes not sent are listed under the page, undone by their x or sent to the agent", async ({
  page,
}) => {
  await browserActors(page);
  const design = {
    on: true,
    sent: 0,
    pending: [
      { id: "d1", label: 'button "Pay"', what: "padding-left: 12px → 30px" },
      { id: "d2", label: 'heading "Checkout"', what: 'text → "Check out"' },
    ],
  };
  await answer(page, "stream", (route) => route.fulfill(screen(events([{ actions: [], design }], "", 60000))));
  const asked: object[] = [];
  await answer(page, "design", async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({ json: design });
  });
  const sent: object[] = [];
  await answer(page, "send", async (route) => {
    sent.push(route.request().postDataJSON());
    await route.fulfill({ json: {} });
  });
  await openOwn(page);
  const button = panel(page).getByRole("button", { name: /^Design mode/ });
  await expect(button).toHaveAttribute("aria-pressed", "true");
  const row = panel(page).locator(".bw-design");
  await expect(row.locator(".pk")).toHaveCount(2);
  await expect(row.locator(".pk").nth(0)).toHaveText(/padding-left: 12px → 30px/);
  await row.getByRole("button", { name: 'Undo text → "Check out"' }).click();
  await row.getByRole("button", { name: "Send to agent" }).click();
  const picker = panel(page).getByRole("dialog", { name: "Send to agent" });
  await picker.getByRole("textbox").fill("Review the proposed changes.");
  await picker.getByRole("button", { name: new RegExp(CODEX, "i") }).click();
  await expect(picker).toBeHidden();
  await expect
    .poll(() => sent)
    .toEqual([
      {
        kind: "design",
        ids: ["d1", "d2"],
        channel: "019a1f2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b",
        text: "Review the proposed changes.",
      },
    ]);
  await row.getByRole("button", { name: "Undo all" }).click();
  await button.click(); // on: turned off
  await expect.poll(() => asked).toEqual([{ action: "undo", id: "d2" }, { action: "reset" }, { on: false }]);
});

test("picked items and screenshots use the same agent picker, with cancellation and retry", async ({ page }) => {
  await browserActors(page);
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ picks: [{ id: "p1", label: 'button "Pay"' }] }], "", 60000))),
  );
  const picked: object[] = [];
  await answer(page, "pick", async (route) => {
    picked.push(route.request().postDataJSON());
    await route.fulfill({ json: { id: "p2", label: "Invoices" } });
  });
  const sent: object[] = [];
  await answer(page, "send", async (route) => {
    const selection = route.request().postDataJSON();
    sent.push(selection);
    if (sent.length === 1) await route.fulfill({ status: 409, json: { error: "refused", message: "Agent is busy." } });
    else await route.fulfill({ json: {} });
  });
  await openOwn(page);
  const p = panel(page);
  const picker = p.getByRole("dialog", { name: "Send to agent" });
  const text = picker.getByRole("textbox");
  const recipient = picker.getByRole("button", { name: new RegExp(CODEX, "i") });
  await p.locator(".bw-picks").getByRole("button", { name: "Send to agent" }).click();
  await expect(picker).toContainText('button "Pay"');
  await text.press("Escape");
  await expect(picker).toBeHidden();
  expect(sent).toEqual([]);

  await p.getByRole("button", { name: "Screenshot: send to agent" }).click();
  await expect(picker).toContainText("Screenshot of Invoices");
  expect(picked).toEqual([{ screenshot: true }]);
  await text.fill("What is wrong with this page?");
  await recipient.click();
  await expect(picker.getByRole("alert")).toHaveText("Agent is busy.");
  await expect(text).toHaveValue("What is wrong with this page?");
  await recipient.click();
  await expect(picker).toBeHidden();
  expect(sent).toEqual(
    Array(2).fill({
      kind: "picks",
      ids: ["p2"],
      channel: "019a1f2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b",
      text: "What is wrong with this page?",
    }),
  );
});

test("design mode in a moment: Option-click asks for it, the row counts down and Cancel calls it off", async ({
  page,
}) => {
  await browserActors(page);
  const design = { on: false, sent: 0, in: 3, pending: [] };
  await answer(page, "stream", (route) => route.fulfill(screen(events([{ actions: [], design }], "", 60000))));
  const asked: object[] = [];
  await answer(page, "design", async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({ json: design });
  });
  await openOwn(page);
  const row = panel(page).locator(".bw-design");
  await expect(row).toHaveText(/Design mode in 3 s: hover what should stay open/);
  await row.getByRole("button", { name: "Cancel" }).click();
  await panel(page)
    .getByRole("button", { name: /^Design mode/ })
    .click({ modifiers: ["Alt"] });
  await expect.poll(() => asked).toEqual([{ action: "later" }, { action: "later" }]);
});

test("design mode off with nothing changed: no row under the page", async ({ page }) => {
  await browserActors(page);
  await answer(page, "stream", (route) =>
    route.fulfill(screen(events([{ actions: [], design: { on: false, sent: 0, pending: [] } }], "", 60000))),
  );
  await openOwn(page);
  await expect(panel(page).getByRole("button", { name: /^Design mode/ })).toHaveAttribute("aria-pressed", "false");
  await expect(panel(page).locator(".bw-design")).toBeHidden();
});

test("with no watch set, nothing is said under the bar", async ({ page }) => {
  await browserActors(page);
  await answer(page, "stream", (route) => route.fulfill(screen(events([{ actions: [] }], ""))));
  await openOwn(page);
  await expect(panel(page).locator(".bw-feed .line .tx")).toHaveText("No agent actions yet");
  await expect(panel(page).locator(".bw-waits")).toBeHidden();
});

test("a tab unloaded -- not shown for a while, its page closed to free what it held -- is dimmed in the strip, and says so", async ({
  page,
}) => {
  await browserActors(page);
  const tabs = [
    { title: "Invoices", url: "https://example.com/invoices", loading: false, target: "T1" },
    { title: "Docs", url: "https://example.com/docs", loading: false, target: "", unloaded: true },
  ];
  await answer(page, "stream", (route) => route.fulfill(screen(events([{ actions: [], tabs }], "", 60000))));
  await openOwn(page);
  const strip = panel(page).locator(".bw-tabs .t");
  await expect(strip).toHaveCount(2);
  await expect(strip.nth(0)).not.toHaveClass(/\bunloaded\b/);
  await expect(strip.nth(1)).toHaveClass(/\bunloaded\b/);
  await expect(strip.nth(1)).toHaveAttribute("title", /Unloaded to save memory: it loads again when shown/);
  await expect(strip.nth(1).locator(".nm")).toHaveCSS("opacity", "0.55");
});
