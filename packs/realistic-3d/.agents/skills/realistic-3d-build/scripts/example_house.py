"""A small house that uses the techniques of the guides: a starting point, and a test of your setup.

    python example_house.py photo house.png                              # with the bpy module
    blender --background --python example_house.py -- photo house.png    # with Blender

Jobs: photo, pool, terrace, detail, room, dusk (a picture), steps (six pictures, grey to finished), clip and
turntable (numbered frames for frames.py), maquette (a picture and an STL file), web (the data folder
of example_page.html). The defaults are for looking; use --percent 100 --samples 256 for the result.
"""

import argparse
import json
import math
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not look next to the script

import bpy
import realism_kit as kit

SIZE = (1080, 1350)
VIEWS = {  # eye, target, lens in millimetres
    "photo": ((-7.2, -12.6, 1.6), (0.4, 0.0, 3.0), 27),
    "pool": ((-10.4, -9.0, 1.3), (-2.4, -1.6, 1.5), 30),
    "terrace": ((-2.0, -6.0, 1.6), (1.9, 0.0, 1.5), 28),
    "detail": ((-4.5, -4.0, 1.5), (-2.3, 0.0, 1.55), 30),
    "room": ((-0.4, 0.7, 1.45), (2.4, 5.5, 1.35), 24),
}
LAMPLIGHT = {"room": 4000}  # the colour, in kelvin, that looks white in a view
EVENING, NOON, DUSK = (11, 238), (55, 200), (-1.5, 238)  # height and heading of the sun
POOL, BEDS = (-9.0, -3.7, -7.4, -4.8), ((-9.6, -5.35, 0.3, 1.9), (6.7, 10.3, 0.4, 1.9))  # x1, x2, y1, y2
PAINTS = {  # colour, range of the gloss, and what makes the surface look laid and used
    "plaster": ((0.72, 0.69, 0.63), (0.75, 0.95), dict(vary=0.05, grain=0.003, bump=0.0006, dirt=0.5)),
    "stone": ((0.42, 0.38, 0.33), (0.55, 0.85), dict(vary=0.22, grain=0.01, bump=0.0012, dirt=0.35)),
    "concrete": ((0.45, 0.43, 0.40), (0.6, 0.9), dict(vary=0.12, grain=0.006, bump=0.0008, dirt=0.6)),
    "paving": ((0.50, 0.46, 0.40), (0.55, 0.9), dict(vary=0.14, grain=0.008, bump=0.0012)),
    "timber": ((0.33, 0.16, 0.07), (0.35, 0.62), dict(vary=0.35, stretch=(1, 1, 0.04))),  # grain upright,
    "deck": ((0.30, 0.17, 0.09), (0.45, 0.8), dict(vary=0.3, bump=0.0006, stretch=(0.04, 1, 1))),  # along X,
    "soffit": ((0.40, 0.21, 0.10), (0.4, 0.65), dict(vary=0.3, stretch=(1, 0.04, 1))),  # and along Y
    "metal": ((0.035, 0.035, 0.038), (0.3, 0.5), dict(vary=0.05, bump=0, metal=0.6)),
    "earth": ((0.045, 0.055, 0.02), (0.85, 1.0), dict(vary=0.35, grain=0.03, bump=0.01)),
    "lawn": ((0.125, 0.145, 0.045), (0.85, 1.0), dict(vary=0.35, grain=0.03, bump=0)),
    "wall": ((0.62, 0.53, 0.43), (0.8, 0.95), dict(vary=0.03, bump=0)),
    "accent": ((0.30, 0.13, 0.08), (0.7, 0.9), dict(vary=0.05, bump=0)),
    "cloth": ((0.62, 0.58, 0.50), (0.85, 1.0), dict(vary=0.06, grain=0.002, bump=0.0006)),
    "curtain": ((0.82, 0.78, 0.70), (0.85, 1.0), dict(vary=0.04, grain=0.002, bump=0.0004, through=0.6)),
    "clay": ((0.36, 0.15, 0.08), (0.6, 0.9), dict(vary=0.12, bump=0.0006)),
    "tile": ((0.30, 0.55, 0.54), (0.12, 0.25), dict(vary=0.15, bump=0)),
    "steel": ((0.55, 0.55, 0.56), (0.15, 0.28), dict(vary=0.02, bump=0, metal=1.0)),
    "soil": ((0.055, 0.035, 0.022), (0.9, 1.0), dict(vary=0.4, grain=0.02, bump=0.008)),
    "rug": ((0.46, 0.38, 0.30), (0.95, 1.0), dict(vary=0.2, grain=0.012, bump=0.004)),
    "glaze": ((0.70, 0.67, 0.60), (0.12, 0.3), dict(vary=0.04, bump=0)),
}


def paints(kind):
    """`real` surfaces, one `grey`, or `flat` colours, the only ones that a GLB file can carry."""
    if kind == "grey":
        grey = kit.plain("grey", (0.5, 0.5, 0.5), 0.8)
        return defaultdict(lambda: grey)
    if kind == "flat":
        return {name: kit.plain(name, colour, sum(rough) / 2, more.get("metal", 0)) for name, (colour, rough, more) in PAINTS.items()}
    return {name: kit.surface(name, colour, rough, **more) for name, (colour, rough, more) in PAINTS.items()}


