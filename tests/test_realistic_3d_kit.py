"""The kits of the realistic-3d pack: the clip tool, and the parts that need Node, three.js, or Blender.

The last two are skipped unless these name what is installed outside the repository:

    THREE_MODULES=<folder>/node_modules    after `npm install three@0.187.0` in <folder>
    BPY_PYTHON=<folder>/bin/python         Python 3.13 after `pip install bpy==5.3.1`
"""

import ast
import http.client
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
from unittest import mock
import zlib

from scripts.evaluate_project_search import ROOT, load

BUILD = ROOT / "packs/realistic-3d/.agents/skills/realistic-3d-build"
SCRIPTS = BUILD / "scripts"
CHECKS = ROOT / "tests/realistic_3d"
frames = load("frames", SCRIPTS / "frames.py")


def picture(level, size=(64, 48)):
    """A small grey PNG: with a bright bar whose place is `level`, or as bright as the function `level` says."""
    width, height = size
    bright = level if callable(level) else lambda x: 200 if 0 <= x - level < 8 else 90
    rows = b"".join(b"\0" + bytes(bright(x) for x in range(width)) for _ in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()


class FrameServerTests(Folder):
    def setUp(self):
        super().setUp()
        page = self.folder / "page"
        (page / "data").mkdir(parents=True)
        (page / "index.html").write_text("<p>page</p>", encoding="utf-8")
        (page / "kit.js").write_text("export {};", encoding="utf-8")
        (page / ".secret").write_text("hidden", encoding="utf-8")
        (self.folder / "outside.txt").write_text("outside", encoding="utf-8")
        with mock.patch("builtins.print"):
            self.server = frames.serve(page, self.folder / "shots", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, host=None):
        line = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(line.close)
        line.request(method, path, body, {"Host": host} if host else {})
        answer = line.getresponse()
        return answer.status, answer.getheader("Content-Type"), answer.read()

    def test_serves_the_page_to_this_computer_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.ask("GET", "/index.html")[0::2], (200, b"<p>page</p>"))
        self.assertEqual(self.ask("GET", "/kit.js")[1], "text/javascript", "a browser refuses a module with another type")
        for path in ("/.secret", "/%2esecret", "/%2Esecret", "/data/../.secret"):
            with self.subTest(path=path):
                self.assertEqual(self.ask("GET", path)[0], 403)
                self.assertEqual(self.ask("HEAD", path)[0], 403)
        self.assertNotIn(b"outside", self.ask("GET", "/data/../../outside.txt")[2])
        self.assertEqual(self.ask("GET", "/index.html", host="page.example.com:80")[0], 403)

    def test_saves_numbered_pictures_and_nothing_else(self):
        self.assertEqual(self.ask("PUT", "/frames/0007.png", picture(3))[0], 204)
        self.assertEqual((self.folder / "shots/0007.png").read_bytes(), picture(3))
        for path, body in (("/frames/0008.png", b"not a picture at all"), ("/frames/a.png", picture(1)), ("/frames/../0009.png", picture(1)),
                           ("/frames/0009.png/", picture(1)), ("/0009.png", picture(1)), ("/frames/0009.html", picture(1)), ("/frames/0010.png", b"")):
            with self.subTest(path=path):
                self.assertIn(self.ask("PUT", path, body)[0], (400, 403))
        self.assertEqual(self.ask("PUT", "/frames/0011.png", picture(1), host="page.example.com")[0], 403)
        self.assertEqual([path.name for path in (self.folder / "shots").iterdir()], ["0007.png"])

    def test_a_page_may_ask_for_many_files_at_once(self):
        """With the usual queue of 5 waiting connections, some of these were reset."""
        self.assertGreaterEqual(self.server.request_queue_size, 100)
        answers = []

        def one():
            try:
                answers.append(self.ask("GET", "/kit.js")[0])
            except OSError as error:
                answers.append(error)

        crowd = [threading.Thread(target=one) for _ in range(80)]
        for member in crowd:
            member.start()
        for member in crowd:
            member.join()
        self.assertEqual(answers, [200] * 80)


