"""Checks realism_kit.py against answers that are known without looking at a picture.

    <python with bpy> tests/realistic_3d/kit_check.py [name ...]

Needs Python 3.13 with `pip install bpy==5.3.1`; tests/test_realistic_3d_kit.py runs it when BPY_PYTHON
names such a Python. Prints one JSON object: check -> [passed, measured value].
"""

import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packs/realistic-3d/.agents/skills/realistic-3d-build/scripts"))
sys.dont_write_bytecode = True

import bpy
import numpy as np
import realism_kit as kit

FOLDER = Path(tempfile.mkdtemp(prefix="kit-check-"))


def pixels(path):
    """Rows from the bottom up, linear for EXR."""
    image = bpy.data.images.load(str(path))
    values = np.empty(image.size[0] * image.size[1] * 4, np.float32)
    image.pixels.foreach_get(values)
    shape = image.size[1], image.size[0], 4
    bpy.data.images.remove(image)
    return values.reshape(shape)


def even_sky():
    world = bpy.data.worlds.new("even")
    bpy.context.scene.world = world
    tree = kit._tree(world)
    air = tree.nodes.new("ShaderNodeBackground")
    air.inputs[0].default_value = (1, 1, 1, 1)
    tree.links.new(air.outputs[0], tree.nodes.new("ShaderNodeOutputWorld").inputs[0])


def top_view(size, width, pixel=120):
    view = bpy.data.cameras.new("top")
    view.type, view.ortho_scale = "ORTHO", width
    eye = bpy.data.objects.new("top", view)
    eye.location = size[0] / 2, size[1] / 2, 9
    bpy.context.scene.collection.objects.link(eye)
    bpy.context.scene.camera = eye
    bpy.context.scene.render.resolution_x = bpy.context.scene.render.resolution_y = pixel


def open_floor_receives_one():
    kit.start(32)
    even_sky()
    floor = kit.joined([kit.box("floor", (0, 0, -0.1), (1, 1, 0), kit.plain("m", (0.5, 0.5, 0.5)), 0)], "floor")
    kit.light_map(floor, FOLDER / "even.exr", 64, 32, area=(0, 1, 0, 1))
    light = float(pixels(FOLDER / "even.exr")[16:48, 16:48, :3].mean())
    return abs(light - 1) < 0.01, round(light, 4)


def shadow_points_away_from_the_sun():
    kit.start(32)
    grey = kit.plain("m", (0.5, 0.5, 0.5))
    floor = kit.joined([kit.box("floor", (-4, -4, -0.1), (4, 4, 0), grey, 0)], "floor")
    kit.box("pole", (-0.1, -0.1, 0), (0.1, 0.1, 1), grey, 0)
    kit.sky(30, 90)  # from +X
    kit.light_map(floor, FOLDER / "pole.exr", 128, 32, area=(-4, 4, -4, 4))
    light = pixels(FOLDER / "pole.exr")[..., 1]
    y, x = np.nonzero(light < 0.6 * np.median(light))
    end, side = -((x.min() / 128 - 0.5) * 8), (y.mean() / 128 - 0.5) * 8
    return abs(end - 1 / math.tan(math.radians(30)) - 0.1) < 0.15 and abs(side) < 0.1, [round(float(end), 2), round(float(side), 2)]


def blades_beside_a_stone_stand_in_the_sun():
    """A low sun leaves the ground behind a stone dark, but the blades there are higher than the stone."""
    lights = []
    for above in (0, 0.04):
        kit.start(32)
        grey = kit.plain("m", (0.2, 0.2, 0.2))
        floor = kit.joined([kit.box("floor", (-2, -2, -0.1), (2, 2, 0), grey, 0)], "floor")
        kit.box("stone", (0, -1, 0), (0.5, 1, 0.035), grey, 0)
        kit.sky(11, 90)  # from +X
        kit.light_map(floor, FOLDER / "blades.exr", 256, 32, area=(-2, 2, -2, 2), above=above)
        light = pixels(FOLDER / "blades.exr")[..., 1]
        lights.append(float(light[96:160, 120:126].mean() / light[96:160, 20:60].mean()))  # 3 to 13 cm behind the stone, and open ground
    return lights[0] < 0.5 and lights[1] > 0.9 and floor.location.z == 0, [round(light, 2) for light in lights]