def sheet(name, x1, x2, y, z1, z2, material, folds=0.0):
    """A pane of glass, or with `folds` a curtain."""
    count, spots, faces = 60 if folds else 1, [], []
    for step in range(count + 1):
        x, wave = x1 + (x2 - x1) * step / count, folds * (math.sin(step * 0.95) + math.sin(step * 2.3) / 3)
        spots += [(x, y + wave, z1), (x, y + wave * 0.7, z2)]
        if step:
            faces.append((2 * step - 2, 2 * step, 2 * step + 1, 2 * step - 1))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(spots, [], faces)
    item = kit.add(name, mesh, material)
    if folds:
        mesh.shade_smooth()
        item.modifiers.new("cloth", "SOLIDIFY").thickness = 0.003
    return item


def pool(paint):
    """A tiled basin at three quarters of its depth, single stones around it, and a ladder."""
    x1, x2, y1, y2 = POOL
    tile, parts = dict(gap=0.004, material=paint["tile"], bevel=0, uneven=0), []
    parts += kit.around("shell", (x1 - 0.2, y1 - 0.2, -1.2), (x2 + 0.2, y2 + 0.2, -0.02), POOL, paint["concrete"], 0)
    parts += [kit.box("shell floor", (x1 - 0.2, y1 - 0.2, -1.3), (x2 + 0.2, y2 + 0.2, -1.2), paint["concrete"], 0)]
    parts += kit.pieces("tiles", (x1, y1, -1.2), (x2, y2, -1.19), (0.3, 0.3), **tile)
    for y in (y1, y2 - 0.01):
        parts += kit.pieces("tiles", (x1, y, -1.19), (x2, y + 0.01, -0.02), (0.3, 0.3), axes=(0, 2), **tile)
    for x in (x1, x2 - 0.01):
        parts += kit.pieces("tiles", (x, y1, -1.19), (x + 0.01, y2, -0.02), (0.3, 0.3), axes=(1, 2), **tile)
    for low, high, size in (((x1 - 0.35, y1 - 0.35), (x2 + 0.35, y1 + 0.02), (0.7, 1)), ((x1 - 0.35, y2 - 0.02), (x2 + 0.35, y2 + 0.35), (0.7, 1)), ((x1 - 0.35, y1 + 0.026), (x1 + 0.02, y2 - 0.026), (1, 0.7)), ((x2 - 0.02, y1 + 0.026), (x2 + 0.35, y2 - 0.026), (1, 0.7))):
        parts += kit.pieces("coping", (*low, -0.02), (*high, 0.035), size, 0.006, paint["paving"], 0.005)
    ladder = [kit.pipe("ladder", [(x, y2 + 0.22, 0.03), (x, y2 + 0.22, 0.75), (x, y2 - 0.12, 0.75), (x, y2 - 0.12, -0.85)], 0.019, paint["steel"], 0.12, 16) for x in (-4.95, -4.45)]
    ladder += [kit.pipe("ladder", [(-4.95, y2 - 0.12, z), (-4.45, y2 - 0.12, z)], 0.016, paint["steel"], 0) for z in (-0.25, -0.5, -0.75)]
    return parts, ladder


def chair(paint):
    """Bent steel tube and single slats, around the origin, the seat towards -Y."""
    items = [kit.pipe("chair frame", [(x, -0.24, 0), (x, -0.22, 0.45), (x, 0.18, 0.42), (x, 0.28, 0.88)], 0.011, paint["metal"], 0.07, 10) for x in (-0.22, 0.22)]
    items += [kit.pipe("chair leg", [(x, 0.30, 0), (x, 0.06, 0.43)], 0.011, paint["metal"], 0, 10) for x in (-0.22, 0.22)]
    items += [kit.box("chair slat", (-0.24, y, 0.438 - 0.075 * (y + 0.21)), (0.24, y + 0.05, 0.456 - 0.075 * (y + 0.21)), paint["deck"], 0.003) for y in (-0.21, -0.15, -0.09, -0.03, 0.03, 0.09)]
    items += [kit.box("chair slat", (-0.24, 0.21 + 0.22 * (z - 0.6), z), (0.24, 0.225 + 0.22 * (z - 0.6), z + 0.06), paint["deck"], 0.003) for z in (0.62, 0.71, 0.80)]
    return items


def shelf(paint, low, high, levels=5, seed=2):
    """Boards with books that differ in size and leave gaps, and a few round things between them."""
    chance, (x1, y1, z1), (x2, y2, z2) = random.Random(seed), low, high
    items = [kit.box("shelf side", (x1, y, z1), (x2, y + 0.025, z2), paint["timber"], 0.002) for y in (y1, y2 - 0.025)]
    for level in range(levels):
        z, at = z1 + 0.06 + (z2 - z1 - 0.085) * level / (levels - 1), y1 + 0.03 + chance.uniform(0, 0.3)
        items.append(kit.box("shelf board", (x1, y1 + 0.025, z), (x2, y2 - 0.025, z + 0.025), paint["soffit"], 0.002))  # its grain runs along Y
        while level < levels - 1 and at < y2 - 0.35:
            for _ in range(chance.randint(4, 11)):
                thick, tall, back = chance.uniform(0.014, 0.042), chance.uniform(0.17, 0.27), chance.uniform(0.015, 0.035)
                if at + thick < y2 - 0.03:
                    items.append(kit.box("book", (x1 + back, at, z + 0.025), (x1 + back + 0.17, at + thick, z + 0.025 + tall), paint[chance.choice(("cloth", "clay", "accent", "metal", "stone", "glaze", "rug"))], 0.001))
                at += thick + 0.001
            if at < y2 - 0.3 and chance.random() < 0.6:
                items.append(kit.turned("vase", VASE, paint[chance.choice(("glaze", "clay"))], (x1 + 0.13, at + 0.12, z + 0.025)))
            at += chance.uniform(0.2, 0.42)
    return items


