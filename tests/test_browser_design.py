"""The Browser's design mode (design.py, and core.py's `Browser.set_design`): which rule a change is made in, where a
rule is from, what the agent is told -- and, where a Chrome is installed, the mode in a real page: an element selected
by a click the page never gets, a handle dragged, a value typed, text rewritten, a change undone, kept across a
reload, sent to the agent and taken off. Run in the app's folder: python -m unittest discover -s tests."""
import base64
import json
import time
import unittest

from lighthouse_browser import core as browser
from lighthouse_browser import design
from test_browser import ChromeBase


def prop(name, value, text=True, **more):
    return {"name": name, "value": value, **({"text": f"{name}: {value};"} if text else {}), **more}


def rule(selector, props, sheet="s1", line=0, **more):
    return {"rule": {"origin": "regular", "styleSheetId": sheet, "selectorList": {"text": selector, "selectors": [
        {"text": selector, "range": {"startLine": line, "startColumn": 2}}]}, "style": {"cssProperties": props}, **more}}


class TargetsTest(unittest.TestCase):
    def test_a_change_goes_to_the_rule_whose_declaration_wins(self):
        matched = {"matchedCSSRules": [
            {"rule": {"origin": "user-agent", "selectorList": {"text": "div"}, "style": {"cssProperties": [prop("display", "block")]}}},
            rule("div", [prop("color", "black")]),
            rule(".card", [prop("padding", "8px 12px"), prop("padding-left", "12px", text=False), prop("color", "red")], line=3),
            rule(".card.big", [prop("font-size", "20px"), prop("color", "blue", disabled=True)], line=9,
                 media=[{"text": "(min-width: 600px)", "source": "mediaRule"}])]}
        got = design.targets(matched)
        self.assertEqual([r["selector"] for r in got["rules"]], ["div", ".card", ".card.big"])   # the page's own only
        self.assertEqual(got["targets"], {"color": 1, "padding-left": 1, "font-size": 2})
        self.assertEqual(got["primary"], 2)              # a property none sets: the most specific rule that names a class
        self.assertEqual(got["rules"][1]["declared"], {"padding-left": "padding: 8px 12px", "color": "color: red"})
        self.assertEqual(got["rules"][2]["wraps"], ["@media (min-width: 600px)"])
        self.assertEqual(got["rules"][1]["line"], 3)

    def test_important_and_the_element_s_own_style_win(self):
        matched = {"matchedCSSRules": [rule(".a", [prop("color", "red", important=True)]), rule(".a.b", [prop("color", "blue")]),
                                       rule(".a.b", [prop("width", "10px")])],
                   "inlineStyle": {"cssProperties": [prop("width", "50px"), prop("color", "green")]}}
        got = design.targets(matched)
        self.assertEqual(got["targets"], {"color": 0, "width": -1})

    def test_no_rule_to_add_to_when_only_tags_style_it_and_nested_rules_are_written_out(self):
        self.assertIsNone(design.targets({"matchedCSSRules": [rule("ul li", [prop("color", "red")])]})["primary"])
        nested = rule("& .x", [prop("gap", "4px"), prop("row-gap", "4px", text=False)], nestingSelectors=[".a"])
        got = design.targets({"matchedCSSRules": [nested]})
        self.assertEqual(got["rules"][0]["selector"], ":is(.a) .x")
        self.assertEqual(got["targets"], {"gap": 0})


class WhereTest(unittest.TestCase):
    # one line of the sheet, written at line 12 of src/card.css: "AAWA" = (column 0, source 0, line +11, column 0)
    MAP = json.dumps({"version": 3, "sources": ["../src/card.css"], "mappings": ";AAWA"})

    def test_a_source_map_names_the_file_and_line(self):
        m = design.SourceMap(self.MAP, "http://localhost:5173/assets/app.css.map")
        self.assertEqual(m.original(1, 4), ("/src/card.css", 12))
        self.assertIsNone(m.original(0, 0))
        self.assertIsNone(m.original(7, 0))
        inline = "data:application/json;base64," + base64.b64encode(self.MAP.encode()).decode()
        self.assertEqual(json.loads(design.inline_map(inline))["sources"], ["../src/card.css"])
        self.assertIsNone(design.inline_map("app.css.map"))

    def test_where_a_rule_is_from(self):
        r = {"line": 1, "column": 2}
        m = design.SourceMap(self.MAP, "http://localhost:5173/assets/app.css.map")
        self.assertEqual(design.where(r, {"sourceURL": "http://localhost:5173/assets/app.css"}, {}, m),
                         {"sheet": "http://localhost:5173/assets/app.css", "line": 2, "file": "/src/card.css", "file_line": 12})
        self.assertEqual(design.where(r, {"isInline": True, "sourceURL": "http://x/p.html", "startLine": 3}),
                         {"sheet": "a <style> element in http://x/p.html", "line": 5})
        self.assertEqual(design.where(r, {"isInline": True, "isMutable": True}, {"data-vite-dev-id": "/app/src/card.css"}),
                         {"sheet": "/app/src/card.css", "line": 2})