class ClipTests(Folder):
    def test_a_missing_picture_is_named(self):
        for number in (3, 4, 5, 7):
            (self.folder / f"{number:04d}.png").write_bytes(picture(number))
        with self.assertRaisesRegex(SystemExit, "first at 6"):
            frames.numbered(self.folder)
        (self.folder / "0006.png").write_bytes(picture(6))
        (self.folder / "notes.png").write_bytes(b"")
        files, first, digits = frames.numbered(self.folder)
        self.assertEqual(([path.name for path in files], first, digits), (["0003.png", "0004.png", "0005.png", "0006.png", "0007.png"], 3, 4))
        (self.folder / "empty").mkdir()
        with self.assertRaisesRegex(SystemExit, "No numbered PNG"):
            frames.numbered(self.folder / "empty")

    def problems(self, bright=None, change=None, shape=(1080, 1920, 24.0), **wanted):
        with mock.patch.object(frames, "measure", return_value=(bright or [100.0] * 48, change or [0.0] + [4.0] * 47, shape)):
            return frames.check("clip.mp4", **wanted)

    def test_check_finds_what_an_eye_notices(self):
        self.assertTrue(self.problems(seconds=2, size="1080x1920", fps=24)["ok"])
        steady, moving = [100.0] * 48, [0.0] + [4.0] * 47
        for bright, change, expected in (
                (steady[:20] + [104.0] + steady[21:], moving, "brightness jumps at frame 20 by 4.0 of 255"),
                (steady, moving[:30] + [0.0] + moving[31:], "frame 30 repeats the one before"),
                (steady, moving[:30] + [12.0] + moving[31:], "frame 30 jumps: it differs by 12.0, its neighbours by 4.0")):
            with self.subTest(expected=expected):
                self.assertEqual(self.problems(bright, change)["problems"], [expected])
        self.assertTrue(self.problems([100 + 0.8 * (i % 2) for i in range(48)], [0.0] + [10.0] * 47)["ok"], "a fast turn changes the brightness a little")
        self.assertTrue(self.problems(steady, [0.0] * 48)["ok"], "a still picture is not a frozen clip")

    def test_check_compares_with_the_order(self):
        report = self.problems(seconds=8, size="1080x1350", fps=30)
        self.assertEqual(report["problems"], ["lasts 2.00 s instead of 8 s", "is 1080x1920 instead of 1080x1350", "runs at 24.0 fps instead of 30"])

    def test_a_real_clip(self):
        try:
            program = frames.find_ffmpeg()
        except SystemExit:
            self.skipTest("FFmpeg is not installed")
        for number in range(24):
            (self.folder / f"{number:04d}.png").write_bytes(picture(number))
        made = frames.encode(self.folder, self.folder / "good.mp4", ffmpeg=program)
        self.assertEqual((made["frames"], made["seconds"]), (24, 1.0))
        self.assertEqual(frames.check(self.folder / "good.mp4", 1, "64x48", 24, program)["problems"], [])
        (self.folder / "0012.png").write_bytes(picture(11))
        frames.encode(self.folder, self.folder / "frozen.mp4", ffmpeg=program)
        self.assertIn("frame 12 repeats the one before", frames.check(self.folder / "frozen.mp4", ffmpeg=program)["problems"])