VASE = [(0, 0), (0.04, 0), (0.058, 0.03), (0.070, 0.07), (0.072, 0.10), (0.064, 0.14), (0.048, 0.18), (0.034, 0.215), (0.029, 0.24), (0.034, 0.26), (0.030, 0.26), (0.025, 0.24), (0.030, 0.21), (0, 0.02)]
BOWL = [(0, 0), (0.05, 0), (0.052, 0.012), (0.09, 0.028), (0.125, 0.055), (0.145, 0.09), (0.140, 0.09), (0.12, 0.058), (0.085, 0.034), (0, 0.02)]
CUP = [(0, 0), (0.026, 0), (0.036, 0.02), (0.040, 0.05), (0.041, 0.085), (0.038, 0.085), (0.037, 0.05), (0.032, 0.02), (0, 0.012)]
POT = [(0, 0), (0.17, 0), (0.225, 0.34), (0.25, 0.35), (0.255, 0.43), (0.225, 0.43), (0.21, 0.36), (0, 0.35)]


def house(paint, glazed=True, web=False):
    """Returns the parts, grouped by how each one gets its light in a web scene."""
    parts, box, pieces, metal = defaultdict(list), kit.box, kit.pieces, paint["metal"]
    # Ground: a lawn with a hole for the pool, a terrace of single planks, stepping stones
    x1, x2, y1, y2 = POOL
    parts["ground"] = kit.around("lawn", (-14, -15, -0.4), (14, 11, 0), (x1 - 0.2, x2 + 0.2, y1 - 0.2, y2 + 0.2), paint["earth"], 0)
    for a, b, c, d in BEDS:  # where two materials meet, a real garden has an edge
        parts["ground"].append(box("bed", (a, c, -0.05), (b, d, 0.012), paint["soil"], 0))
        parts["thin"] += kit.around("edging", (a - 0.006, c - 0.006, -0.05), (b + 0.006, d + 0.006, 0.035), (a, b, c, d), metal, 0)
    parts["pool"], ladder = pool(paint)
    parts["thin"] += ladder
    parts["path"] = pieces("path", (-2.7, -14, -0.03), (-1.3, -3.3, 0.035), (1.4, 0.62), 0.09, paint["paving"], 0.006, uneven=0.003)
    parts["far"] = kit.around("far", (-300, -300, -0.42), (300, 300, -0.02), (-14, 14, -15, 11), paint["earth"], 0)
    parts["terrace"] = pieces("terrace", (-5, -2.7, 0.05), (5, -0.02, 0.12), (3.3, 0.14), 0.006, paint["deck"], 0.003, laid="planks")
    parts["terrace"] += [box("joists", (-5, -2.7, 0), (5, 0, 0.05), metal, 0), box("step", (-3.2, -3.1, 0), (-0.8, -2.72, 0.06), paint["deck"])]
    # Walls with real thickness, a stone front of single slabs, two slabs that stand out
    parts["building"] = [
        box("plinth", (-5, 0, 0), (5, 7, 0.15), paint["concrete"], 0.01),
        box("left", (-5, 0.25, 0.15), (-4.7, 7, 2.88), paint["plaster"]), box("right", (4.7, 0, 0.15), (5, 7, 2.88), paint["plaster"]),
        box("back", (-4.7, 6.7, 0.15), (4.7, 7, 2.88), paint["accent"]), box("behind stone", (-5, 0.03, 0.15), (-2.4, 0.25, 2.88), paint["concrete"], 0),
        box("door", (-2.327, 0.10, 0.156), (-1.363, 0.15, 2.447), paint["timber"]), box("over door", (-2.4, 0.06, 2.45), (-1.3, 0.2, 2.88), paint["plaster"]),
        box("slab", (-5.12, -1.35, 2.88), (5.12, 7, 3.15), paint["plaster"], 0.008),
        box("upper left", (-3.3, -0.95, 3.15), (-3.0, 6, 5.75), paint["plaster"], 0.006), box("upper right", (4.7, -0.95, 3.15), (5.0, 6, 5.75), paint["plaster"], 0.006),
        box("upper back", (-3.0, 5.7, 3.15), (4.7, 6, 5.75), paint["wall"]), box("behind slats", (1.7, 0.3, 3.15), (4.7, 0.5, 5.75), paint["plaster"]),
        box("roof", (-3.3, -0.95, 5.75), (5.0, 6, 6.05), paint["plaster"], 0.006), box("upper soffit", (-3.0, -0.93, 5.725), (4.7, 0.3, 5.75), paint["soffit"], 0),
    ]
    parts["building"] += pieces("stone", (-5.03, -0.012, 0.12), (-2.4, 0.03, 2.85), (0.65, 0.45), 0.004, paint["stone"], 0.003, axes=(0, 2), uneven=0)
    parts["building"] += pieces("soffit", (-5.05, -1.28, 2.855), (4.65, 0.0, 2.88), (0.12, 1.28), 0.004, paint["soffit"], 0 if web else 0.001, uneven=0)  # 1 mm is less than a pixel
    # Thin parts: frames, slats, railing, trims, curtains
    thin = parts["thin"]
    thin += [box("frame", (x, 0.05, 0.15), (x + 0.07, 0.2, 2.45), metal) for x in (-2.4, -1.36)]
    thin += [kit.pipe("handle", [(-1.48, 0.10, 0.9), (-1.48, 0.03, 0.9), (-1.48, 0.03, 1.6), (-1.48, 0.10, 1.6)], 0.012, paint["steel"], 0.03)]
    thin += [box("mat", (-2.24, -0.64, 0.12), (-1.44, -0.14, 0.138), paint["rug"], 0.004), kit.turned("wall lamp", [(0, 0), (0.045, 0), (0.045, 0.17), (0, 0.17)], metal, (-2.72, -0.075, 1.85))]
    thin += [kit.pipe("downpipe", [(-5.05, 0.5, 2.88), (-5.05, 0.5, 0.2), (-5.2, 0.5, 0.06)], 0.038, metal, 0.08, 16)]
    thin += [box("mullion", (-1.29 + 1.485 * step, 0.06, 0.15), (-1.24 + 1.485 * step, 0.16, 2.85), metal) for step in range(5)]
    thin += [box("rail", (-1.29, 0.06, z), (4.7, 0.16, z + 0.06), metal) for z in (0.15, 2.79)]
    thin += [box("upper mullion", (-3.0 + 2.325 * step, 0.3, 3.15), (-2.95 + 2.325 * step, 0.4, 5.75), metal) for step in range(3)]
    thin += [box("upper rail", (-3.0, 0.3, z), (1.7, 0.4, z + 0.06), metal) for z in (3.15, 5.69)]
    thin += [box("slat", (1.72 + step * 0.085, 0.18, 3.17), (1.765 + step * 0.085, 0.27, 5.72), paint["timber"], 0.002) for step in range(35)]
    thin += [box("bar", (-2.98 + step * 0.0998, -0.86, 3.17), (-2.968 + step * 0.0998, -0.848, 4.12), metal, 0) for step in range(78)]
    thin += [box("hand rail", (-3.0, -0.88, 4.12), (4.7, -0.83, 4.16), metal)]
    thin += [box("trim", (-5.14, -1.37, 3.13), (5.14, -1.33, 3.17), metal, 0.002), box("roof trim", (-3.33, -0.98, 6.05), (5.03, 6.03, 6.09), metal, 0.002)]
    thin += [sheet("curtain", x1, x2, y, z1, z2, paint["curtain"], 0.045) for x1, x2, y, z1, z2 in ((-1.2, -0.35, 0.42, 0.17, 2.8), (3.95, 4.65, 0.42, 0.17, 2.8), (-2.95, -2.1, 0.62, 3.17, 5.7))]
    # Rooms: a window is only believable with something behind it. A flat thing with others on it, such as a
    # rug or a table top, belongs to the light map: in its corners, the shadow under a cup would spread
    parts["building"] += pieces("floor", (-4.7, 0.25, 0.15), (4.7, 6.7, 0.165), (1.9, 0.16), 0.003, paint["deck"], 0, uneven=0.0004, laid="planks")
    thin += [box("skirting", low, high, paint["plaster"], 0.003) for low, high in (((-4.7, 6.685, 0.165), (4.7, 6.7, 0.245)), ((4.685, 0.3, 0.165), (4.7, 6.685, 0.245)))]
    parts["building"].append(box("rug", (0.2, 2.4, 0.165), (3.8, 4.75, 0.179), paint["rug"], 0.005))
    thin += [box("sofa", (0.62, 4.68, 0.26), (3.38, 5.62, 0.42), paint["cloth"], 0.03)]
    thin += [kit.turned("sofa foot", [(0, 0), (0.014, 0), (0.022, 0.1), (0, 0.1)], paint["timber"], (x, y, 0.165), 16) for x in (0.6, 3.4) for y in (4.78, 5.55)]
    fine = 2 if web else 5
    for step in range(3):  # single cushions with a gap show how large a sofa is
        left = 0.63 + 0.92 * step
        thin += [kit.cushion("seat", (left, 4.62, 0.40), (left + 0.905, 5.36, 0.57), paint["cloth"], 0.02, 0.045, step, fine), kit.cushion("back", (left, 5.33, 0.55), (left + 0.905, 5.58, 0.95), paint["cloth"], 0.035, 0.06, step + 5, fine)]
    thin += [kit.cushion("arm", (x, 4.62, 0.24), (x + 0.17, 5.64, 0.72), paint["cloth"], 0.008, 0.05, 9, fine) for x in (0.45, 3.4)]
    for name, x, turn in (("clay", 0.86, 0.3), ("rug", 3.1, -0.35)):
        pillow = kit.cushion("pillow", (-0.22, -0.05, -0.21), (0.22, 0.05, 0.21), paint[name], 0.045, 0.03, x, fine)
        pillow.location, pillow.rotation_euler = (x, 5.2, 0.79), (-0.32, 0, turn)
        thin.append(pillow)
    parts["building"] += [box("table", (1.3, 3.0, 0.50), (2.7, 3.75, 0.53), paint["deck"], 0.006), box("table shelf", (1.36, 3.06, 0.27), (2.64, 3.69, 0.285), paint["deck"], 0.003)]
    thin.append(kit.turned("bowl", BOWL, paint["glaze"], (2.3, 3.42, 0.53)))
    thin += [box("magazine", (1.55, 3.2, 0.53), (1.77, 3.5, 0.548), paint["accent"], 0.001), box("magazine", (1.57, 3.22, 0.548), (1.77, 3.49, 0.563), paint["glaze"], 0.001), kit.turned("cup", CUP, paint["glaze"], (1.98, 3.22, 0.53))]
    thin += [box("leg", (x, y, 0.165), (x + 0.035, y + 0.035, 0.5), metal, 0.003) for x in (1.33, 2.635) for y in (3.03, 3.685)]
    thin += shelf(paint, (4.40, 3.3, 0.165), (4.69, 5.2, 2.05))
    thin += [kit.turned("floor pot", POT, paint["clay"], (4.2, 6.1, 0.165)), kit.turned("lamp rose", [(0, 0), (0.05, 0), (0.05, 0.025), (0, 0.025)], metal, (1.2, 3.2, 2.855))]
    parts["building"] += [kit.cushion("bed", (-1.6, 2.5, 3.3), (0.8, 5, 3.65), paint["cloth"], 0.02, 0.06, fine=fine)]
    parts["building"] += [box("picture", (1.3, 6.655, 1.25), (2.6, 6.7, 2.25), metal, 0.002), box("mount", (1.325, 6.650, 1.275), (2.575, 6.66, 2.225), paint["glaze"], 0)]
    parts["building"] += [box("art", low, high, paint[name], 0) for name, low, high in (("rug", (1.55, 6.646, 1.45), (2.35, 6.652, 2.05)), ("accent", (1.55, 6.643, 1.45), (2.05, 6.648, 1.8)), ("tile", (1.95, 6.640, 1.6), (2.25, 6.645, 1.95)))]
    parts["walls"] = pieces("garden wall", (-13, 10, 0), (13, 10.18, 2.1), (2.4, 2.1), 0.012, paint["concrete"], 0.006, axes=(0, 2), uneven=0)
    parts["walls"] += pieces("side wall", (10.5, -9, 0), (10.68, 10, 2.1), (2.4, 2.1), 0.012, paint["concrete"], 0.006, axes=(1, 2), uneven=0)
    if glazed:
        water = bpy.data.meshes.new("water sheet")
        water.from_pydata([(x1, y1, -0.075), (x2, y1, -0.075), (x2, y2, -0.075), (x1, y2, -0.075)], [], [(0, 1, 2, 3)])
        parts["water"], pane = [kit.add("water sheet", water, kit.water())], kit.glass()
        parts["glass"] = [sheet("pane", -1.24 + 1.485 * step, 0.195 + 1.485 * step, 0.11, 0.21, 2.79, pane) for step in range(4)]
        parts["glass"] += [sheet("upper pane", -2.95 + 2.325 * step, -0.675 + 2.325 * step, 0.35, 3.21, 5.69, pane) for step in range(2)]
        glow, spot = kit.lamp("glow", strength=22), kit.lamp("spot", (1, 0.7, 0.42), 45)
        for name, at, radius in (("lamp", (1.2, 3.2, 2.05), 0.17), ("upper lamp", (-0.6, 3.0, 5.0), 0.15)):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=radius, location=at)
            ball = bpy.context.object
            ball.name = name
            ball.data.materials.append(glow)
            ball.data.shade_smooth()
            parts["lamps"].append(ball)
        parts["lamps"] += [box("spot", (x, -0.75, 2.851), (x + 0.09, -0.66, 2.856), spot, 0) for x in (-3.6, -0.4, 2.8)]
        parts["lamps"] += [kit.turned("wall light", [(0, 0), (0.036, 0), (0.036, 0.003), (0, 0.003)], spot, (-2.72, -0.075, z), 24) for z in (1.846, 2.021)]
        thin += [box("cord", (1.196, 3.196, 2.2), (1.204, 3.204, 2.88), metal, 0)]
        for power, at in ((130, (1.2, 3.4, 2.8)), (90, (-0.6, 3.0, 5.7))):  # the light that the small lamps stand for
            light = bpy.data.objects.new("room light", bpy.data.lights.new("room light", "AREA"))
            light.data.energy, light.data.size, light.data.color, light.location = power, 3, (1, 0.72, 0.45), at
            light.visible_camera = light.visible_glossy = light.visible_transmission = False
            bpy.context.scene.collection.objects.link(light)
    return parts


