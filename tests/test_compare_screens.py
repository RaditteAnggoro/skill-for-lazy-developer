import contextlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from scripts.evaluate_project_search import ROOT, load


screens = load("compare_screens", ROOT / ".agents/skills/ui-quality-verification/scripts/compare_screens.py")

WHITE, BLACK, RED, BLUE = (255, 255, 255), (0, 0, 0), (200, 30, 30), (20, 60, 220)


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def paeth(a, b, c):
    p = a + b - c
    return min((a, b, c), key=lambda value: abs(p - value))


def png(pixels, colour=2, filters=(0,), palette=None, trns=None, depth=8, interlace=0):
    """Encode rows of channel tuples (palette indexes for colour 3), cycling through `filters`."""
    step = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]
    prior, raw = bytes(len(pixels[0]) * step), bytearray()
    for y, row in enumerate(pixels):
        line = bytes(value for pixel in row for value in pixel)
        kind = filters[y % len(filters)]
        raw.append(kind)
        for i, value in enumerate(line):
            a = line[i - step] if i >= step else 0
            b = prior[i]
            c = prior[i - step] if i >= step else 0
            raw.append((value - (0, a, b, (a + b) // 2, paeth(a, b, c))[kind]) & 255)
        prior = line
    header = struct.pack(">IIBBBBB", len(pixels[0]), len(pixels), depth, colour, 0, 0, interlace)
    extra = (chunk(b"PLTE", bytes(v for c in palette for v in c)) if palette else b"") + (
        chunk(b"tRNS", trns) if trns is not None else b"")
    return screens.SIGNATURE + chunk(b"IHDR", header) + extra + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")


def canvas(width, height, *boxes, background=WHITE):
    rows = [[background] * width for _ in range(height)]
    for x, y, w, h, colour in boxes:
        for row in rows[y:y + h]:
            row[x:x + w] = [colour] * w
    return rows


class CompareScreensTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def write(self, name, data):
        path = self.directory / name
        path.write_bytes(data)
        return str(path)

    def run_tool(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = screens.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def report(self, reference, actual, *argv):
        code, out, err = self.run_tool(self.write("reference.png", reference), self.write("actual.png", actual),
                                       "--json", *argv)
        self.assertEqual((code, err), (0, ""))
        return json.loads(out)

    def test_identical_images(self):
        image = png(canvas(240, 120, (20, 20, 50, 30, BLUE)))
        report = self.report(image, image)
        self.assertEqual(report["different_percent"], 0)
        self.assertEqual(report["regions"], [])
        self.assertEqual(report["palette"]["missing_in_actual"], [])
        self.assertTrue(report["same_size"])
        self.assertFalse(report["aspect_ratio_differs"])
        self.assertEqual(report["grid"], {"columns": 24, "rows": 12})
        self.assertIn("not meaning", report["limits"])

    def test_changed_rectangle_is_one_region(self):
        report = self.report(png(canvas(240, 120)), png(canvas(240, 120, (60, 40, 40, 20, RED))))
        self.assertEqual((report["different_cells"], report["total_cells"], report["more_regions"]), (8, 288, 0))
        region, = report["regions"]
        box = {"x": 60, "y": 40, "width": 40, "height": 20}
        self.assertEqual((region["reference_box"], region["actual_box"]), (box, box))
        self.assertEqual(region["position"], {"x": 0.25, "y": 0.3333, "width": 0.1667, "height": 0.1667})
        self.assertEqual((region["reference_color"], region["actual_color"]), ("#ffffff", "#c81e1e"))
        self.assertAlmostEqual(region["difference"], (55 + 225 + 225) / 3, places=1)

    def test_regions_are_ranked_and_capped(self):
        boxes = [(x * 40, y * 40, 10, 10, BLACK) for x in range(5) for y in range(3)]
        boxes.append((200, 0, 40, 40, BLACK))
        report = self.report(png(canvas(240, 120)), png(canvas(240, 120, *boxes)))
        self.assertEqual((len(report["regions"]), report["more_regions"]), (12, 4))
        self.assertEqual(report["regions"][0]["reference_box"], {"x": 200, "y": 0, "width": 40, "height": 40})

    def test_other_size_compares_by_position(self):
        report = self.report(png(canvas(240, 120, (60, 40, 60, 40, BLUE))),
                             png(canvas(480, 240, (120, 80, 120, 80, BLUE))))
        self.assertFalse(report["same_size"])
        self.assertFalse(report["aspect_ratio_differs"])
        self.assertEqual(report["different_percent"], 0)

    def test_aspect_ratio_change_is_flagged(self):
        reference = self.write("a.png", png(canvas(240, 120)))
        actual = self.write("b.png", png(canvas(240, 160)))
        code, out, _ = self.run_tool(reference, actual)
        self.assertEqual(code, 0)
        self.assertIn("finding: aspect ratio differs", out)
        self.assertIn("sizes differ", out)

    def test_colour_types_and_filters(self):
        rgb = [[((x * 37 + y) % 256, (y * 53) % 256, (x * y * 11) % 256) for x in range(7)] for y in range(6)]
        grey = [[(p[0],) for p in row] for row in rgb]
        palette = [BLACK, RED, BLUE, WHITE]
        indexes = [[((x + y) % 4,) for x in range(7)] for y in range(6)]
        cases = {
            0: (grey, None, [[p * 3 for p in row] for row in grey]),
            2: (rgb, None, rgb),
            3: (indexes, palette, [[palette[p[0]] for p in row] for row in indexes]),
            4: ([[p + (255,) for p in row] for row in grey], None, [[p * 3 for p in row] for row in grey]),
            6: ([[p + (255,) for p in row] for row in rgb], None, rgb),
        }
        for colour, (pixels, table, expected) in cases.items():
            for filters in ((0,), (1,), (2,), (3,), (4,), (1, 4, 2, 3, 0)):
                with self.subTest(colour=colour, filters=filters):
                    image = screens.decode(png(pixels, colour, filters, table))
                    self.assertEqual([[image.pixel(x, y) for x in range(7)] for y in range(6)], expected)

    def test_alpha_composites_over_white(self):
        half = (127, 127, 127)
        rgba = screens.decode(png([[(0, 0, 0, 0), (0, 0, 0, 128), BLUE + (255,)]], 6))
        self.assertEqual([rgba.pixel(x, 0) for x in range(3)], [WHITE, half, BLUE])
        grey = screens.decode(png([[(0, 128)]], 4))
        self.assertEqual(grey.pixel(0, 0), half)
        indexed = screens.decode(png([[(0,), (1,), (2,)]], 3, palette=[BLACK, BLACK, RED], trns=bytes((0, 128))))
        self.assertEqual([indexed.pixel(x, 0) for x in range(3)], [WHITE, half, RED])
        keyed = screens.decode(png([[BLACK, RED]], 2, trns=bytes(6)))
        self.assertEqual([keyed.pixel(x, 0) for x in range(2)], [WHITE, RED])

    def test_missing_palette_colour_is_listed(self):
        report = self.report(png(canvas(240, 120, (0, 0, 240, 30, BLUE))),
                             png(canvas(240, 120, (0, 0, 240, 30, RED))))
        self.assertEqual(report["palette"]["missing_in_actual"], [{"color": "#143cdc", "share": 0.25}])
        self.assertEqual(report["palette"]["reference"][0], {"color": "#ffffff", "share": 0.75})

    def test_threshold_and_max_different_exit_codes(self):
        reference = self.write("a.png", png(canvas(240, 120)))
        actual = self.write("b.png", png(canvas(240, 120, background=(245, 245, 245))))
        self.assertEqual(self.run_tool(reference, actual, "--max-different", "0")[0], 0)
        code, out, _ = self.run_tool(reference, actual, "--threshold", "9", "--max-different", "99")
        self.assertEqual(code, 1)
        self.assertIn("different: 100.0%", out)
        self.assertEqual(self.run_tool(reference, actual, "--threshold", "9")[0], 0)
        self.assertEqual(self.run_tool(reference, actual, "--threshold", "9", "--max-different", "100")[0], 0)

    def test_rejected_inputs(self):
        good = png(canvas(8, 8))
        cases = {
            "16-bit": png(canvas(8, 8), depth=16),
            "interlaced": png(canvas(8, 8), interlace=1),
            "truncated": good[:-20],
            "not a PNG": b"\xff\xd8\xff\xe0 jpeg",
            "checksum": good[:20] + b"\x01" + good[21:],
            "megapixels": screens.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 8000, 6000, 8, 2, 0, 0, 0))
            + chunk(b"IEND", b""),
            "palette": png([[(3,)]], 3, palette=[BLACK]),
        }
        reference = self.write("good.png", good)
        for message, data in cases.items():
            with self.subTest(message):
                code, out, err = self.run_tool(reference, self.write("bad.png", data))
                self.assertEqual((code, out), (2, ""))
                self.assertIn(message, err)
                self.assertEqual(err.count("\n"), 1)
        code, _, err = self.run_tool(reference, str(self.directory / "absent.png"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_real_snapshot_matches_itself(self):
        path = str(ROOT / "tests/ui/snapshots/plain-360.png")
        code, out, _ = self.run_tool(path, path, "--json", "--max-different", "0")
        report = json.loads(out)
        self.assertEqual((code, report["different_percent"], report["reference"]["height"]), (0, 0, 2453))


if __name__ == "__main__":
    unittest.main()