class CompareTests(Folder):
    """Two pictures of 40 by 50 pixels: grey, and the same with a change in the top left area."""

    def compare(self, one, two, sizes=((40, 50), (40, 50)), **more):
        with mock.patch.object(frames, "pixels", side_effect=[(bytes(one), sizes[0]), (bytes(two), sizes[1])]):
            return frames.compare("before.png", "after.png", width=40, height=50, **more)

    def test_finds_how_much_and_where(self):
        grey = [100] * (40 * 50 * 3)
        self.assertEqual({(area["differs"], area["brighter"]) for area in self.compare(grey, grey)["areas"]}, {(0.0, 0.0)})
        changed = list(grey)
        for line in range(10):  # the first of 4 x 5 areas is 10 by 10 pixels: one half brighter, one half darker
            for spot in range(30):
                changed[3 * 40 * line + spot] += 40 if spot < 15 else -20
        result = self.compare(grey, changed)
        self.assertEqual(result["differs"], 1.5)
        self.assertEqual(result["areas"][0], {"row": 1, "column": 1, "differs": 30.0, "brighter": 10.0})
        self.assertEqual({(area["differs"], area["brighter"]) for area in result["areas"][1:]}, {(0.0, 0.0)})
        self.assertEqual(len(result["areas"]), 20)
        self.assertEqual([(area["differs"], area["brighter"]) for area in self.compare(grey, changed, areas="1x1")["areas"]], [(1.5, 0.5)])

    def test_refuses_two_different_views(self):
        grey = [100] * (40 * 50 * 3)
        self.assertEqual(self.compare(grey, grey, ((1080, 1350), (648, 810)))["differs"], 0.0)  # another size is fine
        with self.assertRaisesRegex(SystemExit, "Not the same view: before.png has 1080x1350 pixels, after.png 1080x1920"):
            self.compare(grey, grey, ((1080, 1350), (1080, 1920)))

    def test_real_pictures(self):
        try:
            program = frames.find_ffmpeg()
        except SystemExit:
            self.skipTest("FFmpeg is not installed")
        for name, bright in (("one.png", 100), ("two.png", 110)):
            (self.folder / name).write_bytes(picture(lambda x: bright if x < 32 else 100))
        result = frames.compare(self.folder / "one.png", self.folder / "two.png", "2x1", 64, 48, self.folder / "where.png", program)
        self.assertEqual([area["brighter"] for area in result["areas"]], [10.0, 0.0])
        (changed, size) = frames.pixels(self.folder / "where.png", 64, 48, program)
        self.assertEqual(size, (64, 48))
        self.assertAlmostEqual(changed[0], 40, delta=2)
        self.assertEqual(changed[3 * 63], 0)
        (self.folder / "broken.png").write_bytes(b"not a picture")
        with self.assertRaisesRegex(SystemExit, "Cannot read"):
            frames.pixels(self.folder / "broken.png", 64, 48, program)