def edges_that_face_the_sun_shine():
    """Two slabs with a joint, the sun low from -X. An edge at 45 degrees gets 4.3 times the sun of level ground."""
    kit.start(16)
    grey, low = kit.plain("m", (0.5, 0.5, 0.5)), math.radians(11)
    slabs = kit.joined([kit.box("one", (0, 0, 0), (0.5, 0.5, 0.05), grey, 0.006), kit.box("two", (0.506, 0, 0), (1, 0.5, 0.05), grey, 0.006)], "slabs")
    gone = kit.drop_hidden(slabs)  # the two sides in the joint, but not the strips below its edges
    kit.sky(11, 270)
    kit.light_map(slabs, FOLDER / "slabs.exr", 128, 16, sun=(-math.cos(low), 0, math.sin(low)))
    mesh, light = slabs.data, pixels(FOLDER / "slabs.exr")[..., 1]
    share, wide, borrowed, sky = {}, set(), [], {}
    for face in mesh.polygons:
        for loop in face.loop_indices:
            spot, mark = mesh.vertices[mesh.loops[loop].vertex_index].co, mesh.uv_layers["LightMap"].data[loop].uv
            sun, free = (value * step for value, step in zip(mesh.color_attributes["Edges"].data[loop].color, (255 / 32, 1)))
            if face.area > 0.01:
                wide.add((round(sun, 3), free))
            elif 0.1 < face.center.y < 0.4 and face.normal.z > 0.9:  # the upper row of the edges along Y
                share.setdefault(round(spot.x, 3), set()).add(round(sun, 1))
                borrowed.append(light[int(mark.y * 128), int(mark.x * 128)])
            elif 0.1 < face.center.y < 0.4 and abs(face.normal.x) > 0.99 and 0.49 < spot.x < 0.51 and spot.z > 0.03:
                sky.setdefault(round(spot.z, 3), []).append(free)
    shining = round(math.cos(math.radians(45) - low) / math.sin(low), 1)
    right = {0.002: {shining}, 0.006: {1}, 0.494: {1}, 0.498: {0}, 0.508: {shining}, 0.512: {1}, 0.994: {1}, 0.998: {0}}
    into = [float(np.mean(sky[depth])) for depth in sorted(sky, reverse=True)]  # below the edge, and 7 mm deeper
    return gone == 2 and share == right and wide == {(1, 1)} and max(borrowed) < 1.1 * min(borrowed) and len(into) == 2 and 0.7 > into[0] > into[1] > 0.05, [gone, {spot: sorted(much) for spot, much in sorted(share.items())}, round(float(max(borrowed) / min(borrowed)), 3), [round(value, 2) for value in into]]


def light_keeps_its_tint():
    """Warm sun that fades into blue shade, with the noise of a wall. Stored as it is, half of the pixels are off by 2% or
    more. Stored too strongly, a dark corner under a warm lamp turns blue: with three times instead of twice, by 33%."""
    kit.start(1)
    chance, size = np.random.default_rng(3), 512
    along, up = np.meshgrid(np.arange(size), np.arange(size))
    sunny, light = (0.5 + 0.5 * np.sin(along / 23) * np.sin(up / 31))[..., None], np.ones((size, size, 4), np.float32)
    light[..., :3] = sunny * (3.2, 2.5, 1.7) + (0.35, 0.45, 0.62)
    light[:64, :, :3] = 0.02, 0.011, 0.0045
    light[..., :3] *= np.exp(chance.normal(0, 0.03, (size, size, 1)))
    image = bpy.data.images.new("tint", size, size, float_buffer=True)
    image.pixels.foreach_set(light.ravel())
    image.file_format, image.filepath_raw = "OPEN_EXR", str(FOLDER / "tint.exr")
    image.save()
    tight, used = kit.web_light(FOLDER / "tint.exr", FOLDER / "tight.webp", 4.0), kit.web_light(FOLDER / "tint.exr", FOLDER / "tint.webp", 6.0)
    stored = pixels(FOLDER / "tint.webp")
    green = stored[..., 1:2]
    found = np.expm1((green + (stored[..., :3] - green) / 2) * math.log(1001)) / 1000 * 6  # as web_kit.js reads it
    ratio = np.log(found / light[..., :3])
    tint = [float(np.percentile(np.abs(ratio[..., channel] - ratio[..., 1]), 50)) for channel in (0, 2)]
    lamp, all_ = float(np.median(ratio[:60, :, 2] - ratio[:60, :, 1])), float(np.median(ratio))
    return max(tint) < 0.015 and abs(all_) < 0.01 and abs(lamp) < 0.05 and used < 1 < tight, [round(value, 4) for value in (*tint, all_, lamp, used, tight)]


