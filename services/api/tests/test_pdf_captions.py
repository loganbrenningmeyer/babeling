import unittest

import pymupdf

from api.parsing.pdf.captions import add_caption_space


class PdfCaptionTests(unittest.TestCase):
    def test_shared_panel_and_clearance(self):
        def panel(x):
            return {"kind": "image", "box": [x, 20, x + 40, 60]}
        def label(text, left, right):
            return {"kind": "text", "text": text, "size": 8, "box": [left, 62, right, 71]}
        shared = label("Both conditions", 18, 84)
        short = label("Output", 104, 122)
        caption = {"kind": "text", "text": "Figure 6: Composition.", "box": [10, 76, 130, 87], "size": 9}
        regions = [panel(10), panel(52), panel(94), shared, short, caption]
        add_caption_space(regions, pymupdf.Rect(0, 0, 150, 150))
        self.assertEqual(shared["captionBox"][::2], [10, 92])
        self.assertEqual(short["captionBox"][::2], [94, 134])
        self.assertLess(shared["captionBox"][3], caption["box"][1])
        self.assertFalse(caption["panelLabel"])

    def test_never_claim_neighboring_text_or_arrow(self):
        image = {"kind": "image", "box": [10, 20, 90, 60]}
        label = {"kind": "text", "text": "Input", "size": 8, "box": [40, 62, 60, 71]}
        for kind in ("image", "text"):
            obstacle = {"kind": kind, "box": [69, 62, 81, 70], "size": 8, "text": "A"}
            add_caption_space([image, label, obstacle], pymupdf.Rect(0, 0, 150, 150))
            self.assertNotIn("captionBox", label)

    def test_caption_centered_over_three_panels(self):
        panels = [{"kind": "image", "box": [x, 52, x + 40, 92]} for x in (10, 52, 94)]
        label = {"kind": "text", "text": "A short prompt", "size": 8, "box": [47, 41, 90, 50]}
        add_caption_space([label, *panels], pymupdf.Rect(0, 0, 150, 150))
        self.assertEqual(label["captionBox"][::2], [10, 134])
        self.assertLess(label["captionBox"][3], panels[0]["box"][1])