class LinesTest(unittest.TestCase):
    def test_the_agent_reads_each_change_under_its_element(self):
        base = {"url": "http://localhost/p", "path": "div.card", "label": 'div "Hello"', "component": ["Card", "List"]}
        got = design.lines([
            {**base, "id": "d1", "kind": "style", "prop": "padding-left", "before": "12px", "after": "30px", "scope": "rule",
             "selector": ".card", "wraps": ["@media (min-width: 600px)"], "count": 3, "declared": "padding: 8px 12px",
             "where": {"sheet": "http://localhost/a.css", "line": 4, "file": "/src/card.css", "file_line": 12}, "image": "/p.png"},
            {**base, "id": "d2", "kind": "style", "prop": "color", "before": "rgb(0, 0, 0)", "after": "#333", "scope": "element"},
            {**base, "id": "d3", "kind": "text", "before": "Hello", "after": "Hello there", "scope": "element"}])
        self.assertEqual(got, [
            'div "Hello" -- div.card -- on http://localhost/p',
            "  drawn by: Card < List",
            "  [d1] padding-left: 12px → 30px, in the rule `.card`, inside @media (min-width: 600px) (styles 3 elements on the "
            "page; written at /src/card.css:12; served as http://localhost/a.css, line 4; it now has `padding: 8px 12px`)",
            "  [d2] color: rgb(0, 0, 0) → #333, on this element only",
            '  [d3] text: "Hello" → "Hello there"',
            "  as it looks with them: /p.png"])
        self.assertEqual(design.what({"kind": "text", "after": "Hello there"}), 'text → "Hello there"')

    def test_elements_at_one_path_in_turn_are_told_apart(self):
        base = {"url": "http://localhost/p", "path": "#gx > div.tip", "kind": "text", "scope": "element"}
        got = design.lines([
            {**base, "id": "d1", "label": 'div "Step one"', "before": "Step one", "after": ""},
            {**base, "id": "d2", "label": 'div "Step two for Sam"', "before": "Step two for Sam", "after": "Step two",
             "image": "/two.png"}])
        self.assertEqual(got, [
            'div "Step one" -- #gx > div.tip -- on http://localhost/p',
            '  [d1] text: "Step one" → "" (deleted)',
            'div "Step two for Sam" -- #gx > div.tip -- on http://localhost/p',
            '  [d2] text: "Step two for Sam" → "Step two"',
            "  as it looks with them: /two.png"])


    def test_a_text_s_heading_has_only_its_own_element_s_picture(self):
        base = {"url": "http://localhost/p", "path": "#b", "label": 'div "Second"'}
        style = {**base, "id": "d1", "kind": "style", "prop": "width", "before": "300px", "after": "50%",
                 "scope": "element", "image": "/now.png"}
        gone = {**base, "id": "d2", "kind": "text", "before": "Second", "after": "Third", "scope": "element",
                "el": "t1", "doc": "d1"}
        self.assertEqual(design.lines([style, gone]), [              # its element gone: none, and the style's apart
            'div "Second" -- #b -- on http://localhost/p',
            "  [d1] width: 300px → 50%, on this element only",
            "    the element at this path now, as it looks with it: /now.png",
            '  [d2] text: "Second" → "Third"'])
        self.assertEqual(design.lines([style, {**gone, "image": "/b.png"}])[1:], [   # there: its own, as the heading's
            "  [d1] width: 300px → 50%, on this element only",
            '  [d2] text: "Second" → "Third"',
            "  as it looks with them: /b.png"])

PAGE = """<!doctype html><title>Cards</title>
<style>
body { margin: 0; font: 16px sans-serif; }
.card { padding: 8px 12px; margin: 20px; width: 300px; color: rgb(10, 20, 30); }
@media (min-width: 100px) { .card.big { font-size: 20px; } }
</style>
<div class="card big" id="a" onclick="document.title = 'clicked'">Hello there</div><div class="card" id="b">Second</div>
<a href="two.html" id="go" style="margin: 20px">A link</a>"""


class DesignBase(ChromeBase):
    """Design mode on, in a page, and the tests' ways to use it as the user does."""
    page = PAGE

    def setUp(self):
        super().setUp()
        self.told = []
        self.bs.tell_fn = lambda *a: self.told.append(a)
        self.text("navigate", url=self.serve("p.html", self.page))
        self.tab = self.b.tab()
        self.b.set_design(True)
        self.assertTrue(self.until(lambda: self.tab.design_ctx is not None and self.tab.design_sent), "the mode's script not there")

    def mouse(self, kind, x, y, count=1):
        self.b.input([{"type": "mouse", "kind": kind, "x": x, "y": y, "button": "left",
                       "buttons": 0 if kind == "mouseReleased" else 1, "clickCount": count}])

    def click(self, x, y, count=1):
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": x, "y": y, "button": "none", "buttons": 0}])
        for i in range(1, count + 1):
            self.mouse("mousePressed", x, y, i)
            self.mouse("mouseReleased", x, y, i)

    def press(self, key, text=""):
        for down in (True, False):
            self.b.input([{"type": "key", "down": down, "key": key, "code": key, "text": text if down else ""}])

    def type(self, text):
        self.b.input([{"type": "text", "text": text}])

    def box(self, selector):
        return json.loads(self.js(f"JSON.stringify(document.querySelector({json.dumps(selector)}).getBoundingClientRect())"))

    def select(self, selector, dx=30, dy=4):
        """`selector`'s element selected, by a click in it -- answered by the Browser (its rules told the script)."""
        r, before = self.box(selector), (self.tab.design_sel or {}).get("n")
        self.click(r["left"] + dx, r["top"] + dy)
        self.assertTrue(self.until(lambda: (self.tab.design_sel or {}).get("n") != before), "not selected")
        self.chores_done()
        self.assertTrue(self.until(lambda: self.ui("__agDesignUI.told()")), "its rules not told the script")

    def ui(self, expression):
        """`expression`'s value in the mode's own world."""
        return self.bs.chrome.cdp().call("Runtime.evaluate", {"expression": expression, "contextId": self.tab.design_ctx,
                                                              "returnByValue": True}, self.tab.session)["result"].get("value")

    def styles(self, name):
        return self.js(f"getComputedStyle(a).{name} + ' ' + getComputedStyle(b).{name}")

    def changes(self):
        self.chores_done()
        return [(c["id"], c["scope"], c["prop"], c["before"], c["after"]) for c in self.b.design_changes]