def planks_keep_their_tone():
    """Joining removes the random number of an object. Without its own number each plank looks alike."""
    kit.start(8)
    kit.sky(50, 200)
    planks = kit.pieces("deck", (0, 0, 0), (2, 2, 0.05), (2, 0.2), 0.01, kit.surface("deck", (0.3, 0.17, 0.09), vary=0.3, bump=0, stretch=(0.04, 1, 1)), 0.003)
    top_view((2, 2), 2)

    def tones(values):
        height, width = values.shape[:2]
        return np.array([values[int((step + 0.3) / 10 * height) : int((step + 0.7) / 10 * height), int(0.2 * width) : int(0.8 * width), :3].mean() for step in range(10)])

    kit.picture(FOLDER / "planks.exr", 100, 8)
    single = tones(pixels(FOLDER / "planks.exr"))
    deck = kit.joined(planks, "deck")
    kit.picture(FOLDER / "deck.exr", 100, 8)
    kit.light_map(deck, FOLDER / "deck light.exr", 256, 4, area=(0, 2, 0, 2))
    kit.colour_map(deck, FOLDER / "deck.webp", 256)
    whole, stored = tones(pixels(FOLDER / "deck.exr")), tones(pixels(FOLDER / "deck.webp"))
    alike = float(np.corrcoef(single, whole)[0, 1]), float(np.corrcoef(single, stored)[0, 1])
    return single.std() / single.mean() > 0.03 and min(alike) > 0.95, [round(value, 3) for value in alike]


def leaves_survive_joining():
    """The trunk has no UV map. Joined first, it once left the leaves without theirs: solid black cards."""
    kit.start(16)
    even_sky()
    leaf = kit.leaf_picture(FOLDER / "leaf.png")
    shrub = kit.tree("shrub", 1.5, kit.plain("bark", (0.1, 0.07, 0.05)), kit.foliage("leaves", leaf), seed=2, trunk=0.05, card=0.34, spread=1.1, levels=3, simple=True)
    kit.camera((0, -4, 0.8), (0, 0, 0.8), 50, (120, 120))
    bpy.context.scene.render.film_transparent = True
    seen = []
    for name in ("parts", "joined"):
        if name == "joined":
            kit.joined(shrub, "shrub")
        kit.picture(FOLDER / f"{name}.exr", 100, 16)
        values = pixels(FOLDER / f"{name}.exr")
        seen.append((float(values[..., 3].mean()), float(values[..., 1].sum() / values[..., 3].sum())))
    (cover, green), (cover2, green2) = seen
    passed = cover > 0.05 and abs(cover2 - cover) < 0.03 * cover and abs(green2 - green) < 0.05 * green
    return passed, {"cover": [round(cover, 4), round(cover2, 4)], "green": [round(green, 4), round(green2, 4)]}