def place(items, at, turn=0.0, size=1.0, copy=True):
    """Put a plant somewhere, as a copy that shares its mesh."""
    if copy:
        items = [item.copy() for item in items]
        for item in items:
            bpy.context.scene.collection.objects.link(item)
    for item in items:
        item.location, item.rotation_euler[2], item.scale = at, turn, (size,) * 3
    return list(items)


def leaf_pictures(folder):
    """Two kinds of leaves: broad ones for the trees, slim and lighter ones for shrubs and pots."""
    return kit.leaf_picture(Path(folder, "broad.png")), kit.leaf_picture(Path(folder, "slim.png"), twigs=11, leaves=8, seed=8, long=(0.075, 0.12), wide=0.16, colour=(0.125, 0.205, 0.062))


def garden(paint, leaf, stones, web=False, eye=VIEWS["photo"][0]):
    """Trees, shrubs, ordinary things, and grass that is dense near `eye`; simpler plants for a web scene."""
    chance, bark = random.Random(5), kit.plain("bark", (0.10, 0.075, 0.05), 0.9)
    green, bush = kit.foliage("leaves", leaf[0]), kit.foliage("bush leaves", leaf[1])
    more = dict(simple=True, rounded=0.7, cards=5) if web else {}
    plants = place(kit.tree("tree", 6.4, bark, green, seed=4, **more), (7.0, -2.6, 0), copy=False)
    back = kit.tree("back tree", 8.5, bark, green, seed=9, **more)
    plants += place(back, (-9.5, 13.5, 0), copy=False)
    for x, y, turn, size in ((9, 15, 4, 0.95), (15, 20, 1, 1.2), (-16, 17, 5, 1.1)) + (() if web else ((1.5, 18, 2, 1.05), (22, 17, 3, 1), (4.5, 26, 2, 1.3), (-24, 30, 0, 1.4))):
        plants += place(back, (x, y, 0), turn, size)
    shrub = kit.tree("shrub", 1.5, bark, bush, seed=2, trunk=0.05, card=0.38 if web else 0.34, spread=1.1, levels=3, simple=web, cards=6 if web else 8, rounded=0.7 if web else 0.5)
    if web:  # the leaves hide the wood
        bpy.data.objects.remove(shrub[0])
        shrub = shrub[1:]
    plants += place(shrub, (-6.2, 1.1, 0), copy=False)
    for x, y in ((-7.5, 1.2), (-8.9, 1.0), (7.2, 1.2), (8.4, 1.1), (9.6, 1.3), (9.6, -3.5), (-12.2, 4.5)):
        plants += place(shrub, (x, y, 0), chance.uniform(0, 6), chance.uniform(0.7, 1.15))
    things = []
    for (x, y, z), size in (((-4.45, -0.75, 0.12), 0.55), ((4.2, 6.1, 0.165), 0.75)):  # one on the terrace, one in the room
        plants += place(shrub, (x, y, z + 0.33), size * 7, size)
        things.append(kit.turned("soil", [(0, 0.33), (0.21, 0.375), (0, 0.39)], paint["soil"], (x, y, z)))
    things.append(kit.turned("pot", POT, paint["clay"], (-4.45, -0.75, 0.12)))
    seat = chair(paint)
    things += place(seat, (2.35, -1.15, 0.12), 0.5, copy=False) + place(seat, (3.95, -1.3, 0.12), -0.7)
    things += [kit.turned("table top", [(0, 0.70), (0.33, 0.70), (0.34, 0.705), (0.34, 0.72), (0.33, 0.725), (0, 0.725)], paint["timber"], (3.15, -1.45, 0.12)), kit.turned("table foot", [(0, 0), (0.2, 0), (0.2, 0.01), (0.02, 0.02), (0.018, 0.70), (0, 0.70)], paint["metal"], (3.15, -1.45, 0.12), 32)]
    things += [kit.turned("cup", CUP, paint["glaze"], (3.02, -1.55, 0.845)), kit.turned("cup", CUP, paint["glaze"], (3.3, -1.38, 0.845)), kit.box("book", (3.08, -1.36, 0.845), (3.2, -1.18, 0.863), paint["accent"], 0.001)]
    blade, grass = kit.surface("grass", (0.2, 0.25, 0.095), (0.5, 0.8), vary=0.5, bump=0, through=0.45), []  # or a lawn is black against the sun
    x1, x2, y1, y2 = POOL
    avoid = kit.footprints(stones) + [(x1 - 0.36, x2 + 0.36, y1 - 0.36, y2 + 0.36), (-5.02, 5.02, -2.72, 7.1), (-3.3, -0.7, -3.2, -2.7), (-13, 14, 9.9, 11), (10.4, 14, -15, 11), *BEDS]
    for index, (tall, count) in enumerate(((0.045, 30000), (0.055, 30000), (0.075, 9000))):
        tuft = kit.tuft(f"tuft {index}", blade, blades=22, height=tall, radius=0.07, seed=index)
        grass += [tuft, kit.scatter(tuft, (-13, 10.4, -13.5, 9.9), count, avoid, seed=index, near=(eye[0], eye[1], 4.0))]
    chip = kit.box("chip", (-0.022, -0.008, 0), (0.022, 0.008, 0.007), paint["soil"], 0.002)  # bark on the soil
    for index, (a, b, c, d) in enumerate(BEDS if not web else ()):
        own = chip if not index else kit.add("chip", chip.data.copy())
        grass += [own, kit.scatter(own, (a + 0.02, b - 0.02, c + 0.02, d - 0.02), 5000, ground=0.012, seed=index)]
    return plants, things, grass, avoid