@unittest.skipUnless(browser.available(), "no Chrome here")
class DesignTest(DesignBase):
    def test_a_handle_dragged_changes_the_rule_for_every_element_it_styles(self):
        self.select("#a")
        self.assertEqual(self.js("document.title"), "Cards")      # the page got no click
        sel = self.tab.design_sel
        self.assertEqual((sel["path"], sel["label"]), ("#a", 'div "Hello there"'))
        self.assertEqual([r["selector"] for r in sel["rules"]], [".card", ".card.big"])
        r = self.box("#a")
        hx, hy = r["left"] + 12, r["top"] + r["height"] / 2 + 9   # padding-left's handle: at the padding's inner edge
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": hx, "y": hy, "button": "none", "buttons": 0}])
        self.mouse("mousePressed", hx, hy)
        self.mouse("mouseMoved", hx + 18, hy)
        self.assertEqual(self.styles("paddingLeft"), "30px 30px")  # drawn as it is dragged, on both cards
        self.mouse("mouseReleased", hx + 18, hy)
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.assertEqual(self.changes(), [("d1", "rule", "padding-left", "12px", "30px")])
        c = self.b.design_changes[0]
        self.assertEqual((c["selector"], c["declared"], c["count"]), (".card", "padding: 8px 12px", 2))
        self.assertEqual(c["where"]["line"], 4)
        self.assertIn("<style> element", c["where"]["sheet"])
        self.assertEqual(self.b.state()["design"]["pending"], [{"id": "d1", "label": 'div "Hello there"',
                                                                "what": "padding-left: 12px → 30px"}])
        self.assertEqual(self.b.log, [])                 # nothing of it told the agent as the user's clicks in the page

        # undone: the page as it was
        self.b.design_undo()
        self.assertTrue(self.until(lambda: self.styles("paddingLeft") == "12px 12px"))
        self.assertEqual(self.changes(), [])

    def test_a_value_typed_for_this_element_only_and_text_rewritten(self):
        self.select("#b")
        self.assertTrue(self.ui("__agDesignUI.press('scope:element')"))
        at = self.ui("__agDesignUI.field('font-size')")           # the middle of the panel's font-size field
        self.click(*at, count=3)                                   # (its value selected)
        self.type("22")
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.assertEqual(self.changes(), [("d1", "element", "font-size", "16px", "22px")])
        self.assertEqual(self.styles("fontSize"), "20px 22px")    # (the first card's is its own rule's)

        r = self.box("#b")
        self.click(r["left"] + 30, r["top"] + 16, count=2)        # a double click: its text, to rewrite
        self.assertTrue(self.until(lambda: self.js("b.isContentEditable")))
        self.type("Third")
        self.press("Enter")
        self.assertTrue(self.until(lambda: len(self.b.design_changes) == 2))
        self.assertEqual(self.changes()[1], ("d2", "element", "text", "Second", "Third"))
        self.assertEqual(self.js("b.textContent + ' ' + b.isContentEditable"), "Third false")

        # a reload: what was not sent yet is drawn again
        self.text("navigate", url=self.tab.url)
        self.assertTrue(self.until(lambda: self.js("document.getElementById('b').textContent") == "Third"))
        self.assertTrue(self.until(lambda: self.styles("fontSize") == "20px 22px"))
        self.b.design_reset()
        self.assertTrue(self.until(lambda: self.js("b.textContent") == "Second" and self.styles("fontSize") == "20px 16px"))

    def rewrite(self, selector, text):
        """`selector`'s text rewritten as the user does: a double click in it, `text` typed over it, Enter."""
        r = self.box(selector)
        self.click(r["left"] + 30, r["top"] + 16, count=2)
        self.assertTrue(self.until(lambda: self.js(f"document.querySelector({json.dumps(selector)}).isContentEditable")))
        self.type(text)
        self.press("Enter")

    def replace(self, text):
        """The page puts another element in #b's place, at its path (as a tour shows its next step's bubble)."""
        self.js("(() => { const n = document.createElement('div'); n.className = 'card'; n.id = 'b';"
                f" n.textContent = {json.dumps(text)}; document.getElementById('b').replaceWith(n); }})()")

    def drawn(self):
        """The page's script told the Browser's changes as they are now, and done with them."""
        self.chores_done()
        want = [c["id"] for c in self.b.design_changes]
        self.assertTrue(self.until(lambda: [c["id"] for c in json.loads(self.tab.design_sent)["changes"]] == want))
        self.ui("0")                                               # (after the page's own evaluation of them)

    def test_text_rewritten_in_an_element_put_in_another_s_place_is_a_change_of_its_own(self):
        self.select("#b")
        self.rewrite("#b", "Third")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.rewrite("#b", "Fourth")                               # the same element again: the same change
        self.assertTrue(self.until(lambda: self.b.design_changes[0]["after"] == "Fourth"))
        self.assertEqual(self.changes(), [("d1", "element", "text", "Second", "Fourth")])

        self.replace("Fourth")                                     # B in A's place, saying just what A was rewritten to
        self.select("#b")
        self.rewrite("#b", "Fifth")
        self.assertTrue(self.until(lambda: len(self.b.design_changes) == 2))
        self.assertEqual(self.changes(), [("d1", "element", "text", "Second", "Fourth"),
                                          ("d2", "element", "text", "Fourth", "Fifth")])

        # each undone puts back only its own element: A's is gone, and B is not taken for it
        self.b.design_undo("d2")
        self.drawn()
        self.assertEqual(self.js("document.getElementById('b').textContent"), "Fourth")
        self.b.design_undo("d1")
        self.drawn()
        self.assertEqual(self.js("document.getElementById('b').textContent"), "Fourth")

    def test_a_rewritten_element_gone_has_no_picture_of_the_one_in_its_place(self):
        self.select("#b")
        self.rewrite("#b", "Third")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.select("#a")
        self.rewrite("#a", "Hi")                                   # one still there: its picture
        self.assertTrue(self.until(lambda: len(self.b.design_changes) == 2))
        self.replace("Third")                                      # B in A's place, saying what A was rewritten to
        self.drawn()
        self.assertEqual(self.js("document.getElementById('b').textContent"), "Third")
        self.b.design_send(["d1", "d2"], self.told.append)
        lines = self.told[-1].splitlines()
        one, two = lines.index('  [d1] text: "Second" → "Third"'), lines.index('  [d2] text: "Hello there" → "Hi"')
        self.assertFalse(lines[one + 1].startswith("  as it looks with them"))
        self.assertTrue(lines[two + 1].startswith("  as it looks with them: "))

    def test_a_rewritten_element_gone_lends_its_heading_no_picture_of_the_one_in_its_place(self):
        self.select("#b")
        at = self.ui("__agDesignUI.field('width')")
        self.click(*at, count=3)
        self.type("50%")
        self.press("Enter")                                        # its rule's width: of every card, B as well
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.rewrite("#b", "Third")
        self.assertTrue(self.until(lambda: len(self.b.design_changes) == 2))
        self.replace("Other")                                      # B in A's place
        self.drawn()
        self.b.design_send(["d1", "d2"], self.told.append)
        lines = self.told[-1].splitlines()
        self.assertEqual(len([x for x in lines if " -- #b -- on " in x]), 1)
        style = next(i for i, x in enumerate(lines) if x.startswith("  [d1] width: 300px → 50%"))
        self.assertTrue(lines[style + 1].startswith("    the element at this path now, as it looks with it: "))
        self.assertIn('  [d2] text: "Second" → "Third"', lines)
        self.assertFalse([x for x in lines if x.startswith("  as it looks with them")])   # no heading picture of B

    def test_a_text_undone_leaves_the_element_in_its_place_as_it_is(self):
        self.select("#b")
        self.rewrite("#b", "Third")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.replace("Third")                                      # B in A's place, saying what A was rewritten to
        self.select("#a")
        self.rewrite("#a", "Hi")                                   # the changes drawn again: B not taken for A's element
        self.assertTrue(self.until(lambda: len(self.b.design_changes) == 2))
        self.drawn()
        self.b.design_undo("d1")
        self.drawn()
        self.assertEqual(self.js("document.getElementById('b').textContent"), "Third")

    def test_a_text_drawn_again_on_a_page_loaded_again_is_still_its_element_s(self):
        self.select("#b")
        self.rewrite("#b", "Third")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.text("navigate", url=self.tab.url)                    # another document: drawn on the element at its path
        self.assertTrue(self.until(lambda: self.js("document.getElementById('b').textContent") == "Third"))
        self.select("#b")
        self.rewrite("#b", "Fourth")                               # that element rewritten again: the same change
        self.assertTrue(self.until(lambda: self.b.design_changes[0]["after"] == "Fourth"))
        self.assertEqual(self.changes(), [("d1", "element", "text", "Second", "Fourth")])
        self.b.design_undo("d1")
        self.assertTrue(self.until(lambda: self.js("document.getElementById('b').textContent") == "Second"))

    def test_the_changes_are_sent_to_the_agent_and_taken_off_once_made(self):
        with self.assertRaises(browser.BrowserError):
            self.b.design_send(["d1"], self.told.append)
        self.select("#b")
        at = self.ui("__agDesignUI.field('width')")
        self.click(*at, count=3)
        self.type("50%")
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        def fail(_text):
            raise browser.BrowserError("agent unavailable")

        with self.assertRaisesRegex(browser.BrowserError, "agent unavailable"):
            self.b.design_send(["d1"], fail)
        self.assertEqual(len(self.b.state()["design"]["pending"]), 1)
        self.b.design_send(["d1"], self.told.append)
        self.assertEqual(self.b.state()["design"], {"on": False, "sent": 1, "in": 0, "pending": [], "selected": 'div "Second"'})
        text = self.told[-1]
        self.assertIn("[d1] width: 300px → 50%, in the rule `.card` (styles 2 elements on the page;", text)
        self.assertIn("as it looks with them: ", text)
        self.assertIn("[d1] width", self.text("design"))
        self.assertTrue(self.until(lambda: self.js("getComputedStyle(document.querySelector('ag-design')).display") == "none"))
        self.assertNotEqual(self.styles("width"), "300px 300px")   # still drawn over the page
        self.assertIn("Took the 1 design change", self.text("design", action="clear"))
        self.assertTrue(self.until(lambda: self.styles("width") == "300px 300px"))
        self.assertIn("no design changes", self.text("design"))

    def test_the_selected_element_dragged_moves_among_its_siblings(self):
        order = lambda: self.js("[...document.body.children].filter((e) => e.id).map((e) => e.id).join(' ')")
        self.select("#a")
        self.assertEqual(order(), "a b go")
        a, b = self.box("#a"), self.box("#b")
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": a["left"] + 30, "y": a["top"] + 10, "button": "none", "buttons": 0}])
        self.mouse("mousePressed", a["left"] + 30, a["top"] + 10)
        self.mouse("mouseMoved", a["left"] + 30, b["top"] + b["height"] - 4)     # below the second card's middle
        self.mouse("mouseReleased", a["left"] + 30, b["top"] + b["height"] - 4)
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.assertEqual(order(), "b a go")
        c = self.b.design_changes[0]
        self.assertEqual((c["kind"], c["path"], c["before"], c["after"], c["prev"], c["next"]),
                         ("move", "#a", "1 of 3", "2 of 3", "div#b", "a#go"))
        self.assertEqual(self.b.state()["design"]["pending"][0]["what"], "moved: place 1 of 3 → 2 of 3")
        self.assertIn("[d1] moved among the elements of its parent `body`: from place 1 of 3 to place 2 of 3 -- now after "
                      "`div#b` and before `a#go`", "\n".join(design.lines(self.b.design_changes)))
        self.text("navigate", url=self.tab.url)          # a reload: moved again
        self.assertTrue(self.until(lambda: order() == "b a go"))
        self.b.design_undo()
        self.assertTrue(self.until(lambda: order() == "a b go"))

    def test_esc_leaves_the_mode_and_the_page_takes_clicks_again(self):
        self.select("#a")
        self.press("Escape")                               # first the selection
        self.assertTrue(self.b.designing)
        self.press("Escape")
        self.assertTrue(self.until(lambda: not self.b.designing))
        self.assertTrue(self.until(lambda: self.js("getComputedStyle(document.querySelector('ag-design')).display") == "none"))
        r = self.box("#a")
        self.click(r["left"] + 30, r["top"] + 4)
        self.assertTrue(self.until(lambda: self.js("document.title") == "clicked"))


