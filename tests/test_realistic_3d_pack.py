"""The separate realistic-3d pack: structure, the three file checkers, and its evaluation cases."""

import base64
import contextlib
import io
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest

import yaml

from scripts.evaluate_project_search import ROOT, load
from scripts.validate_skills import validate_repository

PACK = ROOT / "packs/realistic-3d"
SKILLS = PACK / ".agents/skills"
NAMES = ["realistic-3d-build", "realistic-3d-direction", "realistic-3d-verification"]
budget = load("glb_budget", SKILLS / "realistic-3d-verification/scripts/glb_budget.py")
register = load("asset_register", SKILLS / "realistic-3d-direction/scripts/asset_register.py")
library = load("library_check", SKILLS / "realistic-3d-verification/scripts/library_check.py")


def png(width, height):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height) + b"\x08\x06\0\0\0"


def jpeg(width, height):
    return b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"\0" * 14 + b"\xff\xc2" + struct.pack(">HBHH", 17, 8, height, width) + b"\0" * 10


def webp(kind, width, height):
    if kind == b"VP8X":
        body = b"\0" * 4 + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    elif kind == b"VP8L":
        body = b"\x2f" + ((width - 1) | (height - 1) << 14).to_bytes(4, "little")
    else:
        body = b"\0\0\0\x9d\x01\x2a" + struct.pack("<HH", width, height)
    chunk = kind + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", len(chunk) + 4) + b"WEBP" + chunk


def ktx2(width, height, sizes=(), vk_format=0, levels=None):
    levels = len(sizes) if levels is None else levels
    head = budget.KTX2_MAGIC + struct.pack("<9I", vk_format, 1, width, height, 0, 0, 1, levels, 0) + b"\0" * 32
    return head + b"".join(struct.pack("<3Q", 0, size, size) for size in sizes)


def exr(width, height):
    window = struct.pack("<4i", 0, 0, width - 1, height - 1)
    return b"\x76\x2f\x31\x01" + struct.pack("<I", 2) + b"compression\0compression\0" + struct.pack("<i", 1) + b"\0" \
        + b"dataWindow\0box2i\0" + struct.pack("<i", 16) + window + b"\0"


def glb(document, binary=b""):
    document = dict({"asset": {"version": "2.0"}}, **document)
    text = json.dumps(document).encode("utf-8")
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    body = struct.pack("<I4s", len(text), b"JSON") + text
    if binary:
        body += struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body