class GuideTests(unittest.TestCase):
    """A guide that names a function which does not exist sends its reader into an error."""

    def setUp(self):
        self.guides = {path.name: path.read_text(encoding="utf-8") for path in [BUILD / "SKILL.md", *(BUILD / "references").glob("*.md")]}

    def test_everything_is_written(self):
        for name, text in self.guides.items():
            self.assertEqual(re.findall(r"(?:\{\{|@@|TODO|TBD).{0,40}", text), [], name)
            if name != "SKILL.md":
                self.assertRegex(text, r"\*\*Evidence\.\*\* .*Run for this guide", f"{name} does not say what was run")
                self.assertRegex(text, r"(?i)not\s+run|not\s+tested|general practice", f"{name} does not say what was not run")

    def test_named_functions_exist_and_take_these_values(self):
        python = {}
        for script in ("example_house.py", "realism_kit.py"):  # both have a `clip`; guides mean the kit
            for node in ast.parse((SCRIPTS / script).read_text(encoding="utf-8")).body:
                if isinstance(node, ast.FunctionDef):
                    python[node.name] = [option.arg for option in node.args.args + node.args.kwonlyargs]
        browser = "".join((SCRIPTS / name).read_text(encoding="utf-8") for name in ("web_kit.js", "walk_kit.js", "example_page.html"))
        checked = set()
        for name, text in self.guides.items():
            spans = [" ".join(span.split()) for span in re.findall(r"(?<!`)`([\w.]+\([^`]*\))`", text)] + re.findall(r"```python\n(.*?)```", text, re.S)
            for call in (part for span in spans for part in ast.walk(ast.parse(span)) if isinstance(part, ast.Call)):
                called, ours = (call.func.attr, call.func.value.id == "kit") if isinstance(call.func, ast.Attribute) else (call.func.id, False)
                with self.subTest(guide=name, call=ast.dump(call.func), named=called):
                    if not ours and re.search(rf"\b(function {called}\b|{called}\()", browser):
                        continue
                    self.assertIn(called, python)
                    checked.add(called)
                    self.assertLessEqual({option.arg for option in call.keywords}, set(python[called]))
                    self.assertLessEqual(len(call.args), len(python[called]))
                    for place, value in enumerate(call.args):  # the names stand in the order of the function
                        if isinstance(value, ast.Name) and value.id in python[called]:
                            self.assertEqual(python[called][place], value.id)
        self.assertGreater(len(checked), 15)

    def test_jobs_in_the_guides_exist(self):
        source = (SCRIPTS / "example_house.py").read_text(encoding="utf-8")
        jobs = set(ast.literal_eval(re.search(r"choices=(\[.*?\])", source).group(1)))
        named = {job for text in self.guides.values() for job in re.findall(r"example_house\.py (\w+)", text)}
        self.assertLessEqual(named, jobs)
        self.assertLessEqual({"photo", "steps", "clip", "maquette", "turntable", "web"}, jobs)

    def test_photo_and_browser_show_the_same_waves(self):
        waves = ast.literal_eval(re.search(r"^WAVES = (.*)$", (SCRIPTS / "realism_kit.py").read_text(encoding="utf-8"), re.M).group(1))
        shader = (SCRIPTS / "web_kit.js").read_text(encoding="utf-8")
        found = re.findall(r"dot\( at\.xz, vec2\( (\S+), (\S+) \) \)", shader)
        self.assertEqual([(x, z) for x, z, _, _ in waves], [(float(x), float(z)) for x, z in found])
        speeds = re.search(r"time \* vec4\( (.*?) \)", shader).group(1).split(", ")
        for (x, z, _, _), speed in zip(waves, speeds):
            self.assertAlmostEqual(math.sqrt(9.81 * math.hypot(x, z)), float(speed), 3)
        weights = re.findall(r"(\S+) \* (sin|cos)\( phase\.[xyzw] \)", shader)
        self.assertEqual([(weight, "cos" if way else "sin") for _, _, weight, way in waves], [(float(weight), name) for weight, name in weights])

    def test_the_browser_reads_light_as_blender_stores_it(self):
        blender, browser = ((SCRIPTS / name).read_text(encoding="utf-8") for name in ("realism_kit.py", "web_kit.js"))
        self.assertIn("np.log1p(1000 * share) / math.log(1001)", blender)
        self.assertAlmostEqual(float(re.search(r"const STEEP = (\S+);", browser).group(1)), math.log(1001), 6)
        self.assertEqual((browser.count("- 1.0 ) * 0.001 )"), browser.count("Math.expm1(STEEP * stored) / 1000")), (1, 1))
        self.assertIn("values[channel::4] = values[1::4] + 2 * (values[channel::4] - values[1::4])", blender)
        self.assertEqual((browser.count(".rgb, 0.5 )"), browser.count("stored = (green + bytes[i]) / 510;")), (1, 1), "the difference to green, back to a half")
        self.assertEqual((browser.count("${pictured("), browser.count("${unpacked(")), (2, 1), "light map and grass; corners")

    def test_scripts_are_named_and_parse(self):
        named = "".join(self.guides.values())
        for path in sorted(p for p in SCRIPTS.iterdir() if p.is_file()):  # tests that import a script leave a __pycache__ folder
            with self.subTest(script=path.name):
                self.assertIn(path.name, named)
                if path.suffix == ".py":
                    ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 9))


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class NodeTests(Folder):
    def test_scripts_parse(self):
        for source in SCRIPTS.glob("*.js"):
            shutil.copy(source, self.folder / f"{source.stem}.mjs")
            done = subprocess.run(["node", "--check", str(self.folder / f"{source.stem}.mjs")], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(os.environ.get("THREE_MODULES"), "THREE_MODULES does not name an installed three.js")
    def test_walking_and_web_kit(self):
        os.symlink(Path(os.environ["THREE_MODULES"]).resolve(), self.folder / "node_modules")
        for name in ("walk_kit", "web_kit"):
            shutil.copy(SCRIPTS / f"{name}.js", self.folder / f"{name}.mjs")
            shutil.copy(CHECKS / f"{name}.test.mjs", self.folder)
        done = subprocess.run(["node", "--test", "--test-reporter=tap", "walk_kit.test.mjs", "web_kit.test.mjs"], cwd=self.folder, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-4000:])
        self.assertRegex(done.stdout, r"# pass 30\n")


@unittest.skipUnless(os.environ.get("BPY_PYTHON"), "BPY_PYTHON does not name a Python with Blender")
class BlenderTests(unittest.TestCase):
    def test_known_answers(self):
        done = subprocess.run([os.environ["BPY_PYTHON"], str(CHECKS / "kit_check.py")], capture_output=True, text=True, timeout=600)
        found = re.search(r"^RESULT (.*)$", done.stdout, re.M)
        self.assertTrue(found, done.stdout[-2000:] + done.stderr[-2000:])
        results = json.loads(found.group(1))
        self.assertEqual({name: value for name, (passed, value) in results.items() if not passed}, {})
        self.assertEqual(len(results), 27)


if __name__ == "__main__":
    unittest.main()