MENUS = """<!doctype html><title>Menus</title>
<style>body { margin: 0; font: 16px sans-serif; }
.m { position: absolute; left: 20px; top: 20px; width: 120px; padding: 8px; background: #ddd; }
.sub { display: none; padding: 8px; } .m:hover .sub { display: block; } .m:hover { background: rgb(1, 2, 3); }</style>
<div class="m" id="m">Menu<div class="sub" id="sub">Item</div></div>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class DesignStatesTest(DesignBase):
    """A menu that opens on hover: held open by the mode's key, or by the panel's :hover, to be changed."""

    def setUp(self):
        super().setUp()
        self.b.set_design(False)
        self.text("navigate", url=self.serve("m.html", MENUS))
        self.tab = self.b.tab()
        self.assertTrue(self.until(lambda: self.tab.design_ctx is not None), "the mode's script not in the new page")

    def shown(self):
        return self.js("getComputedStyle(sub).display")

    def toggle(self):
        for down in (True, False):
            self.b.input([{"type": "key", "down": down, "key": "d", "code": "KeyD", "modifiers": 4 | 8}])   # Cmd+Shift+D
        self.chores_done()

    def test_its_key_holds_what_the_pointer_is_over_as_hovered(self):
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": 60, "y": 30, "button": "none", "buttons": 0}])
        self.assertEqual(self.shown(), "block")          # the pointer on it: open
        self.toggle()
        self.assertTrue(self.until(lambda: self.b.designing and self.tab.design_pins))
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": 400, "y": 400, "button": "none", "buttons": 0}])
        self.assertEqual(self.shown(), "block")          # the pointer gone from it: still open, to select what is in it
        self.select("#sub", dx=10, dy=6)
        self.assertEqual(self.tab.design_sel["path"], "#sub")
        self.toggle()                                    # off again: let go of
        self.assertTrue(self.until(lambda: not self.b.designing))
        self.assertTrue(self.until(lambda: self.shown() == "none"))
        self.assertEqual(self.tab.design_pins, {})

    def test_the_panel_holds_a_state_and_a_change_then_goes_to_that_state_s_rule(self):
        self.b.set_design(True)
        self.assertTrue(self.until(lambda: self.tab.design_sent))
        self.select("#m", dx=10, dy=6)
        self.assertEqual(self.shown(), "none")
        self.assertTrue(self.ui("__agDesignUI.press('pin:hover')"))
        self.assertTrue(self.until(lambda: self.shown() == "block"))
        self.assertTrue(self.until(lambda: self.ui("__agDesignUI.pinned()") == ["hover"]), "the script not told its rules again")
        self.assertEqual(self.tab.design_sel["rules"][-1]["selector"], ".m:hover")
        self.chores_done()
        at = self.ui("__agDesignUI.field('background-color')")
        self.click(*at, count=3)
        self.type("rgb(9, 9, 9)")
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        c = self.b.design_changes[0]
        self.assertEqual((c["selector"], c["prop"], c["before"], c["after"]), (".m:hover", "background-color", "rgb(1, 2, 3)", "rgb(9, 9, 9)"))
        self.assertTrue(self.ui("__agDesignUI.press('release')"))
        self.assertTrue(self.until(lambda: self.shown() == "none" and not self.tab.design_pins))
        self.chores_done()
        self.assertEqual(len(self.b.design_changes), 1)   # letting go changed nothing
        self.assertEqual(self.js("getComputedStyle(m).backgroundColor"), "rgb(221, 221, 221)")   # not hovered: as it was


INNER = """<!doctype html><title>Panel</title><style>body { margin: 0; font: 16px sans-serif; }
.row { padding: 6px 10px; margin: 4px; color: rgb(1, 2, 3); }</style>
<div class="row" id="r1">First row</div><div class="row" id="r2">Second row</div>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class DesignFramesTest(DesignBase):
    """The mode inside iframes, as an app's panels are in Lighthouse's page: one of the page's own site (its frames run in
    the page's session), one of another site (Chrome runs it apart, in a session of its own)."""

    def setUp(self):
        super().setUp()
        self.b.set_design(False)
        inner = self.serve("inner.html", INNER)
        port = inner.split(":")[2].split("/")[0]
        self.write("outer.html", f"""<!doctype html><title>Shell</title><body style="margin:0">
<div id="bar" style="height:40px;padding:0 8px">Shell bar</div>
<iframe id="same" src="http://localhost:{port}/inner.html" style="border:0;width:520px;height:560px"></iframe><iframe
 id="other" src="http://127.0.0.1:{port}/inner.html" style="border:0;width:520px;height:560px"></iframe>""")
        self.b.resize(1100, 640, 1)                      # (an app's panel's size: the values panel fits in it)
        self.text("navigate", url=f"http://localhost:{port}/outer.html")
        self.tab = self.b.tab()
        self.b.set_design(True)
        self.assertTrue(self.until(lambda: len([f for f in self.tab.design_frames.values() if f["url"] or f["main"]]) == 3,
                                   wait=8), "the mode's script not in all three frames")
        self.assertTrue(self.until(lambda: all(f["sent"] for f in self.tab.design_frames.values())))

    def frame(self, which):
        """The mode's frame `which`: "same" (the page's session) or "other" (its own)."""
        return next(f for f in self.tab.design_frames.values()
                    if not f["main"] and (f["session"] == self.tab.session) == (which == "same"))

    def in_frame(self, which, expression):
        f = self.frame(which)
        return self.bs.chrome.cdp().call("Runtime.evaluate", {"expression": expression, "contextId": f["ctx"],
                                                              "returnByValue": True}, f["session"])["result"].get("value")

    def pick_in(self, which, dy):
        """The first row of iframe `which` selected, by a click at its place on the page; -> its frame."""
        box = self.box("#" + which)
        before = (self.tab.design_sel or {}).get("n"), (self.tab.design_sel or {}).get("ctx")
        self.click(box["left"] + 60, box["top"] + dy)
        self.assertTrue(self.until(lambda: ((self.tab.design_sel or {}).get("n"), (self.tab.design_sel or {}).get("ctx")) != before),
                        f"nothing selected in {which}")
        self.chores_done()
        self.assertTrue(self.until(lambda: self.in_frame(which, "__agDesignUI.told()")))
        return self.frame(which)

    def test_an_element_in_an_iframe_of_the_page_s_site_is_changed_and_kept_by_its_frame(self):
        self.pick_in("same", 12)
        sel = self.tab.design_sel
        self.assertEqual((sel["path"], sel["main"], [r["selector"] for r in sel["rules"]]), ("#r1", False, [".row"]))
        self.assertEqual(self.js("document.title"), "Shell")      # neither frame got the click
        at = self.in_frame("same", "__agDesignUI.field('padding-left')")
        top = self.box("#same")
        self.click(top["left"] + at[0], top["top"] + at[1], count=3)
        self.type("30")
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        c = self.b.design_changes[0]
        self.assertEqual((c["selector"], c["prop"], c["after"], c["count"]), (".row", "padding-left", "30px", 2))
        self.assertTrue(c["url"].endswith("/inner.html") and c["page"] == self.tab.url, c)
        self.assertTrue(c["frame"].startswith("frame http://localhost:"), c["frame"])
        self.assertEqual(self.in_frame("same", "getComputedStyle(r2).paddingLeft"), "30px")
        self.assertEqual(self.in_frame("other", "getComputedStyle(r2).paddingLeft"), "10px")   # another frame: not it
        self.assertIn("(an iframe in the page ", "\n".join(design.lines(self.b.design_changes)))

        # the page loaded again: drawn again in its iframe
        self.text("navigate", url=self.tab.url)
        self.assertTrue(self.until(lambda: any(not f["main"] and f["url"] for f in self.tab.design_frames.values()), wait=8))
        self.assertTrue(self.until(lambda: self.in_frame("same", "getComputedStyle(r2).paddingLeft") == "30px", wait=5))

        self.b.design_send(["d1"], self.told.append)
        self.assertEqual(self.b.state()["design"]["sent"], 1)
        self.assertTrue(self.b.design_changes[0]["image"], "no picture of an element in an iframe")

    def test_an_element_in_an_iframe_of_another_site_and_one_panel_at_a_time(self):
        other = self.pick_in("other", 12)
        self.assertEqual(self.tab.design_sel["session"], other["session"])
        self.assertNotEqual(other["session"], self.tab.session)    # (Chrome runs it apart)
        top = self.box("#other")
        at = self.in_frame("other", "__agDesignUI.field('color')")
        self.click(top["left"] + at[0], top["top"] + at[1], count=3)
        self.type("rgb(200, 0, 0)")
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.assertEqual(self.b.design_changes[0]["frame"].split(":")[0:2], ["frame http", "//127.0.0.1"])
        self.assertEqual(self.in_frame("other", "getComputedStyle(r1).color"), "rgb(200, 0, 0)")
        panel = "(() => { const h = document.querySelector('ag-design'); return !!h; })()"
        self.assertTrue(self.in_frame("other", panel))

        # a click in the page's own frame selects there; the iframe lets go of its selection
        self.click(20, 20)
        self.assertTrue(self.until(lambda: (self.tab.design_sel or {}).get("main") is True))
        self.assertTrue(self.until(lambda: self.in_frame("other", "__agDesignUI.selOf(0) === null && !__agDesignUI.told()")))

    def test_an_element_s_text_deleted_in_an_iframe(self):
        # as Lighthouse's new tab's heading, in the Launcher's panel: its text double-clicked, deleted, kept deleted
        self.pick_in("same", 12)
        top = self.box("#same")
        r = json.loads(self.in_frame("same", "JSON.stringify(r1.getBoundingClientRect())"))
        self.click(top["left"] + r["left"] + 30, top["top"] + r["top"] + r["height"] / 2, count=2)
        self.assertTrue(self.until(lambda: self.in_frame("same", "r1.isContentEditable")))
        self.press("Backspace")                                  # (the whole text selected as the edit starts)
        self.assertTrue(self.until(lambda: self.in_frame("same", "r1.textContent") == ""))
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        self.assertEqual(self.changes(), [("d1", "element", "text", "First row", "")])
        self.assertEqual(self.in_frame("same", "r1.textContent + ' ' + r1.isContentEditable"), " false")
        self.assertEqual(design.what(self.b.design_changes[0]), "text deleted")
        self.assertIn('text: "First row" → "" (deleted)', "\n".join(design.lines(self.b.design_changes)))

        # undone: its text back
        self.b.design_undo()
        self.assertTrue(self.until(lambda: self.in_frame("same", "r1.textContent") == "First row"))
        self.assertEqual(self.changes(), [])


