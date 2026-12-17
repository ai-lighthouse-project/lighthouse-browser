// The Browser's panel in its browser tests (browser.spec.ts): its actor and its instance in the test home, its panel
// and its stream, scripted -- the test home has no Browser, nor a Chrome to run one. Lighthouse's helpers (./lighthouse: the
// test home, `test` with its checks, a panel's faked connection) are linked in by playwright.config.ts.
import type { FrameLocator, Page, Request, Route } from "@playwright/test";
import { appOrigin, appsListedAs, fakePanelSocket, pageHomeAs } from "./lighthouse/test";
import { CLAUDE, GATHERER, openActor } from "./lighthouse/home";
import { appItem, inTask, treeAs } from "./lighthouse/tree";

export const KEY = "0123456789abcdef";

/** Whether `url` is the Browser's panel asking its backend for `what` (lighthouse.request, lighthouse.stream: /api/<what>,
 * the instance in its query) -- any of its requests, `what` left out. */
const asked = (url: URL, what?: string): boolean =>
  url.origin === appOrigin("browser") &&
  (what === undefined ? url.pathname.startsWith("/api/") : url.pathname === `/api/${what}`) &&
  url.searchParams.get("instance") === KEY;

/** Its panel's request of its backend for `what` (backend.py's routes) answered by `answer` (routes added later are
 * tried first). */
export const answer = (page: Page, what: string, answer: (route: Route, request: Request) => unknown) =>
  page.route((url) => asked(url, what), (route) => answer(route, route.request()));

/** The task the Browser and its actor are in: task:99, at the test home's group's top. */
const TASK = 99;

/** The test home's Claude Code actor (CLAUDE) as a Browser's (its session's `role`), the Browser an instance of the
 * app attached to it, the two one task (TASK, as the platform keeps an app and the agent it started) -- in the list's
 * tree, where the page reads it (Lighthouse's shipped treeAs: the home, and its group's apps.list, which carries the tree
 * too); the home held still from its first, so the platform's own does not replace this one. Every request of its
 * panel's to its backend answered {} unless a test says otherwise (`answer`). */
export async function browserActors(page: Page) {
  let channel = "";
  await pageHomeAs(
    page,
    (home) => {
      for (const a of home.gatherers.find((g: { name: string }) => g.name === GATHERER).agents)
        if (a.harness === "claude") {
          a.session = { ...(a.session || {}), role: JSON.stringify({ app: "browser", key: KEY }) };
          channel = a.channel;
        }
      return home;
    },
    { still: true },
  );
  await appsListedAs(page, (got, group) => {
    if (group === undefined) return got;
    got.instances.push({ id: KEY, app: "browser", gatherer: GATHERER, folder: "/work", title: "work", data: {} });
    got.attached[KEY] = [channel];
    return got;
  });
  await treeAs(page, (tree) => inTask(tree, TASK, [channel, appItem(KEY)]));
  await page.route(
    (url) => asked(url),
    (route) => route.fulfill({ json: {} }),
  );
  await fakePanelSocket(page, KEY);
}

/** The Browser's actor shown -- its row a task's, with its Browser -- the pointer then off the list, so the task's card
 * (live while hovered) does not lie over the panel. */
export async function openOwn(page: Page) {
  await openActor(page, CLAUDE);
  await page.mouse.move(0, 0);
}
/** The Browser's panel: its frame, on the app's own origin, above the actor. */
export const panel = (page: Page): FrameLocator => page.frameLocator("#top-row .app-pane[data-app=browser] iframe");

/** One frame of the Browser's stream (Response.stream, as lighthouse_app's frames.py frames it): its head's length and its
 * data's length (4 bytes each; 0xFFFFFFFF: no data), its head (JSON), its data. */
function message(head: object, data: Uint8Array | null = null): Buffer {
  const h = Buffer.from(JSON.stringify(head));
  const n = data ? data.length : 0;
  const out = Buffer.alloc(8 + h.length + n);
  out.writeUInt32BE(h.length, 0);
  out.writeUInt32BE(data ? n : 0xffffffff, 4);
  h.copy(out, 8);
  if (data) Buffer.from(data).copy(out, 8 + h.length);
  return out;
}

/** The Browser's stream, as its backend sends it (backend.py's `stream`): joined again `retry` ms after it ends; a JPEG
 * frame (`frame`: base64, its bytes sent raw; "" none in it); then each state as core.py's `state` sends it. The body
 * of the stream's answer, as `route.fulfill` takes it. */
export const events = (states: object[], frame: string, retry = 150): Buffer =>
  Buffer.concat([
    message({ e: "retry", ms: retry }),
    message({ e: "frame", w: 800, h: 600 }, Buffer.from(frame, "base64")),
    ...states.map((s) =>
      message({
        e: "state",
        s: {
          tabs: [{ title: "Invoices", url: "https://example.com/invoices", loading: false }],
          active: 0,
          picks: [],
          acting: null,
          dialog: null,
          error: "",
          running: true,
          viewport: [800, 600],
          chrome: "own",
          allow: false,
          video: false,
          video_off: "",
          cursor: "",
          tip: null,
          popup: null,
          chooser: null,
          downloads: [],
          ...s,
        },
      }),
    ),
  ]);

/** The stream's answer: its frames (`events`), as the platform sends a backend's Response.stream. */
export const screen = (body: Buffer) => ({ status: 200, contentType: "application/vnd.lighthouse.frames", body });
