"""Pick inside iframes (core.py's `Browser._deepest`): the element under the user's click picked in whichever frame
it is -- one of the page's own site, which Chrome finds through, and one of another site, which runs in a process of
its own and is looked up again inside -- its box on the page as shown, its picture of it, and a ref the agent's tools
act on there. Run in the app's folder: python -m unittest discover -s tests."""
import struct
import time
import unittest

from lighthouse_browser import core as browser
from test_browser import ChromeBase

INNER = """<!doctype html><title>Inner</title><body style="margin:0">
<button id="b" style="margin:30px;padding:10px" onclick="this.textContent = 'Pressed'">Inner button</button>"""


def png_size(path: str):
    with open(path, "rb") as fh:
        return struct.unpack(">II", fh.read(24)[16:24])


@unittest.skipUnless(browser.available(), "no Chrome here")
class PickFramesTest(ChromeBase):
    def setUp(self):
        super().setUp()
        inner = self.serve("inner.html", INNER)
        port = inner.split(":")[2].split("/")[0]
        self.write("outer.html", f"""<!doctype html><title>Outer</title><body style="margin:0">
<div style="height:50px">Top</div>
<iframe id="same" src="http://localhost:{port}/inner.html" style="border:0;width:400px;height:150px;display:block"></iframe>
<iframe id="other" src="http://127.0.0.1:{port}/inner.html" style="border:0;width:400px;height:150px;display:block"></iframe>""")
        self.b.resize(900, 600, 1)
        self.text("navigate", url=f"http://localhost:{port}/outer.html")
        self.assertTrue(self.until(lambda: self.b.tab().frames, wait=5), "the frame of another site not attached")
        time.sleep(0.5)

    def picked(self, x, y):
        p = self.b.pick(x, y)
        return p, self.b.kept_picks[p["id"]]

    def test_an_element_in_an_iframe_of_the_page_s_site_is_picked_where_it_is_on_the_page(self):
        p, k = self.picked(80, 100)
        self.assertEqual(p["label"], 'button "Inner button"')
        self.assertEqual(k["box"][:2], [30, 80])           # 50 down to the iframe, 30 its margin: the page's place
        self.assertEqual(k["target"], self.b.tab().target)  # (its frame is the page's: Chrome finds through it)
        w, h = png_size(k["image"])
        self.assertLess(w, 200)                              # a picture of the button, not of the page around it

    def test_an_element_in_an_iframe_of_another_site_is_picked_and_the_agent_acts_on_it_there(self):
        p, k = self.picked(80, 250)
        self.assertEqual(p["label"], 'button "Inner button"')   # the button, not the iframe
        self.assertEqual(k["box"][:2], [30, 230])
        self.assertIn(k["target"], self.b.tab().frames)        # its frame's own
        self.assertLess(png_size(k["image"])[0], 200)
        got = self.call("click", ref=p["id"], expect=[{"js": "document.title === 'Outer'", "why": "the page"}])
        self.assertFalse(got.get("isError"), got)
        self.assertIn('Clicked button "Inner button"', got["content"][0]["text"])
        p2, _ = self.picked(80, 250)
        self.assertEqual(p2["label"], 'button "Pressed"')      # pressed inside the frame

    def test_the_outline_follows_the_pointer_into_a_frame_and_away(self):
        self.b.hover(80, 250)
        self.assertIn(self.b.hover_session, self.b.tab().frames.values())
        self.b.hover(80, 100)
        self.assertEqual(self.b.hover_session, self.b.tab().session)
        self.b.hover(None, None)
        self.assertIsNone(self.b.hover_session)


if __name__ == "__main__":
    unittest.main()