def scene(**extra):
    """One mesh of 12 triangles, drawn by two nodes, with one textured material."""
    base = {"scene": 0, "scenes": [{"nodes": [0, 1]}], "nodes": [{"mesh": 0}, {"mesh": 0}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
            "accessors": [{"count": 24}, {"count": 36}],
            "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}], "textures": [{"source": 0}]}
    return dict(base, **extra)


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode("utf-8"))
        return path

    def run_tool(self, tool, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tool.main([str(arg) for arg in args])
        return code, out.getvalue() + err.getvalue()


class ModelSizeTests(Folder):
    def test_image_sizes_and_memory_of_every_format(self):
        full = int(640 * 480 * 4 * 4 / 3)
        for data, name, size in (
                (png(640, 480), "PNG", full), (jpeg(640, 480), "JPEG", full), (webp(b"VP8X", 640, 480), "WebP", full),
                (webp(b"VP8L", 640, 480), "WebP", full), (webp(b"VP8 ", 640, 480), "WebP", full),
                (b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 480 +X 640\n", "HDR", 640 * 480 * 8), (exr(640, 480), "EXR", 640 * 480 * 8),
                (ktx2(640, 480, (307200, 76800), vk_format=145), "KTX2", 384000), (ktx2(640, 480, (9,)), "KTX2 (Basis)", 307200),
                (ktx2(640, 480, (9, 9, 9)), "KTX2 (Basis)", int(307200 * 4 / 3))):
            with self.subTest(name=name, size=size):
                self.assertEqual(budget.image_memory(data), (640, 480, name, size))
        for damaged in (b"", b"GIF89a", png(640, 480)[:18], b"\xff\xd8\xff", b"RIFF\0\0\0\0WEBPABCD", exr(4, 4)[:20], png(0, 5)):
            with self.subTest(damaged=damaged[:12]), self.assertRaises(budget.Unreadable):
                budget.image_memory(damaged)

    def test_model_counts_triangles_draws_and_only_the_textures_in_use(self):
        used, idle = png(1024, 1024), png(2048, 2048)
        document = scene(images=[{"bufferView": 0, "mimeType": "image/png"}, {"bufferView": 1, "name": "forgotten"}],
                         buffers=[{"byteLength": len(used) + len(idle)}],
                         bufferViews=[{"buffer": 0, "byteLength": len(used)}, {"buffer": 0, "byteOffset": len(used), "byteLength": len(idle)}])
        path = self.write("house.glb", glb(document, used + idle))
        measured = budget.measure([path, path])
        self.assertEqual((measured["triangles"], measured["draw_calls"], measured["files"]), (24, 2, 1))
        self.assertAlmostEqual(measured["texture_mb"], 1024 * 1024 * 4 * 4 / 3 / 1e6, places=5)
        self.assertEqual(measured["unused_images"], ["house.glb: image 1 (forgotten)"])
        self.assertAlmostEqual(measured["download_mb"], path.stat().st_size / 1e6)

    def test_copies_strips_children_and_hidden_nodes(self):
        document = {"scenes": [{"nodes": [0]}], "accessors": [{"count": 30}, {"count": 6}, {"count": 50}],
                    "nodes": [{"children": [1]}, {"mesh": 0, "extensions": {"EXT_mesh_gpu_instancing": {"attributes": {"TRANSLATION": 2}}}}, {"mesh": 0}],
                    "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}, {"attributes": {"POSITION": 1}, "mode": 5},
                                               {"attributes": {"POSITION": 1}, "mode": 1}]}]}
        measured = budget.measure([self.write("trees.glb", glb(document))])
        self.assertEqual((measured["triangles"], measured["draw_calls"]), (50 * (10 + 4), 3), "the third node is not in the scene")

    def test_linked_files_count_once_and_never_leave_the_folder(self):
        document = dict(scene(textures=[{"source": 0, "extensions": {"EXT_texture_webp": {"source": 1}}}],
                              images=[{"uri": "fallback.png"}, {"uri": "wall%20paint.webp"}], buffers=[{"uri": "house.bin", "byteLength": 4}]),
                        asset={"version": "2.0"})
        model = self.write("house.gltf", document)
        image, data = self.write("wall paint.webp", webp(b"VP8X", 512, 512)), self.write("house.bin", b"\0" * 400)
        for order in ([model, image], [image, model], [model]):
            measured = budget.measure(order)
            self.assertEqual(measured["files"], 3, "the PNG fallback is not downloaded by a viewer that reads WebP")
            self.assertAlmostEqual(measured["download_mb"], sum(p.stat().st_size for p in (model, image, data)) / 1e6)
            self.assertEqual(len(measured["textures"]), 1)
        outside = self.write("secret.png", png(4, 4))
        (self.folder / "scene").mkdir()
        for uri in ("../" + outside.name, "https://example.com/a.png", outside.as_uri()):
            with self.subTest(uri=uri):
                path = self.write("scene/a.gltf", dict(scene(images=[{"uri": uri}]), asset={"version": "2.0"}))
                self.assertEqual({item["metric"] for item in budget.measure([path])["unread"]}, {"download_mb", "texture_mb"})
        inline = "data:image/png;base64," + base64.b64encode(png(256, 256)).decode()
        path = self.write("scene/b.gltf", dict(scene(images=[{"uri": inline}]), asset={"version": "2.0"}))
        self.assertEqual(budget.measure([path])["unread"], [])

    def test_limits_decide_the_exit_code(self):
        small = png(64, 64)
        model = self.write("a.glb", glb(scene(images=[{"bufferView": 0}], buffers=[{}], bufferViews=[{"buffer": 0, "byteLength": len(small)}]), small))
        code, text = self.run_tool(budget, model)
        self.assertEqual(code, 0, text)
        self.assertEqual(text.count("PASS"), 4)
        code, text = self.run_tool(budget, model, "--max-triangles", 23, "--max-texture-mb", 0.01)
        self.assertEqual((code, text.count("FAIL"), text.count("PASS")), (1, 2, 2), text)
        code, text = self.run_tool(budget, self.write("sky.webp", webp(b"VP8X", 4096, 2048)), "--json")
        rows = {row["metric"]: row["status"] for row in json.loads(text)["limits"]}
        self.assertEqual((code, rows["triangles"], rows["texture_mb"]), (0, "NOT RUN", "PASS"))

    def test_a_small_download_can_still_fail_on_memory(self):
        code, text = self.run_tool(budget, *[self.write("t{}.webp".format(i), webp(b"VP8X", 2048, 2048)) for i in range(7)])
        self.assertEqual(code, 1)
        self.assertIn("PASS     download", text)
        self.assertIn("FAIL     texture memory  156.59 MB of 128.00 MB", text)

    def test_what_cannot_be_measured_is_never_a_pass(self):
        missing = self.write("a.gltf", dict(scene(images=[{"uri": "gone.png"}]), asset={"version": "2.0"}))
        code, text = self.run_tool(budget, missing)
        self.assertEqual((code, text.count("BLOCKED")), (2, 2), text)
        self.assertIn("linked file not found next to the model: gone.png", text)
        broken = {"cut.glb": glb(scene())[:-9], "text.glb": b"hello", "loop.glb": glb({"nodes": [{"children": [0]}], "scenes": [{"nodes": [0]}]}),
                  "dangling.glb": glb({"nodes": [{"mesh": 5}], "scenes": [{"nodes": [0]}]}), "old.glb": b"glTF" + struct.pack("<II", 1, 12)}
        for name, data in broken.items():
            with self.subTest(name=name):
                self.assertEqual(self.run_tool(budget, self.write(name, data))[0], 2)
        self.assertEqual(self.run_tool(budget, self.folder / "absent.glb")[0], 2)
        self.assertEqual(self.run_tool(budget, self.write("notes.txt", b"x"))[0], 2)


