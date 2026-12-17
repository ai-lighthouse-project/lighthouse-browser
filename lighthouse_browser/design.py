"""The Browser's design mode: the user changes how a page looks by hand -- drags an element's margins and padding, types
its sizes, font and colors, rewrites its text -- and the changes are handed to the agent to make in the page's source.
Nothing here knows how a page is built (plain CSS, Tailwind, a component library): a change says which element, which
CSS rule gave it the value, where that rule comes from as far as the page tells, and the value before and after; the
agent, working in the project, writes it the way that project does its styling.

What each piece is:

    in the page           DESIGN_JS, in a world of its own (DESIGN_WORLD: the page's scripts neither see nor change it),
                          put in a tab's pages when design mode is first turned on in it (core's `Browser.set_design`).
                          While the mode is on, a cover over the page takes every pointer event -- the page gets none --
                          and draws, in a closed shadow root: the element under the pointer outlined; the one clicked
                          with its margin and padding as bands, a handle on each side of each, and a panel of its values.
                          It tells the Browser, by its binding (DESIGN_BINDING), what the user selected and each change
                          once its gesture ends
    a change, live        never written to the page's own styles: every live change is one rule of a stylesheet of the
                          script's own (document.adoptedStyleSheets), `<the rule's selector> { <property>: <value>
                          !important }` inside the rule's own @media -- so every element the rule styles changes, as
                          they will once the source is edited -- or, for "only this element", the same under an
                          attribute put on the element (MARK). Text is changed in the page's own nodes. The sheet is
                          drawn again from the list the Browser keeps (`__agDesignUI.set`): undoing one, or a reload,
                          is the list given again
    which rule            `targets`: of what Chrome says of the selected element (CSS.getMatchedStylesForNode), the rule
                          whose declaration wins for each property the mode changes -- that is the one a change is
                          made in -- and, for a property no rule of the page sets, the element's most specific rule
    where a rule is from  `where`: its stylesheet's address or the <style> element that holds it (a dev server's own
                          mark of the file it came from: `data-vite-dev-id`), its line there, and, where the sheet has
                          a source map (`SourceMap`), the file and line it was written in
    what the agent reads  `lines`: the changes as it is told them, by element

Standard library only."""
import base64
import bisect
import json
import re
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

DESIGN_WORLD = "ag-design"          # the world DESIGN_JS runs in, in a tab's pages
DESIGN_BINDING = "__agDesignSay"    # how it tells the Browser (Runtime.addBinding, in that world only)
MARK = "data-ag-design"             # the attribute put on an element changed alone: its rule's selector
MAX_VALUE = 200                     # the most characters of a property's value
MAX_TEXT = 2_000                    # ... of an element's text, before or after
MAX_HTML = 20_000                   # ... of its markup, where its words have elements of their own (bold, a link)
MAX_MAP = 8_000_000                 # the most characters of a source map read
KEEP = 200                          # the most changes kept, sent or not

#: The properties the mode changes: what its panel shows, and all a page's script may ask the Browser to record.
PROPS = ("margin-top", "margin-right", "margin-bottom", "margin-left",
         "padding-top", "padding-right", "padding-bottom", "padding-left",
         "width", "height", "gap", "font-size", "font-weight", "line-height", "letter-spacing", "text-align",
         "color", "background-color", "border-radius", "opacity")
#: A shorthand among them: the longhands a rule may set it by.
PARTS = {"gap": ("row-gap", "column-gap"),
         "border-radius": ("border-top-left-radius", "border-top-right-radius", "border-bottom-right-radius",
                           "border-bottom-left-radius")}
#: The stylesheet's own marks of the file it was written in, on the <style> element a dev server or a framework put in
#: the page: Vite's, Next's, webpack's style-loader's (none), Emotion's and styled-components' (which name no file).
FILE_MARKS = ("data-vite-dev-id", "data-n-href", "data-href", "data-source", "data-file")


# ---- which rule a change is made in ------------------------------------------------------------------------------

def _selector(rule: dict) -> str:
    """A rule's selector as a stylesheet of its own can have it: a nested rule's (CSS nesting) with its parents'
    written out, innermost first in `nestingSelectors`."""
    text = str((rule.get("selectorList") or {}).get("text") or "").strip()
    for parent in rule.get("nestingSelectors") or []:
        parent = str(parent).strip()
        if not parent:
            continue
        text = text.replace("&", f":is({parent})") if "&" in text else f":is({parent}) {text}"
    return text


def _wraps(rule: dict) -> List[str]:
    """The at-rules a rule is inside, innermost first, as text to wrap one of the same selector in: its @media (also a
    sheet linked or imported for a medium), @container and @supports. Its @layer and @scope are left out: a change
    is drawn over the page's rules whatever their layer."""
    out: List[str] = []
    for m in rule.get("media") or []:
        text = str(m.get("text") or "").strip()
        if text and text.lower() != "all":
            out.append(f"@media {text}")
    for c in rule.get("containerQueries") or []:
        text = str(c.get("text") or "").strip()
        if text:
            name = str(c.get("name") or "").strip()
            out.append(f"@container {name + ' ' if name else ''}{text}")
    for s in rule.get("supports") or []:
        text = str(s.get("text") or "").strip()
        if text and s.get("active", True):
            out.append(f"@supports {text}")
    return out


def _declares(style: dict, prop: str) -> Optional[dict]:
    """How a rule's declarations set `prop`, if they do: {"important", "text"} -- `text`, the declaration as written
    that sets it (the property's own, or the shorthand that holds it: `padding: 8px 12px` for padding-left). Chrome
    lists a shorthand's longhands beside it, without text."""
    names = (prop, *PARTS.get(prop, ()))
    found = None
    for p in style.get("cssProperties") or []:
        if p.get("disabled") or p.get("parsedOk") is False or p.get("name") not in names:
            continue
        found = {"important": bool(p.get("important")), "text": ""}     # (the last of them: it wins in its rule)
    if found is None:
        return None
    written = [p for p in style.get("cssProperties") or [] if p.get("text") and not p.get("disabled")
               and p.get("parsedOk") is not False]
    for p in reversed(written):
        name = str(p.get("name") or "")
        if name in names or prop.startswith(name + "-") or any(n.startswith(name + "-") for n in names):
            found["text"] = " ".join(str(p["text"]).strip().rstrip(";").split())[:MAX_VALUE]
            break
    return found


def _broad(selector: str) -> bool:
    """A selector that names no class, id or attribute: a tag's or everything's (`*`, `body`, `ul li`) -- a reset, not
    the rule to put a new declaration in."""
    return not re.search(r"[.#\[]", selector)


def targets(matched: dict) -> dict:
    """Of what Chrome says styles an element (CSS.getMatchedStylesForNode's answer): the page's own rules that do, in
    the cascade's order, and for each of PROPS the one a change of it is made in.

    -> {"rules": [{"selector", "wraps", "sheet", "line", "column", "declared": {prop: text}}],
        "targets": {prop: its rule's index, or -1: the element's own style attribute sets it},
        "primary": the index of the rule a property none sets is added to, or None}"""
    rules: List[dict] = []
    wins: Dict[str, Tuple[int, bool]] = {}               # prop -> (the rule's index, important)
    for entry in matched.get("matchedCSSRules") or []:   # in the cascade's order: a later one wins
        rule = entry.get("rule") or {}
        style = rule.get("style") or {}
        selector = _selector(rule)
        if rule.get("origin") != "regular" or not rule.get("styleSheetId") or not selector:
            continue                                     # (the browser's own, an extension's: not the page's source)
        start = ((rule.get("selectorList") or {}).get("selectors") or [{}])[0].get("range") or style.get("range") or {}
        this = {"selector": selector, "wraps": _wraps(rule), "sheet": rule["styleSheetId"],
                "line": int(start.get("startLine") or 0), "column": int(start.get("startColumn") or 0), "declared": {}}
        index = len(rules)
        rules.append(this)
        for prop in PROPS:
            d = _declares(style, prop)
            if d is None:
                continue
            this["declared"][prop] = d["text"]
            held = wins.get(prop)
            if held is None or d["important"] or not held[1]:
                wins[prop] = (index, d["important"])
    out: Dict[str, int] = {p: i for p, (i, _) in wins.items()}
    inline = matched.get("inlineStyle") or {}
    for prop in PROPS:
        d = _declares(inline, prop)
        if d is not None and (d["important"] or prop not in wins or not wins[prop][1]):
            out[prop] = -1
    primary = next((i for i in range(len(rules) - 1, -1, -1) if not _broad(rules[i]["selector"])), None)
    return {"rules": rules, "targets": out, "primary": primary}