def corners_of_a_leaf_card_are_lit():
    """They lie outside the leaf, where a bake finds nothing. Under an even sky each one receives 1."""
    kit.start(16)
    even_sky()
    mesh = bpy.data.meshes.new("card")
    mesh.from_pydata([(0, 0, 1), (1, 0, 1), (1, 0, 2), (0, 0, 2)], [], [(0, 1, 2, 3)])
    layer = mesh.uv_layers.new(name="UVMap")
    for loop, spot in zip(layer.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = spot
    mesh.materials.append(kit.foliage("leaves", kit.leaf_picture(FOLDER / "leaf.png")))
    card = bpy.data.objects.new("card", mesh)
    bpy.context.scene.collection.objects.link(card)
    kit.corner_light(card, 6.0, 64, step=9)
    light = [round(math.expm1(corner.color[1] * math.log(1001)) / 1000 * 6, 3) for corner in mesh.color_attributes["Light"].data]
    return len(light) == 4 and all(abs(value - 1) < 0.01 for value in light), light


def leaves_look_to_the_side_of_their_normal():
    """With its normal behind the face, a leaf is rendered black: once, that was half of every crown."""
    kit.start(1)
    leaf, bark, worst = kit.foliage("leaves", kit.leaf_picture(FOLDER / "leaf.png")), kit.plain("bark", (0.1, 0.07, 0.05)), []
    for rounded, simple in ((0.0, False), (0.5, False), (0.7, True), (1.0, True)):
        crown = kit.tree("tree", 4, bark, leaf, rounded=rounded, simple=simple)[1].data
        worst.append(min(crown.corner_normals[loop].vector.dot(face.normal) for face in crown.polygons for loop in face.loop_indices))
    return min(worst) > -1e-3, [round(value, 3) for value in worst]


def a_foot_in_the_ground_does_not_darken_the_post():
    """Its lowest corners receive nothing. Over a black floor every side receives half of an even sky."""
    kit.start(64)
    even_sky()
    kit.box("ground", (-99, -99, -0.2), (99, 99, 0), kit.plain("black", (0, 0, 0)), 0)
    post = kit.box("post", (0, 0, -0.05), (0.05, 0.05, 1), kit.plain("m", (0.5, 0.5, 0.5)), 0)
    kit.corner_light(post, 6.0, 256)
    stored, heights = post.data.color_attributes["Light"].data, {}
    for face in post.data.polygons:
        for loop, corner in zip(face.loop_indices, face.vertices) if abs(face.normal.z) < 0.1 else ():
            heights.setdefault(round(post.data.vertices[corner].co.z, 2), []).append(math.expm1(stored[loop].color[1] * math.log(1001)) / 1000 * 6)
    light = {height: round(float(np.mean(values)), 3) for height, values in sorted(heights.items())}
    return min(light) == -0.05 and all(abs(value - 0.5) < 0.04 for value in light.values()), light


def a_pot_has_corners_between_foot_and_rim():
    """Light in corners can only change at a corner. A pot of 34 cm without any was black down to its foot."""
    kit.start(1)
    pot = kit.turned("pot", [(0, 0), (0.17, 0), (0.225, 0.34), (0.2, 0.34), (0.15, 0.02), (0, 0.02)])
    heights = sorted({round(corner.co.z, 4) for corner in pot.data.vertices if math.hypot(corner.co.x, corner.co.y) > 0.169})
    return max(high - low for low, high in zip(heights, heights[1:])) < 0.1 and heights[0] == 0 and heights[-1] == 0.34, heights


def steel_receives_the_light_of_paint():
    """Polished metal only mirrors. Baked as it is, every handle and ladder would be stored as black."""
    kit.start(16)
    even_sky()
    steel = kit.plain("steel", (0.5, 0.5, 0.5), 0.2, 1.0)
    plate = kit.joined([kit.box("plate", (0, 0, 0), (1, 1, 0.1), steel, 0)], "plate")
    kit.corner_light(plate, 6.0, 64, step=9)
    stored = plate.data.color_attributes["Light"].data
    light = [round(math.expm1(stored[loop].color[1] * math.log(1001)) / 1000 * 6, 3) for face in plate.data.polygons if face.normal.z > 0.9 for loop in face.loop_indices]
    metal = next(node for node in steel.node_tree.nodes if node.type == "BSDF_PRINCIPLED").inputs["Metallic"].default_value
    return len(light) == 4 and all(abs(value - 1) < 0.01 for value in light) and metal == 1, [light, metal]


def smooth_corners_share_one_light():
    """Fewer vertices in the file and half the noise, but a box keeps one light for each of its sides."""
    kit.start(4)
    kit.sky(30, 90)
    grey = kit.plain("m", (0.5, 0.5, 0.5))
    seat, block = kit.cushion("seat", (0, 0, 0), (0.9, 0.7, 0.2), grey, fine=2), kit.box("block", (2, 0, 0), (3, 1, 1), grey, 0)
    lights = []
    for item in (seat, block):
        kit.corner_light(item, 4.0, 4, step=9)
        found = {}
        for loop, corner in zip(item.data.loops, item.data.color_attributes["Light"].data):
            found.setdefault(loop.vertex_index, set()).add(tuple(round(value, 4) for value in corner.color))
        lights.append(max(len(colours) for colours in found.values()))
    return lights[0] == 1 and lights[1] == 3, lights


def light_map_is_the_second_uv_map():
    kit.start(4)
    even_sky()
    wall = kit.joined([kit.box("wall", (0, 0, 0), (1, 0.2, 1), kit.plain("m", (0.5, 0.5, 0.5)))], "wall")
    pixel = kit.light_map(wall, FOLDER / "wall.exr", 128, 4)
    layers = [(layer.name, layer.active_render) for layer in wall.data.uv_layers]
    return layers == [("UVMap", True), ("LightMap", False)] and 0.005 < pixel < 0.05, [layers, round(pixel, 4)]


def rooms_and_hidden_faces_come_off():
    """Five planks on a slab: their undersides and the sides between them, but for a strip where the joint is open: along
    the top and at both ends. Nothing else that is seen. And in rows that are offset, a side faces two planks."""
    kit.start(1)
    slab, planks = kit.box("slab", (0, 0, 0), (2, 1, 0.1), bevel=0), kit.pieces("plank", (0, 0, 0.1), (2, 1, 0.12), (2, 0.2), 0.003, bevel=0, uneven=0)
    whole = kit.joined([slab, *planks], "floor")
    before, gone = len(whole.data.polygons), kit.drop_hidden(whole)
    up = sorted(round(face.center.z, 3) for face in whole.data.polygons if face.normal.z > 0.9)
    above = kit.split(whole, [((-1, -1, 0.115), (1.99, 2, 0.2)), ((5, 5, 5), (6, 6, 6))], "above")
    kept = len(whole.data.polygons), len(above.data.polygons)
    rows = kit.joined([kit.box("slab", (0, 0, 0), (4, 1, 0.1), bevel=0), *kit.pieces("row", (0, 0, 0.1), (4, 1, 0.12), (1, 0.2), 0.003, bevel=0, uneven=0, laid="bricks")], "rows")
    kit.drop_hidden(rows)
    sides = [min(rows.data.vertices[corner].co.z for corner in face.vertices) for face in rows.data.polygons if abs(face.normal.z) < 0.1 and 0.01 < face.center.y < 0.99 and 0.01 < face.center.x < 3.99 and face.center.z > 0.1]
    return (before, gone) == (36, 13) and up == [0.1] + [0.12] * 5 and kept == (34, 13) and len(sides) > 30 and min(sides) > 0.1125, [before, gone, up, kept, len(sides), round(min(sides), 4)]


def rows_are_laid_as_named():
    """A floor of 4 m by 1 m from planks of 1 m: where the joints of each row lie, seen from its start."""
    kit.start(1)
    found, whole = {}, True
    for laid in ("grid", "bricks", "planks"):
        rows = {}
        for item in kit.pieces(laid, (0, 0, 0), (4, 1, 0.02), (1, 0.1), 0.01, bevel=0, laid=laid):
            spots = [corner.co for corner in item.data.vertices]
            rows.setdefault(round(min(spot.y for spot in spots), 4), []).append((min(spot.x for spot in spots), max(spot.x for spot in spots)))
        found[laid] = []
        for _, row in sorted(rows.items()):
            row.sort()
            whole = whole and abs(row[0][0]) < 1e-5 and abs(row[-1][1] - 4) < 1e-5 and all(abs(after[0] - before[1] - 0.01) < 1e-5 for before, after in zip(row, row[1:]))
            found[laid].append(row[0][1] + 0.01)
    step = 4.01 / 4
    apart = [abs(one - two) / step for one, two in zip(found["planks"], found["planks"][1:])]
    grid, bricks = ({round(value / step, 3) for value in found[laid][::2]} | {-round(value / step, 3) for value in found[laid][1::2]} for laid in ("grid", "bricks"))
    return whole and len(apart) == 8 and min(apart) >= 0.199 and grid == {1.0, -1.0} and bricks == {1.0, -0.5}, [whole, [round(value, 2) for value in apart], sorted(grid), sorted(bricks)]


def exposure_reaches_the_wanted_grey():
    kit.start(16)
    kit.sky(20, 200)
    kit.box("floor", (-20, -20, -0.1), (20, 20, 0), kit.plain("m", (0.3, 0.3, 0.3)), 0)
    kit.camera((0, -5, 1.6), (0, 0, 1.4), 30, (128, 160))
    exposure = kit.expose(0.16)
    kit.picture(FOLDER / "grey.exr", 100, 32)
    light = pixels(FOLDER / "grey.exr")[..., :3] @ np.array([0.2126, 0.7152, 0.0722])
    average = float(np.exp(np.log(np.maximum(light, 1e-5)).mean()) * 2**exposure)
    return abs(average - 0.16) < 0.01, round(average, 4)


def verticals_stay_vertical():
    kit.start(1)
    view = kit.camera((3, -9, 1.6), (0, 0, 4), 27, (1080, 1350))
    bpy.context.view_layer.update()
    from bpy_extras.object_utils import world_to_camera_view

    see = lambda *spot: world_to_camera_view(bpy.context.scene, view, kit.Vector(spot))
    centre, foot, head = see(0, 0, 4), see(2, 1, 0), see(2, 1, 6)
    return abs(centre.x - 0.5) < 1e-4 and abs(centre.y - 0.5) < 1e-4 and abs(foot.x - head.x) < 1e-5, [round(centre.x, 4), round(centre.y, 4), round(abs(foot.x - head.x), 6)]


def print_report_finds_thin_and_open_parts():
    kit.start(1)
    good, thin, opened = kit.box("good", (0, 0, 0), (1, 0.1, 2)), kit.box("thin", (2, 0, 0), (3, 0.04, 2)), kit.box("open", (4, 0, 0), (5, 0.1, 2), bevel=0)
    form = kit.bmesh.new()
    form.from_mesh(opened.data)
    form.faces.ensure_lookup_table()
    form.faces.remove(form.faces[0])
    form.to_mesh(opened.data)
    report = {line["part"]: (line["open_edges"], line["thinnest_mm"], line["ok"]) for line in kit.print_report([good, thin, opened], 50)}
    return report["good"] == (0, 2.0, True) and report["thin"] == (0, 0.8, False) and report["open"][0] == 4 and not report["open"][2], report


def cut_is_closed():
    kit.start(1)
    cap = kit.plain("cap", (0, 0, 0))
    wall, low, high = kit.box("wall", (0, 0, 0), (4, 0.3, 3)), kit.box("low", (0, 1, 0), (1, 2, 0.5)), kit.box("high", (0, 1, 2.5), (1, 2, 3))
    left = kit.cut_above([wall, low, high], 1.5, cap)
    names, top = [item.name for item in left], max((left[0].matrix_world @ kit.Vector(corner)).z for corner in left[0].bound_box)
    gaps = kit.print_report([left[0]], 50)[0]["open_edges"]
    return names == ["wall", "low"] and abs(top - 1.5) < 1e-4 and gaps == 0, [names, round(top, 4), gaps]


def shapes_are_closed_and_have_their_volume():
    """A bent tube, a cup with a real rim, cushions, and a wall with a window."""
    kit.start(1)
    cup = kit.turned("cup", [(0, 0), (0.04, 0), (0.05, 0.09), (0.046, 0.09), (0.036, 0.01), (0, 0.01)])
    rail = kit.pipe("rail", [(0, 0, 0), (0, 0, 1), (1, 0, 1)], 0.02, None, 0.1, 12)
    shapes = [cup, rail, kit.cushion("seat", (0, 0, 0), (0.9, 0.7, 0.2)), kit.cushion("rough", (0, 0, 0), (0.9, 0.7, 0.2), fine=2)]
    wall = kit.around("wall", (0, 0, 0), (4, 0.3, 3), (1, 2, 1, 2), bevel=0, axes=(0, 2))
    gaps, volumes = [line["open_edges"] for line in kit.print_report(shapes + wall, 1)], []
    for items in ([rail], wall):
        volumes.append(0.0)
        for item in items:
            form = kit.bmesh.new()
            form.from_mesh(item.data)
            volumes[-1] += form.calc_volume()
            form.free()
    tube = (1.8 + 0.1 * math.pi / 2) * 3 * 0.02**2  # twelve sides enclose 3 r^2
    return not any(gaps) and abs(volumes[0] / tube - 1) < 0.03 and abs(volumes[1] - 3.3) < 1e-4, [gaps, [round(value, 5) for value in volumes], round(tube, 5)]


def grass_grows_between_the_stones():
    kit.start(1)
    avoid = kit.footprints(kit.pieces("path", (0, 0, 0), (1, 5, 0.05), (1, 0.6), 0.1, uneven=0), 0.01)
    places = kit.scatter(kit.tuft("tuft", None), (-1, 2, 0, 5), 3000, avoid)
    spots = [face.center for face in places.data.polygons]
    on = sum(a < spot.x < b and c < spot.y < d for spot in spots for a, b, c, d in avoid)
    between = sum(0.05 < spot.x < 0.95 for spot in spots)
    return on == 0 and between > 40 and len(avoid) == 7, [on, between, len(avoid)]


def water_mirrors_as_much_as_water_does():
    """Under an even sky and over a black floor, the camera sees the mirrored share and nothing else."""
    kit.start(256)
    even_sky()
    black, mesh, seen = kit.plain("black", (0, 0, 0), 1.0), bpy.data.meshes.new("water"), []
    next(node for node in black.node_tree.nodes if node.type == "BSDF_PRINCIPLED").inputs["Specular IOR Level"].default_value = 0
    kit.box("floor", (-20, -20, -1.1), (20, 20, -1), black, 0)
    mesh.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    material = kit.water(slope=0)
    kit.add("water", mesh, material)
    for angle in (0.01, 45, 70):
        turn = math.radians(angle)
        kit.camera((0, -10 * math.sin(turn), 10 * math.cos(turn)), (0, 0, 0), 1000, (32, 32), level=False)
        kit.picture(FOLDER / "water.exr", 100, 256)
        c = math.cos(turn)
        g = math.sqrt(1.333**2 - 1 + c * c)
        wanted = 0.5 * ((g - c) / (g + c)) ** 2 * (1 + ((c * (g + c) - 1) / (c * (g - c) + 1)) ** 2)
        seen.append((round(float(pixels(FOLDER / "water.exr")[..., :3].mean()), 4), round(wanted, 4)))
    bpy.context.scene.render.fps = 24
    bpy.context.scene.frame_set(36)
    graph = bpy.context.evaluated_depsgraph_get()
    clock = next(node for node in material.evaluated_get(graph).node_tree.nodes if node.type == "VALUE").outputs[0].default_value
    return all(abs(got - wanted) < 0.03 * wanted + 0.001 for got, wanted in seen) and abs(clock - 1.5) < 1e-4, [seen, round(clock, 4)]


def cloth_lets_light_through():
    """A sheet above an even white glow: seen from the far side it shows colour times `through`, from the
    near side the rest."""
    kit.start(64)
    bpy.context.scene.view_settings.exposure = 0
    bpy.context.scene.world = bpy.data.worlds.new("black")
    glow = kit.lamp("glow", (1, 1, 1), 1.0)
    kit.box("glow", (-300, -300, -1.1), (300, 300, -1), glow, 0)
    sheet = bpy.data.meshes.new("sheet")
    sheet.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    kit.add("sheet", sheet, kit.surface("cloth", (0.8, 0.8, 0.8), vary=0, bump=0, through=0.6))
    seen = []
    for name, eye in (("far", (0, 0, 2)), ("near", (0, 0, -0.9))):
        view = kit.camera(eye, (0, 0.001, 0), 50, (32, 32), level=False)
        view.data.clip_start = 0.01
        kit.picture(FOLDER / f"{name}.exr", 100, 256)
        seen.append(round(float(pixels(FOLDER / f"{name}.exr")[8:24, 8:24, 1].mean()), 3))
    return abs(seen[0] - 0.48) < 0.03 and abs(seen[1] - 0.32) < 0.05, seen


def photo_texture_has_its_true_size():
    kit.start(1)
    wall = kit.box("wall", (0, 0, 0), (2.5, 0.2, 2.0), bevel=0)
    kit.uv_metres(wall, 0.6)
    spots = np.array([loop.uv for loop in wall.data.uv_layers[0].data])
    wide = [round(float(value), 3) for value in np.ptp(spots, axis=0)]
    return abs(max(wide) - 2.5 / 0.6) < 0.01, wide


def turntable_turns_once():
    kit.start(1)
    model, played = kit.box("model", (0, 0, 0), (1, 1, 1)), []
    kept, kit._film = kit._film, lambda *options: played.append(options)
    try:
        kit.turntable(FOLDER, [model], (0.5, 0.5, 0), seconds=1, fps=12)
    finally:
        kit._film = kept
    corners = []
    for frame in (0, 3, 12):
        bpy.context.scene.frame_set(frame)
        corners.append([round(value, 3) for value in model.matrix_world @ kit.Vector((1, 0.5, 0))])
    return corners == [[1.0, 0.5, 0.0], [0.5, 1.0, 0.0], [1.0, 0.5, 0.0]] and played[0][1] == 12, corners


def colour_table_keeps_grey_grey():
    kit.start(1)
    bpy.context.scene.view_settings.view_transform, bpy.context.scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
    kit.colour_table(FOLDER / "colours.png", 16)
    values = np.rint(pixels(FOLDER / "colours.png")[..., :3] * 255)
    greys = np.array([values[step, step + step * 16] for step in range(16)])
    return bool((np.ptp(greys, axis=1) <= 2).all() and (np.diff(greys[:, 1]) >= 0).all() and greys[-1, 1] > 240 and greys[0, 1] < 5), greys[:, 1].tolist()


CHECKS = [open_floor_receives_one, shadow_points_away_from_the_sun, blades_beside_a_stone_stand_in_the_sun, edges_that_face_the_sun_shine, light_keeps_its_tint, planks_keep_their_tone, leaves_survive_joining, corners_of_a_leaf_card_are_lit, leaves_look_to_the_side_of_their_normal, a_foot_in_the_ground_does_not_darken_the_post, a_pot_has_corners_between_foot_and_rim, steel_receives_the_light_of_paint, smooth_corners_share_one_light, light_map_is_the_second_uv_map,
          rooms_and_hidden_faces_come_off, rows_are_laid_as_named, shapes_are_closed_and_have_their_volume, grass_grows_between_the_stones, water_mirrors_as_much_as_water_does, cloth_lets_light_through, exposure_reaches_the_wanted_grey, verticals_stay_vertical, print_report_finds_thin_and_open_parts, cut_is_closed, photo_texture_has_its_true_size,
          turntable_turns_once, colour_table_keeps_grey_grey]


if __name__ == "__main__":
    wanted, results = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:], {}
    for check in CHECKS:
        if not wanted or check.__name__ in wanted:
            passed, value = check()
            results[check.__name__] = [bool(passed), value]
    print("RESULT " + json.dumps(results, default=str))
    sys.exit(0 if results and all(passed for passed, _ in results.values()) else 1)