RICH = """<!doctype html><title>Rich</title><body style="margin:0;font:16px sans-serif">
<p id="p" style="margin:20px;width:600px">It separates <strong id="s">apps</strong> from <b>agents</b>, as the <a id="fw" href="#fw">framework</a> says.</p>"""


@unittest.skipUnless(browser.available(), "no Chrome here")
class DesignRichTextTest(DesignBase):
    """Text whose words have elements of their own -- a paragraph with bold words and a link, as a README's -- rewritten
    in place: the paragraph edited whole, wherever in it the double click is, its bold words and link kept."""
    page = RICH

    def test_a_paragraph_with_bold_words_and_a_link_is_rewritten_with_them_kept(self):
        was = self.js("p.innerHTML")
        s = self.box("#s")
        self.click(s["left"] + 5, s["top"] + s["height"] / 2, count=2)   # its bold word: the paragraph it is in
        self.assertTrue(self.until(lambda: self.js("p.getAttribute('contenteditable')") == "plaintext-only"))
        self.assertIsNone(self.js("s.getAttribute('contenteditable')"))
        self.assertTrue(self.js("getSelection().isCollapsed"))   # the caret where it was double-clicked: not all of it
        self.type("very ")
        self.assertIn("very ", self.js("p.textContent"))
        self.press("Escape")                                     # called off: as it was, its bold word and link too
        self.assertTrue(self.until(lambda: self.js("p.innerHTML") == was and not self.js("p.isContentEditable")))
        self.assertEqual(self.changes(), [])

        p = self.box("#p")
        self.click(p["left"] + 10, p["top"] + p["height"] / 2, count=2)   # its own words
        self.assertTrue(self.until(lambda: self.js("p.isContentEditable")))
        self.js("(() => { const r = document.createRange(); r.selectNodeContents(p); r.collapse(false); "
                "getSelection().removeAllRanges(); getSelection().addRange(r); })()")   # (at its end)
        self.type(" Really.")
        self.press("Enter")
        self.assertTrue(self.until(lambda: self.b.design_changes))
        before = "It separates apps from agents, as the framework says."
        self.assertEqual(self.changes(), [("d1", "element", "text", before, before + " Really.")])
        edited = self.js("p.innerHTML")
        self.assertEqual(edited, was + " Really.")
        self.assertEqual(self.js("p.isContentEditable"), False)

        # a reload: drawn again with its markup
        self.text("navigate", url=self.tab.url)
        self.assertTrue(self.until(lambda: self.js("document.getElementById('p').innerHTML") == edited))
        self.b.design_reset()                                    # undone: as it was, not flattened to its words
        self.assertTrue(self.until(lambda: self.js("p.innerHTML") == was))
        self.assertEqual(self.js("s.textContent + ' ' + fw.textContent"), "apps framework")