# ---- where a rule comes from --------------------------------------------------------------------------------------

_B64 = {c: i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")}


class SourceMap:
    """A stylesheet's source map (version 3, not sectioned): the file and line a place in the sheet was written at."""

    def __init__(self, text: str, base: str = ""):
        data = json.loads(text[text.index("{"):] if text.lstrip().startswith(")]}'") else text)
        if not isinstance(data, dict) or "mappings" not in data:
            raise ValueError("not a source map")
        root = str(data.get("sourceRoot") or "")
        self.sources = [_joined(base, root, str(s or "")) for s in data.get("sources") or []]
        self.lines: List[List[Tuple[int, int, int]]] = []     # per line of the sheet: (column, source, its line)
        src = line = 0
        for part in str(data["mappings"]).split(";"):
            col = 0
            here: List[Tuple[int, int, int]] = []
            for seg in part.split(","):
                v = _vlq(seg)
                if not v:
                    continue
                col += v[0]
                if len(v) >= 4:
                    src += v[1]
                    line += v[2]
                    here.append((col, src, line))
            self.lines.append(here)

    def original(self, line: int, column: int) -> Optional[Tuple[str, int]]:
        """(The file, its line from 1) the sheet's `line` (from 0), `column` was written at; None if it says none."""
        if not 0 <= line < len(self.lines) or not self.lines[line]:
            return None
        here = self.lines[line]
        at = max(0, bisect.bisect_right([s[0] for s in here], column) - 1)
        _, src, src_line = here[at]
        if not 0 <= src < len(self.sources):
            return None
        return self.sources[src], src_line + 1


def _vlq(seg: str) -> List[int]:
    out, value, shift = [], 0, 0
    for ch in seg:
        digit = _B64.get(ch)
        if digit is None:
            return []
        value |= (digit & 31) << shift
        if digit & 32:
            shift += 5
            continue
        out.append(-(value >> 1) if value & 1 else value >> 1)
        value = shift = 0
    return out


def _joined(base: str, root: str, source: str) -> str:
    """A source's name as the agent is to read it: the map's own if it is a path or a bundler's (webpack://...), else
    against its root and the map's address -- an address of this computer's dev server kept as its path."""
    if re.match(r"^[a-z][a-z0-9+.-]*:", source, re.I) and not source.lower().startswith(("http:", "https:")):
        return source
    full = urllib.parse.urljoin(base, (root.rstrip("/") + "/" if root else "") + source) if base or root else source
    parsed = urllib.parse.urlsplit(full)
    if parsed.scheme in ("http", "https"):
        return urllib.parse.unquote(parsed.path) or full
    return full


def inline_map(url: str) -> Optional[str]:
    """A source map given in its own address (a data: URL), as text; None for one to be fetched."""
    if not url.startswith("data:"):
        return None
    head, _, body = url[5:].partition(",")
    try:
        if head.endswith(";base64"):
            return base64.b64decode(body + "=" * (-len(body) % 4)).decode("utf-8", "replace")
        return urllib.parse.unquote(body)
    except (ValueError, UnicodeError):
        return None


def where(rule: dict, header: Optional[dict], attrs: Optional[Dict[str, str]] = None,
          source_map: Optional[SourceMap] = None) -> dict:
    """Where one of `targets`' rules comes from, as far as the page tells: {"sheet", "line"} -- its stylesheet's address
    (or what holds it: a <style> element, with the file a dev server marked it as from), the rule's line there -- and
    {"file", "file_line"} where its source map names them. `header`: its sheet's (CSS.styleSheetAdded); `attrs`: the
    attributes of the element that holds the sheet."""
    header, attrs = header or {}, attrs or {}
    line, column = int(rule.get("line") or 0), int(rule.get("column") or 0)
    out: Dict[str, Any] = {}
    marked = next((attrs[a] for a in FILE_MARKS if attrs.get(a)), "")
    url = str(header.get("sourceURL") or "")
    if marked:
        out["sheet"], out["line"] = marked, line + 1
    elif header.get("isInline") and not header.get("isMutable"):   # a <style> the page's HTML has: its line in the page
        out["sheet"] = f"a <style> element in {url}" if url else "a <style> element in the page"
        out["line"] = line + 1 + int(header.get("startLine") or 0)
    elif url:
        out["sheet"], out["line"] = url, line + 1
    elif header.get("isConstructed"):
        out["sheet"] = "a stylesheet a script made (constructed)"
    else:
        ident = attrs.get("id") or attrs.get("data-emotion") or attrs.get("data-styled") or ""
        out["sheet"] = "a <style> element a script put in the page" + (f" ({ident})" if ident else "")
        out["line"] = line + 1
    if source_map is not None:
        try:
            got = source_map.original(line, column)
        except (IndexError, ValueError):
            got = None
        if got:
            out["file"], out["file_line"] = got
    return out


# The names of the components that draw an element, innermost first, as its framework keeps them on it: React's (its
# fiber: a component's name, and where it was written when the build says), Vue's, Svelte's. Run in the page's own
# world -- a framework's marks are its script's, which an isolated world does not see -- and only reads.
COMPONENT_JS = r"""function (el) {
  const out = [], skip = /^(Fragment|Suspense|StrictMode|Provider|Consumer|Context|ForwardRef|Memo|Anonymous|_?c\d*)$/;
  try {
    const key = Object.keys(el).find((k) => k.startsWith('__reactFiber$') || k.startsWith('__reactInternalInstance$'));
    for (let f = key && el[key], n = 0; f && out.length < 4 && n < 80; f = f.return, n++) {
      const t = f.type;
      if (!t || typeof t === 'string') continue;
      const name = t.displayName || t.name || (t.render && (t.render.displayName || t.render.name)) || (t.type && (t.type.displayName || t.type.name));
      if (typeof name !== 'string' || !name || skip.test(name)) continue;
      const s = f._debugSource;
      out.push(s && s.fileName ? `${name} (${s.fileName}:${s.lineNumber})` : name);
    }
    for (let v = !out.length && el.__vueParentComponent, n = 0; v && out.length < 4 && n < 40; v = v.parent, n++) {
      const t = v.type || {}, name = t.name || t.__name;
      if (name || t.__file) out.push(t.__file ? `${name || 'component'} (${t.__file})` : name);
    }
    const m = !out.length && el.__svelte_meta;
    if (m && m.loc && m.loc.file) out.push(`${m.loc.file}:${m.loc.line}`);
  } catch (e) { /* a page's own objects: nothing told of them */ }
  return out.map((s) => String(s).slice(0, 200));
}"""


# ---- what the agent is told ---------------------------------------------------------------------------------------

def what(change: dict) -> str:
    """A change in a few words, as the Browser's panel lists it."""
    if change.get("kind") == "text":
        if not change.get("after"):
            return "text deleted"
        return f"text → {json.dumps(_cut(change.get('after', ''), 60), ensure_ascii=False)}"
    if change.get("kind") == "move":
        return f"moved: place {change.get('before')} → {change.get('after')}"
    return f"{change.get('prop')}: {change.get('before')} → {change.get('after')}"


def _cut(text: str, most: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most - 1] + "…"


def _place(change: dict) -> str:
    """Where a style change is made: its rule, the elements it styles, where it is from and what it holds now -- or the
    element alone."""
    if change.get("scope") != "rule":
        return "on this element only"
    out = f"in the rule `{change.get('selector')}`"
    for wrap in change.get("wraps") or []:
        out += f", inside {wrap}"
    notes = []
    count = change.get("count")
    if isinstance(count, int) and count > 0:
        notes.append(f"styles {count} element{'s' if count != 1 else ''} on the page")
    w = change.get("where") or {}
    if w.get("file"):
        notes.append(f"written at {w['file']}:{w.get('file_line')}")
    if w.get("sheet"):
        notes.append(f"{'served as ' if w.get('file') else 'from '}{w['sheet']}" + (f", line {w['line']}" if w.get("line") else ""))
    declared = change.get("declared")
    notes.append(f"it now has `{declared}`" if declared else "it does not set this property yet")
    return out + " (" + "; ".join(notes) + ")"


def lines(changes: List[dict]) -> List[str]:
    """The changes as the agent reads them: under each element -- what it is, where it is in the page, the components
    that draw it, a picture of it with the changes on -- its changes, each with its id. Two texts at one path are two
    elements there in turn, each under its own heading."""
    out: List[str] = []
    seen: Dict[Tuple[str, str], List[List[dict]]] = {}
    for c in changes:
        groups = seen.setdefault((str(c.get("url") or ""), str(c.get("path") or "")), [[]])
        if c.get("kind") == "text" and any(x.get("kind") == "text" for x in groups[-1]):
            groups.append([])                    # another element at that path, one the page put in the first's place
        groups[-1].append(c)                     # (one element's text is one change: `Browser._design_text`)
    for (url, path), group in ((k, g) for k, gs in seen.items() for g in gs):
        first = group[0]
        # A text change knows its element (`el`): the heading's picture is that element's, or none if it is gone. The
        # other changes' pictures are of whatever is at the path now -- told with each of them, not as the heading's.
        text = next((c for c in group if c.get("kind") == "text" and c.get("el")), None)
        image = text.get("image") if text else next((c["image"] for c in group if c.get("image")), None)
        apart = set() if text is None or image else {c["image"] for c in group if c.get("image") and c is not text}
        page = str(first.get("page") or "")
        out.append(f"{first.get('label') or 'an element'} -- {path or 'the page'}" + (f" -- on {url}" if url else "")
                   + (f" (an iframe in the page {page})" if page else ""))
        if first.get("component"):
            out.append("  drawn by: " + " < ".join(first["component"]))
        for c in group:
            if c.get("kind") == "text":
                out.append(f"  [{c['id']}] text: {json.dumps(c.get('before', ''), ensure_ascii=False)} → "
                           f"{json.dumps(c.get('after', ''), ensure_ascii=False)}" + ("" if c.get("after") else " (deleted)"))
            elif c.get("kind") == "move":
                where_now = " and ".join(x for x in (f"after `{c['prev']}`" if c.get("prev") else "",
                                                     f"before `{c['next']}`" if c.get("next") else "") if x)
                out.append(f"  [{c['id']}] moved among the elements of its parent `{c.get('parent') or 'element'}`: from place "
                           f"{c.get('before')} to place {c.get('after')}" + (f" -- now {where_now}" if where_now else "")
                           + " (the path above is where it was)")
            else:
                out.append(f"  [{c['id']}] {c.get('prop')}: {c.get('before')} → {c.get('after')}, {_place(c)}")
            if c.get("image") in apart:
                apart.discard(c["image"])
                out.append(f"    the element at this path now, as it looks with it: {c['image']}")
        if image:
            out.append(f"  as it looks with them: {image}")
    return out


SEND_HEAD = "Changes the user made in Browser design mode:"
SEND_TAIL = ("The changes are only drawn over the page for now: nothing in its source has changed. If asked to edit the source, find where each "
             "value is set in the project (the rule and file named are what the page itself tells; a build may have "
             "moved or renamed them) and write it the way the project styles things -- its own CSS file, utility "
             "classes, a component's props or theme. A change made in a rule changes every element that rule styles, "
             "as the user saw. When the source is edited, call the design tool with action \"clear\" so the page "
             "shows what its source gives, reload the page if it does not update itself, and compare it with the "
             "pictures. If a change can't be made as asked, say which and why.")


# ---- the page's script --------------------------------------------------------------------------------------------

DESIGN_JS = r"""(() => {
  if (window.__agDesignUI) return;
  const say = (o) => { try { window.__agDesignSay(JSON.stringify(o)); } catch (e) { /* the binding gone: a page going away */ } };
  const MARK = "data-ag-design";
  const MAX_HTML = 20000;                 // as design.MAX_HTML
  const SIDES = ["top", "right", "bottom", "left"];
  const UNITLESS = new Set(["line-height", "opacity", "font-weight"]);
  const ROWS = [
    ["Margin", [["margin-top", "T"], ["margin-right", "R"], ["margin-bottom", "B"], ["margin-left", "L"]]],
    ["Padding", [["padding-top", "T"], ["padding-right", "R"], ["padding-bottom", "B"], ["padding-left", "L"]]],
    ["Size", [["width", "W"], ["height", "H"], ["gap", "Gap"]]],
    ["Text", [["font-size", "Size"], ["font-weight", "Weight"], ["line-height", "Line"]]],
    ["", [["letter-spacing", "Spacing"], ["text-align", "Align"]]],
    ["Color", [["color", "Text"], ["background-color", "Fill"]]],
    ["Box", [["border-radius", "Radius"], ["opacity", "Opacity"]]],
  ];
  const ALIGNS = ["left", "center", "right", "justify"];
  const CSSTEXT = `:host { all: initial; }
    [hidden] { display: none !important; }
    * { box-sizing: border-box; }
    .cover { position: fixed; inset: 0; pointer-events: auto; }
    .box, .band, .tag, .bub { position: fixed; pointer-events: none; }
    .hov { border: 1px solid #2563EB; background: color-mix(in srgb, #2563EB 6%, transparent); }
    .sel { border: 2px solid #2563EB; border-radius: 1px; }
    .mg { background: rgba(246, 178, 107, .42); }
    .pd { background: rgba(147, 196, 125, .45); }
    .tag { padding: 1px 6px; border-radius: 3px; background: #2563EB; color: #fff; white-space: nowrap;
      font: 11px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; max-width: 60vw; overflow: hidden; text-overflow: ellipsis; }
    .hd { position: fixed; width: 14px; height: 14px; margin: -7px 0 0 -7px; pointer-events: auto; display: grid; place-items: center; }
    .hd::before { content: ""; width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid #fff; box-shadow: 0 0 0 1px rgba(0, 0, 0, .35); }
    .hd.m::before { background: #E8830C; } .hd.p::before { background: #3E9B4F; }
    .hd.v { cursor: ns-resize; } .hd.h { cursor: ew-resize; }
    .hd:hover::before, .hd.on::before { transform: scale(1.35); }
    .drop { position: fixed; pointer-events: none; background: #7c3aed; border-radius: 2px; box-shadow: 0 0 0 1px #fff; }
    .bub { padding: 2px 7px; border-radius: 4px; background: #18181b; color: #fff; white-space: nowrap;
      font: 11px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; transform: translate(10px, -130%); }
    .ins { position: fixed; top: 12px; right: 12px; width: min(300px, calc(100vw - 16px)); max-height: calc(100vh - 24px); overflow: auto; pointer-events: auto;
      background: #1f2023; color: #e7e7ea; border: 1px solid #3a3b40; border-radius: 10px; box-shadow: 0 8px 28px rgba(0, 0, 0, .35);
      font: 12px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; user-select: none; }
    .ins .bar { display: flex; align-items: center; gap: 6px; padding: 8px 8px 6px 10px; cursor: move; }
    .ins .ttl { flex: 1; min-width: 0; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ins button { all: unset; cursor: pointer; }
    .ins .x { width: 20px; height: 20px; border-radius: 5px; text-align: center; color: #a3a3ad; font-size: 14px; line-height: 20px; }
    .ins .x:hover { background: #33343a; color: #fff; }
    .ins.mini { width: auto; max-width: calc(100vw - 16px); }
    .ins.mini > :not(.bar) { display: none; }
    .ins .fold { width: 20px; height: 20px; border-radius: 5px; text-align: center; color: #a3a3ad; font-size: 11px; line-height: 20px; }
    .ins .fold:hover { background: #33343a; color: #fff; }
    .ins .crumbs { display: flex; flex-wrap: wrap; gap: 2px 3px; padding: 0 10px 6px; color: #8b8b96;
      font: 11px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
    .ins .crumbs button { color: #9db7ff; max-width: 110px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ins .crumbs button:hover { text-decoration: underline; }
    .ins .scope { display: grid; grid-template-columns: 1fr auto; gap: 4px; margin: 0 10px 8px; }
    .ins .scope button { padding: 3px 8px; border-radius: 6px; border: 1px solid #3a3b40; color: #c9c9d1; text-align: center;
      overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ins .scope button[aria-pressed=true] { background: #2563EB; border-color: #2563EB; color: #fff; }
    .ins .scope button[disabled] { opacity: .45; cursor: default; }
    .ins .state { display: flex; align-items: center; gap: 4px; margin: 0 10px 8px; }
    .ins .state > span { width: 48px; flex: none; color: #8b8b96; }
    .ins .state button { padding: 2px 7px; border-radius: 6px; border: 1px solid #3a3b40; color: #c9c9d1;
      font: 11px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
    .ins .state button[aria-pressed=true] { background: #7c3aed; border-color: #7c3aed; color: #fff; }
    .ins .state button[disabled] { opacity: .45; cursor: default; }
    .ins .state .rel { margin-left: auto; font-family: inherit; color: #d8c7ff; border-color: #6d4fc4; }
    .ins .rows { padding: 2px 10px 6px; border-top: 1px solid #2c2d31; }
    .ins .row { display: flex; align-items: center; gap: 4px; margin-top: 6px; }
    .ins .row > span { width: 48px; flex: none; color: #8b8b96; }
    .ins label { flex: 1; min-width: 0; display: flex; align-items: center; gap: 3px; padding: 0 5px; height: 24px;
      border: 1px solid #3a3b40; border-radius: 6px; background: #17181a; cursor: text; }
    .ins label:focus-within { border-color: #5b8cff; }
    .ins label.bad { border-color: #e5484d; }
    .ins label i { flex: none; color: #76767f; font-style: normal; font-size: 10px; }
    .ins label b { flex: none; width: 12px; height: 12px; border-radius: 3px; border: 1px solid #55565c; }
    .ins input { all: unset; flex: 1; min-width: 0; width: 100%; color: #f2f2f4; user-select: text;
      font: 11px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; }
    .ins input:disabled { color: #6c6c75; }
    .ins .seg { flex: 1; display: flex; border: 1px solid #3a3b40; border-radius: 6px; overflow: hidden; height: 24px; }
    .ins .seg button { flex: 1; text-align: center; color: #c9c9d1; font-size: 11px; line-height: 22px; }
    .ins .seg button + button { border-left: 1px solid #3a3b40; }
    .ins .seg button[aria-pressed=true] { background: #3a3f4d; color: #fff; }
    .ins .foot { padding: 7px 10px 9px; border-top: 1px solid #2c2d31; color: #8b8b96; font-size: 11px; }
    .ins .none { padding: 10px; color: #a3a3ad; }`;
  let host = null, root = null, cover, hovBox, selBox, tag, bub, ins, bands = {}, hds = {}, fields = {}, sheet = null;
  let on = false, changes = [], pend = [], sel = null, selN = 0, info = null, scope = "rule", hov = null;
  let drag = null, moving = null, editing = null, cur = null, later = 0, tick = 0, veiled = false;
  let lastX = -1, lastY = -1, held = 0;
  let top = true, elsewhere = false, holed = "";
  let unfolded = null;                    // the panel unfolded (true) or folded to its bar (false) by the user; null: as
                                          // the frame's size says -- folded in a small frame, whose content it would cover
  const folded = () => (unfolded === null ? innerWidth < 480 || innerHeight < 360 : !unfolded);   // the page's own frame; the selection in another frame; the cover's holes   // where the pointer last was; the elements a state is held on (`hold`)
  const texts = new Map();                // the text changes done in the page: id -> {el, before, after}
  // A rewritten element's identity, in this document (the script is one per document): a text change is of the element
  // rewritten, not of whatever is at its path later -- an element the page put in its place is another one. On another
  // document (the page loaded again) the change is drawn again on the element at its path that says what it did, and
  // that element takes its identity (`textEl`).
  const DOC = "d" + Math.random().toString(36).slice(2, 12);
  const byTid = new Map();                // a rewritten element by its identity
  const tids = new WeakMap();             // ... and its identity
  function tidOf(el) {
    let t = tids.get(el);
    if (!t) { t = "t" + Math.random().toString(36).slice(2, 12); tids.set(el, t); byTid.set(t, el); }
    return t;
  }
  const moves = new Map();                // the elements moved among their siblings: id -> {el, parent, from}
  let grab = null, dropLine = null;       // the selected element pressed, perhaps to drag it to another place

  // ---- the stylesheet of the live changes, drawn from the Browser's list and what a gesture is changing now
  function ruleOf(c) {
    let t = `${c.scope === "rule" ? c.selector : `[${MARK}="${c.mark}"]`} { ${c.prop}: ${c.after} !important; }`;
    for (const w of c.wraps || []) t = `${w} { ${t} }`;
    return t;
  }
  function rebuild() {
    const all = [...changes.filter((c) => c.kind === "style"), ...pend];
    if (!sheet) { if (!all.length) return; sheet = new CSSStyleSheet(); }
    try { sheet.replaceSync(all.map(ruleOf).join("\n")); } catch (e) { /* a rule it can't have: the rest stay as they were */ }
    if (!document.adoptedStyleSheets.includes(sheet)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  }
  function find(c) {
    if (c.el) { const el = byTid.get(c.el); return el && el.isConnected ? el : null; }   // a text change's: its own
    try {
      return (c.mark && document.querySelector(`[${MARK}="${c.mark}"]`)) || (c.path && document.querySelector(c.path)) || null;
    } catch (e) { return null; }
  }
  function applied() {                    // the marks of the elements changed alone, and the texts changed, as the list has them
    const used = new Set();
    for (const c of [...changes, ...pend]) {
      if (c.scope !== "element" || !c.mark) continue;
      used.add(c.mark);
      const el = find(c);
      if (el && el.getAttribute(MARK) !== c.mark) el.setAttribute(MARK, c.mark);
    }
    for (const el of document.querySelectorAll(`[${MARK}]`)) if (!used.has(el.getAttribute(MARK))) el.removeAttribute(MARK);
    const live = new Set();
    for (const c of changes) {
      if (c.kind !== "text") continue;
      live.add(c.id);
      const had = texts.get(c.id);
      const el = textEl(c);
      if (!el) continue;
      if (c.html_after != null) {         // its words' own elements as well: put back only on the very markup it was made
        if (el.innerHTML === c.html_before || (had && el.innerHTML === had.html_after)) el.innerHTML = c.html_after;
        if (el.innerHTML === c.html_after) texts.set(c.id, { el, before: c.before, after: c.after, html_before: c.html_before, html_after: c.html_after });
        continue;
      }
      if (el.textContent === c.before || (had && el.textContent === had.after)) el.textContent = c.after;
      if (el.textContent === c.after) texts.set(c.id, { el, before: c.before, after: c.after });
    }
    for (const [id, t] of texts) {
      if (live.has(id)) continue;
      if (t.html_after != null) { if (t.el.isConnected && t.el.innerHTML === t.html_after) t.el.innerHTML = t.html_before; }
      else if (t.el.isConnected && t.el.textContent === t.after) t.el.textContent = t.before;
      texts.delete(id);
    }
    const moved = new Set();
    for (const c of changes) {
      if (c.kind !== "move") continue;
      moved.add(c.id);
      const had = moves.get(c.id);
      const el = had && had.el.isConnected ? had.el : find(c);
      if (!el || !el.parentElement) continue;
      if (kids(el.parentElement).indexOf(el) !== c.to) put(el, el.parentElement, c.to);
      moves.set(c.id, { el, parent: el.parentElement, from: c.from });
    }
    for (const [id, m] of moves) {
      if (moved.has(id)) continue;
      if (m.el.isConnected && m.el.parentElement === m.parent) put(m.el, m.parent, m.from);
      moves.delete(id);
    }
  }
  function textEl(c) {                    // the element a text change is of here, or null: see DOC
    if (!c.el) { const had = texts.get(c.id); return had && had.el.isConnected ? had.el : find({ path: c.path }); }
    const el = byTid.get(c.el);
    if (el) return el.isConnected ? el : null;            // gone: not the one at its path now
    if (c.doc === DOC || !c.path) return null;
    let at = null;
    try { at = document.querySelector(c.path); } catch (e) { return null; }
    if (!at || tids.has(at)) return null;
    const says = c.html_after != null ? [c.html_before, c.html_after].includes(at.innerHTML)
                                      : [c.before, c.after].includes(at.textContent);
    if (!says) return null;
    tids.set(at, c.el); byTid.set(c.el, at);
    return at;
  }
  // An element's place among its parent's elements (the mode's own aside), and the element put at one.
  const kids = (parent) => [...parent.children].filter((e) => e !== host && e.localName !== "ag-cues");
  function put(el, parent, index) {
    const others = kids(parent).filter((e) => e !== el);
    if (others[index]) parent.insertBefore(el, others[index]);
    else if (others.length) others[others.length - 1].after(el);
  }

  // ---- what it draws
  function ensure() {
    if (host && host.isConnected) return true;
    const at = document.documentElement;
    if (!at) return false;
    if (!host) {
      host = document.createElement("ag-design");
      host.style.cssText = "all: initial; position: fixed; inset: 0; z-index: 2147483646; pointer-events: none; display: block;";
      root = host.attachShadow({ mode: "closed" });
      const div = (cls) => `<div class="${cls}" hidden></div>`;
      root.innerHTML = `<style>${CSSTEXT}</style><div class="cover"></div>${div("box hov")}` +
        SIDES.map((s) => `<div class="band mg" data-s="${s}" hidden></div><div class="band pd" data-s="${s}" hidden></div>`).join("") +
        div("box sel") + div("tag") +
        SIDES.map((s) => `<div class="hd m ${s === "top" || s === "bottom" ? "v" : "h"}" data-p="margin-${s}" title="margin-${s}: drag" hidden></div>` +
          `<div class="hd p ${s === "top" || s === "bottom" ? "v" : "h"}" data-p="padding-${s}" title="padding-${s}: drag" hidden></div>`).join("") +
        div("bub") + div("drop") + '<div class="ins" hidden></div>';
      cover = root.querySelector(".cover"); hovBox = root.querySelector(".hov"); selBox = root.querySelector(".sel");
      tag = root.querySelector(".tag"); bub = root.querySelector(".bub"); ins = root.querySelector(".ins");
      dropLine = root.querySelector(".drop");
      for (const b of root.querySelectorAll(".band")) bands[(b.classList.contains("mg") ? "margin-" : "padding-") + b.dataset.s] = b;
      for (const h of root.querySelectorAll(".hd")) hds[h.dataset.p] = h;
    }
    at.appendChild(host);
    return true;
  }
  const px = (v) => parseFloat(v) || 0;
  const place = (el, x, y, w, h) => { el.hidden = !(w > 0 && h > 0); Object.assign(el.style, { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` }); };
  const name = (el) => el.localName + (el.id ? `#${el.id}` : el.classList.length ? "." + [...el.classList].slice(0, 2).join(".") : "");
  // The cover has a hole over each iframe: the pointer there goes to the iframe, whose own copy of this script takes it.
  // Iframes may overlap (a popup's over an app's pane): the holes are their union, cut as rectangles that don't
  // overlap -- the even-odd rule would fill an overlap in again.
  function holes() {
    const rs = [];
    for (const f of document.querySelectorAll("iframe, frame")) {
      const r = f.getBoundingClientRect();
      const x0 = Math.max(0, r.left), y0 = Math.max(0, r.top), x1 = Math.min(innerWidth, r.right), y1 = Math.min(innerHeight, r.bottom);
      if (x1 - x0 >= 2 && y1 - y0 >= 2) rs.push([x0, y0, x1, y1]);
    }
    let d = "";
    if (rs.length) {
      const xs = [...new Set(rs.flatMap((r) => [r[0], r[2]]))].sort((a, b) => a - b);
      const ys = [...new Set(rs.flatMap((r) => [r[1], r[3]]))].sort((a, b) => a - b);
      for (let j = 0; j + 1 < ys.length; j++) {          // each band between two edges: its runs of covered cells
        const my = (ys[j] + ys[j + 1]) / 2;
        let from = null;
        for (let i = 0; i + 1 < xs.length; i++) {
          const mx = (xs[i] + xs[i + 1]) / 2;
          const inside = rs.some((r) => mx > r[0] && mx < r[2] && my > r[1] && my < r[3]);
          if (inside && from === null) from = xs[i];
          if ((!inside || i + 2 === xs.length) && from !== null) {
            const to = inside ? xs[i + 1] : xs[i];
            d += `M${from} ${ys[j]}H${to}V${ys[j + 1]}H${from}Z`;
            from = null;
          }
        }
      }
    }
    const v = d ? `path(evenodd, "M0 0H${innerWidth}V${innerHeight}H0Z${d}")` : "";
    if (v !== holed) { holed = v; cover.style.clipPath = v; }
  }
  function draw() {
    if (!host) return;
    host.style.display = on && !veiled ? "block" : "none";
    if (!on) return;
    holes();
    if (sel && !sel.isConnected) deselect();
    const h = hov && hov !== sel && !drag && !editing && hov.isConnected ? hov.getBoundingClientRect() : null;
    if (h) place(hovBox, h.left, h.top, h.width, h.height); else hovBox.hidden = true;
    const able = !!(sel && info && !editing);
    if (!sel) { for (const k in bands) bands[k].hidden = true; for (const k in hds) hds[k].hidden = true; selBox.hidden = tag.hidden = true; return; }
    const r = sel.getBoundingClientRect(), st = getComputedStyle(sel);
    const m = {}, p = {}, b = {};
    for (const s of SIDES) { m[s] = px(st[`margin-${s}`]); p[s] = px(st[`padding-${s}`]); b[s] = px(st[`border-${s}-width`]); }
    place(selBox, r.left, r.top, r.width, r.height);
    place(bands["margin-top"], r.left, r.top - m.top, r.width, m.top);
    place(bands["margin-bottom"], r.left, r.bottom, r.width, m.bottom);
    place(bands["margin-left"], r.left - m.left, r.top - Math.max(m.top, 0), m.left, r.height + Math.max(m.top, 0) + Math.max(m.bottom, 0));
    place(bands["margin-right"], r.right, r.top - Math.max(m.top, 0), m.right, r.height + Math.max(m.top, 0) + Math.max(m.bottom, 0));
    const il = r.left + b.left, it = r.top + b.top, iw = r.width - b.left - b.right, ih = r.height - b.top - b.bottom;
    place(bands["padding-top"], il, it, iw, p.top);
    place(bands["padding-bottom"], il, it + ih - p.bottom, iw, p.bottom);
    place(bands["padding-left"], il, it + p.top, p.left, ih - p.top - p.bottom);
    place(bands["padding-right"], il + iw - p.right, it + p.top, p.right, ih - p.top - p.bottom);
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2, off = 9;
    const at = { "margin-top": [cx - off, r.top - Math.max(m.top, 0)], "padding-top": [cx + off, it + p.top],
      "margin-bottom": [cx - off, r.bottom + Math.max(m.bottom, 0)], "padding-bottom": [cx + off, it + ih - p.bottom],
      "margin-left": [r.left - Math.max(m.left, 0), cy - off], "padding-left": [il + p.left, cy + off],
      "margin-right": [r.right + Math.max(m.right, 0), cy - off], "padding-right": [il + iw - p.right, cy + off] };
    for (const k in hds) {
      hds[k].hidden = !able;
      hds[k].style.left = `${at[k][0]}px`; hds[k].style.top = `${at[k][1]}px`;
      hds[k].classList.toggle("on", !!drag && drag.prop === k);
    }
    tag.hidden = false;
    tag.textContent = `${name(sel)}  ${Math.round(r.width * 100) / 100} × ${Math.round(r.height * 100) / 100}`;
    tag.style.left = `${Math.max(2, r.left)}px`;
    tag.style.top = `${r.top - m.top >= 22 ? r.top - Math.max(m.top, 0) - 20 : Math.min(innerHeight - 20, r.bottom + Math.max(m.bottom, 0) + 3)}px`;
  }

  // ---- the panel of the selected element's values
  const short = (prop) => {
    const v = getComputedStyle(sel).getPropertyValue(prop).trim();
    const n = /^(-?\d*\.?\d+)px$/.exec(v);
    if (n) return String(Math.round(parseFloat(n[1]) * 100) / 100);
    const c = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(v);
    return c ? "#" + c.slice(1).map((x) => (+x).toString(16).padStart(2, "0")).join("") : v;
  };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function target(prop) {                 // where a change of `prop` is made: its rule, or the element alone
    if (scope === "rule" && info) {
      let i = info.targets[prop];
      if (i === undefined || i === null) i = info.primary;
      if (i !== null && i !== undefined && i >= 0 && info.rules[i]) return { scope: "rule", rule: i, selector: info.rules[i].selector, wraps: info.rules[i].wraps };
    }
    return { scope: "element", mark: marked() };
  }
  function marked() {                     // the selected element's own mark, given it if it has none
    let mark = sel.getAttribute(MARK);
    if (!mark) { mark = "m" + Math.random().toString(36).slice(2, 10); sel.setAttribute(MARK, mark); }
    return mark;
  }
  function count(selector) { try { return document.querySelectorAll(selector).length; } catch (e) { return 0; } }
  function panel() {
    if (!ins) return;
    cur = null;                           // (its fields are made anew: none of the old ones is left to take a value from)
    ins.hidden = !on || (!sel && (!top || elsewhere));   // (with nothing selected: only the page's own frame says how to
    if (ins.hidden) { fields = {}; return; }           // begin, and none while another frame has the selection)
    if (!sel) {
      ins.classList.remove("mini");
      ins.innerHTML = '<div class="bar"><span class="ttl">Design mode</span><button class="x" data-act="leave" title="Leave design mode (Esc)">×</button></div>' +
        '<div class="none">Click an element on the page to change its spacing, size, text and colors.</div>' +
        (held ? `<div class="state"><span>Held</span><button class="rel" data-act="release" title="Let go of every state held on the page">Release ${held} held</button></div>` : "");
      fields = {};
      return;
    }
    const chain = [];
    for (let e = sel; e && e.nodeType === 1 && chain.length < 4; e = e.parentElement) chain.unshift(e);
    const prim = info && info.primary !== null && info.primary !== undefined ? info.rules[info.primary] : null;
    const n = prim ? count(prim.selector) : 0;
    let h = `<div class="bar"><span class="ttl" title="${esc((info && info.label) || name(sel))}">${esc((info && info.label) || name(sel))}</span>` +
      `<button class="fold" data-act="fold" title="${folded() ? "Show the values" : "Fold to this bar"}">${folded() ? "▾" : "▴"}</button>` +
      '<button class="x" data-act="leave" title="Leave design mode (Esc)">×</button></div><div class="crumbs">' +
      chain.map((e, i) => i === chain.length - 1 ? `<span>${esc(name(e))}</span>`
        : `<button data-act="up:${chain.length - 1 - i}" title="Select ${esc(name(e))}">${esc(name(e))}</button><span>›</span>`).join("") + "</div>" +
      `<div class="scope"><button data-act="scope:rule" aria-pressed="${scope === "rule" && !!prim}" ${prim ? "" : "disabled"} ` +
      `title="${prim ? esc(`Change the rule ${prim.selector}: every element it styles changes`) : "No rule of the page styles this element by a class or id"}">` +
      `${prim ? esc(`All ${n} like ${prim.selector}`) : "No shared rule"}</button>` +
      `<button data-act="scope:element" aria-pressed="${scope === "element" || !prim}" title="Change this element only">Only this</button></div>` +
      '<div class="state"><span>State</span>' + ["hover", "focus", "active"].map((st) =>
        `<button data-act="pin:${st}" aria-pressed="${!!(info && (info.pins || []).includes(st))}" ${info ? "" : "disabled"} ` +
        `title="Show this element as :${st}, and change how it looks then">:${st}</button>`).join("") +
      (held ? `<button class="rel" data-act="release" title="Let go of every state held on the page">Release ${held}</button>` : "") +
      '</div><div class="rows">';
    for (const [label, cells] of ROWS) {
      h += `<div class="row"><span>${label}</span>`;
      for (const [prop, l] of cells) {
        if (prop === "text-align") {
          h += '<div class="seg">' + ALIGNS.map((a) => `<button data-act="set:text-align:${a}" data-al="${a}" title="text-align: ${a}">${a[0].toUpperCase()}</button>`).join("") + "</div>";
        } else {
          const color = prop.endsWith("color");
          h += `<label data-l="${prop}" title="${prop}">${color ? "<b></b>" : `<i>${l}</i>`}<input data-p="${prop}" spellcheck="false" autocomplete="off" aria-label="${prop}"></label>`;
        }
      }
      h += "</div>";
    }
    h += '</div><div class="foot">Drag a dot to change a margin (orange) or padding (green). Type a value; ↑ ↓ step it. ' +
      "Double-click text to rewrite it. Drag the selected element to move it among its neighbours. Esc leaves. " +
      "For a menu or card that opens on hover: Option-click the Design button, hover it open within 3 s, and the mode holds it open.</div>";
    ins.innerHTML = h;
    ins.classList.toggle("mini", folded());
    fields = {};
    for (const i of ins.querySelectorAll("input")) fields[i.dataset.p] = i;
    values();
  }
  function values(skip) {                 // the fields, as the element is now
    if (!sel || !on) return;
    for (const prop in fields) {
      const i = fields[prop];
      i.disabled = !info;
      if (i !== skip) { i.value = short(prop); i.parentElement.classList.remove("bad"); }
      const sw = i.parentElement.querySelector("b");
      if (sw) sw.style.background = getComputedStyle(sel).getPropertyValue(prop);
    }
    const al = getComputedStyle(sel).textAlign;
    for (const b of ins.querySelectorAll("[data-al]")) b.setAttribute("aria-pressed", String(b.dataset.al === al || (b.dataset.al === "left" && al === "start")));
  }
  function dock() {                       // the panel, out of the selected element's way (until the user moves it)
    if (!ins || moving || ins.dataset.moved || !sel) return;
    const r = sel.getBoundingClientRect();
    const right = !(r.right > innerWidth - 324 && r.left >= 324);   // on the left only if it covers the right and not the left
    ins.style.right = right ? "12px" : "auto";
    ins.style.left = right ? "auto" : "12px";
  }

  // ---- selecting, changing
  function select(el) {
    commit();
    if (editing) finish(true);
    sel = el; info = null; selN += 1; pend = pend.filter((p) => p.done);
    if (sel) say({ t: "select", n: selN });
    panel(); dock(); draw();
  }
  function deselect(quiet) {
    if (sel && !quiet) say({ t: "deselect", n: selN });
    sel = null; info = null; selN += 1; pend = pend.filter((p) => p.done); panel();
  }
  function norm(prop, text) {             // what the user typed as a value of `prop`, or null
    let t = String(text).trim();
    if (!t || t.length > 200) return null;
    if (/^-?\d*\.?\d+$/.test(t) && !UNITLESS.has(prop)) t += "px";
    return CSS.supports(prop, t) ? t : null;
  }
  function preview(prop, value) {
    if (!sel || !info) return;
    let p = pend.find((q) => q.prop === prop && !q.done);
    if (!p) {
      p = { kind: "style", prop, before: getComputedStyle(sel).getPropertyValue(prop).trim(), ...target(prop) };
      pend.push(p);
    }
    p.after = value;
    rebuild(); draw();
  }
  function commit(prop) {                 // a gesture over: its change told the Browser, which keeps the list
    clearTimeout(later); later = 0;
    for (const p of pend) {
      if (p.done || (prop && p.prop !== prop)) continue;
      p.done = Date.now();
      setTimeout(settle, 900);
      say({ t: "change", n: selN, prop: p.prop, value: p.after, before: p.before, scope: p.scope, selector: p.selector, wraps: p.wraps, mark: p.mark,
        count: p.scope === "rule" ? count(p.selector) : 1 });
    }
  }
  const kept = (p) => changes.some((c) => c.kind === "style" && c.prop === p.prop && c.after === p.after &&
    (p.scope === "rule" ? c.scope === "rule" && c.selector === p.selector : c.mark === p.mark));
  function settle() {                     // what was told the Browser and is in its list by now (or was dropped there)
    const n = pend.length;
    pend = pend.filter((p) => !p.done || (!kept(p) && Date.now() - p.done < 800));
    if (pend.length !== n) { rebuild(); applied(); if (on) { values(); draw(); } }
  }
  function typed(i, done) {
    const prop = i.dataset.p, v = norm(prop, i.value);
    i.parentElement.classList.toggle("bad", v === null && i.value.trim() !== "");
    const same = i.value.trim() === short(prop) && !pend.some((p) => p.prop === prop && !p.done);   // as it is: no change
    if (v !== null && !same) { preview(prop, v); values(i); }
    clearTimeout(later);
    if (done) { commit(prop); if (v === null) values(); } else later = setTimeout(() => commit(prop), 700);
  }
  function step(i, by) {
    const prop = i.dataset.p;
    const m = /^(-?\d*\.?\d+)([a-z%]*)$/i.exec(i.value.trim()) || /^(-?\d*\.?\d+)([a-z%]*)$/i.exec(getComputedStyle(sel).getPropertyValue(prop).trim());
    if (!m) return;
    const fine = prop === "opacity" || (prop === "line-height" && !m[2]) || m[2] === "em" || m[2] === "rem";
    let n = Math.round((parseFloat(m[1]) + by * (prop === "font-weight" ? 100 : fine ? 0.1 : 1)) * 100) / 100;
    if (/^(padding|width|height|font-size|gap|border-radius|opacity)/.test(prop)) n = Math.max(0, n);
    i.value = `${n}${m[2] === "px" ? "" : m[2]}`;
    typed(i, false);
  }
  function under(x, y) {
    for (const e of document.elementsFromPoint(x, y)) if (e !== host && e.localName !== "ag-cues") return e;
    return null;
  }
  // ---- text rewritten in place: an element of words, theirs with elements of their own (bold, a link) as well
  const NOT_WORDS = new Set(["img", "svg", "video", "audio", "canvas", "iframe", "object", "embed", "picture", "math", "input",
    "textarea", "select", "button", "script", "style", "template", "noscript"]);
  function words(el) {                    // only words in it: text, and inline elements of text (at most 200 of them)
    if (!el || el.nodeType !== 1 || !el.textContent.trim()) return false;
    let n = 0;
    for (const d of el.querySelectorAll("*")) {
      if (++n > 200 || NOT_WORDS.has(d.localName)) return false;
      if (d.localName !== "br" && !/^(inline|contents|none)$/.test(getComputedStyle(d).display)) return false;
    }
    return true;
  }
  function wordsAt(el) {                  // what a double click on `el` rewrites: the run of words it is in, from its
    if (!words(el)) return null;          // bold word or link out to the paragraph (or the heading, list item, button) of them
    while (el.parentElement && el.parentElement !== document.body && getComputedStyle(el).display === "inline"
           && words(el.parentElement)) el = el.parentElement;
    return el;
  }
  const rich = (el) => el.childElementCount > [...el.children].filter((c) => c.localName === "br").length;
  function edit(el, x, y) {
    select(el);
    editing = { el, before: el.textContent, html: el.innerHTML, rich: rich(el), had: el.getAttribute("contenteditable"), n: selN };
    el.setAttribute("contenteditable", "plaintext-only");
    cover.style.pointerEvents = "none";
    el.focus({ preventScroll: true });
    // a short label's whole text selected, to type over; else the caret where it was double-clicked: no keystroke
    // takes a paragraph, its bold words and its links all at once
    let range = editing.rich || editing.before.length > 80 ? document.caretRangeFromPoint(x, y) : null;
    if (!range || !el.contains(range.startContainer)) { range = document.createRange(); range.selectNodeContents(el); }
    const s = getSelection(); s.removeAllRanges(); s.addRange(range);
    draw();
  }
  function finish(keep) {
    const e = editing;
    if (!e) return;
    editing = null;
    cover.style.pointerEvents = "";
    if (e.had === null) e.el.removeAttribute("contenteditable"); else e.el.setAttribute("contenteditable", e.had);
    getSelection().removeAllRanges();
    let after = e.el.textContent;
    if (!keep) {                          // as it was, its words' own elements too
      if (e.rich) { if (e.el.innerHTML !== e.html) e.el.innerHTML = e.html; } else e.el.textContent = e.before;
      draw(); return;
    }
    if (!after.trim()) { after = ""; e.el.textContent = ""; }   // its text deleted: a change too (no stray <br> left)
    if (after !== e.before && e.n === selN) {
      const html = e.rich && e.html.length <= MAX_HTML && e.el.innerHTML.length <= MAX_HTML ? { html_before: e.html, html_after: e.el.innerHTML } : {};
      say({ t: "text", n: selN, before: e.before.slice(0, 2000), after: after.slice(0, 2000), el: tidOf(e.el), doc: DOC, ...html });
    }
    draw();
  }
  function scroller(el, dx, dy) {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const st = getComputedStyle(e);
      if (dy && /(auto|scroll|overlay)/.test(st.overflowY) && e.scrollHeight > e.clientHeight + 1) return e;
      if (dx && /(auto|scroll|overlay)/.test(st.overflowX) && e.scrollWidth > e.clientWidth + 1) return e;
    }
    return document.scrollingElement || document.documentElement;
  }

  // ---- the user's input, all taken at the window before the page's own listeners: the page gets none of it
  const mine = (ev) => (root ? root.elementFromPoint(ev.clientX, ev.clientY) : null);
  const AXIS = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] };
  function act(a) {
    if (a === "leave") return say({ t: "leave" });
    const [k, v, w] = a.split(":");
    if (k === "up") { let e = sel; for (let i = 0; i < +v && e && e.parentElement; i++) e = e.parentElement; if (e) select(e); }
    if (k === "scope") { commit(); scope = v; panel(); }
    if (k === "set" && info) { preview(v, w); commit(v); values(); }
    if (k === "pin" && info) { commit(); say({ t: "pin", n: selN, state: v }); }
    if (a === "release") say({ t: "release" });
    if (a === "fold") { unfolded = folded(); panel(); dock(); }
  }
  function down(ev) {
    const hit = mine(ev);
    if (editing) {
      if (!editing.el.contains(ev.target)) { ev.preventDefault(); finish(true); }
      return;
    }
    if (hit && hit.classList.contains("hd") && sel && info && ev.button === 0) {
      ev.preventDefault();
      commit();
      const prop = hit.dataset.p, side = prop.split("-")[1], margin = prop.startsWith("margin");
      drag = { prop, margin, start: px(getComputedStyle(sel).getPropertyValue(prop)), x: ev.clientX, y: ev.clientY, d: AXIS[side], id: ev.pointerId };
      try { cover.setPointerCapture(ev.pointerId); } catch (e) { /* no such pointer: a script's event */ }
      host.style.cursor = side === "top" || side === "bottom" ? "ns-resize" : "ew-resize";
      draw();
      return;
    }
    if (hit && hit.closest(".ins")) {
      if (hit.closest(".bar") && !hit.closest("button") && ev.button === 0) {
        const r = ins.getBoundingClientRect();
        moving = { dx: ev.clientX - r.left, dy: ev.clientY - r.top };
        ev.preventDefault();
      }
      const i = hit.closest("label");
      if (i && hit.localName !== "input") { ev.preventDefault(); i.querySelector("input").focus(); }
      return;
    }
    ev.preventDefault();
    if (root.activeElement) root.activeElement.blur();
    commit();
    if (ev.button !== 0) return;
    const el = under(ev.clientX, ev.clientY);
    if (sel && info && el && sel.contains(el) && sel.parentElement && kids(sel.parentElement).length > 1) {
      grab = { x: ev.clientX, y: ev.clientY, el, id: ev.pointerId, on: false, to: -1 };   // dragged: moved; let go: selected
      try { cover.setPointerCapture(ev.pointerId); } catch (e) { /* no such pointer */ }
      return;
    }
    if (el && el !== sel) select(el);
  }
  function dragging(ev) {                 // the selected element dragged among its siblings: where it would go, shown
    const parent = sel.parentElement, others = kids(parent).filter((e) => e !== sel);
    const boxes = others.map((e) => e.getBoundingClientRect());
    const row = boxes.length > 1 ? Math.abs(boxes[0].top - boxes[1].top) < Math.min(boxes[0].height, boxes[1].height) / 2
      : Math.abs(boxes[0].top - sel.getBoundingClientRect().top) < boxes[0].height / 2;   // side by side, or one under another
    const at = row ? ev.clientX : ev.clientY;
    let to = boxes.findIndex((b) => at < (row ? b.left + b.width / 2 : b.top + b.height / 2));
    if (to < 0) to = others.length;
    grab.to = to;
    const b = boxes[Math.min(to, boxes.length - 1)], end = to >= boxes.length;
    dropLine.hidden = false;
    Object.assign(dropLine.style, row
      ? { left: `${(end ? b.right : b.left) - 2}px`, top: `${b.top}px`, width: "4px", height: `${b.height}px` }
      : { left: `${b.left}px`, top: `${(end ? b.bottom : b.top) - 2}px`, width: `${b.width}px`, height: "4px" });
    host.style.cursor = "grabbing";
  }
  function dropped() {
    const g = grab;
    grab = null;
    try { cover.releasePointerCapture(g.id); } catch (e) { /* let go already */ }
    dropLine.hidden = true; host.style.cursor = "";
    if (!g.on) { if (g.el !== sel) select(g.el); return; }      // a click in it: what is under the pointer selected
    const parent = sel.parentElement, from = kids(parent).indexOf(sel);
    if (g.to < 0 || g.to === from) return;
    const mark = marked();
    put(sel, parent, g.to);
    const all = kids(parent), i = all.indexOf(sel);
    say({ t: "move", n: selN, from, to: i, count: all.length, mark, prev: i > 0 ? name(all[i - 1]) : "", next: all[i + 1] ? name(all[i + 1]) : "",
      parent: name(parent) });
    draw();
  }
  function move(ev) {
    if (grab) {
      if (!grab.on && Math.hypot(ev.clientX - grab.x, ev.clientY - grab.y) > 6) grab.on = true;
      if (grab.on) dragging(ev);
      return;
    }
    if (drag) {
      // the value grows as the pointer goes right or down, whichever side it is: in a page laid out from its top left,
      // what the handle is on then moves with the pointer (a left margin pushes the element right, a right one its
      // neighbour; padding moves the text, or the element's far edge)
      let v = Math.round(drag.start + (drag.d[0] ? ev.clientX - drag.x : ev.clientY - drag.y));
      if (ev.shiftKey) v = Math.round(v / 4) * 4;
      if (!drag.margin) v = Math.max(0, v);
      preview(drag.prop, `${v}px`); values();
      bub.hidden = false; bub.textContent = `${drag.prop}: ${v}px`;
      bub.style.left = `${ev.clientX}px`; bub.style.top = `${ev.clientY}px`;
      return;
    }
    if (moving) {
      ins.dataset.moved = "1";
      Object.assign(ins.style, { right: "auto", left: `${Math.max(0, Math.min(innerWidth - 60, ev.clientX - moving.dx))}px`,
        top: `${Math.max(0, Math.min(innerHeight - 30, ev.clientY - moving.dy))}px` });
      return;
    }
    if (editing) return;
    const hit = mine(ev);
    const h = hit === cover ? under(ev.clientX, ev.clientY) : null;
    host.style.cursor = hit && hit.classList.contains("hd") ? (hit.classList.contains("v") ? "ns-resize" : "ew-resize") : hit === cover ? "crosshair" : "default";
    if (h !== hov) { hov = h; draw(); }
  }
  function up(ev) {
    if (grab) dropped();
    if (drag) {
      const prop = drag.prop;
      try { cover.releasePointerCapture(drag.id); } catch (e) { /* let go already */ }
      drag = null; bub.hidden = true; host.style.cursor = "";
      commit(prop); draw();
    }
    moving = null;
  }
  const POINTER = ["pointerdown", "pointermove", "pointerup", "pointercancel", "mousedown", "mousemove", "mouseup", "click", "dblclick",
    "auxclick", "contextmenu", "mouseover", "mouseout", "mouseenter", "mouseleave", "pointerover", "pointerout", "pointerenter",
    "pointerleave", "touchstart", "touchmove", "touchend", "wheel"];
  const LISTEN = [];
  for (const type of POINTER) LISTEN.push([type, (ev) => {
    if (!on || !host || !ev.isTrusted) return;
    ev.stopImmediatePropagation();
    if (type === "pointerdown") down(ev);
    else if (type === "pointermove") move(ev);
    else if (type === "pointerup" || type === "pointercancel") up(ev);
    else if (type === "pointerout" && ev.target === host && ev.relatedTarget !== host && hov) { hov = null; draw(); }
    else if (type === "click") {
      const hit = mine(ev), b = hit && hit.closest("[data-act]");
      if (b && !b.disabled) act(b.dataset.act);
    } else if (type === "dblclick") {
      if (editing || mine(ev) !== cover) return;
      const el = wordsAt(under(ev.clientX, ev.clientY));
      if (el) edit(el, ev.clientX, ev.clientY);
    } else if (type === "contextmenu") { if (!editing) ev.preventDefault(); }
    else if (type === "mousedown") { if (!editing && mine(ev) === cover) ev.preventDefault(); }
    else if (type === "wheel") {
      if (mine(ev) !== cover && !editing) return;
      ev.preventDefault();
      const k = ev.deltaMode === 1 ? 40 : ev.deltaMode === 2 ? innerHeight : 1;
      scroller(under(ev.clientX, ev.clientY), ev.deltaX, ev.deltaY).scrollBy(ev.deltaX * k, ev.deltaY * k);
      draw();
    }
  }, { capture: true, passive: false }]);
  LISTEN.push(["keydown", (ev) => {
    if (!on || !ev.isTrusted) return;
    const field = root && root.activeElement && root.activeElement.dataset.p ? root.activeElement : null;
    if (editing) {
      ev.stopImmediatePropagation();
      if (ev.key === "Escape") { ev.preventDefault(); finish(false); }
      else if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); finish(true); }
      return;
    }
    if (field) {
      ev.stopImmediatePropagation();
      cur = field;
      if (ev.key === "Enter") { ev.preventDefault(); typed(field, true); cur = null; field.select(); }
      else if (ev.key === "Escape") { ev.preventDefault(); values(); field.blur(); }
      else if (ev.key === "ArrowUp" || ev.key === "ArrowDown") { ev.preventDefault(); step(field, (ev.key === "ArrowUp" ? 1 : -1) * (ev.shiftKey ? 10 : 1)); }
      return;
    }
    if (ev.key === "Escape") {
      ev.preventDefault(); ev.stopImmediatePropagation();
      if (grab) { grab.on = false; grab.el = sel; dropped(); }
      else if (drag) { pend = pend.filter((p) => p.done); drag = null; bub.hidden = true; rebuild(); values(); draw(); }
      else if (sel) { deselect(); draw(); }
      else say({ t: "leave" });
    } else if ((ev.metaKey || ev.ctrlKey) && !ev.altKey && ev.key.toLowerCase() === "z") {
      ev.preventDefault(); ev.stopImmediatePropagation();
      commit(); pend = []; say({ t: "undo" });
    }
  }, { capture: true }]);
  for (const type of ["keyup", "keypress", "input", "change", "beforeinput", "focusin", "focusout"]) LISTEN.push([type, (ev) => {
    if (!on) return;
    const field = root && root.activeElement && root.activeElement.dataset.p ? root.activeElement : null;
    if (type === "focusout" && cur && ev.target === host) { const was = cur; cur = null; if (was.isConnected) typed(was, true); }
    if (editing || field || ev.target === host) ev.stopImmediatePropagation();
    if (type === "input" && field) { cur = field; typed(field, false); }
  }, { capture: true }]);
  LISTEN.push(["scroll", () => { if (on && sel) draw(); }, { capture: true, passive: true }]);
  LISTEN.push(["resize", () => { if (on) { dock(); draw(); } }, { passive: true }]);

  // Always on, once the script is in a page: where the pointer is, and the key that turns the mode on and off with the
  // pointer where it is -- over a menu that opens on hover, which the Browser then holds as hovered (`chain`).
  let lastAt = 0;                         // when the pointer last moved in this frame (`pointerAt`: the frame it is in)
  addEventListener("mousemove", (ev) => { if (ev.isTrusted) { lastX = ev.clientX; lastY = ev.clientY; lastAt = Date.now(); } }, { capture: true, passive: true });
  addEventListener("keydown", (ev) => {
    if (!ev.isTrusted || !(ev.metaKey || ev.ctrlKey) || !ev.shiftKey || ev.altKey || ev.key.toLowerCase() !== "d") return;
    ev.preventDefault(); ev.stopImmediatePropagation();
    if (editing) finish(true);
    commit();
    say({ t: "toggle" });
  }, { capture: true });

  window.__agDesignUI = {
    // What the Browser keeps, drawn: whether the mode is on, and its list of live changes.
    set(state) {
      const was = on;
      on = !!state.on;
      changes = state.changes || [];
      const heldWas = held, placeWas = `${top}${elsewhere}`;
      held = state.held || 0;
      top = state.top !== false;
      elsewhere = !!state.elsewhere;
      if (elsewhere && sel) { if (editing) finish(true); commit(); deselect(true); }   // selected in another frame
      pend = pend.filter((p) => !p.done || (!kept(p) && Date.now() - p.done < 800));
      rebuild(); applied();
      if (on && !ensure()) return;
      if (!on) { if (editing) finish(true); drag = moving = grab = null; hov = null; if (dropLine) dropLine.hidden = true; }
      if (on !== was) {
        for (const [type, fn, how] of LISTEN) (on ? addEventListener : removeEventListener)(type, fn, how);   // only while it is on
        clearInterval(tick);
        tick = on ? setInterval(() => { if (sel && !drag && !(root.activeElement && root.activeElement.dataset.p)) values(); draw(); }, 300) : 0;
        if (!on) { sel = null; info = null; selN += 1; }
        panel();
      } else if (on && (held !== heldWas || `${top}${elsewhere}` !== placeWas) && !(root.activeElement && root.activeElement.dataset.p)) panel();
      else if (on) values(root.activeElement && root.activeElement.dataset.p ? root.activeElement : undefined);
      draw();
    },
    // The Browser's answer for the selection `n`: what it is called, the rules that style it, where each change goes.
    matched(x) {
      if (!sel || x.n !== selN) return;
      info = x;
      panel(); dock(); draw();
    },
    selOf: (n) => (n === selN ? sel : null),
    // the element the pointer is over and those it is in, innermost first: what a real hover is on
    pointerAt: () => lastAt,
    chain() { const out = []; for (let e = lastX < 0 ? null : under(lastX, lastY); e && e.nodeType === 1; e = e.parentElement) out.push(e); return out; },
    pinned: () => (info && info.pins) || null,
    told: () => !!info,                     // (for its tests: the selection's rules told, a panel's button pressed, where
    press: (a) => { act(a); return true; }, // a field is)
    field(prop) { const r = fields[prop].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; },
    find: (c) => find(c),
    veil(v) { veiled = !!v; draw(); },      // its marks out of a picture's way
  };
})()"""