class AssetRegisterTests(Folder):
    GOOD = {"file": "textures/oak_*.webp", "title": "Oak veneer", "author": "Mara", "source": "https://example.com/oak",
            "license": "CC-BY-4.0", "retrieved": "2026-01-31", "changes": "resized"}

    def problems(self, entry, **options):
        return register.check_entry(dict(self.GOOD, **entry), **options)[0]

    def test_complete_register_passes_and_every_file_needs_an_entry(self):
        for name in ("textures/oak_color.webp", "textures/oak_rough.webp", "textures/.cache.webp", "readme.txt"):
            self.write("assets/" + name, b"x")
        path = self.write("register.json", {"assets": [self.GOOD]})
        code, text = self.run_tool(register, "check", path, "--assets", self.folder / "assets")
        self.assertEqual((code, text.splitlines()[0]), (0, "PASS: 1 entry, 2 media file(s), 0 problem(s)"))
        self.write("assets/models/chair.glb", b"x")
        path = self.write("register.json", {"assets": [self.GOOD, dict(self.GOOD, file="gone.png"), dict(self.GOOD, file="*rough*")]})
        code, text = self.run_tool(register, "check", path, "--assets", self.folder / "assets")
        self.assertEqual(code, 1)
        for expected in ("models/chair.glb: no recorded origin or license", "gone.png: no file matches this entry",
                         "textures/oak_rough.webp: covered by more than one entry"):
            self.assertIn(expected, text)

    def test_licenses(self):
        self.assertEqual(self.problems({}), [])
        self.assertIn("does not allow commercial use", self.problems({"license": "CC-BY-NC-4.0"})[0])
        self.assertEqual(self.problems({"license": "CC-BY-NC-4.0"}, commercial=False), [])
        self.assertIn("does not allow a changed version", self.problems({"license": "CC-BY-ND-4.0"})[0])
        self.assertIn("`author` is empty", self.problems({"author": " "})[0])
        self.assertEqual(self.problems({"license": "CC0-1.0", "author": ""}), [])
        self.assertIn("not in the known list", self.problems({"license": "free"})[0])
        self.assertIn("`license` is empty", self.problems({"license": ""})[0])
        self.assertIn("`retrieved` must be a date", self.problems({"retrieved": "last week"})[0])
        self.assertIn("web address", self.problems({"source": "a forum"})[0])

    def test_assets_without_a_public_license_need_their_own_evidence(self):
        self.assertEqual(register.check_entry({"file": "a.glb", "title": "Our sofa", "license": "LicenseRef-Own"})[0], [])
        self.assertEqual(self.problems({"license": "LicenseRef-Purchased"}), ["LicenseRef-Purchased needs `proof`", "LicenseRef-Purchased needs `terms`"])
        self.assertEqual(self.problems({"license": "LicenseRef-Purchased", "proof": "receipt folder", "terms": "https://example.com/terms"}), [])
        self.assertEqual(self.problems({"license": "LicenseRef-Generated"}), ["LicenseRef-Generated needs `terms`"])
        self.assertEqual(self.problems({"license": "LicenseRef-Permission"}), ["LicenseRef-Permission needs `proof`"])

    def test_credits(self):
        path = self.write("register.json", {"assets": [self.GOOD, dict(self.GOOD, title="Sky", license="CC0-1.0"),
                                                       dict(self.GOOD, title="Lamp", license="LicenseRef-Purchased", credit=True)]})
        code, text = self.run_tool(register, "credits", path)
        self.assertEqual(code, 0)
        self.assertIn('"Oak veneer" by Mara, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). '
                      "Source: https://example.com/oak. Changes: resized.", text)
        self.assertIn('"Lamp" by Mara', text)
        self.assertNotIn('"Sky"', text)
        self.assertIn("1 more asset(s) need no credit", text)
        self.assertIn('"Sky"', self.run_tool(register, "credits", path, "--all")[1])
        self.assertEqual(register.CREATIVE_COMMONS["CC-BY-NC-SA-4.0"], "https://creativecommons.org/licenses/by-nc-sa/4.0/")

    def test_unreadable_register_and_unchecked_files_are_reported(self):
        for data in (b"{", b"[]", {"assets": ["x"]}, {"files": []}):
            with self.subTest(data=data):
                self.assertEqual(self.run_tool(register, "check", self.write("r.json", data))[0], 2)
        path = self.write("r.json", {"assets": [self.GOOD]})
        self.assertIn("NOT RUN: files were not compared", self.run_tool(register, "check", path)[1])
        self.assertEqual(self.run_tool(register, "check", path, "--assets", self.folder / "none")[0], 2)

    def test_example_in_the_guide_is_valid(self):
        guide = (SKILLS / "realistic-3d-direction/references/asset-rights.md").read_text(encoding="utf-8")
        example = json.loads(re.search(r"```json\n(.*?)```", guide, re.S).group(1))
        self.assertEqual([register.check_entry(entry)[0] for entry in example["assets"]], [[]])


class LibraryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.assets = self.root / "aset-glb"
        (self.assets / "kendaraan").mkdir(parents=True)
        self.entry = {"jenis": "kendaraan", "kunci": "motor", "segitiga": [], "berkas": [], "lisensi": "LicenseRef-Own"}
        for level, triangles in enumerate((40, 12, 4)):
            self.level(level, triangles, ["badan", "nyala_utama" if level < 2 else "nyala_depan_jauh", "pelat"])

    def level(self, level, triangles, materials, side=256):
        """Write one level and keep its record in step with it."""
        parts = [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}] + \
                [{"attributes": {"POSITION": 0}, "indices": 2, "material": index} for index in range(1, len(materials))]
        picture = png(side, side)
        document = {"scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": parts}],
                    "accessors": [{"count": 3}, {"count": triangles * 3}, {"count": 0}], "textures": [{"source": 0}],
                    "materials": [dict({"name": name}, **({"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}} if not index else {}))
                                  for index, name in enumerate(materials)],
                    "images": [{"bufferView": 0, "mimeType": "image/png"}], "buffers": [{"byteLength": len(picture)}],
                    "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(picture)}]}
        name = "kendaraan/motor_lod{}.glb".format(level)
        (self.assets / name).write_bytes(glb(document, picture))
        if level < len(self.entry["berkas"]):
            self.entry["segitiga"][level] = triangles
        else:
            self.entry["berkas"].append(name)
            self.entry["segitiga"].append(triangles)

    def run_check(self, *extra, command="check"):
        data = self.root / "data-aset.json"
        data.write_text(json.dumps({"aset": [self.entry]}), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = library.main([command, str(data), "--assets", str(self.assets), *extra])
        return code, output.getvalue()

    def assert_problem(self, words):
        code, output = self.run_check()
        self.assertEqual(code, 1, output)
        self.assertIn(words, output)

    def test_sound_asset_passes_and_colour_stays_open(self):
        code, output = self.run_check()
        self.assertEqual(code, 0, output)
        self.assertIn("NOT RUN: colour", output)

    def test_lamp_or_plate_lost_in_a_farther_level(self):
        self.level(1, 12, ["badan", "kaca_lensa", "pelat"])
        self.assert_problem("motor_lod1.glb: the front lamp of the near level is gone")
        self.level(1, 12, ["badan", "nyala_utama"])
        self.assert_problem("motor_lod1.glb: the number plate of the near level is gone")

    def test_triangles_must_match_the_record_and_fall(self):
        self.level(2, 20, ["badan", "nyala_depan_jauh", "pelat"])
        self.assert_problem("more triangles than the nearer level")
        self.level(2, 4, ["badan", "nyala_depan_jauh", "pelat"])
        self.entry["segitiga"][2] = 5
        self.assert_problem("4 triangles, recorded 5")

    def test_picture_of_a_far_level_has_a_limit(self):
        self.level(2, 4, ["badan", "nyala_depan_jauh", "pelat"], side=1024)
        self.assert_problem("picture of 1024 pixels, this level needs 512")

    def test_stamp_notices_a_later_change(self):
        data = self.root / "data-aset.json"
        code, output = self.run_check("--out", str(data), command="stamp")
        self.assertEqual((code, output), (0, "stamped 1 asset(s)\n"))
        self.entry = json.loads(data.read_text(encoding="utf-8"))["aset"][0]
        self.assertEqual(self.run_check()[0], 0)
        self.level(1, 12, ["badan", "nyala_utama", "pelat", "krom"])
        self.assert_problem("motor_lod1.glb: changed since it was recorded")

    def test_missing_damaged_and_foreign_files(self):
        target = self.assets / self.entry["berkas"][1]
        target.write_bytes(b"glTF broken")
        self.assert_problem("motor_lod1.glb: ")
        target.unlink()
        self.assert_problem("motor_lod1.glb: missing")
        (self.root / "secret.glb").write_bytes(b"x")
        self.entry["berkas"][1] = "../secret.glb"
        self.assert_problem("outside the folder")

    def test_license_and_source_are_needed(self):
        for license_name, words in (("", "no license recorded"), ("CC-BY-NC-4.0", "forbids"), ("CC-BY-4.0", "no source recorded")):
            self.entry["lisensi"] = license_name
            self.assert_problem(words)
        self.entry["sumber"] = "https://example.com/motor"
        self.assertEqual(self.run_check()[0], 0)

    def test_unreadable_data_file_and_unknown_kind_are_blocked(self):
        self.assertEqual(self.run_check("--kind", "kapal")[0], 2)
        broken = self.root / "broken.json"
        broken.write_text("{", encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(library.main(["check", str(broken), "--assets", str(self.assets)]), 2)


class PackTests(unittest.TestCase):
    def test_pack_is_separate_from_the_core(self):
        self.assertEqual(sorted(p.name for p in SKILLS.iterdir()), NAMES)
        for path in list((ROOT / ".agents/skills").rglob("*.md")) + list((ROOT / ".agents/skills").rglob("*.json")) + [ROOT / "AGENTS.snippet.md"]:
            self.assertNotIn("realistic-3d", path.read_text(encoding="utf-8"), path)

    def test_pack_is_valid_when_it_is_installed_alone(self):
        self.assertEqual(validate_repository(PACK), [], "links must not leave the pack")

    def test_verdict_table_is_complete(self):
        text = (SKILLS / "realistic-3d-direction/references/technique-verdicts.md").read_text(encoding="utf-8")
        rows = [[cell.strip() for cell in line.strip("| ").split("|")] for line in text.splitlines() if line.startswith("| ")]
        rows = [row for row in rows if not row[0].startswith(("**", "Technique", "---"))]
        self.assertEqual(len([row for row in rows if "●" in row[0]]), 24)
        for row in rows:
            self.assertEqual(len(row), 7, row[0])
            self.assertLessEqual(set(row[1:6]), {"Use", "Limited", "Drop", "–"}, row[0])
            self.assertTrue(row[6], row[0])

    def test_limits_agree_between_the_brief_the_gate_and_the_tool(self):
        self.assertEqual([limit for _, _, limit in budget.LIMITS], [5.0, 600000, 200, 128.0])
        direction = (SKILLS / "realistic-3d-direction/SKILL.md").read_text(encoding="utf-8").replace("\n", " ")
        for text in ("5 MB download", "600,000 triangles", "128 MB texture memory"):
            self.assertIn(text, direction)
        self.assertRegex(direction, r"200\s+draw calls")
        self.assertIn("--max-mb 5 --max-triangles 600000 --max-draws 200 --max-texture-mb 128",
                      (SKILLS / "realistic-3d-verification/SKILL.md").read_text(encoding="utf-8"))

    def test_evaluation_cases_cover_each_skill_and_one_control(self):
        fired = {}
        for prompt in sorted((PACK / "evals").glob("*/prompt.md")):
            _, front, body = prompt.read_text(encoding="utf-8").split("---\n", 2)
            settings = yaml.safe_load(front)
            self.assertLessEqual(set(settings), {"description", "tags", "max_turns", "timeout_seconds", "allowed_tools"})
            self.assertEqual(settings["allowed_tools"], ["Read", "Glob", "Grep", "Skill"], "cases must not write or run anything")
            self.assertNotIn("realistic-3d", body, "the prompt must not name the skill")
            graders = [yaml.safe_load(path.read_text(encoding="utf-8").split("---\n", 2)[1]) for path in (prompt.parent / "graders").glob("*.md")]
            fired[prompt.parent.name] = next(g for g in graders if g["type"] == "tool_used")
            self.assertGreaterEqual(len(graders), 2, prompt.parent.name)
        control = fired.pop("control-ordinary-table")
        self.assertEqual((control["min"], control["max"], control["arm"]), (0, 0, "both"))
        self.assertEqual(len(fired), 9)
        covered = {name for name in NAMES for grader in fired.values()
                   if re.search(grader["input_match"], '{"skill": "realistic-3d:' + name + '"}')}
        self.assertEqual(covered, set(NAMES))
        self.assertTrue(all(re.search(control["input_match"], '{"skill":"%s"}' % name) for name in NAMES))

    def test_control_answer_pattern_accepts_common_fixes_only(self):
        text = (PACK / "evals/control-ordinary-table/graders/numeric-sort.md").read_text(encoding="utf-8")
        pattern = yaml.safe_load(text.split("---\n", 2)[1])["pattern"]
        for answer in ("(a, b) => Number(a.amount) - Number(b.amount)", "parseFloat(a.amount) - parseFloat(b.amount)",
                       "+a.amount - +b.amount", "a.amount.localeCompare(b.amount, undefined, { numeric: true })"):
            self.assertRegex(answer, pattern)
        self.assertNotRegex("(a, b) => a.amount.localeCompare(b.amount)", pattern)


if __name__ == "__main__":
    unittest.main()
