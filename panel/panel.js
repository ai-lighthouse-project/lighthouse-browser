// The Browser's panel: a Chrome tab the user and the agent attached to it use together -- its bar (back, forward,
// reload, the address, Pick, Area, its downloads, "⋯"), its tabs when it has more than one, and its screen, as Chrome casts it over
// the Browser's stream (`listen`), at the panel's own size (`resize`), the page laid out to it. In the desktop app the
// tab's own native page is laid over the screen instead (lighthouse.ui.nativePlace: `bwNative`): the stream sends no
// screen then. What the user does on the screen -- mouse, wheel, keys, a paste -- goes to the tab as Chrome's own input
// (`queue`); Cmd+C copies what the page has selected. Pick and Area leave a chip below the page, with a ref the
// Browser tools take. Picked elements, areas, screenshots and design changes can be sent with a message to a chosen agent.
// What the agent
// does is outlined on the screen and said in a line under it (`feed`), done or not; the element it acted on flashes,
// its outline fading over 3 s. While the panel is seen (`watch`), each action is first shown coming -- the agent's
// pointer moved to it, "Next: ..." -- a moment before it is done, and Esc, or Stop, stops it.
//
// It reaches the rest through the panel kit's `lighthouse` object (Lighthouse.connect(): the theme, its agent, a link handed
// to it, the native page), its backend's routes among them (lighthouse.request: `post`, `get`; lighthouse.stream: `listen`).
(async function () {
  "use strict";

  // ---------------------------------------------------------------- helpers (the platform page's own, small)
  const el = window.agKit.el;                       // the panels' kit (frontend/packages/kit/src/kit.js)
  const svgEl = (tag, attrs = {}) => {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    return n;
  };
  function strokeIcon(d, size = 15) {
    const svg = svgEl("svg", { viewBox: "0 0 16 16", width: size, height: size, "aria-hidden": "true", fill: "none", stroke: "currentColor",
      "stroke-width": 1.4, "stroke-linecap": "round", "stroke-linejoin": "round" });
    svg.append(svgEl("path", { d }));
    return svg;
  }
  const ICONS = {
    back: "M9.75 3.5 5.25 8l4.5 4.5",
    forward: "M6.25 3.5 10.75 8l-4.5 4.5",
    reload: "M13.25 8a5.25 5.25 0 1 1-1.54-3.71M13.25 2.5v3h-3",
    plus: "M8 3.25v9.5M3.25 8h9.5",
    pointer: "M3.25 2.25l9.5 4.6-4.05 1.35-1.7 4.3z",
    screenshot: "M2.5 5.5h2.6l1.1-2h3.6l1.1 2h2.6v7h-11zM10 9a2 2 0 1 1-4 0 2 2 0 0 1 4 0z",
    design: "M2.5 13.5l.6-3 7.4-7.4a1.4 1.4 0 0 1 2 0l.4.4a1.4 1.4 0 0 1 0 2l-7.4 7.4zM9.5 4.1l2.4 2.4",
    area: "M2.5 5V2.5H5M11 2.5h2.5V5M13.5 11v2.5H11M5 13.5H2.5V11M7 2.5h2M7 13.5h2M2.5 7v2M13.5 7v2",
    chevron: "M6 3.5 10.5 8 6 12.5",
    more: "M8 3.5h.01M8 8h.01M8 12.5h.01",
    stop: "M4.5 4.5l7 7M11.5 4.5l-7 7",
    close: "M5 5l6 6M11 5l-6 6",
    lock: "M4.5 7.5h7v5.5h-7zM6 7.5V5.5a2 2 0 0 1 4 0v2",
    warn: "M8 2.75 14 13H2zM8 6.5v3M8 11.25h.01",
    info: "M8 2.75a5.25 5.25 0 1 1 0 10.5 5.25 5.25 0 0 1 0-10.5zM8 7.25v3.5M8 5.25h.01",
    search: "M7 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM10 10l3 3",
    file: "M4.5 2.5h4.5l2.5 2.5v8.5h-7zM9 2.5V5h2.5",
    globe: "M8 2.5a5.5 5.5 0 1 1 0 11 5.5 5.5 0 0 1 0-11zM2.5 8h11M8 2.5c1.6 1.6 2.3 3.4 2.3 5.5S9.6 11.9 8 13.5M8 2.5C6.4 4.1 5.7 5.9 5.7 8s.7 3.9 2.3 5.5",
    sound: "M3 6.25h2l3-2.5v8.5l-3-2.5H3zM10.5 6a2.5 2.5 0 0 1 0 4M12 4.5a4.5 4.5 0 0 1 0 7",
    muted: "M3 6.25h2l3-2.5v8.5l-3-2.5H3zM10.5 6.5l3 3M13.5 6.5l-3 3",
    download: "M8 2.75v7M4.75 6.75 8 10l3.25-3.25M3.25 13.25h9.5",
  };
  const RING = 2 * Math.PI * 13;                     // the downloads button's ring's length (radius 13, in its 30 x 30)
  const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  const KEY = MAC ? "⌘" : "Ctrl+";
  const signature = (value) => JSON.stringify(value);
  const clock = (t) => t ? new Date(t * 1000).toLocaleString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "–";
  const ago = agKit.ago;                             // as the platform says it (the panels' kit)

  // ---------------------------------------------------------------- Lighthouse around it, and its backend
  const lighthouse = await Lighthouse.connect();
  const NATIVE = lighthouse.has("ui.nativePlace");          // in the desktop app: its native pages
  const PAGE = Math.random().toString(36).slice(2, 12);    // this panel, as its Browser knows it: whether it is seen
  // its backend's routes (backend.py): what it is asked, its JSON answer (a refusal: an Error, its message the backend's)
  const post = (what, body) => lighthouse.request(what, body || {});
  const get = (what, query) => lighthouse.request(what, null, { query });
  // a word of what went wrong, under the page a few seconds
  let sayTimer = 0;
  const sayEl = el("div", { class: "bw-say", role: "status", hidden: "" });
  function say(text) {
    sayEl.textContent = text;
    sayEl.hidden = false;
    clearTimeout(sayTimer);
    sayTimer = setTimeout(() => { sayEl.hidden = true; }, 6000);
  }
  const bwSay = () => (e) => say(`Browser: ${e.message}`);
  let crew = [];
  lighthouse.ui.actors((group) => { crew = group?.agents || []; });

  // ---------------------------------------------------------------- the view
  const b = { state: null, frameSize: [0, 0], mode: null, queue: [], sending: false, hovering: false, drag: null, sized: "",
              lastClick: { at: 0, x: 0, y: 0, n: 0 }, outlined: "", feedOpen: false, es: null, seenNow: true };
  const btn = (icon, label, onclick, extra = {}) => el("button", { type: "button", title: label, "aria-label": label, onclick, ...extra }, strokeIcon(icon, 16));
  // The bar, as Chrome's: Back, Forward, Reload (Stop while the page loads), the address box -- the site's
  // security before it, its host dark and the rest grey until clicked, its zoom after it -- Pick, Area and "⋯"; over
  // it the tabs (bwTabs), always, as Chrome's; under it the page's loading, a line filling (bwLoading).
  b.back = btn(ICONS.back, "Back", () => post("nav", { action: "back" }).catch(bwSay(b)), { title: `Back (${KEY}[)` });
  b.fwd = btn(ICONS.forward, "Forward", () => post("nav", { action: "forward" }).catch(bwSay(b)), { title: `Forward (${KEY}])` });
  b.reload = btn(ICONS.reload, "Reload", (ev) => post("nav", { action: b.loadingNow ? "stop" : ev.shiftKey ? "hard-reload" : "reload" })
    .catch(bwSay(b)), { title: `Reload (${KEY}R)` });
  b.newTab = el("button", { type: "button", class: "add", title: `New tab (${KEY}T)`,
    "aria-label": "New tab", onclick: () => bwNewTab(b) }, strokeIcon(ICONS.plus, 16));
  b.addr = el("input", { type: "text", spellcheck: "false", autocomplete: "off", "aria-label": "Address and search bar", placeholder: "Search Google or type a URL" });
  b.addrShown = el("div", { class: "shown", "aria-hidden": "true" });
  b.site = el("span", { class: "site" });
  b.zoomBadge = el("button", { type: "button", class: "zoom", hidden: "", onclick: () => bwZoom(b, 0) });
  const form = b.addrForm = el("form", { class: "omni" }, b.site, el("div", { class: "field" }, b.addr, b.addrShown), b.zoomBadge);
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const url = b.addr.value.trim();
    b.histClose?.();
    if (url) post("nav", { url }).then(() => b.stage.focus()).catch(bwSay(b));
  });
  b.addr.addEventListener("paste", (ev) => {     // lines pasted run together with a space, as in Chrome's address bar
    const text = ev.clipboardData?.getData("text/plain") || "";   // (a text box drops the breaks: "oneline two")
    if (!/[\r\n]/.test(text)) return;
    ev.preventDefault();
    b.addr.setRangeText(text.replace(/\s*[\r\n]+\s*/g, " ").trim(), b.addr.selectionStart, b.addr.selectionEnd, "end");
    b.addr.dispatchEvent(new Event("input", { bubbles: true }));
  });
  // a click into it picks the whole address, as Chrome's does (a drag picks what it covers); its keys too
  let clickedIn = false;
  b.addr.addEventListener("mousedown", () => { clickedIn = document.activeElement !== b.addr; });
  b.addr.addEventListener("mouseup", () => {
    if (clickedIn && b.addr.selectionStart === b.addr.selectionEnd) b.addr.select();
    clickedIn = false;
  });
  b.addr.addEventListener("focus", () => { if (!clickedIn) b.addr.select(); });
  b.addr.addEventListener("blur", () => bwAddr(b, b.addr.value));   // what was typed kept, as in Chrome, until the page moves on
  b.pickBtn = btn(ICONS.pointer, "Pick an element (Esc to cancel)", () => bwMode(b, bwModeOn(b) === "pick" ? null : "pick"), { "aria-pressed": "false" });
  b.areaBtn = btn(ICONS.area, "Pick an area by dragging over the page (Esc to cancel)", () => bwMode(b, bwModeOn(b) === "area" ? null : "area"), { "aria-pressed": "false" });
  b.screenshotBtn = btn(ICONS.screenshot, "Screenshot: send to agent", async () => {
    b.screenshotBtn.disabled = true;
    try {
      const shot = await post("pick", { screenshot: true });
      bwSend(b.screenshotBtn, "picks", [shot.id], `Screenshot of ${shot.label}`);
    } catch (e) { bwSay(b)(e); }
    finally { b.screenshotBtn.disabled = false; }
  }, { "aria-haspopup": "dialog" });
  // design mode (the backend's design.py): the page's look changed by hand, in the page itself, where it is all drawn
  // Option-click (Alt-click): on in 3 s, holding open what is hovered then -- a menu or card that opens on hover
  b.designBtn = btn(ICONS.design, "Design mode: edit the page's spacing, sizes, text and colors, then send the changes to the agent (Esc to leave). Option-click: on in 3 s, to hover a menu open first", () => {}, { "aria-pressed": "false" });
  b.designBtn.onclick = (ev) => {
    if (bwModeOn(b)) bwMode(b, null);
    post("design", ev.altKey ? { action: "later" } : { on: !b.state?.design?.on }).catch(bwSay(b));
  };
  b.moreBtn = btn(ICONS.more, "More", () => moreMenu(), { "aria-haspopup": "menu" });
  b.dlBtn = bwDownloadsButton(b);
  b.mine = el("span", { class: "mine", hidden: "", text: "Your Chrome",
    title: "Runs in your own Chrome, with your logins and history. The tab is hidden from Chrome's tab strip." });
  b.find = bwFindBar(b);
  b.loadLine = el("div", { class: "bw-load", "aria-hidden": "true" }, el("div"));
  b.bar = el("div", { class: "bw-bar" }, b.back, b.fwd, b.reload, form, b.find, b.mine, b.pickBtn, b.areaBtn, b.screenshotBtn, b.designBtn, el("span", { class: "sep" }),
    b.dlBtn, b.moreBtn, b.loadLine);
  b.tabList = el("div", { class: "list", role: "tablist", "aria-label": "Tabs" });
  b.tabs = el("div", { class: "bw-tabs" }, b.tabList, b.newTab);
  b.img = el("img", { alt: "" });
  b.cv = el("canvas", { class: "screen", hidden: "" });   // the screen as video, where it comes so (bwVideo)
  b.acting = el("div", { class: "acting", hidden: "" });
  b.acting.addEventListener("animationend", (ev) => { if (ev.animationName === "bw-fade") bwOutline(b, null); });
  b.agentPtr = el("div", { class: "agent-pointer", hidden: "", "aria-hidden": "true" }, (() => {
    const svg = svgEl("svg", { width: 20, height: 20, viewBox: "0 0 20 20" });
    svg.append(svgEl("path", { d: "M3 2 L3 16 L7 12.2 L9.6 18 L12.2 16.8 L9.7 11.2 L15 11 Z", fill: "#E8590C", stroke: "#fff",
      "stroke-width": "1.4", "stroke-linejoin": "round" }));
    return svg;
  })(), el("span", { class: "ripple" }));
  b.dragBox = el("div", { class: "drag", hidden: "" });
  b.hint = el("div", { class: "hint", hidden: "" });
  b.cover = el("div", { class: "cover" }, el("div", { text: "Opening the browser…" }));
  b.dialog = bwShield(el("div", { class: "dialog", hidden: "" }));   // (its input and buttons its own, not the page's)
  b.tip = el("div", { class: "tip", role: "tooltip", hidden: "" });
  b.chooser = bwShield(el("div", { class: "dialog chooser", hidden: "" }));
  b.stage = el("div", { class: "bw-stage", tabindex: "0", "aria-label": "Page" },
    b.img, b.cv, b.acting, b.agentPtr, b.keycap = el("kbd", { class: "keycap", hidden: "", "aria-hidden": "true" }),
    b.scrollCue = el("div", { class: "scroll-cue", hidden: "", "aria-hidden": "true" }),
    b.dragBox, b.hint, b.tip, b.dialog, b.chooser, b.cover);
  b.picks = el("div", { class: "bw-picks", "aria-label": "Picked in the browser", hidden: "" });
  b.design = el("div", { class: "bw-design", "aria-label": "Design changes", hidden: "" });
  b.waits = el("div", { class: "bw-waits", role: "status", "aria-label": "What the agent waits for you to do", hidden: "" });
  b.asks = el("div", { class: "bw-asks", role: "alert", "aria-label": "Sites agents ask to use", hidden: "" });
  b.feed = bwFeed(b);
  b.host = document.getElementById("app");
  b.host.append(b.tabs, b.bar, b.asks, b.waits, b.stage, b.picks, b.design, b.feed.root, sayEl);
  bwTabDrag(b);
  document.addEventListener("keydown", (ev) => {     // the Browser's keys while the panel has them, not the page
    if (!ev.defaultPrevented && !ev.target.closest?.(".bw-sheet") && bwKey(b, ev)) ev.preventDefault();
  });
  bwInput(b);
  // the user scrolling: an outline from before is no longer where its element is
  b.stage.addEventListener("wheel", () => { bwOutline(b, null); b.agentPtr.hidden = true; }, { passive: true, capture: true });
  b.stage.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !b.mode && bwStoppable(b)) {          // the agent's actions stopped, not the page's Esc
      ev.preventDefault();
      ev.stopImmediatePropagation();
      b.escTaken = true;                                             // (its keyup too)
      return bwStop(b);
    }
    if (BW_SCROLL_KEYS.has(ev.key)) { bwOutline(b, null); b.agentPtr.hidden = true; }
  }, { capture: true });
  b.stage.addEventListener("keyup", (ev) => {
    if (ev.key === "Escape" && b.escTaken) { b.escTaken = false; ev.preventDefault(); ev.stopImmediatePropagation(); }
  }, { capture: true });
  bwUi(b);
  bwHistory(b);
  new ResizeObserver(() => bwResize(b)).observe(b.stage);

  // The native page over the screen, in the desktop app (native_view): where the screen is, and whether something of
  // the panel's own is over it (a menu, the address bar's suggestions: `covered`), told the page each frame and every
  // 250 ms while one is shown (lighthouse.ui.nativePlace) -- a panel without one is not woken each frame for nothing.
  // While it is covered the desktop app sends a still picture of it (lighthouse.ui.nativeStills), drawn in the screen's
  // own <img>, under what covers it; once it is drawn, the desktop app is told (lighthouse.ui.nativeDrawn) and hides the
  // page, so the panel's own menu shows over its picture. A picture is drawn at its own size, from the screen's top
  // left -- the page as it was laid out when it was taken -- never stretched to the screen, which may have changed size
  // since (a window resized while a menu is open): past it, the page's own colour at its bottom right corner, not the
  // panel's (black in a dark theme), until a picture at the screen's new size comes.
  const NATIVE_GRID = 5;                               // points across and down the screen looked at for something over it
  const native = { target: "", told: "", loop: null, stillAsked: 0 };
  function nativeShow(target) {
    native.target = target;
    nativeReport();
    nativeLook();
  }
  function nativeCovered(r) {
    for (let i = 0; i < NATIVE_GRID; i++)
      for (let j = 0; j < NATIVE_GRID; j++) {
        const hit = document.elementFromPoint(r.left + (r.width * (i + 0.5)) / NATIVE_GRID, r.top + (r.height * (j + 0.5)) / NATIVE_GRID);
        if (hit && hit !== b.stage && hit !== b.img) return true;
      }
    return false;
  }
  function nativeReport() {
    let place = null;
    if (native.target && b.stage.isConnected) {
      const r = b.stage.getBoundingClientRect();
      if (r.width >= 2 && r.height >= 2 && b.stage.checkVisibility())
        place = { target: native.target, x: r.left, y: r.top, w: r.width, h: r.height, covered: nativeCovered(r) };
    }
    const said = JSON.stringify(place);
    if (said === native.told) return;
    native.told = said;
    lighthouse.ui.nativePlace(place).catch(() => { native.told = ""; });
  }
  function nativeLook() {
    if (native.loop || !native.target) return;
    const me = (native.loop = { interval: setInterval(() => step(), 250) });
    const step = () => {
      if (native.loop !== me) return false;
      if (!native.target) { clearInterval(me.interval); native.loop = null; return false; }
      nativeReport();
      return true;
    };
    const tick = () => { if (step()) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  }
  const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()));
  // The colour of a picture's bottom right pixel ("": none to be had)
  function cornerColour(img) {
    try {
      const c = el("canvas", { width: 1, height: 1 });
      const g = c.getContext("2d", { willReadFrequently: true });
      g.drawImage(img, img.naturalWidth - 1, img.naturalHeight - 1, 1, 1, 0, 0, 1, 1);
      const [r, gr, bl, a] = g.getImageData(0, 0, 1, 1).data;
      return a ? `rgb(${r}, ${gr}, ${bl})` : "";
    } catch {
      return "";
    }
  }
  async function nativeStill(still) {
    const n = ++native.stillAsked;
    if (!still || still.target !== native.target) return;
    const img = b.img;                                 // (the JPEG frames' own: none come in the desktop app)
    if (!still.url) { img.hidden = true; b.stage.style.backgroundColor = ""; return; }
    img.src = still.url;
    await img.decode().catch(() => {});
    if (n !== native.stillAsked) return;
    // its pixels over the panel's own (the screen's, the platform's zoom with it): the size it was taken at
    const dpr = window.devicePixelRatio || 1;
    const w = img.naturalWidth ? img.naturalWidth / dpr : b.stage.clientWidth;
    const h = img.naturalHeight ? img.naturalHeight / dpr : b.stage.clientHeight;
    Object.assign(img.style, { width: `${w}px`, height: `${h}px` });
    b.stage.style.backgroundColor = cornerColour(img);
    img.hidden = false;
    await nextFrame();                                 // (drawn in this frame, on screen by the next)
    await nextFrame();
    if (n === native.stillAsked) lighthouse.ui.nativeDrawn(still.target).catch(() => {});
  }
  // In the desktop app (native_view), the tab's own native page is placed over the screen (`nativeShow`): the stream
  // sends no screen, and the panel says which page it shows.
  function bwNative(b) {
    if (!NATIVE) return;
    const st = b.state || {}, tab = st.tabs?.[st.active];
    nativeShow(tab && tab.target ? String(tab.target) : "");
    b.framed = !!tab;                                  // the page shows over the view: nothing to wait for under it
    // Pick and Area run in the native page (core.py's set_mode).
    b.pickBtn.setAttribute("aria-pressed", String(st.picking === "pick"));
    b.areaBtn.setAttribute("aria-pressed", String(st.picking === "area"));
  }
  // The Browser's stream: its state and screen, as its backend sends them (backend.py's `stream`), each a frame
  // (lighthouse.stream): its head (`e` what it is) and its bytes -- a JPEG frame's, a video chunk's, as they are. Joined
  // again `retry` ms after it ends (2 s, unless it said). While the panel is out of sight, it says so (`hidden`), as the
  // platform's page did while its tab was.
  function bwListen(b) {
    if (b.es) return;
    b.seenNow = seen();                                // what joining says: told again only once it changes
    const q = { page: PAGE, ...(NATIVE ? { native: "1" } : typeof VideoDecoder === "function" ? { video: "1" } : {}),
                ...(!b.seenNow ? { hidden: "1" } : {}) };
    // (b.es: the stream, joined or to be joined again -- the panel's word on being seen goes on meanwhile)
    const es = b.es = { stream: lighthouse.stream("stream", q), retry: 2000 };
    es.stream.on(({ head, data }) => { if (b.es === es) bwTake(b, es, head, data); });
    es.stream.done.then(() => setTimeout(() => { if (b.es === es) { b.es = null; bwListen(b); } }, es.retry));
  }
  function bwTake(b, es, head, data) {
    if (head.e === "state") {
      b.state = head.s || {};
      bwNative(b);
      bwDraw(b);
    } else if (head.e === "frame") {
      const url = URL.createObjectURL(new Blob([data], { type: "image/jpeg" }));
      const was = b.imgUrl;
      b.imgUrl = url;
      b.img.src = url;
      if (was) setTimeout(() => URL.revokeObjectURL(was), 1000);   // (once the new one has taken its place)
      if (head.w && head.h && (head.w !== b.frameSize[0] || head.h !== b.frameSize[1])) {
        b.frameSize = [head.w, head.h];
        Object.assign(b.img.style, { width: `${head.w}px`, height: `${head.h}px` });
      }
      if (b.img.hidden) { b.img.hidden = false; b.cv.hidden = true; }
      b.framed = true;
      b.cover.hidden = true;
    } else if (head.e === "video") {
      bwVideo(b, head, data);
    } else if (head.e === "retry" && Number.isFinite(head.ms)) {
      es.retry = Math.max(0, head.ms);
    }
  }
  // The screen as video, where the backend sends it so (its own Chrome: video.py): each chunk decoded and drawn on the
  // canvas where the JPEG frames' image is -- the page at its own size, from its top left, so a click lands where it
  // would on the image. A key frame (re)starts the decoder; one failing, the stream is joined again, for a key frame.
  function bwVideo(b, c, data) {
    if (c.t === "key" && c.codec) {
      const kind = `${c.codec} ${c.w}x${c.h}`;
      if (!b.dec || b.dec.state === "closed" || b.decKind !== kind) {
        try { if (b.dec && b.dec.state !== "closed") b.dec.close(); } catch (e) { /* gone already */ }
        b.dec = new VideoDecoder({ output: (f) => bwShowVideo(b, f), error: () => bwVideoLost(b) });
        b.dec.configure({ codec: c.codec, hardwareAcceleration: "prefer-hardware", optimizeForLatency: true });
        b.decKind = kind;
      }
      b.keyed = true;
    }
    if (!b.dec || b.dec.state !== "configured" || !b.keyed) return;
    try { b.dec.decode(new EncodedVideoChunk({ type: c.t, timestamp: c.ts, data })); } catch (e) { bwVideoLost(b); }
  }
  function bwShowVideo(b, f) {
    const cv = b.cv, vw = (b.state && b.state.viewport && b.state.viewport[0]) || f.displayWidth;
    const k = f.displayWidth / vw || 1;                 // the screen's pixels per page pixel
    if (cv.width !== f.displayWidth || cv.height !== f.displayHeight) {
      cv.width = f.displayWidth; cv.height = f.displayHeight;
      Object.assign(cv.style, { width: `${f.displayWidth / k}px`, height: `${f.displayHeight / k}px` });
    }
    (b.cvCtx || (b.cvCtx = cv.getContext("2d"))).drawImage(f, 0, 0);
    f.close();
    if (cv.hidden) { cv.hidden = false; b.img.hidden = true; }
    b.framed = true;
    b.cover.hidden = true;
  }
  function bwVideoLost(b) {
    try { if (b.dec && b.dec.state !== "closed") b.dec.close(); } catch (e) { /* gone already */ }
    b.dec = null; b.keyed = false;
    if (b.es) { const es = b.es; b.es = null; es.stream.close(); bwListen(b); }
  }
  // The view's size, told: the page laid out to it (and the agent's screenshots at it).
  function bwResize(b) {
    clearTimeout(b.sizing);
    b.sizing = setTimeout(() => {
      const r = b.stage.getBoundingClientRect();
      if (r.width < 50 || r.height < 50) return;
      const want = [Math.floor(r.width), Math.floor(r.height), Math.min(2, window.devicePixelRatio || 1)];
      if (want.join() === b.sized) return;
      b.sized = want.join();
      post("resize", { width: want[0], height: want[1], dpr: want[2] }).catch(() => { b.sized = ""; });
    }, 120);
  }
  function bwDraw(b) {
    const st = b.state || {}, tab = (st.tabs || [])[st.active] || null;
    bwTabs(b);
    bwAddr(b);
    // the address bar asked for: Cmd+L, Cmd+T on the ag app's page (core.py's `ask_address`), each time it counts up
    if (Number.isInteger(st.address)) {
      if (b.addrAsked !== undefined && st.address > b.addrAsked) bwAddrFocus(b);
      b.addrAsked = st.address;
    }
    // Back and Forward where there is somewhere to go; Reload, or Stop while the page loads, and the line filling
    b.back.disabled = !tab?.back;
    b.fwd.disabled = !tab?.fwd;
    const loading = !!tab?.loading;
    if (loading !== !!b.loadingNow) {
      b.loadingNow = loading;
      const label = loading ? "Stop loading this page" : `Reload (${KEY}R) · Shift-click for a hard reload`;
      b.reload.replaceChildren(strokeIcon(loading ? ICONS.stop : ICONS.reload, 16));
      b.reload.title = label;
      b.reload.setAttribute("aria-label", loading ? "Stop" : "Reload");
    }
    bwLoading(b, loading, tab?.target || "");
    // its zoom, as Chrome's address box shows one not 100% (the ag app's pages only)
    const z = Math.round((tab?.zoom || 1) * 100);
    b.zoomBadge.hidden = !NATIVE || z === 100;
    b.zoomBadge.textContent = `${z}%`;
    b.zoomBadge.title = `Zoom ${z}% · click to reset (${KEY}0)`;
    // what the agent is about to do, and does now: outlined, its pointer there; what it did, flashed then fading
    // (bwFeedDraw), and said under the page
    const a = st.acting, nx = st.next;
    if (nx && nx.box) { bwOutline(b, nx.box, "next"); bwPoint(b, nx.box); }
    else if (a && a.box) {
      bwOutline(b, a.box, "doing");
      bwPoint(b, a.box);
      if (a.tool === "click" && b.pressed !== a.label + a.box.join()) { b.pressed = a.label + a.box.join(); bwPress(b); }
    } else if (b.outlined === "doing" || b.outlined === "next") bwOutline(b, null);
    bwCue(b, nx || a);
    if (!nx && !a && !b.agentPtr.hidden && !b.agentIdle) b.agentIdle = setTimeout(() => { b.agentPtr.hidden = true; b.agentIdle = 0; }, 2500);
    bwFeedDraw(b);
    if (b.outlined && b.outlinedAt !== bwSpot(b)) bwOutline(b, null);   // another page, or tab: it is not there
    // the page's dialog: answered here, or by the agent
    const d = st.dialog;
    b.dialog.hidden = !d;
    if (d && b.dialog.dataset.sig !== JSON.stringify(d)) {
      b.dialog.dataset.sig = JSON.stringify(d);
      const input = d.type === "prompt" ? el("input", { type: "text", value: d.default || "" }) : null;
      const answer = (accept) => post("dialog", { accept, ...(input ? { text: input.value } : {}) }).catch(bwSay(b));
      b.dialog.replaceChildren(...[el("div", { class: "lbl", text: "The page says" }), el("div", { class: "msg", text: d.message }), input].filter(Boolean),
        el("div", { class: "row" }, d.type === "alert" ? null : el("button", { type: "button", onclick: () => answer(false) }, "Cancel"),
          el("button", { type: "button", class: "primary", onclick: () => answer(true) }, "OK")));
    }
    if (!d) b.dialog.dataset.sig = "";
    b.mine.hidden = st.chrome !== "mine";
    // nothing to show yet, or why not -- your Chrome asking whether to let the platform in, first
    const err = st.allow ? "" : st.error;
    b.cover.hidden = !!b.framed && !err && !st.allow;
    if (!b.cover.hidden) b.cover.replaceChildren(...[el("div", { text: st.allow ? "Waiting for Chrome. Click Allow in its “Allow remote debugging?” dialog."
      : err ? "The browser did not open." : "Opening the browser…" }), err ? el("div", { class: "err", text: err }) : null].filter(Boolean));
    bwPicks(b);
    bwDesign(b);
    bwWaits(b);
    bwAsks(b);
    bwUiDraw(b);
  }
  // The outline of what the agent acts on (`kind` "doing"), did ("done": flashed, then fading over 3 s), didn't
  // because a check of it failed ("no", amber, the same), or did once, its line hovered ("hover", "hover no": where its
  // element is now). Gone as the user scrolls, and on another page or tab (`bwSpot`: where it was drawn).
  const BW_SCROLL_KEYS = new Set(["PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " "]);
  const bwSpot = (b) => { const st = b.state || {}, t = (st.tabs || [])[st.active]; return `${st.active}|${t ? t.url : ""}`; };
  function bwOutline(b, box, kind = "") {
    const o = b.acting;
    if (!box) { o.hidden = true; o.className = "acting"; b.outlined = ""; return; }
    Object.assign(o.style, { left: `${box[0] - 3}px`, top: `${box[1] - 3}px`, width: `${box[2] + 6}px`, height: `${box[3] + 6}px` });
    if (b.outlined !== kind || kind === "done" || kind === "no") {
      o.className = "acting";
      void o.offsetWidth;                              // its flash and fade started again
      o.className = `acting ${kind}`;
    }
    o.hidden = false;
    b.outlined = kind;
    b.outlinedAt = bwSpot(b);
    if (kind === "doing" || kind === "next") b.doingAt = b.outlinedAt;
  }
  // The agent's pointer, gliding to where it acts (css: .agent-pointer's transition): from the bottom middle of the page
  // the first time, and after it was hidden (2.5 s after the agent last acted, or the user scrolled). A click: a ripple.
  function bwPoint(b, box) {
    const p = b.agentPtr, x = box[0] + box[2] / 2, y = box[1] + box[3] / 2;
    clearTimeout(b.agentIdle);
    b.agentIdle = 0;
    if (p.hidden) {
      p.style.transition = "none";
      p.style.transform = `translate(${b.stage.clientWidth / 2}px, ${b.stage.clientHeight - 30}px)`;
      p.hidden = false;
      void p.offsetWidth;
      p.style.transition = "";
    }
    p.style.transform = `translate(${x}px, ${y}px)`;
  }
  // The tabs, over the bar, as Chrome's: each its site's icon (a spinner while it loads; the agent's pointer on one the
  // agent opened), its title, its sound (in the ag app: a click mutes it) and its x; a click shows it, a middle click
  // closes it, a drag moves it (bwTabDrag). Drawn again only when they change, and not during a drag.
  function bwTabs(b) {
    const st = b.state || {}, tabs = st.tabs || [], acting = !!(st.acting || st.next);
    const sig = signature([tabs.map((t) => [t.target, t.title, t.url, t.loading, t.icon, t.agent, t.audible, t.muted, t.unloaded]), st.active, acting]);
    if (sig === b.tabsSig || b.tabDrag) return;
    b.tabsSig = sig;
    b.tabList.replaceChildren(...tabs.map((t, i) => bwTab(b, t, i, i === st.active, acting && i === st.active)));
    b.tabList.style.setProperty("--n", String(tabs.length));   // (its width: the tabs' at their widest, as space allows)
  }
  function bwTab(b, t, i, on, acting) {
    const name = t.title || (t.url && t.url !== "about:blank" ? t.url : "New tab");
    let icon;
    if (t.loading) icon = el("span", { class: "spin", "aria-label": "Loading" });
    else if (t.icon) {
      icon = el("img", { class: "fav", alt: "", src: t.icon, referrerpolicy: "no-referrer", draggable: "false" });
      icon.addEventListener("error", () => icon.replaceWith(strokeIcon(ICONS.globe, 14)), { once: true });
    } else icon = strokeIcon(ICONS.globe, 14);
    const mark = el("span", { class: "ic" }, icon, t.agent ? el("span", { class: "by", title: "Opened by the agent" }) : null);
    const sound = NATIVE && (t.audible || t.muted)
      ? el("button", { type: "button", class: "snd", title: t.muted ? "Unmute this tab" : "Mute this tab", "aria-label": t.muted ? "Unmute this tab" : "Mute this tab",
        onclick: (ev) => { ev.stopPropagation(); post("tab", { action: "mute", index: i, muted: !t.muted }).catch(bwSay(b)); } },
      strokeIcon(t.muted ? ICONS.muted : ICONS.sound, 14))
      : null;
    // (one unloaded -- not shown for a while, its page closed to free what it held: core.py's `_unload` -- dimmed, as
    // Chrome's discarded tabs are; shown, it loads again)
    const n = el("div", { class: "t" + (on ? " on" : "") + (t.agent ? " agent" : "") + (acting ? " acting" : "") + (t.unloaded ? " unloaded" : ""),
      role: "tab", "aria-selected": String(on), draggable: "true", "data-i": String(i),
      title: `${t.title || name}\n${t.url}${t.agent ? "\nOpened by the agent" : ""}${acting ? "\nThe agent is using this tab" : ""}` +
        `${t.unloaded ? "\nUnloaded to save memory: it loads again when shown" : ""}` },
      mark, el("span", { class: "nm", text: name }), sound,
      el("button", { type: "button", class: "x", title: `Close tab (${KEY}W)`, "aria-label": "Close tab",
        onclick: (ev) => { ev.stopPropagation(); post("tab", { action: "close", index: i }).catch(bwSay(b)); } }, strokeIcon(ICONS.close, 12)));
    n.addEventListener("click", () => { if (!on) post("tab", { action: "switch", index: i }).catch(bwSay(b)); });
    n.addEventListener("mousedown", (ev) => { if (ev.button === 1) ev.preventDefault(); });   // (no scrolling by it)
    n.addEventListener("auxclick", (ev) => { if (ev.button === 1) { ev.preventDefault(); post("tab", { action: "close", index: i }).catch(bwSay(b)); } });
    return n;
  }
  // A tab dragged along the strip: a line where it would go, and moved there when let go (core.py's `move_tab`).
  function bwTabDrag(b) {
    const list = b.tabList;
    const slot = (x) => {                               // the place it would go: before which tab
      const ts = [...list.querySelectorAll(".t")];
      const k = ts.findIndex((n) => { const r = n.getBoundingClientRect(); return x < r.left + r.width / 2; });
      return k < 0 ? ts.length : k;
    };
    const unmark = () => list.querySelectorAll(".drop-l, .drop-r").forEach((n) => n.classList.remove("drop-l", "drop-r"));
    list.addEventListener("dragstart", (ev) => {
      const n = ev.target.closest?.(".t");
      if (!n) return;
      b.tabDrag = { from: Number(n.dataset.i) };
      n.classList.add("dragging");
      ev.dataTransfer.effectAllowed = "move";
      ev.dataTransfer.setData("text/plain", (b.state?.tabs || [])[b.tabDrag.from]?.url || "");
    });
    list.addEventListener("dragover", (ev) => {
      if (!b.tabDrag) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = "move";
      unmark();
      const ts = list.querySelectorAll(".t"), k = slot(ev.clientX);
      if (k < ts.length) ts[k].classList.add("drop-l"); else ts[ts.length - 1]?.classList.add("drop-r");
    });
    list.addEventListener("dragleave", (ev) => { if (!list.contains(ev.relatedTarget)) unmark(); });
    list.addEventListener("drop", (ev) => {
      if (!b.tabDrag) return;
      ev.preventDefault();
      const from = b.tabDrag.from, k = slot(ev.clientX), to = k > from ? k - 1 : k;
      if (to !== from) post("tab", { action: "move", index: from, to }).catch(bwSay(b));
    });
    list.addEventListener("dragend", () => {
      unmark();
      list.querySelector(".dragging")?.classList.remove("dragging");
      b.tabDrag = null;
      b.tabsSig = "";
      bwTabs(b);
    });
  }
  // The address box: the page's address, or `url` (the agent's, as it comes); while not being typed in, shown as
  // Chrome shows it -- its host dark, the rest grey, no https:// or www. -- after what it is: secure (https), not
  // secure (http but this machine), a file, or a search to type.
  function bwAddr(b, url) {
    const st = b.state || {}, tab = (st.tabs || [])[st.active];
    const u = url ?? (tab && tab.url !== "about:blank" ? tab.url : "");
    if (document.activeElement !== b.addr) b.addr.value = u;
    const m = /^(https?):\/\/(?:www\.)?([^/?#]+)(.*)$/i.exec(u);
    if (signature([u]) === b.addrSig) return;
    b.addrSig = signature([u]);
    b.addrForm.classList.toggle("has-url", !!u);
    b.addrShown.replaceChildren(...(m ? [el("span", { class: "host", text: m[2] }), el("span", { class: "rest", text: m[3] === "/" ? "" : m[3] })]
      : [el("span", { class: "host", text: u })]));
    const local = m && /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i.test(m[2]);
    const [icon, label, word] = !u ? [ICONS.search, "Search Google or type a URL", ""]
      : /^file:/i.test(u) ? [ICONS.file, "A file on this computer", ""]
      : m && m[1].toLowerCase() === "https" ? [ICONS.lock, "Connection is secure", ""]
      : local ? [ICONS.info, "A page on this computer", ""]
      : m ? [ICONS.warn, "Your connection to this site isn't secure", "Not secure"]
      : [ICONS.info, "", ""];
    b.site.replaceChildren(...[strokeIcon(icon, 14), word ? el("span", { text: word }) : null].filter(Boolean));
    b.site.title = label;
    b.site.classList.toggle("warn", !!word);
  }
  function bwAddrFocus(b) {
    bwTakeKeys(b, () => { b.addr.focus(); b.addr.select(); });
  }
  // The keys to the panel's own box (`focus`): in the ag app first taken back from the native page, which had them --
  // the box focused again once that is done, as the platform focuses the panel's frame for it, its own focus lost.
  function bwTakeKeys(b, focus) {
    focus();
    if (NATIVE) lighthouse.ui.nativeRelease().then(focus, () => {});
  }
  function bwNewTab(b) {
    post("tab", { action: "new" }).then(() => bwAddrFocus(b)).catch(bwSay(b));
  }
  // The line under the bar while the page loads: filling, slower as it goes, then full and gone as it finishes.
  function bwLoading(b, loading, target) {
    const line = b.loadLine;
    if (loading && (!line.classList.contains("on") || b.loadFor !== target)) {
      b.loadFor = target;
      line.classList.remove("on", "done");
      void line.offsetWidth;                            // (its filling started again)
      line.classList.add("on");
    } else if (!loading && line.classList.contains("on")) {
      line.classList.replace("on", "done");
      clearTimeout(b.loadDone);
      b.loadDone = setTimeout(() => line.classList.remove("done"), 450);
    }
  }
  // The page's zoom: a step in (1), out (-1), or back to 100% (0), as Chrome's Cmd+= / Cmd+- / Cmd+0 (the ag app only).
  function bwZoom(b, step) {
    const i = b.state?.active;
    return post("tab", { action: "zoom", step, ...(Number.isInteger(i) ? { index: i } : {}) }).catch(bwSay(b));
  }
  // A browser's own keys, as Chrome's (frontend/desktop/src/keys.ts has them for the app's own pages): done on the Browser,
  // and true; else false, the key the page's (or the platform's). Cmd+T, Cmd+W and Cmd+1..9 reach the panel only in
  // the ag app: an ordinary browser keeps them.
  function bwKey(b, ev) {
    if (ev.isComposing) return false;
    const cmd = MAC ? ev.metaKey && !ev.ctrlKey : ev.ctrlKey && !ev.metaKey;
    const k = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
    const st = b.state || {}, n = (st.tabs || []).length, at = st.active || 0;
    const sw = (i) => { if (n > 1) post("tab", { action: "switch", index: ((i % n) + n) % n }).catch(bwSay(b)); };
    if (ev.ctrlKey && !ev.metaKey && !ev.altKey && k === "Tab") { sw(at + (ev.shiftKey ? -1 : 1)); return true; }
    if (!cmd) return false;
    if (ev.altKey) {
      if (k === "ArrowRight" || k === "ArrowLeft") { sw(at + (k === "ArrowRight" ? 1 : -1)); return true; }
      return false;
    }
    const nav = (action) => { post("nav", { action }).catch(bwSay(b)); return true; };
    if (ev.shiftKey) {
      if (k === "t") { post("tab", { action: "reopen" }).catch(bwSay(b)); return true; }
      if (k === "r") return nav("hard-reload");
      if (k === "[" || k === "{" || k === "]" || k === "}") { sw(at + (k === "[" || k === "{" ? -1 : 1)); return true; }
      if ((k === "=" || k === "+") && NATIVE) { bwZoom(b, 1); return true; }
      return false;
    }
    if (/^[1-8]$/.test(k)) { if (Number(k) <= n) sw(Number(k) - 1); return true; }
    if (k === "9") { sw(n - 1); return true; }
    if (k === "t") { bwNewTab(b); return true; }
    if (k === "w") { if (n) post("tab", { action: "close", index: at }).catch(bwSay(b)); return true; }
    if (k === "l") { bwAddrFocus(b); return true; }
    if (k === "r") return nav("reload");
    if (k === "[" && ev.target !== b.addr) return nav("back");
    if (k === "]" && ev.target !== b.addr) return nav("forward");
    if (NATIVE && (k === "=" || k === "+" || k === "-" || k === "0")) { bwZoom(b, k === "-" ? -1 : k === "0" ? 0 : 1); return true; }
    return false;
  }
  function bwPress(b) {
    b.agentPtr.classList.remove("press");
    void b.agentPtr.offsetWidth;
    b.agentPtr.classList.add("press");
  }
  // Where an action acts outside the page (core.py's `_cue`), pointed at as it comes and while it is done: the address
  // bar, filled with the address it opens; Back, Forward, Reload; the tab it switches to or closes, or + for a new one;
  // the key it presses on the page as a whole, as a key cap; the way it scrolls the page, as an arrow.
  function bwCue(b, c) {
    const t = c ? c.tool : "", x = (c && c.cue) || {};
    const mark = (node, on) => { if (node) node.classList.toggle("coming", !!on); };
    mark(b.back, t === "back"); mark(b.fwd, t === "forward"); mark(b.reload, t === "reload");
    mark(b.addr, t === "navigate");
    if (t === "navigate" && x.url && document.activeElement !== b.addr) bwAddr(b, x.url);
    mark(b.newTab, t === "tabs" && x.action === "new");
    mark(b.tabs.querySelector(".add"), t === "tabs" && x.action === "new");
    b.tabs.querySelectorAll(".t").forEach((n, i) => mark(n, t === "tabs" && x.action !== "new" && i === Number(x.index) - 1));
    b.keycap.hidden = !(t === "press" && x.key);
    if (t === "press" && x.key) b.keycap.textContent = x.key;
    b.scrollCue.hidden = !(t === "scroll" && x.direction);
    if (t === "scroll" && x.direction) b.scrollCue.dataset.dir = x.direction;
  }
  // Esc, or Stop: the agent's actions stopped -- the one shown coming, the rest of its steps -- until the user's next
  // message (core.py's `stop`). Offered while it acts, or is about to, and not stopped already.
  const bwStoppable = (b) => { const st = b.state || {}; return !st.halted && !!(st.next || st.acting || st.playing); };
  const bwStop = (b) => post("stop", {}).catch(bwSay(b));
  // Whether the panel is seen: its page shown, its frame in sight (a panel held out of sight while its agent works is
  // not) -- told the Browser, which shows each action coming only while one is (`watch`).
  let inSight = true;
  const seen = () => !document.hidden && inSight;
  const tellSeen = () => {
    if (!b.es || b.seenNow === seen()) return;       // (not joined yet: its joining says it)
    b.seenNow = seen();
    post("watch", { page: PAGE, visible: b.seenNow }).catch(() => {});
  };
  document.addEventListener("visibilitychange", tellSeen);
  new IntersectionObserver((entries) => { inSight = entries.some((e) => e.isIntersecting); tellSeen(); }).observe(b.stage);
  // The Browsers' pages shown in the platform's theme, as one's own Chrome shows them in the system's (core.py's
  // `set_scheme`): told at the start, on each change of the theme, and when the panel is looked at again (another
  // panel, in another theme, may have told its own meanwhile).
  let scheme = "", theme = "light";
  function tellScheme(again = false) {
    const s = theme || "light";
    if (s === scheme && !again) return;
    scheme = s;
    post("scheme", { scheme: s }).catch(() => { scheme = ""; });
  }
  lighthouse.ui.theme((t) => { theme = (t && t.mode) || "light"; tellScheme(); });   // (what it is now, first)
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") tellScheme(true); });

  // What the agent did (core.py's `show`: the state's `actions`), as the user is told it: the latest in a line under
  // the page -- while it acts, what it does now -- which opens to the last ten, with their times; one of them hovered,
  // outlined again where its element is now (`where`), if it is still on the page. Each new one flashes the element it
  // was on (or, not done, the one whose check failed); one done before the view was shown, or more than BW_FRESH ms
  // ago (the view shown again later), is listed, not flashed.
  const BW_FRESH = 4000;
  function bwFeed(b) {
    const f = { dot: el("span", { class: "dot", "aria-hidden": "true" }), text: el("span", { class: "tx", "aria-live": "polite" }),
                when: el("span", { class: "tm", "aria-hidden": "true" }), list: el("ol", { class: "list", hidden: "" }) };
    f.line = el("button", { type: "button", class: "line", "aria-expanded": "false", onclick: () => bwFeedOpen(b, !b.feedOpen) },
      f.dot, f.text, f.when, el("span", { class: "more", "aria-hidden": "true" }, strokeIcon(ICONS.chevron, 12)));
    f.stop = el("button", { type: "button", class: "stop", hidden: "", title: "Stop the agent until your next message (Esc)",
                            onclick: () => bwStop(b) }, "Stop", el("kbd", { text: "Esc" }));
    f.root = el("div", { class: "bw-feed idle" }, f.list, el("div", { class: "row" }, f.line, f.stop));
    f.root.addEventListener("keydown", (ev) => {
      if (ev.key !== "Escape") return;
      if (b.feedOpen) { ev.preventDefault(); ev.stopPropagation(); bwFeedOpen(b, false); f.line.focus(); }
      else if (bwStoppable(b)) { ev.preventDefault(); ev.stopPropagation(); bwStop(b); }
    });
    return f;
  }
  function bwFeedDraw(b) {
    const st = b.state || {}, f = b.feed, acts = st.actions || [], last = acts[acts.length - 1] || null;
    const doing = st.next ? { label: `Next: ${st.next.label}` } : st.acting;
    const top = last ? last.i : 0;
    if (b.seen === undefined || top < b.seen) b.seen = top;            // joined (or the platform started again)
    else if (top > b.seen) {
      b.seen = top;
      // done: where its element was as it acted -- unless that took it to another page (a check that failed: now)
      if (last.box && Date.now() - last.at < BW_FRESH && (!last.ok || !b.doingAt || b.doingAt === bwSpot(b)))
        bwOutline(b, last.box, last.ok ? "done" : "no");
      f.root.classList.remove("fresh");
      void f.root.offsetWidth;
      f.root.classList.add("fresh");
    }
    if (st.reading) {                                  // looking at the page: said a moment, however quick the look
      b.reading = st.reading;
      b.readUntil = performance.now() + 700;
      clearTimeout(b.readTimer);
      b.readTimer = setTimeout(() => bwFeedDraw(b), 720);
    }
    const reading = !doing && b.reading && (st.reading || performance.now() < b.readUntil) ? b.reading : "";
    f.root.classList.toggle("reading", !!reading);
    f.root.classList.toggle("idle", !doing && !last && !reading);
    f.root.classList.toggle("doing", !!doing);
    f.root.classList.toggle("no", !doing && !!last && !last.ok && !st.halted);
    f.root.classList.toggle("halted", !doing && !!st.halted);
    f.stop.hidden = !bwStoppable(b);
    const said = doing ? `${doing.label}…` : reading ? `${reading}…` : st.halted ? "Agent stopped until your next message"
      : last ? last.text : "No agent actions yet";
    if (f.text.textContent !== said) f.text.textContent = said;
    f.line.title = doing || !last ? "" : last.detail ? `${last.text}\n\nWhat the agent was told:\n${last.detail}` : last.text;
    if (!doing && !reading && last && !st.halted) { f.when.dataset.ago = String(last.at / 1000); f.when.textContent = ago(last.at / 1000); }
    else { delete f.when.dataset.ago; f.when.textContent = ""; }
    f.line.disabled = !acts.length;
    if (!acts.length && b.feedOpen) bwFeedOpen(b, false);
    if (b.feedOpen) bwFeedList(b);
  }
  setInterval(() => { const w = b.feed.when; if (w.dataset.ago) w.textContent = ago(Number(w.dataset.ago)); }, 1000);
  function bwFeedOpen(b, open) {
    b.feedOpen = open;
    b.feed.list.hidden = !open;
    b.feed.line.setAttribute("aria-expanded", String(open));
    b.feed.root.classList.toggle("open", open);
    if (open) bwFeedList(b);
    else if (b.outlined.startsWith("hover")) bwOutline(b, null);
  }
  function bwFeedList(b) {
    const acts = (b.state && b.state.actions) || [];
    const sig = signature(acts.map((a) => a.i));
    if (b.feed.list.dataset.sig === sig) return;
    b.feed.list.dataset.sig = sig;
    b.feed.list.replaceChildren(...acts.slice().reverse().map((a) => el("li", {
      class: a.ok ? "" : "no", title: a.detail ? `${a.text}\n\nWhat the agent was told:\n${a.detail}` : a.text,
      onmouseenter: () => bwWhere(b, a), onmouseleave: () => { b.hoverI = 0; if (b.outlined.startsWith("hover")) bwOutline(b, null); } },
    el("span", { class: "dot", "aria-hidden": "true" }), el("span", { class: "tx", text: a.text }),
    el("span", { class: "tm", text: clock(a.at / 1000) }))));
  }
  async function bwWhere(b, a) {
    b.hoverI = a.i;
    let box = null;
    try { box = (await post("where", { i: a.i })).box; } catch (e) { /* not there */ }
    if (b.hoverI === a.i && b.feedOpen) bwOutline(b, box, a.ok ? "hover" : "hover no");
  }
  document.addEventListener("pointerdown", (ev) => {
    if (b.feedOpen && !b.feed.root.contains(ev.target)) bwFeedOpen(b, false);
    if (b.more && !b.more.contains(ev.target) && ev.target !== b.moreBtn && !b.moreBtn.contains(ev.target)) closeMore();
    if (b.dlList && !b.dlList.root.contains(ev.target) && !b.dlBtn.contains(ev.target)) bwDlClose(b);
  }, true);

  // Pick (an element) and Area (a box): what the pointer does on the screen meanwhile; Esc, or the button again, stops it.
  const bwModeOn = (b) => (NATIVE ? b.state?.picking || null : b.mode);   // the Pick or Area on: the page's, in the app
  function bwMode(b, mode) {
    if (NATIVE) return void post("mode", { mode }).catch(bwSay(b));      // in the app's page itself (bwNative)
    b.mode = mode;
    b.pickBtn.setAttribute("aria-pressed", String(mode === "pick"));
    b.areaBtn.setAttribute("aria-pressed", String(mode === "area"));
    b.stage.classList.toggle("picking", !!mode);
    b.hint.hidden = !mode;
    b.hint.textContent = mode === "pick" ? "Click an element to pick it" : mode === "area" ? "Drag over an area" : "";
    b.dragBox.hidden = true; b.drag = null;
    if (mode !== "pick" && b.hovered) { b.hovered = false; post("hover", {}).catch(() => {}); }
    if (mode) b.stage.focus();
  }
  // What the user does on the screen, in order, one request at a time; a move waiting to go replaced by the next.
  function bwQueue(b, e) {
    const last = b.queue[b.queue.length - 1];
    if (e.kind === "mouseMoved" && last && last.kind === "mouseMoved") b.queue[b.queue.length - 1] = e;
    else if (e.kind === "mouseWheel" && last && last.kind === "mouseWheel") { last.deltaX += e.deltaX; last.deltaY += e.deltaY; }
    else b.queue.push(e);
    if (!b.sending) bwFlush(b);
  }
  async function bwFlush(b) {
    b.sending = true;
    while (b.queue.length) {
      const events = b.queue.splice(0);
      try {
        const r = await post("input", { events });
        if (r && r.clipboard) bwToClipboard(b, r.clipboard);
      } catch (e) { say(`Browser: ${e.message}`); }
    }
    b.sending = false;
  }
  // What a copy or cut in the page put on its Chrome's clipboard, onto the user's: its text, and its formatting if
  // it had some (Google Docs', a code editor's colours). Nothing when nothing was copied: the user's stays.
  function bwToClipboard(b, c) {
    if (!c.text && !c.html) return;
    const item = { "text/plain": new Blob([c.text || ""], { type: "text/plain" }) };
    if (c.html) item["text/html"] = new Blob([c.html], { type: "text/html" });
    navigator.clipboard.write([new ClipboardItem(item)]).catch(() => navigator.clipboard.writeText(c.text || "")).catch(bwSay(b));
  }
  const bwMods = (ev) => (ev.altKey ? 1 : 0) | (ev.ctrlKey ? 2 : 0) | (ev.metaKey ? 4 : 0) | (ev.shiftKey ? 8 : 0);
  const BW_BUTTONS = ["left", "middle", "right"];
  function bwInput(b) {
    const at = (ev) => { const r = (b.cv.hidden ? b.img : b.cv).getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
    const st = b.stage;
    st.addEventListener("pointerdown", (ev) => {
      st.focus({ preventScroll: true });
      const p = at(ev);
      if (b.mode === "pick") {
        ev.preventDefault();
        bwMode(b, null);
        post("pick", p).catch(bwSay(b));
        return;
      }
      if (b.mode === "area") { ev.preventDefault(); b.drag = { x: p.x, y: p.y }; st.setPointerCapture(ev.pointerId); return; }
      if (ev.button > 2) return;
      st.setPointerCapture(ev.pointerId);
      const c = b.lastClick, now = Date.now();
      c.n = now - c.at < 450 && Math.abs(c.x - p.x) < 5 && Math.abs(c.y - p.y) < 5 ? c.n + 1 : 1;
      Object.assign(c, { at: now, x: p.x, y: p.y });
      bwQueue(b, { type: "mouse", kind: "mousePressed", ...p, button: BW_BUTTONS[ev.button], buttons: ev.buttons, clickCount: c.n, modifiers: bwMods(ev) });
    });
    st.addEventListener("pointermove", (ev) => {
      const p = at(ev);
      if (b.mode === "pick") {                         // the element under it outlined, as DevTools' picker does
        b.hoverAt = p;
        if (!b.hovering) {
          b.hovering = true;
          const go = () => { const q = b.hoverAt; b.hoverAt = null;
            post("hover", q).catch(() => {}).finally(() => { b.hovered = true; if (b.hoverAt && b.mode === "pick") go(); else b.hovering = false; }); };
          go();
        }
        return;
      }
      if (b.mode === "area") {
        if (!b.drag) return;
        const x = Math.min(b.drag.x, p.x), y = Math.min(b.drag.y, p.y);
        b.dragBox.hidden = false;
        Object.assign(b.dragBox.style, { left: `${x}px`, top: `${y}px`, width: `${Math.abs(p.x - b.drag.x)}px`, height: `${Math.abs(p.y - b.drag.y)}px` });
        return;
      }
      bwQueue(b, { type: "mouse", kind: "mouseMoved", ...p, button: ev.buttons ? BW_BUTTONS[[1, 4, 2].indexOf(ev.buttons & 7)] || "left" : "none",
        buttons: ev.buttons, modifiers: bwMods(ev) });
    });
    st.addEventListener("pointerup", (ev) => {
      const p = at(ev);
      if (b.mode === "area") {
        if (!b.drag) return;
        const box = [Math.min(b.drag.x, p.x), Math.min(b.drag.y, p.y), Math.abs(p.x - b.drag.x), Math.abs(p.y - b.drag.y)];
        b.drag = null;
        bwMode(b, null);
        if (box[2] >= 4 && box[3] >= 4) post("pick", { box }).catch(bwSay(b));
        return;
      }
      if (b.mode) return;
      bwQueue(b, { type: "mouse", kind: "mouseReleased", ...p, button: BW_BUTTONS[ev.button] || "left", buttons: ev.buttons,
        clickCount: b.lastClick.n, modifiers: bwMods(ev) });
    });
    st.addEventListener("pointerleave", () => { if (b.mode === "pick" && b.hovered) { b.hovered = false; post("hover", {}).catch(() => {}); } });
    st.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      const k = ev.deltaMode === 1 ? 40 : ev.deltaMode === 2 ? b.stage.clientHeight : 1;
      bwQueue(b, { type: "mouse", kind: "mouseWheel", ...at(ev), deltaX: ev.deltaX * k, deltaY: ev.deltaY * k, modifiers: bwMods(ev) });
    }, { passive: false });
    st.addEventListener("contextmenu", (ev) => ev.preventDefault());
    st.addEventListener("keydown", (ev) => {
      if (ev.isComposing) return;
      ev.stopPropagation();                            // the page's keys, not the platform's (its Esc, its shortcuts)
      if (b.mode && ev.key === "Escape") { ev.preventDefault(); return bwMode(b, null); }
      const cmd = ev.metaKey || ev.ctrlKey;
      if (cmd && (ev.key === "v" || ev.key === "V")) { b.pasteMods = bwMods(ev); return; }   // the paste event brings the clipboard
      if (cmd && /^[cxCX]$/.test(ev.key)) {                     // the page's own copy or cut, then onto the user's clipboard
        ev.preventDefault();
        bwQueue(b, { type: "copy", cut: /x/i.test(ev.key), modifiers: bwMods(ev) });
        return;
      }
      if (bwKey(b, ev)) { ev.preventDefault(); b.keyTaken = ev.code; return; }   // the Browser's (Cmd+T, Cmd+L, ...)
      ev.preventDefault();
      bwQueue(b, { type: "key", down: true, key: ev.key, code: ev.code, keyCode: ev.keyCode, location: ev.location, repeat: ev.repeat, modifiers: bwMods(ev) });
    });
    st.addEventListener("keyup", (ev) => {
      ev.stopPropagation();
      if (b.keyTaken === ev.code) { b.keyTaken = ""; return; }
      if (b.mode || ((ev.metaKey || ev.ctrlKey) && /^[cvxCVX]$/.test(ev.key))) return;
      ev.preventDefault();
      bwQueue(b, { type: "key", down: false, key: ev.key, code: ev.code, keyCode: ev.keyCode, location: ev.location, modifiers: bwMods(ev) });
    });
    st.addEventListener("paste", (ev) => {                       // pasted by the page itself, its formatting kept
      const d = ev.clipboardData, text = d ? d.getData("text/plain") : "", html = d ? d.getData("text/html") : "";
      if (!text && !html) return;
      ev.preventDefault();
      bwQueue(b, { type: "paste", text, html, modifiers: b.pasteMods || 4 });
    });
  }
  // What Chrome would show itself, which a Chrome with no window doesn't (core.py's UI_JS tells it, in the state): the
  // pointer's shape; a tooltip; a drop-down's list or a date or color picker, opened here, in the user's own Chrome
  // (what they choose set in the page: choose); the right-click menu; the find bar; the page's file chooser (the
  // user's own, the files sent: file, chosen); files dropped on the view (drop); a download done (shown in its folder:
  // reveal).
  const BW_USER_WAIT = 4000;   // ms after the user's click or key in the view that a list, picker or file chooser the page
                               // asks for opens by itself (the browser opens one only just after the user acted)
  const BW_FILE_MAX = 22e6;    // the largest file sent for the page (core.py's MAX_UPLOAD)
  function bwUi(b) {
    const st = b.stage;
    b.userAt = 0; b.pointer = { x: 0, y: 0 }; b.pop = null;
    const at = (ev) => { const r = st.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
    const inPop = (ev) => b.pop && b.pop.contains(ev.target);
    st.addEventListener("pointerdown", (ev) => {
      if (inPop(ev)) return;
      b.userAt = Date.now(); b.pointer = at(ev); b.down = true; b.later = null;
      bwPopClose(b);
    }, true);
    const up = () => {                               // the button up: a list or chooser the page asked for meanwhile, opened
      b.down = false;
      const later = b.later;
      b.later = null;
      if (later) setTimeout(later, 0);
    };
    st.addEventListener("pointerup", up, true);
    st.addEventListener("pointercancel", up, true);
    st.addEventListener("pointermove", (ev) => { b.pointer = at(ev); }, true);
    st.addEventListener("wheel", (ev) => { if (!inPop(ev)) bwPopClose(b); }, { capture: true, passive: true });
    st.addEventListener("keydown", (ev) => {
      if (inPop(ev)) return;
      b.userAt = Date.now();
      if (ev.key === "Escape" && b.pop) { ev.preventDefault(); ev.stopImmediatePropagation(); bwPopClose(b); }   // ours, not the page's
    }, true);
    const files = (ev) => ev.dataTransfer && [...ev.dataTransfer.types].includes("Files");
    st.addEventListener("dragover", (ev) => {
      if (!files(ev)) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = "copy";
      st.classList.add("dropping");
    });
    st.addEventListener("dragleave", (ev) => { if (!st.contains(ev.relatedTarget)) st.classList.remove("dropping"); });
    st.addEventListener("drop", (ev) => {
      st.classList.remove("dropping");
      if (!files(ev)) return;
      ev.preventDefault();
      const p = at(ev), list = [...ev.dataTransfer.files];
      if (list.length) bwUpload(b, list).then((ids) => post("drop", { ...p, ids })).catch(bwSay(b));
    });
  }
  // A box of the panel's over the page: what is done in it is not the page's.
  function bwShield(node) {
    for (const t of ["pointerdown", "pointerup", "pointermove", "click", "dblclick", "wheel", "keydown", "keyup", "paste", "copy"])
      node.addEventListener(t, (ev) => ev.stopPropagation());
    node.addEventListener("contextmenu", (ev) => { ev.stopPropagation(); ev.preventDefault(); });
    return node;
  }
  // Files the user gives the page, sent to the backend, one at a time -> their ids.
  async function bwUpload(b, files) {
    const ids = [];
    for (const f of files) {
      if (f.size > BW_FILE_MAX) throw new Error(`${f.name} is larger than ${Math.round(BW_FILE_MAX / 1e6)} MB`);
      const data = await new Promise((ok, no) => {
        const r = new FileReader();
        r.onload = () => ok(String(r.result).split(",")[1] || "");
        r.onerror = () => no(r.error);
        r.readAsDataURL(f);
      });
      ids.push((await post("file", { name: f.name, data })).id);
    }
    return ids;
  }
  function bwUiDraw(b) {
    const st = b.state || {};
    b.stage.style.setProperty("--bw-cursor", st.cursor || "default");
    // the page's tooltip, by the pointer
    const tip = st.tip;
    b.tip.hidden = !tip;
    if (tip) {
      b.tip.textContent = tip.text;
      const [x, y] = tip.at || [b.pointer.x, b.pointer.y], w = b.stage.clientWidth, h = b.stage.clientHeight;
      b.tip.style.left = `${Math.max(4, Math.min(x + 10, w - b.tip.offsetWidth - 4))}px`;
      b.tip.style.top = `${y + 24 + b.tip.offsetHeight > h ? Math.max(4, y - b.tip.offsetHeight - 8) : y + 20}px`;
    }
    // a list, picker, menu or find bar the page asked for: opened once, and only if the user just acted in the view
    const p = st.popup;
    if (p && p.n !== b.popSeen) {
      b.popSeen = p.n;
      if (p.k === "suggest" && !p.options.length) { if (b.pop && b.pop.classList.contains("suggest")) bwPopClose(b); }   // gone
      else if (NATIVE ? p.k === "find" : Date.now() - b.userAt < BW_USER_WAIT) bwWhenUp(b, () => bwPopOpen(b, p));   // (in
      // the app only the user's own Cmd+F in the page asks: core.py's CUES_JS)
    }
    if (!p && b.pop) bwPopClose(b);                  // the page it was on went
    // the page's file chooser: the user's own, at once if they just acted, else from the bar
    const c = st.chooser;
    b.chooser.hidden = !c;
    if (c && b.chooserSeen !== c.n) {
      b.chooserSeen = c.n;
      const many = c.mode === "multiple";
      b.chooser.replaceChildren(el("div", { text: `The page asks for ${many ? "files" : "a file"}` }),
        el("div", { class: "row" }, el("button", { type: "button", onclick: () => post("chosen", { n: c.n, ids: [] }).catch(bwSay(b)) }, "Cancel"),
          el("button", { type: "button", class: "primary", onclick: () => bwChoose(b, c) }, many ? "Choose files…" : "Choose a file…")));
      if (Date.now() - b.userAt < BW_USER_WAIT) bwWhenUp(b, () => bwChoose(b, c));
    }
    // its downloads: the bar's button, and its list if open
    bwDownloads(b);
  }
  // `open` now, or once the user's mouse button is up, if it is down: a Mac's own menu (a drop-down's list), opened
  // while the button is down, takes its release as a choice -- of the item put under the pointer, the one chosen
  // already -- and closes at once.
  function bwWhenUp(b, open) {
    if (b.down) b.later = open; else open();
  }
  // The user's own file chooser, for the page's: the files chosen sent, then given to the page.
  function bwChoose(b, c) {
    const input = el("input", { type: "file" });
    if (c.mode === "multiple") input.multiple = true;
    if (c.accept) input.accept = c.accept;
    input.addEventListener("change", () => {
      const list = [...input.files];
      if (list.length) bwUpload(b, list).then((ids) => post("chosen", { n: c.n, ids })).catch(bwSay(b));
    });
    input.click();
  }
  const bwPlace = (node, box) => Object.assign(node.style, { left: `${box[0]}px`, top: `${box[1]}px`,
    width: `${Math.max(box[2], 1)}px`, height: `${Math.max(box[3], 1)}px` });
  function bwPopClose(b) {
    if (b.pop) { b.pop.remove(); b.pop = null; }
  }
  function bwPopOpen(b, p) {
    bwPopClose(b);
    const box = p.box || [b.pointer.x, b.pointer.y, 0, 0];
    const back = () => b.stage.focus({ preventScroll: true });
    if (p.k === "select") {                          // a drop-down: the user's Chrome's own list, at the page's
      const s = el("select", { class: "pop-native", tabindex: "-1", "aria-hidden": "true" });
      let group = null;
      for (const o of p.options) {
        const opt = el("option", { text: o.t });
        opt.disabled = !!o.d;
        if (o.g && !(group && group.label === o.g)) s.append(group = el("optgroup", { label: o.g }));
        else if (!o.g) group = null;
        (group || s).append(opt);
      }
      s.selectedIndex = p.i;
      bwPlace(s, box);
      b.stage.append(s);
      s.getBoundingClientRect();                     // laid out first: its list opens where it is, not at the view's corner
      s.addEventListener("change", () => { const i = s.selectedIndex; bwPopClose(b); back(); post("choose", { n: p.n, index: i }).catch(bwSay(b)); });
      const own = () => {                            // a list of the panel's, under the field
        const items = [];
        let last = null;
        p.options.forEach((o, i) => {
          if (o.g && o.g !== last) items.push({ head: o.g });
          last = o.g;
          items.push({ label: o.t, on: i === p.i, disabled: o.d, run: () => post("choose", { n: p.n, index: i }).catch(bwSay(b)) });
        });
        bwMenu(b, box[0], box[1] + box[3], items, "list", { width: box[2] });
      };
      try { s.showPicker(); } catch (e) { s.remove(); return own(); }   // the browser shows none now
      b.pop = s;
      setTimeout(() => {                             // its list closed at once, nothing chosen and the user not on it since:
        if (b.pop === s && !s.matches(":open")) own();   // never shown (a Chrome with no window shows none)
      }, 300);
      return;
    }
    if (p.k === "picker") {                          // a date's or a color's: the user's Chrome's own picker
      const input = el("input", { type: p.type, class: "pop-native", tabindex: "-1", "aria-hidden": "true" });
      for (const k of ["min", "max", "step"]) if (p[k]) input.setAttribute(k, p[k]);
      input.value = p.value;
      const send = () => post("choose", { n: p.n, value: input.value }).catch(bwSay(b));
      input.addEventListener("change", () => { clearTimeout(b.colorT); send(); bwPopClose(b); back(); });
      if (p.type === "color") input.addEventListener("input", () => { clearTimeout(b.colorT); b.colorT = setTimeout(send, 150); });
      bwPlace(input, box);
      b.stage.append(input);
      input.getBoundingClientRect();                 // laid out first: its picker opens where it is
      try { input.showPicker(); b.pop = input; return; } catch (e) { input.remove(); }
      input.className = "";                          // the browser opens none now: the field, to open it from
      input.removeAttribute("style");
      const m = bwShield(el("div", { class: "bw-menu field" }, input,
        el("button", { type: "button", text: "Set", onclick: () => { send(); bwPopClose(b); back(); } })));
      b.stage.append(m);
      b.pop = m;
      bwPlace(m, [box[0], box[1] + box[3] + 2, 0, 0]);
      Object.assign(m.style, { width: "", height: "" });
      return;
    }
    if (p.k === "suggest") {                         // a field's suggestions, under it: the field keeps the keys
      return bwMenu(b, box[0], box[1] + box[3] + 2, p.options.map((o, i) => ({ label: o.t, note: o.l,
        run: () => post("choose", { n: p.n, index: i }).catch(bwSay(b)) })), "suggest", { focus: false, width: box[2] });
    }
    if (p.k === "menu") {                            // the right-click menu, where the page has none of its own
      const [x, y] = p.at || [b.pointer.x, b.pointer.y];
      const copy = (text) => navigator.clipboard.writeText(text).catch(bwSay(b));
      const nav = (action) => () => post("nav", { action }).catch(bwSay(b));
      const tab = (url) => () => post("tab", { action: "new", url }).catch(bwSay(b));
      const items = [];
      if (p.link) items.push({ label: "Open link in new tab", run: tab(p.link) }, { label: "Copy link address", run: () => copy(p.link) }, null);
      if (p.img) items.push({ label: "Open image in new tab", run: tab(p.img) }, { label: "Copy image address", run: () => copy(p.img) }, null);
      const own = (cut) => () => bwQueue(b, { type: "copy", cut, modifiers: 4 });   // the page's own copy, as Cmd+C's
      const paste = async () => {                      // as Cmd+V: the page's own paste, with the clipboard's formatting
        let text = "", html = "";
        try {
          for (const item of await navigator.clipboard.read()) {
            if (item.types.includes("text/plain")) text = await (await item.getType("text/plain")).text();
            if (item.types.includes("text/html")) html = await (await item.getType("text/html")).text();
          }
        } catch (e) { text = await navigator.clipboard.readText(); }
        if (text || html) bwQueue(b, { type: "paste", text, html, modifiers: 4 });
      };
      if (p.sel && p.editable) items.push({ label: "Cut", run: own(true) });
      if (p.sel) items.push({ label: "Copy", run: own(false) });
      if (p.editable) items.push({ label: "Paste", run: () => paste().catch(bwSay(b)) });
      if (p.sel || p.editable) items.push(null);
      items.push({ label: "Back", run: nav("back") }, { label: "Forward", run: nav("forward") }, { label: "Reload", run: nav("reload") }, null,
        { label: "Find in page…", run: () => bwFindOpen(b) },
        { label: "Pick this element", run: () => post("pick", { x, y }).catch(bwSay(b)) });
      return bwMenu(b, x, y, items);
    }
    if (p.k === "find") bwFindOpen(b);
  }
  // A menu of the panel's over the page, at (x, y): items {label, note?, run, on?, disabled?} | {head} | null (a
  // line); focused (its keys its own) unless `focus` is false, at least `width` wide.
  function bwMenu(b, x, y, items, kind = "", { focus = true, width = 0 } = {}) {
    bwPopClose(b);
    const m = bwShield(el("div", { class: `bw-menu ${kind}`.trim(), role: "menu" }));
    for (const it of items) {
      if (!it) { if (m.lastChild && m.lastChild.localName !== "hr") m.append(el("hr")); continue; }
      if (it.head) { m.append(el("div", { class: "grp", text: it.head })); continue; }
      const btn = el("button", { type: "button", role: "menuitem", class: it.on ? "on" : "", title: it.label, tabindex: focus ? null : "-1" },
        it.label, it.note ? el("span", { class: "note", text: it.note }) : null);
      btn.disabled = !!it.disabled;
      btn.addEventListener("click", () => { bwPopClose(b); b.stage.focus({ preventScroll: true }); it.run(); });
      m.append(btn);
    }
    if (m.lastChild && m.lastChild.localName === "hr") m.lastChild.remove();
    m.addEventListener("keydown", (ev) => {
      const all = [...m.querySelectorAll("button:not([disabled])")], i = all.indexOf(document.activeElement);
      if (ev.key === "Escape") { ev.preventDefault(); bwPopClose(b); b.stage.focus({ preventScroll: true }); }
      else if ((ev.key === "ArrowDown" || ev.key === "ArrowUp") && all.length) {
        ev.preventDefault();
        const down = ev.key === "ArrowDown", n = all.length;
        all[i < 0 ? (down ? 0 : n - 1) : (i + (down ? 1 : n - 1)) % n].focus();
      }
    });
    if (width) m.style.minWidth = `${width}px`;
    b.stage.append(m);
    b.pop = m;
    const w = b.stage.clientWidth, h = b.stage.clientHeight;
    m.style.left = `${Math.max(4, Math.min(x, w - m.offsetWidth - 4))}px`;
    m.style.top = `${y + m.offsetHeight + 4 > h ? Math.max(4, y - m.offsetHeight) : y}px`;
    if (focus) (m.querySelector("button.on:not([disabled])") || m.querySelector("button:not([disabled])"))?.focus({ preventScroll: true });
  }
  // The address bar's suggestions: the pages the Browsers went to (backend.py's `visited`: visited.py), under it as the
  // user types -- Up/Down to one (the box then has its address), Enter or a click opens it, Esc closes them (the box
  // has what was typed again); its x, or Shift+Delete on the one picked, forgets it. They lie over the page: in the ag
  // app the native page is then its still picture -- which the shade over the whole page makes sure of (`nativeReport`
  // looks at points across it for something over it), a click on it closing them.
  function bwHistory(b) {
    const list = el("div", { class: "bw-menu hist", id: "bw-hist", role: "listbox", "aria-label": "Visited pages", hidden: "" });
    const shade = el("div", { class: "hist-shade", hidden: "" });
    for (const n of [list, shade]) {
      bwShield(n);
      n.addEventListener("mousedown", (ev) => { ev.preventDefault(); ev.stopPropagation(); });   // the box keeps the keys
    }
    b.stage.append(shade, list);
    Object.entries({ role: "combobox", "aria-autocomplete": "list", "aria-controls": "bw-hist", "aria-expanded": "false" })
      .forEach(([k, v]) => b.addr.setAttribute(k, v));
    const shown = (u) => u.replace(/^https?:\/\//i, "").replace(/^www\./i, "").replace(/\/$/, "");
    let pages = [], at = -1, typed = "", asked = 0, timer = 0;
    const close = b.histClose = () => {
      asked++;
      clearTimeout(timer);
      list.hidden = shade.hidden = true;
      pages = [];
      at = -1;
      b.addr.setAttribute("aria-expanded", "false");
      b.addr.removeAttribute("aria-activedescendant");
    };
    function draw() {
      if (!pages.length || document.activeElement !== b.addr) return close();
      list.replaceChildren(...pages.map((p, i) => {
        const row = el("div", { class: "row" + (i === at ? " on" : ""), role: "option", id: `bw-hist-${i}`, "aria-selected": String(i === at),
          title: p.title ? `${p.title}\n${p.url}` : p.url },
          el("span", { class: "u", text: shown(p.url) }), p.title ? el("span", { class: "tt", text: p.title }) : null,
          el("button", { type: "button", class: "x", tabindex: "-1", title: "Forget this page (Shift+Delete)", "aria-label": "Forget this page", text: "×" }));
        row.addEventListener("click", (ev) => { if (ev.target.closest(".x")) forget(i); else go(p.url); });
        return row;
      }));
      const s = b.stage.getBoundingClientRect(), a = b.addr.getBoundingClientRect();
      const w = Math.min(Math.max(a.width, 360), s.width - 8);
      Object.assign(list.style, { width: `${w}px`, top: "4px", left: `${Math.max(4, Math.min(a.left - s.left, s.width - w - 4))}px` });
      list.hidden = false;
      shade.hidden = !NATIVE;
      b.addr.setAttribute("aria-expanded", "true");
      if (at >= 0) { b.addr.setAttribute("aria-activedescendant", `bw-hist-${at}`); list.children[at]?.scrollIntoView({ block: "nearest" }); }
      else b.addr.removeAttribute("aria-activedescendant");
    }
    async function ask() {
      const q = b.addr.value.trim(), n = ++asked;
      if (!q) return close();
      let got;
      try { got = await get("visited", { q }); } catch { return; }
      if (n !== asked || document.activeElement !== b.addr) return;
      pages = got.pages || [];
      at = -1;
      draw();
    }
    function go(url) {
      b.addr.value = url;
      b.addrForm.requestSubmit();
    }
    function forget(i) {
      const p = pages[i];
      if (!p) return;
      post("visited", { forget: p.url }).catch(bwSay(b));
      const picked = at;
      pages.splice(i, 1);
      if (picked === i) {                              // the one picked: the next takes its place, in the box too
        at = Math.min(i, pages.length - 1);
        b.addr.value = at >= 0 ? pages[at].url : typed;
      } else if (picked > i) at = picked - 1;
      draw();
    }
    b.addr.addEventListener("input", () => {
      typed = b.addr.value;
      clearTimeout(timer);
      timer = setTimeout(ask, 40);
    });
    b.addr.addEventListener("keydown", (ev) => {
      if (list.hidden) {
        if (ev.key === "ArrowDown" && b.addr.value.trim()) { ev.preventDefault(); typed = b.addr.value; ask(); }
        return;
      }
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        const n = pages.length;
        at = ev.key === "ArrowDown" ? (at + 1 >= n ? -1 : at + 1) : (at < 0 ? n - 1 : at - 1);
        b.addr.value = at < 0 ? typed : pages[at].url;
        draw();
      } else if (ev.key === "Escape") {
        ev.preventDefault();                           // (theirs, not the platform's: the SDK passes on no Esc taken)
        b.addr.value = typed;
        close();
      } else if ((ev.key === "Delete" || ev.key === "Backspace") && ev.shiftKey && at >= 0) {
        ev.preventDefault();
        forget(at);
      }
    });
    b.addr.addEventListener("blur", close);
    shade.addEventListener("click", () => { close(); b.stage.focus({ preventScroll: true }); });
  }
  // The find bar, in the Browser's bar (Cmd+F, where the page takes it not; or the right-click menu): Enter for the
  // next, Shift+Enter the one before, Esc to close it.
  function bwFindBar(b) {
    const input = el("input", { type: "text", spellcheck: "false", "aria-label": "Find in page", placeholder: "Find in page" });
    const count = el("span", { class: "n", "aria-live": "polite" });
    let seq = 0, timer = 0;
    const run = async (back, again) => {
      const q = input.value, mine = ++seq;
      if (!q) { count.textContent = ""; count.classList.remove("none"); return; }
      try {
        const r = await post("find", { q, back, again });
        if (mine !== seq) return;
        count.textContent = !r.count ? "No matches" : r.index >= 0 ? `${r.index + 1} of ${r.count}` : `${r.count} ${r.count === 1 ? "match" : "matches"}`;
        count.classList.toggle("none", !r.count);
      } catch (e) { if (mine === seq) count.textContent = ""; bwSay(b)(e); }
    };
    b.findRun = run;
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => run(false, false), 150); });
    input.addEventListener("keydown", (ev) => {
      ev.stopPropagation();                          // the bar's keys, not the platform's
      if (ev.key === "Enter") { ev.preventDefault(); run(ev.shiftKey, true); }
      else if (ev.key === "Escape") { ev.preventDefault(); bwFindClose(b); }
      else if ((ev.metaKey || ev.ctrlKey) && (ev.key === "f" || ev.key === "F")) { ev.preventDefault(); input.select(); }
    });
    const btn = (d, label, onclick) => el("button", { type: "button", title: label, "aria-label": label, onclick }, strokeIcon(d, 14));
    b.findInput = input; b.findCount = count;
    return el("div", { class: "bw-find", hidden: "" }, input, count,
      btn("M4 10 8 6l4 4", "Previous (Shift+Enter)", () => run(true, true)),
      btn("M4 6l4 4 4-4", "Next (Enter)", () => run(false, true)),
      btn("M4.5 4.5l7 7M11.5 4.5l-7 7", "Close (Esc)", () => bwFindClose(b)));
  }
  function bwFindOpen(b) {
    b.find.hidden = false;
    bwTakeKeys(b, () => { b.findInput.focus(); b.findInput.select(); });
    if (b.findInput.value) b.findRun(false, false);
  }
  function bwFindClose(b) {
    b.find.hidden = true;
    b.findCount.textContent = "";
    if (NATIVE) post("find", { q: "" }).catch(() => {});   // the native page's own find ended, its marks gone
    b.stage.focus({ preventScroll: true });
  }
  // What the agent waits for the user to do (its watches, core.py's `Browsers._watch`), or the page to show (its
  // background waits), under the bar, over the page -- in every view of the Browser, as its Chrome is kept running while
  // one is set: each with an x that cancels it (the agent told, and woken). One on a tab not shown says which.
  function bwWaits(b) {
    const st = b.state || {};
    const waits = st.watches || [];
    const sig = signature(waits.map((w) => [w.id, w.kind, w.says, w.tab, w.tab === (st.active || 0) + 1]));
    if (b.waits.dataset.sig === sig) return;
    b.waits.dataset.sig = sig;
    b.waits.hidden = !waits.length;
    b.waits.replaceChildren(...waits.map((w) => el("div", { class: w.kind === "wait" ? "wt ag" : "wt", title: w.kind === "wait"
        ? `The agent set ${w.id}: it goes on by itself once the page shows it, or is told it didn't`
        : `The agent set ${w.id}: it goes on by itself once the page shows it is done` },
      el("span", { class: "lbl", text: w.kind === "wait" ? "Agent waits for:" : "Waiting for you:" }), el("span", { class: "nm", text: w.says }),
      w.tab === (st.active || 0) + 1 ? null : el("span", { class: "tb", text: `tab ${w.tab}` }),
      el("button", { type: "button", "aria-label": `Stop waiting: ${w.says}`, title: "Stop waiting (the agent is told, and goes on)", text: "×",
        onclick: () => post("unwatch", { id: w.id }).catch(bwSay(b)) }))));
  }
  // What the Browser asks the user (core.py's `Browsers._ask`): whether agents of its group may use a site -- the agent
  // that asks named, and what it was doing -- for an hour, always, or not; answered for every Browser of the group.
  function bwAsks(b) {
    const asks = (b.state || {}).asks || [];
    const sig = signature(asks.map((a) => [a.n, a.site, a.who, a.what]));
    if (b.asks.dataset.sig === sig) return;
    b.asks.dataset.sig = sig;
    b.asks.hidden = !asks.length;
    const answer = (a, how) => post("site", { n: a.n, answer: how }).catch(bwSay(b));
    b.asks.replaceChildren(...asks.map((a) => el("div", { class: "ak" },
      el("span", { class: "q" }, el("b", { text: a.who }), " wants to use ", el("b", { text: a.site }),
        a.what ? el("span", { class: "wh", text: ` (${a.what})` }) : null),
      el("span", { class: "row" },
        el("button", { type: "button", title: "Agents of this group may use it for an hour", onclick: () => answer(a, "hour") }, "Allow for an hour"),
        el("button", { type: "button", title: "Agents of this group may use it from now on", onclick: () => answer(a, "always") }, "Always allow"),
        el("button", { type: "button", class: "no", title: "The agent is told you didn't allow it", onclick: () => answer(a, "deny") }, "Don't allow")))));
  }
  // The sites the user said agents of the Browser's group may, or may not, use: each taken back with ×.
  async function sitesSheet() {
    const list = el("div", { class: "list", role: "group", "aria-label": "Sites" });
    const note = el("div", { class: "note", text: "Loading…" });
    const sheet = bwShield(el("div", { class: "bw-sheet", role: "dialog", "aria-label": "Sites agents may use" },
      el("div", { class: "box" }, el("h4", { text: "Sites agents may use" }), note, list,
        el("div", { class: "row" }, el("button", { type: "button", onclick: () => sheet.remove() }, "Close")))));
    sheet.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { ev.preventDefault(); sheet.remove(); } });
    b.host.append(sheet);
    const draw = async () => {
      let sites;
      try { sites = (await get("sites")).sites || []; } catch (e) { note.textContent = e.message; note.classList.add("err"); return; }
      note.textContent = sites.length ? "For this group's agents. A site taken back is asked again."
        : "None yet: an agent asks you the first time it uses a site. This computer's own pages need no asking.";
      list.replaceChildren(...sites.map((s) => el("div", { class: "site" }, el("span", { text: s.site }),
        el("span", { class: "n", text: s.rule === "deny" ? "not allowed, for now" : s.until ? "for now" : "always" }),
        el("button", { type: "button", "aria-label": `Take back ${s.site}`, title: "Take it back: agents ask again", text: "×",
          onclick: () => post("sites", { site: s.site }).then(draw).catch(bwSay(b)) }))));
    };
    draw();
  }
  function agentName(a) {
    const name = typeof a.name === "string" ? a.name : a.name?.text;
    const first = (a.last_user_message || a.said || "").split("\n")[0].trim();
    return a.role === "coordinator" ? "Coordinator agent"
      : name || (first ? `“${first.length > 40 ? first.slice(0, 40).trimEnd() + "…" : first}”` : `Agent ${a.channel.slice(0, 8)}`);
  }

  // The same message-then-recipient interaction as Mail and Slack.
  async function bwSend(anchor, kind, ids, about) {
    if (b.sendSheet) return;
    const ask = el("textarea", { rows: "2", "aria-label": "What the agent should do", placeholder: "Add a message (optional)" });
    const list = el("div", { class: "list", role: "group", "aria-label": "Agents" });
    const err = el("div", { class: "note err", role: "alert" });
    const cancel = el("button", { type: "button", onclick: () => close() }, "Cancel");
    const sheet = bwShield(el("div", { class: "bw-sheet bw-send", role: "dialog", "aria-modal": "true", "aria-label": "Send to agent" },
      el("div", { class: "box" }, el("h4", { text: "Send to agent" }), el("div", { class: "note", text: about }),
        ask, list, el("div", { class: "row" }, err, cancel))));
    let busy = false, selected = 0;
    const rows = [];
    function close() {
      if (busy) return;
      sheet.remove();
      b.sendSheet = null;
      (anchor.isConnected ? anchor : b.stage).focus({ preventScroll: true });
      if (NATIVE) nativeReport();
    }
    async function send(a) {
      if (busy) return;
      const text = ask.value.trim();
      busy = true;
      cancel.disabled = true;
      err.textContent = "Sending…";
      list.setAttribute("aria-busy", "true");
      try {
        await post("send", { kind, ids, channel: a.channel, text });
        busy = false;
        close();
        say(`Sent to ${agentName(a)}.`);
      } catch (e) {
        busy = false;
        cancel.disabled = false;
        list.removeAttribute("aria-busy");
        err.textContent = e.message || "Could not send the message.";
      }
    }
    function mark(index) {
      rows[selected]?.classList.remove("on");
      selected = index;
      rows[selected].classList.add("on");
    }
    sheet.addEventListener("click", (e) => { if (e.target === sheet) close(); });
    sheet.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !e.isComposing) {
        e.preventDefault();
        close();
      }
    });
    ask.addEventListener("keydown", (e) => {
      if (e.isComposing || e.keyCode === 229 || !rows.length) return;
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        rows[selected].click();
      } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && !ask.value.includes("\n")) {
        e.preventDefault();
        mark((selected + (e.key === "ArrowDown" ? 1 : rows.length - 1)) % rows.length);
        rows[selected].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Tab" && e.shiftKey) {
        e.preventDefault();
        cancel.focus();
      }
    });
    cancel.addEventListener("keydown", (e) => {
      if (e.key === "Tab" && !e.shiftKey) {
        e.preventDefault();
        ask.focus();
      }
    });
    ask.addEventListener("input", () => { if (!busy) err.textContent = ""; });
    list.textContent = "Loading agents…";
    b.sendSheet = sheet;
    b.host.append(sheet);
    if (NATIVE) nativeReport();
    ask.focus();

    let listed;
    try {
      listed = await lighthouse.agents.list({ all: true });
    } catch (e) {
      if (!crew.length) err.textContent = e.message;
    }
    if (!sheet.isConnected) return;
    const byChannel = new Map((listed || []).map((a) => [a.channel, a]));
    for (const a of crew) byChannel.set(a.channel, { ...byChannel.get(a.channel), ...a });
    const status = (a) => Array.isArray(a.status) ? a.status : [a.status, ""];
    const rank = (a) => a.own ? 0 : a.role === "coordinator" ? 1 : 2;
    const agents = [...byChannel.values()].filter((a) => a.channel && (a.own || a.saved || status(a)[0] !== "closed"));
    agents.sort((x, y) => rank(x) - rank(y) || (y.last || 0) - (x.last || 0));
    if (!agents.length) {
      list.textContent = "No agents in this group.";
      return;
    }
    for (const [i, a] of agents.entries()) {
      const avatar = a.avatar
        ? el("img", { src: `${lighthouse.origin || ""}/avatars/${encodeURIComponent(a.avatar)}.svg`, alt: "" })
        : el("span", { class: "dot", "aria-hidden": "true" });
      rows.push(el("button", { type: "button", class: "recipient", onclick: () => send(a),
        onpointermove: () => mark(i), onfocus: () => mark(i) },
      avatar, el("span", { class: "nm", text: agentName(a) }),
      el("span", { class: "note", text: a.own ? "Browser’s agent" : status(a)[1] || "" })));
    }
    list.replaceChildren(...rows);
    mark(0);
  }

  function bwPicks(b) {
    const picks = b.state?.picks || [];
    const sig = signature(picks.map((p) => [p.id, p.label]));
    if (b.picks.dataset.sig === sig) return;
    b.picks.dataset.sig = sig;
    b.picks.hidden = !picks.length;
    b.picks.replaceChildren(el("span", { class: "lbl", text: "Picked:" }), ...picks.map((p) => el("span", { class: "pk", title: `${p.id}: ${p.label}` },
      el("span", { class: "id", text: p.id }), el("span", { class: "nm", text: p.label }),
      el("button", { type: "button", "aria-label": `Remove ${p.id}`, text: "×", onclick: () => post("unpick", { id: p.id }).catch(bwSay(b)) }))),
    el("button", { type: "button", class: "go", "aria-haspopup": "dialog", text: "Send to agent",
      onclick: (e) => bwSend(e.currentTarget, "picks", picks.map((p) => p.id), picks.length === 1 ? picks[0].label : `${picks.length} Browser captures`) }));
  }

  // Design mode's row, under the page: the changes the user made by hand and has not sent yet -- each undone by its
  // x -- sent to the agent, to make in the page's source, or all undone. Those sent stay drawn over the page until the
  // agent takes them off.
  function bwDesign(b) {
    const d = (b.state && b.state.design) || { on: false, pending: [], sent: 0 };
    b.designBtn.setAttribute("aria-pressed", String(!!d.on));
    const sig = signature([d.on, d.sent, d.in || 0, d.pending.map((c) => [c.id, c.label, c.what])]);
    if (b.design.dataset.sig === sig) return;
    b.design.dataset.sig = sig;
    b.design.hidden = !d.on && !d.pending.length && !d.sent && !d.in;
    const act = (action, more) => () => post("design", { action, ...more }).catch(bwSay(b));
    const n = d.pending.length;
    if (d.in) return void b.design.replaceChildren(      // a delayed start's countdown (the backend's design_later)
      el("span", { class: "lbl", text: `Design mode in ${d.in} s: hover what should stay open, and keep the pointer there` }),
      el("span", { class: "grow" }),
      el("button", { type: "button", class: "quiet", text: "Cancel", onclick: act("later") }));
    b.design.replaceChildren(
      el("span", { class: "lbl", text: n ? "Design changes:" : d.sent ? `${d.sent} sent to the agent, still shown on the page` : "Design mode: click an element on the page to change it" }),
      ...d.pending.map((c) => el("span", { class: "pk", title: `${c.label}\n${c.what}` },
        el("span", { class: "nm", text: c.what }),
        el("button", { type: "button", "aria-label": `Undo ${c.what}`, title: "Undo this change", text: "×", onclick: act("undo", { id: c.id }) }))),
      ...(n ? [el("span", { class: "grow" }),
        el("button", { type: "button", class: "go", text: "Send to agent", "aria-haspopup": "dialog",
          onclick: (e) => bwSend(e.currentTarget, "design", d.pending.map((c) => c.id), `${n} design change${n === 1 ? "" : "s"}`) }),
        el("button", { type: "button", class: "quiet", text: "Undo all", onclick: act("reset") })] : []));
  }

  // ---------------------------------------------------------------- its downloads: the bar's button, and its list
  // The button shows once the Browser has a download (the backend's `downloads`, kept in its database: the latest 50):
  // a ring round it filling while any runs (going round while a size is unknown), a dot once one has ended that the
  // list was not opened on since (`seen`, the backend's), a nudge as one begins. Its list, under it as Chrome's: each
  // download newest first -- its name; its size, or how far it got; its site; when; whose (the user's, or the
  // agent's action's) -- one done shown in the Finder, opened in the Files app (its link: Lighthouse's file viewers),
  // its path copied, never opened by the app it is of; one running canceled; the folder they go to opened. It lies
  // over the page: in the desktop app the native page is its still picture meanwhile -- a shade over the screen makes
  // sure of it (`nativeReport`, as for the address bar's suggestions), a click on it closing the list.
  function dlBytes(n) {
    return n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB`
      : n >= 1e3 ? `${Math.round(n / 1e3)} KB` : `${n} bytes`;
  }
  function bwDownloadsButton(b) {
    const ring = svgEl("svg", { class: "ring", viewBox: "0 0 30 30", "aria-hidden": "true" });
    b.dlArc = svgEl("circle", { class: "arc", cx: 15, cy: 15, r: 13, "stroke-dasharray": RING.toFixed(2), "stroke-dashoffset": RING.toFixed(2) });
    ring.append(svgEl("circle", { class: "track", cx: 15, cy: 15, r: 13 }), b.dlArc);
    b.dlDot = el("span", { class: "dot", hidden: "", "aria-hidden": "true" });
    const button = el("button", { type: "button", class: "dl-btn", hidden: "", title: "Downloads", "aria-label": "Downloads",
      "aria-haspopup": "dialog", "aria-expanded": "false", onclick: () => (b.dlList ? bwDlClose(b) : bwDlOpen(b)) },
    ring, strokeIcon(ICONS.download, 16), b.dlDot);
    button.addEventListener("animationend", (ev) => { if (ev.animationName === "bw-dl-arrive") button.classList.remove("arrived"); });
    return button;
  }
  function bwDownloads(b) {
    const ds = (b.state && b.state.downloads) || [];
    const running = ds.filter((d) => d.state === "running");
    b.dlBtn.hidden = !ds.length;
    if (!ds.length && b.dlList) bwDlClose(b);
    const sized = running.every((d) => d.total > 0);
    const got = running.reduce((s, d) => s + d.received, 0), all = running.reduce((s, d) => s + d.total, 0);
    b.dlBtn.classList.toggle("running", running.length > 0);
    b.dlBtn.classList.toggle("unsized", running.length > 0 && !sized);
    const part = running.length && sized && all ? Math.min(1, got / all) : 0.25;
    b.dlArc.setAttribute("stroke-dashoffset", (RING * (1 - part)).toFixed(2));
    const fresh = ds.some((d) => d.state !== "running" && !d.seen);
    b.dlDot.hidden = !fresh || !!b.dlList;
    const label = running.length ? `Downloads: ${running.length} running` : fresh ? "Downloads: new" : "Downloads";
    if (b.dlBtn.title !== label) { b.dlBtn.title = label; b.dlBtn.setAttribute("aria-label", label); }
    // one begun since this panel last looked: the button nudged (not on the panel's first state)
    const top = ds.length ? ds[ds.length - 1].n : 0;
    if (b.dlTop !== undefined && top > b.dlTop) {
      b.dlBtn.classList.remove("arrived");
      void b.dlBtn.offsetWidth;                        // (the animation again, from its start)
      b.dlBtn.classList.add("arrived");
    }
    b.dlTop = top;
    if (!b.dlList) return;
    if (fresh && !b.dlSeeing) {                        // the list open: what ended is seen
      b.dlSeeing = true;
      post("download", { action: "seen" }).catch(() => {}).finally(() => { b.dlSeeing = false; });
    }
    bwDlRows(b, ds);
  }
  function bwDlOpen(b) {
    closeMore();
    const rows = el("div", { class: "rows" });
    const clear = el("button", { type: "button", class: "lnk", title: "Take the finished ones off the list. Their files stay.",
      onclick: () => post("download", { action: "clear" }).catch(bwSay(b)) }, "Clear list");
    const m = bwShield(el("div", { class: "bw-menu bw-dl-menu", role: "dialog", "aria-label": "Downloads", tabindex: "-1" },
      el("div", { class: "head", text: "Downloads" }), rows,
      el("div", { class: "foot" }, el("button", { type: "button", class: "lnk",
        onclick: () => post("download", { action: "folder" }).catch(bwSay(b)) }, "Open downloads folder"), clear)));
    m.addEventListener("keydown", (ev) => {
      if (ev.key !== "Escape") return;
      ev.preventDefault();
      bwDlClose(b);
      b.dlBtn.focus();
    });
    const shade = bwShield(el("div", { class: "dl-shade" }));
    if (NATIVE) b.stage.append(shade);
    b.host.append(m);
    b.dlList = { root: m, rows, clear, shade, kept: new Map() };
    const top = Math.round(b.dlBtn.getBoundingClientRect().bottom + 4);
    m.style.top = `${top}px`;
    m.style.maxHeight = `${Math.max(160, b.host.clientHeight - top - 8)}px`;   // (the panel's height below the button)
    b.dlBtn.setAttribute("aria-expanded", "true");
    bwDownloads(b);
    m.focus({ preventScroll: true });
  }
  function bwDlClose(b) {
    if (!b.dlList) return;
    b.dlList.root.remove();
    b.dlList.shade.remove();
    b.dlList = null;
    b.dlBtn.setAttribute("aria-expanded", "false");
    bwDownloads(b);
  }
  // The list's rows, newest first, each kept by its download (`n`) and changed in place: a Cancel pressed while its
  // progress comes is not taken from under the pointer.
  function bwDlRows(b, ds) {
    const L = b.dlList;
    for (const [n, r] of L.kept) if (!ds.some((d) => d.n === n)) { r.root.remove(); L.kept.delete(n); }
    [...ds].reverse().forEach((d, i) => {
      let r = L.kept.get(d.n);
      if (!r) L.kept.set(d.n, (r = bwDlRow(b)));
      r.update(d);
      if (L.rows.children[i] !== r.root) L.rows.insertBefore(r.root, L.rows.children[i] || null);
    });
    L.clear.disabled = !ds.some((d) => d.state !== "running");
  }
  function bwDlRow(b) {
    const nm = el("div", { class: "nm" }), meta = el("div", { class: "meta" }), fill = el("i"), acts = el("div", { class: "acts" });
    const bar = el("div", { class: "bar", hidden: "" }, fill);
    const root = el("div", { class: "row", role: "group" }, el("span", { class: "ic" }, strokeIcon(ICONS.file, 18)),
      el("div", { class: "body" }, nm, meta, bar, acts));
    const act = (label, run) => el("button", { type: "button", class: "lnk", onclick: run }, label);
    const ask = (body) => () => post("download", body).catch(bwSay(b));
    let shownActs = "";
    return {
      root,
      update(d) {
        root.className = `row ${d.state}${d.gone ? " gone" : ""}`;
        root.setAttribute("aria-label", d.name);
        nm.textContent = d.name;
        nm.title = d.path || d.name;
        const said = d.state === "running" ? (d.total ? `${dlBytes(d.received)} of ${dlBytes(d.total)}` : dlBytes(d.received))
          : d.state === "done" ? (d.gone ? "File deleted" : dlBytes(d.total || d.received))
            : d.state === "canceled" ? "Canceled" : "Failed";
        meta.textContent = [said, d.site, d.state === "running" ? "" : ago(d.ended || d.started),
          d.by === "agent" ? "by the agent" : "by you"].filter(Boolean).join(" · ");
        bar.hidden = d.state !== "running";
        bar.classList.toggle("unsized", !d.total);
        fill.style.width = d.total ? `${Math.min(100, (100 * d.received) / d.total).toFixed(1)}%` : "";
        const which = `${d.state} ${d.gone}`;
        if (which === shownActs) return;
        shownActs = which;
        acts.replaceChildren(...(d.state === "running" ? [act("Cancel", ask({ action: "cancel", n: d.n }))]
          : d.state === "done" && !d.gone ? [act(MAC ? "Show in Finder" : "Show in folder", ask({ action: "reveal", n: d.n })),
            act("Open in Files", () => bwOpenInFiles(b, d.path)),
            act("Copy path", () => navigator.clipboard.writeText(d.path).then(() => say("Copied the path")).catch(bwSay(b)))]
            : []));
      },
    };
  }
  // A download's file opened in the Files app -- its link (the Files app's file/<path...>), one open shown, else a new
  // one -- and the list closed.
  function bwOpenInFiles(b, path) {
    const href = `ag://files/file/${path.replace(/^\/+/, "").split("/").map(encodeURIComponent).join("/")}`;
    lighthouse.ui.link(href).then(() => bwDlClose(b), bwSay(b));
  }

  // ---------------------------------------------------------------- "⋯": the logins of the user's Chrome, imported
  function closeMore() { if (b.more) { b.more.remove(); b.more = null; } }
  function moreMenu() {
    if (b.more) return closeMore();
    bwDlClose(b);
    const st = b.state || {}, mine = st.chrome === "mine", tab = (st.tabs || [])[st.active];
    const item = (label, kb, run, extra = {}) => el("button", { type: "button", role: "menuitem", onclick: () => { closeMore(); run(); }, ...extra },
      el("span", { text: label }), kb ? el("span", { class: "kb", text: kb }) : null);
    const z = Math.round((tab?.zoom || 1) * 100);
    const zs = el("span", { class: "z", text: `${z}%` });
    const zoomBtn = (label, text, step) => el("button", { type: "button", "aria-label": label, title: label, text,
      onclick: () => bwZoom(b, step).then((r) => { if (r && r.zoom) zs.textContent = `${Math.round(r.zoom * 100)}%`; }) });
    const m = bwShield(el("div", { class: "bw-menu bw-more-menu", role: "menu" },
      item("New tab", `${KEY}T`, () => bwNewTab(b)),
      item("Reopen closed tab", `${MAC ? "⇧⌘" : "Ctrl+Shift+"}T`, () => post("tab", { action: "reopen" }).catch(bwSay(b)),
        { disabled: st.closed ? null : "" }),
      el("hr"),
      NATIVE ? el("div", { class: "zoomrow" }, el("span", { text: "Zoom" }), zoomBtn("Zoom out", "−", -1),
        zs, zoomBtn("Zoom in", "+", 1)) : null,
      item("Find in page…", `${KEY}F`, () => bwFindOpen(b)),
      item("Design mode in 3 seconds", "", () => post("design", { action: "later" }).catch(bwSay(b)),
        { title: "Then hover a menu or card open: the mode holds it open as it turns on" }),
      el("hr"),
      item("Sites agents may use…", "", () => sitesSheet()),
      el("button", { type: "button", role: "menuitem", disabled: mine ? "" : null,
        title: mine ? "Already uses your Chrome's logins" : "Copy site logins from your Chrome to the Browsers",
        onclick: () => { closeMore(); logins(); } }, "Import logins from your Chrome…")));
    b.host.append(m);
    b.more = m;
    m.style.top = `${Math.round(b.moreBtn.getBoundingClientRect().bottom + 4)}px`;
    m.querySelector("button:not([disabled])")?.focus();
  }
  async function logins() {
    const note = el("div", { class: "note", text: "Waiting for Chrome. Click Allow in its “Allow remote debugging?” dialog." });
    const filter = el("input", { type: "text", placeholder: "Filter sites", spellcheck: "false", "aria-label": "Filter sites", hidden: "" });
    const list = el("div", { class: "list", role: "group", "aria-label": "Sites", hidden: "" });
    const count = el("span", { class: "note" });
    const take = el("button", { type: "button", class: "primary", disabled: "" }, "Import");
    const sheet = bwShield(el("div", { class: "bw-sheet", role: "dialog", "aria-label": "Import logins" },
      el("div", { class: "box" }, el("h4", { text: "Import logins from your Chrome" }), note, filter, list,
        el("div", { class: "row" }, count, el("button", { type: "button", onclick: () => sheet.remove() }, "Cancel"), take))));
    sheet.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { ev.preventDefault(); sheet.remove(); } });
    b.host.append(sheet);
    const picked = new Set();
    let sites = [];
    const draw = () => {
      const q = filter.value.trim().toLowerCase();
      list.replaceChildren(...sites.filter((x) => !q || x.site.includes(q)).map((x) => el("label", {},
        Object.assign(el("input", { type: "checkbox", onchange: (ev) => { if (ev.target.checked) picked.add(x.site); else picked.delete(x.site); drawCount(); } }), { checked: picked.has(x.site) }),
        el("span", { text: x.site }), el("span", { class: "n", text: `${x.cookies}` }))));
    };
    const drawCount = () => {
      count.textContent = picked.size ? `${picked.size} picked` : "";
      if (picked.size) take.removeAttribute("disabled"); else take.setAttribute("disabled", "");
    };
    filter.addEventListener("input", draw);
    try {
      sites = (await get("logins")).sites || [];
    } catch (e) {
      note.textContent = e.message;
      note.classList.add("err");
      return;
    }
    note.textContent = `Your Chrome has cookies for ${sites.length} sites. Choose which logins to share with every Browser and its agent.`;
    filter.hidden = list.hidden = false;
    draw();
    filter.focus();
    take.addEventListener("click", async () => {
      take.setAttribute("disabled", "");
      try {
        const got = await post("logins", { sites: [...picked] });
        const done = got.imported.map((i) => `${i.site} (${i.cookies} cookie${i.cookies === 1 ? "" : "s"})`).join(", ");
        const again = got.reloaded ? ` Reloaded ${got.reloaded} tab${got.reloaded === 1 ? "" : "s"}.` : "";
        note.textContent = `Imported: ${done}.${again}`;
        note.classList.remove("err");
        filter.hidden = list.hidden = true;
        count.textContent = "";
      } catch (e) {
        count.textContent = e.message;
        drawCount();
      }
    });
  }

  // ---------------------------------------------------------------- started
  // a link clicked in the platform, in an agent's pane (the open-url intent): opened here -- in the tab shown, if this
  // Browser was just opened for it, else in a new tab (backend.py's `open`)
  lighthouse.intents.on("open-url", (d) => {
    if (d && d.url) post("open", { url: String(d.url) }).catch(bwSay(b));
  });
  // a link to one of its tabs clicked in the platform (`ag://browser/tab/<its id>`, app.toml's [[links]]), or its
  // notification of a watch opened (its `where`: the tab's id) -- the panel shown first: that tab shown
  const showTab = (id) => { if (id) post("tab", { action: "switch", id: String(id) }).catch(bwSay(b)); };
  if (lighthouse.links && lighthouse.links.onOpen)
    lighthouse.links.onOpen((form, values) => { if (form === "tab/<tab>") showTab(values && values.tab); });
  if (lighthouse.notices && lighthouse.notices.onOpen) lighthouse.notices.onOpen((where) => showTab(where && where.tab));
  // its agent's next message, seen by the backend, puts the picks away: drawn again with the state that says so
  if (NATIVE) lighthouse.ui.nativeStills((still) => nativeStill(still));
  bwListen(b);
  bwDraw(b);
  requestAnimationFrame(() => bwResize(b));
})();