def scene(kind="real", glazed=True, planted=True, sun=EVENING, samples=64, leaf=None, web=False, view="photo"):
    kit.start(samples)
    paint = paints(kind)
    parts = house(paint, glazed, web)
    if planted:
        parts["plants"], parts["things"], parts["grass"], parts["avoid"] = garden(paint, leaf_pictures(leaf), parts["path"], web, VIEWS[view][0])
    kit.sky(*sun)
    return parts


def look(view="photo", grey=0.16, kelvin=None):
    eye, target, lens = VIEWS[view]
    kit.camera(eye, target, lens, SIZE)
    return kit.expose(grey, kelvin=kelvin)


def steps(folder, options, leaf):
    """Six pictures with one camera: form, light, glass, surfaces, surroundings, colour."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    for step in range(1, 7):
        scene("real" if step > 3 else "grey", step > 2, step > 4, NOON if step == 1 else EVENING, options.samples, leaf)
        look()
        if step < 6:
            bpy.context.scene.view_settings.view_transform = "Standard"
        kit.picture(Path(folder, f"{step}.png"), options.percent)


def clip(folder, options, leaf):
    scene(samples=options.samples, leaf=leaf)
    kit.camera((-8.4, -13.4, 1.6), (0.2, 0, 2.7), 24, (1080, 1920))
    kit.expose(0.16)

    def path(share):  # three metres in eight seconds, slower than a walk
        done = kit.ease(share)
        return (-8.4 + 2.4 * done, -13.4 + 1.8 * done, 1.6), (0.2 + 0.4 * done, 0, 2.7)

    kit.clip(folder, path, options.seconds, 24, options.percent)


def maquette(out, options, scale=50):
    """The ground floor as a card model on a wooden base, seen like a small thing."""
    parts = scene("grey", planted=False, samples=options.samples)
    card, wood, cut = kit.plain("card", (0.82, 0.80, 0.76), 0.9), kit.surface("ply", (0.50, 0.32, 0.18), (0.45, 0.65), vary=0.2, grain=0.01, stretch=(0.05, 1, 1)), kit.plain("cut", (0.05, 0.05, 0.05))
    keep = parts["building"] + parts["terrace"] + [item for item in parts["thin"] if item.name.split(".")[0] not in ("cord", "ladder", "edging")]
    for item in [item for item in bpy.data.objects if item not in keep]:
        bpy.data.objects.remove(item)
    for item in keep:
        item.data.materials.clear()
        item.data.materials.append(wood if item.name.split(".")[0] in ("terrace", "floor", "step") else card)
    left = kit.cut_above(keep, 2.0, cut)
    left.append(kit.box("base", (-6.2, -4.2, -0.5), (6.2, 8.0, 0.0), wood, 0.03))
    kit.studio((0, 1.5, -0.5), 12)
    kit.camera((-19.5, -41, 35.5), (0, 1.6, 0.2), 85, SIZE, level=False, f_stop=8 / scale)
    kit.expose(0.30)
    if options.job == "turntable":
        return kit.turntable(out, left, (0, 1.9, 0), options.seconds, 24, options.percent)
    kit.picture(out, options.percent)
    walls = [item for item in left if item.name.split(".")[0] in ("plinth", "left", "right", "back", "behind stone", "mullion", "bar")]
    kit.export_print(Path(out).with_suffix(".stl"), walls, scale)
    report = kit.print_report(walls, scale)
    return {"scale": f"1:{scale}", "parts": len(report), "refused": [line for line in report if not line["ok"]]}


def web(folder, options, leaf, scale=6.0, bright=16.0):
    """Everything that example_page.html loads, and the picture to compare it with."""
    data, area = Path(folder), (-14, 14, -15, 11)
    data.mkdir(parents=True, exist_ok=True)
    parts = scene(samples=options.samples, leaf=leaf, web=True)
    turned = lambda spot: [spot[0], spot[2], -spot[1]]  # Blender's axes to those of three.js
    height, heading = (math.radians(angle) for angle in EVENING)
    sun = (math.sin(heading) * math.cos(height), math.cos(heading) * math.cos(height), math.sin(height))
    views, stops = {}, {}
    for name in ("room", "pool", "terrace", "photo"):  # the photo last: its exposure stays for everything that follows
        stops[name] = look(name, kelvin=LAMPLIGHT.get(name))
        if name in LAMPLIGHT:
            kit.colour_table(data / f"colours_{name}.png")
        eye, target, lens = VIEWS[name]
        views["front" if name == "photo" else name] = {"eye": turned(eye), "target": turned(target), "lens": lens, "table": int(name in LAMPLIGHT)}
    exposure = stops["photo"]
    for name, view in views.items():
        view["stops"] = round(stops.get(name, exposure) - exposure, 3)
    kit.picture(data / "poster.jpg", options.percent)
    kit.colour_table(data / "colours.png")
    for item in parts.pop("grass"):  # the browser plants its own; from afar a lawn has the colour of its blades
        bpy.data.objects.remove(item)
    for item in parts["ground"] + parts["far"]:
        if item.data.materials[0].name == "earth":
            item.data.materials[0] = bpy.data.materials["lawn"]
    with tempfile.TemporaryDirectory() as raw:
        raw = Path(raw)
        kit.panorama(raw / "around.exr", (0, -3.5, 1.6), 1024, 48)
        kit.panorama(raw / "room.exr", (0.6, 3.6, 1.4), 512, 128)
        meshes = [item for item in bpy.data.objects if item.type == "MESH"]
        for item in meshes:
            item.hide_render = True
        kit.panorama(raw / "sky.exr", (0, -3.5, 1.6), 512, 16)
        for item in meshes:
            item.hide_render = False
        building = kit.joined([item for name in ("building", "walls", "terrace", "path", "pool") for item in parts[name]], "building")
        ground = kit.joined(parts["ground"], "ground")  # alone: a map seen from above has no room for the sides of a step
        thin, plants = kit.joined(parts["thin"] + parts["things"], "thin"), kit.joined(parts["plants"], "plants")
        far = kit.joined(parts["far"], "far")
        hidden = {item.name: kit.drop_hidden(item) for item in (building, thin)}
        rooms = ((-4.75, 0.12, 0.155), (4.75, 6.75, 2.885)), ((-3.05, 0.35, 3.145), (4.75, 5.75, 5.755))  # far darker than the garden
        inside, furniture, indoor = (kit.split(item, rooms, name) for item, name in ((building, "inside"), (thin, "furniture"), (plants, "indoor plants")))
        pixel = {item.name: kit.light_map(item, raw / f"{item.name}.exr", options.map, options.samples, sun=sun) for item in (building, inside)}
        pixel["ground"] = kit.light_map(ground, raw / "ground.exr", options.map // 2, options.samples, area=area, above=0.04)  # the grass hides it
        for item, times, step in ((thin, 1, 0.4), (furniture, 4, 0.4), (plants, 1, 9), (indoor, 4, 9), (far, 1, 1000)):
            kit.corner_light(item, scale, options.samples * times, step)  # a room gets its light from bounces: more noise
        for item in (plants, indoor):  # the normals are used up, and were a sixth of the file
            item.data.normals_split_custom_set_from_vertices([(0, 0, 1)] * len(item.data.vertices))
        for item in (building, ground, inside):
            kit.colour_map(item, data / f"{item.name}_colour.webp", options.map // 2)
        maps = {"building": (scale,), "ground": (scale,), "inside": (scale,), "around": (bright,), "room": (bright,), "sky": (bright, 100)}
        used = {name: round(kit.web_light(raw / f"{name}.exr", data / f"{name}.webp", *how), 2) for name, how in maps.items()}
    flat = paints("flat")
    for item in (building, inside, ground, thin, furniture, far):  # same names, but colours that fit into the file
        for slot, material in enumerate(item.data.materials):
            item.data.materials[slot] = flat[material.name.split(".")[0]]
    kit.export_web(data / "house.glb", [building, inside, ground, thin, furniture, plants, indoor, kit.joined(parts["glass"], "glass"), kit.joined(parts["lamps"], "lamps"), kit.joined(parts["water"], "water"), far])
    facts = {"scale": scale, "bright": bright, "exposure": exposure, "grain": {name: {"vary": more["vary"], "stretch": more.get("stretch", (1, 1, 1)), "relief": [more.get("grain", 0.004), more.get("bump", 0.0003)]} for name, (_, _, more) in PAINTS.items()}, "views": views, "sun": turned(sun), "avoid": parts["avoid"], "size": SIZE, "table": [32, -10, 6], "area": area, "probe": [0, 1.6, 3.5], "room": [[-14, 0, -10], [14, 12, 15]]}
    Path(data, "scene.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")
    return {"hidden_faces": hidden, "curve_used": used, "metres_per_pixel": {name: round(value, 4) for name, value in pixel.items()}, "triangles": {item.name: sum(len(face.vertices) - 2 for face in item.data.polygons) for item in (building, inside, ground, thin, furniture, plants, indoor)}, "bytes": {file.name: file.stat().st_size for file in sorted(data.iterdir())}}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", choices=["photo", "pool", "terrace", "detail", "room", "dusk", "steps", "clip", "maquette", "turntable", "web"])
    parser.add_argument("out")
    parser.add_argument("--percent", type=int, default=40)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--seconds", type=float, default=8)
    parser.add_argument("--map", type=int, default=2048, help="edge of the light maps in pixels")
    options, facts = parser.parse_args(argv), None
    with tempfile.TemporaryDirectory() as folder:
        leaf = folder  # for the painted leaves
        if options.job in ("steps", "clip"):
            {"steps": steps, "clip": clip}[options.job](options.out, options, leaf)
        elif options.job in ("maquette", "turntable"):
            facts = maquette(options.out, options)
        elif options.job == "web":
            facts = web(options.out, options, leaf)
        else:
            view = options.job if options.job in VIEWS else "photo"
            scene(sun=DUSK if options.job == "dusk" else EVENING, samples=options.samples, leaf=leaf, view=view)
            look(view, 0.10 if options.job == "dusk" else 0.16, LAMPLIGHT.get(view))
            kit.picture(options.out, options.percent)
    print(json.dumps({"job": options.job, "out": options.out, "facts": facts}, indent=2))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:])