LIST = """<!doctype html><title>List</title><body style="margin:0;font:16px sans-serif">
<div id="row" style="padding:12px">Folder</div>
<script>
row.addEventListener('mouseenter', () => parent.postMessage('show', '*'));
row.addEventListener('mouseleave', () => setTimeout(() => parent.postMessage('hide', '*'), 150));
</script>"""
CARD = """<!doctype html><title>Card</title><body style="margin:0;font:14px sans-serif;background:#eee">
<h3 id="title" style="margin:8px">Folder card</h3><div id="rows" style="height:120px;overflow:auto">""" + \
    "".join(f'<p style="margin:8px">Agent {i}</p>' for i in range(30)) + "</div>"


@unittest.skipUnless(browser.available(), "no Chrome here")
class DesignLaterTest(DesignBase):
    """A delayed start: a hover card that opens only while its row in one iframe is hovered -- the card in another
    iframe, placed by the page over a third (an app's pane), as Lighthouse's Sidebar does -- hovered open during the countdown, and held open once the
    mode turns on."""

    def setUp(self):
        super().setUp()
        self.b.set_design(False)
        self.serve("list.html", LIST)
        port = self.serve("card.html", CARD).split(":")[2].split("/")[0]
        self.write("shell.html", f"""<!doctype html><title>Shell</title><body style="margin:0">
<iframe id="list" src="http://127.0.0.1:{port}/list.html" style="border:0;width:300px;height:300px;position:absolute;left:0;top:0"></iframe>
<iframe id="pane" src="http://127.0.0.1:{port}/list.html" style="border:0;width:500px;height:500px;position:absolute;left:310px;top:0"></iframe>
<iframe id="card" src="http://127.0.0.1:{port}/card.html" style="border:0;width:300px;height:400px;position:absolute;left:330px;top:20px;display:none"></iframe>
<script>addEventListener('message', (e) => {{ card.style.display = e.data === 'show' ? 'block' : 'none'; }});</script>""")
        self.b.resize(900, 600, 1)
        self.text("navigate", url=f"http://localhost:{port}/shell.html")
        self.tab = self.b.tab()
        self.assertTrue(self.until(lambda: len(self.tab.frames) == 3, wait=5), "the three frames not attached")

    def move(self, x, y):
        self.b.input([{"type": "mouse", "kind": "mouseMoved", "x": x, "y": y, "button": "none", "buttons": 0}])

    def card(self):
        return self.js("getComputedStyle(card).display")

    def test_what_is_hovered_when_it_turns_on_stays_open(self):
        self.b.design_later(1.5)
        self.assertGreater(self.b.state()["design"]["in"], 0)
        self.assertFalse(self.b.designing)
        self.assertTrue(self.until(lambda: len(self.tab.design_frames) == 4, wait=5), "the mode's script not in the frames")
        self.move(400, 400)
        self.move(40, 20)                                # the row hovered: its card opens
        self.assertTrue(self.until(lambda: self.card() == "block"))
        self.assertTrue(self.until(lambda: self.b.designing, wait=5), "the mode did not turn on")
        self.assertEqual(self.b.state()["design"]["in"], 0)
        self.move(600, 500)                              # the pointer gone from the row: the card stays
        time.sleep(0.5)
        self.assertEqual(self.card(), "block")
        r = self.box("#card")
        self.click(r["left"] + 40, r["top"] + 20)        # what is in the card selected, in the card's frame
        self.assertTrue(self.until(lambda: "Folder card" in (self.tab.design_sel or {}).get("label", "")))
        self.assertFalse(self.tab.design_sel["main"])     # (the card's, over the pane: not the page's iframe element)
        f = next(f for f in self.tab.design_frames.values() if f["url"].endswith("card.html"))
        rows = lambda: self.bs.chrome.cdp().call("Runtime.evaluate", {"expression": "document.getElementById('rows').scrollTop",
                                                                    "contextId": f["ctx"], "returnByValue": True}, f["session"])["result"]["value"]
        self.b.input([{"type": "mouse", "kind": "mouseWheel", "x": r["left"] + 60, "y": r["top"] + 90, "deltaX": 0, "deltaY": 200}])
        self.assertTrue(self.until(lambda: rows() > 0), "the card's list not scrolled")

    def test_a_second_call_calls_it_off(self):
        self.b.design_later(1.0)
        self.b.design_later()
        self.assertEqual(self.b.state()["design"]["in"], 0)
        time.sleep(1.5)
        self.assertFalse(self.b.designing)


if __name__ == "__main__":
    unittest.main()
