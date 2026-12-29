"""Building blocks for a realistic scene in Blender. All sizes are metres.

Put this file next to your build script and import it, then run the script with Blender:
`blender --background --python build.py`, or with Python and the `bpy` module. It only creates
objects and writes the files you name. Run with Blender 5.3.1; `Thin Wall` needs Blender 5.
"""

import math
import random
import tempfile
from pathlib import Path

import bpy
import bmesh  # exists only after bpy, when Blender runs as a Python module
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree


# Scene, light, camera, picture ----------------------------------------------------------------


def start(samples=128):
    """An empty scene in metres that is path traced, on the graphics card when there is one."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.samples, cycles.adaptive_threshold, cycles.use_denoising = samples, 0.02, True
    cycles.max_bounces, cycles.diffuse_bounces = 12, 6
    cycles.transparent_max_bounces = 32  # leaves stand behind leaves; too few turns them black
    cycles.caustics_reflective = cycles.caustics_refractive = False
    options = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
        try:
            options.compute_device_type = kind
        except TypeError:
            continue  # this build has no support for that kind of card
        options.get_devices()
        cards = [device for device in options.devices if device.type == kind]
        if cards:
            for device in options.devices:
                device.use = device.type == kind
            cycles.device = "GPU"
            break
    return scene


def sky(elevation=8.0, heading=235.0, strength=1.0):
    """One sky for the background, the reflections, and the sun. Degrees; heading 0 is +Y, 90 is +X."""
    world = bpy.data.worlds.new("sky")
    bpy.context.scene.world = world
    tree = _tree(world)
    air = tree.nodes.new("ShaderNodeTexSky")
    air.sky_type = "MULTIPLE_SCATTERING"
    air.sun_elevation, air.sun_rotation = math.radians(elevation), math.radians(heading)
    light = tree.nodes.new("ShaderNodeBackground")
    light.inputs["Strength"].default_value = strength
    tree.links.new(air.outputs[0], light.inputs["Color"])
    tree.links.new(light.outputs[0], tree.nodes.new("ShaderNodeOutputWorld").inputs["Surface"])
    return world


def camera(eye, target, lens=28.0, size=(1080, 1350), level=True, f_stop=None, name="camera"):
    """A camera at `eye`. `level` keeps it horizontal and shifts the lens, so verticals stay straight."""
    scene = bpy.context.scene
    view = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(view)
    view.data.lens, view.data.clip_end = lens, 5000
    if f_stop:
        view.data.dof.use_dof, view.data.dof.aperture_fstop = True, f_stop
    aim(view, eye, target, level)
    scene.camera = view
    scene.render.resolution_x, scene.render.resolution_y = size
    return view


def aim(view, eye, target, level=True):
    """Move a camera and point it at something, as in `camera`."""
    eye, target = Vector(eye), Vector(target)
    way = target - eye
    view.data.shift_y, view.data.dof.focus_distance = 0, way.length
    if level:
        view.data.shift_y = way.z / math.hypot(way.x, way.y) * view.data.lens / view.data.sensor_width
        way = Vector((way.x, way.y, 0))
    view.location, view.rotation_euler = eye, way.to_track_quat("-Z", "Y").to_euler()


def expose(grey=0.18, look="AgX - Medium High Contrast", kelvin=None):
    """Measure a small render and set the exposure so that its average lands on `grey`.

    `kelvin` is the colour of light that shall look white: leave it out by day, and use about 4000
    in a room with warm lamps, where the picture otherwise turns orange.
    """
    scene, render = bpy.context.scene, bpy.context.scene.render
    scene.view_settings.view_transform, scene.view_settings.look = "AgX", look
    scene.view_settings.use_white_balance = kelvin is not None
    if kelvin:
        scene.view_settings.white_balance_temperature = kelvin
    kept = render.resolution_percentage, scene.cycles.samples, render.image_settings.file_format
    render.resolution_percentage = max(1, round(12800 / max(render.resolution_x, render.resolution_y)))
    scene.cycles.samples, render.image_settings.file_format = 32, "OPEN_EXR"
    with tempfile.TemporaryDirectory() as folder:
        render.filepath = str(Path(folder, "light.exr"))
        bpy.ops.render.render(write_still=True)
        seen = bpy.data.images.load(render.filepath)
        values = list(seen.pixels)
        bpy.data.images.remove(seen)
    render.resolution_percentage, scene.cycles.samples, render.image_settings.file_format = kept
    light = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in zip(values[0::4], values[1::4], values[2::4])]
    average = math.exp(sum(math.log(max(value, 1e-5)) for value in light) / len(light))
    scene.view_settings.exposure = math.log2(grey / average)
    return scene.view_settings.exposure


def picture(path, percent=100, samples=None):
    """Render the active camera to a file, at a percentage of its full size."""
    scene = bpy.context.scene
    if samples:
        scene.cycles.samples = samples
    scene.render.image_settings.file_format = {".jpg": "JPEG", ".exr": "OPEN_EXR"}.get(Path(path).suffix, "PNG")
    scene.render.resolution_percentage, scene.render.filepath = percent, str(Path(path).resolve())
    bpy.ops.render.render(write_still=True)


def clip(folder, place, seconds=8, fps=24, percent=100, samples=None, level=True):
    """Render a camera move as numbered pictures, with the blur of a real shutter.

    `place(share)` returns the eye and the target for a share of the clip from 0 to 1. Pictures that
    exist are skipped, so an interrupted render continues where it stopped. frames.py makes the MP4.
    """
    view, count = bpy.context.scene.camera, round(seconds * fps)
    turn = None
    for frame in range(count):
        aim(view, *place(frame / max(1, count - 1)), level=level)
        if turn:
            view.rotation_euler.make_compatible(turn)  # otherwise the camera may spin once around
        turn = view.rotation_euler.copy()
        view.keyframe_insert("location", frame=frame)
        view.keyframe_insert("rotation_euler", frame=frame)
        view.data.keyframe_insert("shift_y", frame=frame)
        view.data.keyframe_insert("dof.focus_distance", frame=frame)
    _film(folder, count, fps, percent, samples)


def turntable(folder, items, centre=(0, 0, 0), seconds=8, fps=24, percent=100, samples=None):
    """One turn of the model while camera, lamps, and paper stand still. The clip can repeat: the next
    picture after the last one is the first."""
    hub, count = bpy.data.objects.new("turntable", None), round(seconds * fps)
    bpy.context.scene.collection.objects.link(hub)
    hub.location = centre
    bpy.context.view_layer.update()
    for item in items:
        item.parent, item.matrix_parent_inverse = hub, hub.matrix_world.inverted()
    for frame in range(-1, count + 1):  # one more on each side, for the blur of the first and the last
        hub.rotation_euler[2] = 2 * math.pi * frame / count
        hub.keyframe_insert("rotation_euler", frame=frame)
    _film(folder, count, fps, percent, samples)


def _film(folder, count, fps, percent, samples):
    scene, render = bpy.context.scene, bpy.context.scene.render
    scene.frame_start, scene.frame_end, render.fps = 0, count - 1, fps
    render.use_motion_blur, render.motion_blur_shutter = True, 0.5
    render.use_persistent_data, render.use_overwrite, render.use_placeholder = True, False, False
    render.image_settings.file_format, render.resolution_percentage = "PNG", percent
    render.filepath = str(Path(folder).resolve() / "####.png")
    if samples:
        scene.cycles.samples = samples
    bpy.ops.render.render(animation=True)


def ease(share):
    """Start and stop softly: 0 to 1, without a jerk at either end."""
    return share * share * (3 - 2 * share)


# Form -----------------------------------------------------------------------------------------


def add(name, mesh, material=None, bevel=0.0):
    """Link a mesh as an object, with a small rounded edge that catches the light. The object gets a
    random number of its own, always the same for the same name, from which `surface` takes its tone."""
    item = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(item)
    if mesh.polygons and "piece" not in mesh.attributes:
        own = random.Random(item.name).uniform(0.001, 1)
        mesh.attributes.new("piece", "FLOAT", "FACE").data.foreach_set("value", [own] * len(mesh.polygons))
    if material:
        mesh.materials.append(material)
    if bevel:
        edge = item.modifiers.new("edge", "BEVEL")
        edge.width, edge.segments, edge.angle_limit = bevel, 2, math.radians(40)
        edge.harden_normals = True
        mesh.shade_smooth()
    return item


def box(name, low, high, material=None, bevel=0.004):
    """A closed box between two corners."""
    low, high = Vector(low), Vector(high)
    form, mesh = bmesh.new(), bpy.data.meshes.new(name)
    place = Matrix.Translation((low + high) / 2) @ Matrix.Diagonal((*(high - low), 1))
    bmesh.ops.create_cube(form, size=1, matrix=place)
    form.to_mesh(mesh)
    form.free()
    return add(name, mesh, material, bevel)


def pieces(name, low, high, size, gap, material=None, bevel=0.002, axes=(0, 1), uneven=0.0008, seed=1, laid="grid"):
    """Fill a box with separate planks, slabs, or panels. Open joints and small height errors are
    what make a floor or a facade look laid instead of printed. `laid` says how the rows lie: "grid" for
    tiles and slabs; "bricks" moves every second row by half a piece; "planks" begins each row with
    another length, as a carpenter does, so that no joint goes on in the next row."""
    if laid not in ("grid", "bricks", "planks"):
        raise ValueError(f"laid has to be grid, bricks, or planks, not {laid!r}")
    chance, own, items = random.Random(seed), random.Random(f"{name} {seed}"), []
    third, run = 3 - sum(axes), int(size[1] > size[0])  # a row runs along the longer side of a piece
    counts = [max(1, round((high[axis] - low[axis] + gap) / (length + gap))) for axis, length in zip(axes, size)]
    steps = [(high[axis] - low[axis] + gap) / count for axis, count in zip(axes, counts)]
    share = 0.0
    for row in range(counts[1 - run]):
        if laid == "bricks":
            share = 0.5 * (row % 2)
        elif laid == "planks":
            before = share
            while abs(share - before) < 0.2:
                share = own.uniform(0.2, 0.8)
        ends = [0, *(share + place for place in range(counts[run])), counts[run]] if share else range(counts[run] + 1)
        for place, reach in enumerate(zip(ends, ends[1:])):
            one, two = list(low), list(high)
            for axis, step, (begin, end) in ((axes[run], steps[run], reach), (axes[1 - run], steps[1 - run], (row, row + 1))):
                one[axis], two[axis] = low[axis] + begin * step, low[axis] + end * step - gap
            two[third] += chance.uniform(-uneven, uneven)
            items.append(box(f"{name}.{row}.{place}", one, two, material, bevel))
    return items


def around(name, low, high, hole, material=None, bevel=0.004, axes=(0, 1)):
    """A box with an opening right through it, as four boxes: a wall with a window, a lawn with a pool.
    `hole` = (a1, a2, b1, b2) along the two `axes`; a wall that faces the front has axes (0, 2)."""
    (first, second), (a1, a2, b1, b2), items = axes, hole, []
    sides = ((low[first], a1, low[second], high[second]), (a2, high[first], low[second], high[second]), (a1, a2, low[second], b1), (a1, a2, b2, high[second]))
    for index, (from_a, to_a, from_b, to_b) in enumerate(sides):
        one, two = list(low), list(high)
        one[first], two[first], one[second], two[second] = from_a, to_a, from_b, to_b
        if min(to_a - from_a, to_b - from_b) > 1e-6:
            items.append(box(f"{name}.{index}", one, two, material, bevel))
    return items


def turned(name, outline, material=None, at=(0, 0, 0), sides=48, step=0.1):
    """A round thing from half of its outline, as on a lathe: pot, vase, bowl, cup, lamp shade, column.

    `outline` lists (radius, height). Start at the bottom centre, go up the outside, over the rim, and
    down the inside: the rim then has a real thickness, which is what makes a pot look like a pot.
    Parts longer than `step` metres are divided: `corner_light` stores light only where a corner is.
    """
    form, last, line = bmesh.new(), None, [outline[0]]
    for before, after in zip(outline, outline[1:]):
        cuts = max(1, math.ceil(math.dist(before, after) / step))
        line += [tuple(one + (two - one) * cut / cuts for one, two in zip(before, after)) for cut in range(1, cuts + 1)]
    for radius, height in line:
        ring = [form.verts.new((radius * math.cos(turn), radius * math.sin(turn), height)) for turn in (2 * math.pi * side / sides for side in range(sides if radius > 1e-6 else 1))]
        for side in range(sides if last else 0):
            after = side + 1
            corners = last[side % len(last)], last[after % len(last)], ring[after % len(ring)], ring[side % len(ring)]
            form.faces.new(list(dict.fromkeys(corners)))  # three corners at the axis
        last = ring
    bmesh.ops.recalc_face_normals(form, faces=form.faces)
    mesh = bpy.data.meshes.new(name)
    form.to_mesh(mesh)
    form.free()
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(40))
    item = add(name, mesh, material)
    item.location = at
    return item


def pipe(name, points, radius, material=None, bend=0.05, sides=12):
    """A tube along some points, with a real radius in every bend: handle, railing, chair, ladder, cable."""
    points = [Vector(point) for point in points]
    line = [points[0]]
    for before, corner, after in zip(points, points[1:], points[2:]):
        start, end = (corner + (other - corner).normalized() * min(bend, (other - corner).length / 2) for other in (before, after))
        line += [start.lerp(corner, step / 6).lerp(corner.lerp(end, step / 6), step / 6) for step in range(7)]
    line.append(points[-1])
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.use_fill_caps = "3D", radius, max(0, sides // 2 - 2), True
    spline = curve.splines.new("POLY")
    spline.points.add(len(line) - 1)
    for spot, place in zip(spline.points, line):
        spot.co = (*place, 1)
    holder = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(holder)
    bpy.context.view_layer.update()
    mesh = _solid(holder)
    bpy.data.objects.remove(holder)
    bpy.data.curves.remove(curve)
    form = bmesh.new()
    form.from_mesh(mesh)
    bmesh.ops.remove_doubles(form, verts=form.verts, dist=1e-6)  # the caps come as separate pieces
    form.to_mesh(mesh)
    form.free()
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(40))
    return add(name, mesh, material)


def cushion(name, low, high, material=None, crown=0.025, edge=0.04, seed=1, fine=5):
    """A soft block for seats, pillows, and mattresses: round edges, fuller in the middle, never flat.
    `fine` is the number of cuts on each side of the middle: 5 for a photo, 2 for a browser."""
    low, high = Vector(low), Vector(high)
    centre, half = (low + high) / 2, (high - low) / 2
    edge = min(edge, *(0.9 * size for size in half))
    lines = []  # where the grid is cut along each axis: evenly inside, and at even angles around the edge
    for size in half:
        rim = [size - edge + edge * math.tan(math.radians(turn)) for turn in (22.5, 45)]
        lines.append([-cut for cut in reversed(rim)] + [(size - edge) * step / fine for step in range(-fine, fine + 1)] + rim)
    form, spots = bmesh.new(), {}

    def corner(place):
        key = tuple(round(value, 6) for value in place)
        if key not in spots:
            share = [value / size for value, size in zip(place, half)]
            flat = Vector(max(-size + edge, min(size - edge, value)) for value, size in zip(place, half))
            out = Vector(place) - flat
            for axis in range(3):
                if abs(share[axis]) > 0.9999:
                    one, two = (share[other] for other in range(3) if other != axis)
                    fold = noise.noise(Vector(place) * 5 + Vector((seed * 7.3, 0, 0)))
                    flat[axis] += share[axis] * crown * (1 + 0.4 * fold) * (1 - one * one) * (1 - two * two)
            spots[key] = form.verts.new(centre + flat + out.normalized() * edge)
        return spots[key]

    for axis in range(3):
        one, two = (other for other in range(3) if other != axis)
        for side in (-half[axis], half[axis]):
            for a1, a2 in zip(lines[one], lines[one][1:]):
                for b1, b2 in zip(lines[two], lines[two][1:]):
                    corners = [[0.0] * 3 for _ in range(4)]
                    for place, a, b in zip(corners, (a1, a2, a2, a1), (b1, b1, b2, b2)):
                        place[axis], place[one], place[two] = side, a, b
                    form.faces.new([corner(place) for place in corners])
    bmesh.ops.recalc_face_normals(form, faces=form.faces)
    mesh = bpy.data.meshes.new(name)
    form.to_mesh(mesh)
    form.free()
    mesh.shade_smooth()
    return add(name, mesh, material)


# Surfaces -------------------------------------------------------------------------------------


def _tree(owner):
    if not owner.node_tree:
        owner.use_nodes = True  # needed before Blender 5
    owner.node_tree.nodes.clear()
    return owner.node_tree


def _material(name, **values):
    material = bpy.data.materials.new(name)
    tree = _tree(material)
    shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
    tree.links.new(shader.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    for key, value in values.items():
        shader.inputs[key.replace("_", " ")].default_value = value
    return material, tree, shader


def _thin(through):
    """A thin sheet that lets this share of the light through. Cycles sends half of the light below the
    surface to each side; what goes beyond that has to be pushed forward."""
    return {"Thin_Wall": True, "Subsurface_Weight": min(1, 2 * through), "Subsurface_Anisotropy": max(0, 2 * through - 1)}


def plain(name, colour, rough=0.7, metal=0.0):
    """One constant colour and gloss: for the grey picture, for a maquette, and for export to the web."""
    return _material(name, Base_Color=(*colour, 1), Roughness=rough, Metallic=metal)[0]


def surface(name, colour, rough=(0.55, 0.8), vary=0.08, grain=0.004, bump=0.0003, stretch=(1, 1, 1), dirt=0.0, metal=0.0, through=0.0):
    """A procedural surface whose colour and gloss are never the same twice.

    `rough` is the range of the gloss, `vary` how much lightness differs between and inside pieces,
    `grain` and `bump` the size and depth of the fine relief in metres, `stretch` pulls the pattern
    along an axis (wood along X: (0.04, 1, 1)), `dirt` is the height of the splash zone above ground.
    `through` is the share of the light that passes a thin sheet: about 0.6 for a curtain, which
    otherwise turns black in front of a lit room.
    """
    cloth = {"Specular_IOR_Level": 0.1, **_thin(through)} if through else {}
    material, tree, shader = _material(name, Metallic=metal, **cloth)
    link, new = tree.links.new, tree.nodes.new
    where, item, stored = new("ShaderNodeTexCoord"), new("ShaderNodeObjectInfo"), new("ShaderNodeAttribute")
    stored.attribute_name = "piece"  # it survives `joined`; the random number of an object does not
    absent, own = new("ShaderNodeMath"), new("ShaderNodeMath")
    absent.operation, absent.inputs[1].default_value, own.operation = "LESS_THAN", 1e-6, "MULTIPLY_ADD"
    link(stored.outputs["Fac"], absent.inputs[0])
    link(item.outputs["Random"], own.inputs[0])
    link(absent.outputs[0], own.inputs[1])
    link(stored.outputs["Fac"], own.inputs[2])
    shifted = new("ShaderNodeVectorMath")
    shifted.operation = "MULTIPLY_ADD"
    shifted.inputs[1].default_value = stretch
    link(where.outputs["Object"], shifted.inputs[0])
    apart = new("ShaderNodeMath")
    apart.operation, apart.inputs[1].default_value = "MULTIPLY", 50.0
    link(own.outputs[0], apart.inputs[0])
    link(apart.outputs[0], shifted.inputs[2])

    def pattern(size, low, high, detail=6.0):
        noise, scaled = new("ShaderNodeTexNoise"), new("ShaderNodeMapRange")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 1 / size, detail
        scaled.inputs["From Min"].default_value, scaled.inputs["From Max"].default_value = 0.3, 0.7
        scaled.inputs["To Min"].default_value, scaled.inputs["To Max"].default_value = low, high
        link(shifted.outputs[0], noise.inputs["Vector"])
        link(noise.outputs[0], scaled.inputs["Value"])
        return scaled.outputs[0]

    tone, single = new("ShaderNodeHueSaturation"), new("ShaderNodeMath")
    tone.inputs["Color"].default_value = (*colour, 1)
    single.operation = "MULTIPLY_ADD"
    link(own.outputs[0], single.inputs[0])
    single.inputs[1].default_value = vary
    link(pattern(0.6 if min(stretch) == 1 else 0.02, 1 - 1.5 * vary, 1 + 0.5 * vary), single.inputs[2])
    link(single.outputs[0], tone.inputs["Value"])
    paint = tone.outputs[0]
    if dirt:
        spot, height, zone = new("ShaderNodeNewGeometry"), new("ShaderNodeSeparateXYZ"), new("ShaderNodeMapRange")
        link(spot.outputs["Position"], height.inputs[0])
        link(height.outputs["Z"], zone.inputs["Value"])
        zone.inputs["From Min"].default_value, zone.inputs["From Max"].default_value = 0.0, dirt
        zone.inputs["To Min"].default_value, zone.inputs["To Max"].default_value = 0.75, 0.0
        patch, stain = new("ShaderNodeMath"), new("ShaderNodeMix")
        patch.operation = "MULTIPLY"
        link(zone.outputs[0], patch.inputs[0])
        link(pattern(0.12, 0.2, 1.0), patch.inputs[1])
        stain.data_type = "RGBA"
        link(patch.outputs[0], stain.inputs["Factor"])
        link(paint, stain.inputs[6])
        stain.inputs[7].default_value = (*(0.35 * part for part in colour), 1)
        paint = stain.outputs[2]
    link(paint, shader.inputs["Base Color"])
    link(pattern(0.15, *rough), shader.inputs["Roughness"])
    if bump:
        relief = new("ShaderNodeBump")
        relief.inputs["Distance"].default_value = bump
        link(pattern(grain, 0, 1, 3.0), relief.inputs["Height"])
        link(relief.outputs[0], shader.inputs["Normal"])
    return material


def photo_surface(name, colour, roughness, normal, strength=1.0):
    """A surface from three photo textures. Give the mesh true-size UVs with `uv_metres`."""
    material, tree, shader = _material(name)
    for file, socket in ((colour, "Base Color"), (roughness, "Roughness"), (normal, "Normal")):
        image = tree.nodes.new("ShaderNodeTexImage")
        image.image = bpy.data.images.load(str(Path(file).resolve()), check_existing=True)
        if socket != "Base Color":
            image.image.colorspace_settings.name = "Non-Color"
        if socket == "Normal":
            bent = tree.nodes.new("ShaderNodeNormalMap")
            bent.inputs["Strength"].default_value = strength
            tree.links.new(image.outputs[0], bent.inputs["Color"])
            image = bent
        tree.links.new(image.outputs[0], shader.inputs[socket])
    return material


def uv_metres(item, width):
    """Lay textures at true size: a texture that shows `width` metres repeats every `width` metres."""
    mesh = item.data
    layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
    for face in mesh.polygons:
        side = max(range(3), key=lambda axis: abs(face.normal[axis]))
        across, up = {0: (1, 2), 1: (0, 2), 2: (0, 1)}[side]
        for loop in face.loop_indices:
            spot = item.matrix_world @ mesh.vertices[mesh.loops[loop].vertex_index].co
            layer.data[loop].uv = spot[across] / width, spot[up] / width


def glass(name="glass", tint=(0.93, 0.97, 0.95)):
    """Window glass on a single flat sheet: reflects at a flat angle, lets the light into the room."""
    return _material(name, Base_Color=(*tint, 1), Roughness=0.0, IOR=1.5, Transmission_Weight=1.0, Thin_Wall=True)[0]


WAVES = ((3.1, 1.7, 0.5, 0), (7.3, -5.1, 0.3, 0), (-1.3, 3.7, 0.5, 1), (4.3, 8.1, 0.3, 1))


def water(name="water", slope=0.012):
    """The surface of a pool on one flat sheet: from above clear, at a flat angle a mirror.

    `slope` is how much the surface tilts: 0.012 without wind, 0.05 in a light breeze. The four waves
    are the ones of `water` in web_kit.js, so photo and browser show the same ripples. They move with
    the frames of a clip. The sheet does not bend light: build the basin at three quarters of its
    depth, and paint its tiles in the colour that the water shall have.
    """
    material = bpy.data.materials.new(name)
    tree = _tree(material)
    link, new = tree.links.new, tree.nodes.new

    def math_(kind, *values):
        node = new("ShaderNodeMath")
        node.operation = kind
        for socket, value in zip(node.inputs, values):
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                link(value, socket)
        return node.outputs[0]

    where, seconds = new("ShaderNodeNewGeometry"), new("ShaderNodeValue")
    clock = seconds.outputs[0].driver_add("default_value").driver
    clock.type, clock.expression = "SCRIPTED", "frame / rate"
    rate = clock.variables.new()
    rate.name, rate.type = "rate", "SINGLE_PROP"
    rate.targets[0].id_type, rate.targets[0].id, rate.targets[0].data_path = "SCENE", bpy.context.scene, "render.fps"
    tilt = [0.0, 0.0]
    for x, z, weight, way in WAVES:  # z of the browser is -y here
        along = new("ShaderNodeVectorMath")
        along.operation, along.inputs[1].default_value = "DOT_PRODUCT", (x, -z, 0)
        link(where.outputs["Position"], along.inputs[0])
        phase = math_("ADD", along.outputs["Value"], math_("MULTIPLY", seconds.outputs[0], math.sqrt(9.81 * math.hypot(x, z))))
        tilt[way] = math_("ADD", tilt[way], math_("MULTIPLY", math_("COSINE" if way else "SINE", phase), weight * slope))
    bent, normal = new("ShaderNodeCombineXYZ"), new("ShaderNodeVectorMath")
    normal.operation, bent.inputs[2].default_value = "NORMALIZE", 1
    link(math_("MULTIPLY", tilt[0], -1), bent.inputs[0])
    link(tilt[1], bent.inputs[1])
    link(bent.outputs[0], normal.inputs[0])
    share, clear, mirror, both = (new(kind) for kind in ("ShaderNodeFresnel", "ShaderNodeBsdfTransparent", "ShaderNodeBsdfAnisotropic", "ShaderNodeMixShader"))
    link(math_("ADD", 1.333, math_("MULTIPLY", where.outputs["Backfacing"], 0.75 - 1.333)), share.inputs["IOR"])  # seen from below, too, as from the air
    mirror.inputs["Color"].default_value, mirror.inputs["Roughness"].default_value = (1, 1, 1, 1), 0
    link(normal.outputs[0], share.inputs["Normal"])
    link(normal.outputs[0], mirror.inputs["Normal"])
    for source, socket in ((share, both.inputs[0]), (clear, both.inputs[1]), (mirror, both.inputs[2])):
        link(source.outputs[0], socket)
    link(both.outputs[0], new("ShaderNodeOutputMaterial").inputs["Surface"])
    return material


def lamp(name, colour=(1.0, 0.62, 0.32), strength=30.0):
    return _material(name, Base_Color=(0, 0, 0, 1), Emission_Color=(*colour, 1), Emission_Strength=strength)[0]


# Plants ---------------------------------------------------------------------------------------


def leaf_picture(path, size=512, twigs=9, leaves=7, seed=3, long=(0.085, 0.135), wide=0.25, colour=(0.145, 0.22, 0.057)):
    """Paint a small branch with separate leaves on a transparent background, for use when no scanned
    leaf is at hand. On a card of 0.5 m one leaf is about 6 cm long. Give every kind of plant its own
    shape and green: `long` and `wide` are shares of the card and of the length of a leaf. A real leaf
    mirrors about a tenth of the green light and lets another tenth through: `colour` holds both."""
    import numpy as np

    chance = random.Random(seed)
    image = np.zeros((size, size, 4), np.float32)
    image[..., :3] = [0.8 * part for part in colour]  # under the transparent parts, so edges do not turn white
    y, x = np.mgrid[0:size, 0:size] / size

    def line(at, angle, length, wide):
        u = (x - at[0]) * math.sin(angle) + (y - at[1]) * math.cos(angle)
        v = (x - at[0]) * math.cos(angle) - (y - at[1]) * math.sin(angle)
        image[(u > 0) & (u < length) & (np.abs(v) < wide * (1 - 0.6 * u / length))] = (0.06, 0.04, 0.02, 1)

    def leaf(at, angle, length, shade, yellow):
        u = ((x - at[0]) * math.sin(angle) + (y - at[1]) * math.cos(angle)) / length
        v = ((x - at[0]) * math.cos(angle) - (y - at[1]) * math.sin(angle)) / length
        inside = (u > 0) & (u < 1) & (np.abs(v) < wide * np.sin(np.pi * np.clip(u, 0, 1) ** 0.75))
        light = shade * (0.9 + 0.15 * np.sign(v) * (0.5 - u) + 0.5 * np.exp(-((v * 40) ** 2)))
        for band, value in enumerate((colour[0] + 0.05 * yellow, *colour[1:])):
            image[..., band][inside] = (value * light)[inside]
        image[..., 3][inside] = 1

    line((0.5, 0), 0, 0.9, 0.006)
    for twig in range(twigs):
        up, side = 0.14 + 0.72 * twig / (twigs - 1), 1 if twig % 2 else -1
        angle, length = side * chance.uniform(0.7, 1.15), chance.uniform(0.26, 0.4) * (1.1 - 0.6 * up)
        line((0.5, up), angle, length, 0.003)
        for index in range(leaves):
            along = (index + 1) / leaves * length
            at = 0.5 + math.sin(angle) * along, up + math.cos(angle) * along
            turn = angle + (0 if index == leaves - 1 else (1 if index % 2 else -1) * chance.uniform(0.5, 1.1))
            leaf(at, turn, chance.uniform(*long), chance.uniform(0.7, 1.3), chance.random() ** 3)
    saved = bpy.data.images.new("leaf", size, size, alpha=True)
    linear = image[..., :3]
    image[..., :3] = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    saved.pixels.foreach_set(image.ravel())
    saved.file_format, saved.filepath_raw = "PNG", str(Path(path).resolve())
    saved.save()
    return path


def foliage(name, file, tint=1.0, through=0.5):
    """A cut-out leaf that lets half of the light through, so a crown glows when the sun is behind it."""
    material, tree, shader = _material(name, Roughness=0.55, Specular_IOR_Level=0.25, **_thin(through))
    image, tone = (tree.nodes.new(kind) for kind in ("ShaderNodeTexImage", "ShaderNodeHueSaturation"))
    image.image = bpy.data.images.load(str(Path(file).resolve()), check_existing=True)
    tone.inputs["Value"].default_value = tint
    tree.links.new(image.outputs["Color"], tone.inputs["Color"])
    tree.links.new(tone.outputs[0], shader.inputs["Base Color"])
    tree.links.new(image.outputs["Alpha"], shader.inputs["Alpha"])
    return material


def tree(name, height, bark, leaf, seed=1, trunk=0.35, card=0.5, spread=0.75, cards=2, rounded=0.5, levels=4, simple=False):
    """A tree from tapered branches with leaf cards on the outer twigs. Make three with other seeds.

    `rounded` turns the light on the leaves towards that of one round crown: 0 for path tracing up
    close, about 0.7 for a web scene, where single cards otherwise flicker between light and dark. Three
    `levels` of branches are enough for a shrub. `simple` makes flat cards and uses a quarter of the
    triangles for the wood, for a web scene or a tree in the distance.
    """
    chance = random.Random(seed)
    wood, twigs = bmesh.new(), []

    def branch(point, way, length, radius, depth):
        sides, steps = ((8, 5, 3, 3) if simple else (10, 7, 5, 4))[depth], ((7, 4, 3, 1) if simple else (7, 5, 4, 3))[depth]
        ring = None
        for step in range(steps + 1):
            along = step / steps
            across = way.orthogonal().normalized()
            other = way.cross(across)
            wide = radius * (1 - 0.72 * along)
            spots = [point + (across * math.cos(turn) + other * math.sin(turn)) * wide for turn in (2 * math.pi * side / sides for side in range(sides))]
            fresh = [wood.verts.new(spot) for spot in spots]
            for side in range(sides if ring else 0):
                wood.faces.new((ring[side], ring[(side + 1) % sides], fresh[(side + 1) % sides], fresh[side]))
            ring = fresh
            if depth == levels - 1 and step:
                twigs.append((point.copy(), way.copy()))
            if depth < levels - 1 and along >= (trunk if depth == 0 else 0.25):
                for _ in range(2 if depth else 3):
                    turn = chance.uniform(0, 2 * math.pi)
                    out = (across * math.cos(turn) + other * math.sin(turn)) * chance.uniform(0.7, 1.2) * spread + way * chance.uniform(0.5, 0.9)
                    branch(point.copy(), out.normalized(), length * chance.uniform(0.42, 0.62) * (1.2 - 0.6 * along), wide * 0.55, depth + 1)
            bend = Vector((chance.gauss(0, 0.12), chance.gauss(0, 0.12), chance.gauss((0.05, 0.05, 0, -0.06)[depth], 0.06)))
            way = (way + bend).normalized()
            point = point + way * (length / steps)

    branch(Vector((0, 0, -0.05)), Vector((0, 0, 1)), height * 0.78, height * 0.022, 0)
    body = bpy.data.meshes.new(f"{name} wood")
    wood.to_mesh(body)
    wood.free()
    body.shade_smooth()

    centre = sum((spot for spot, _ in twigs), Vector()) / len(twigs)
    spots, faces, uvs, normals = [], [], [], []
    for spot, way in twigs:
        for _ in range(cards):
            grow = (way + Vector((chance.gauss(0, 0.6), chance.gauss(0, 0.6), chance.gauss(0.1, 0.45)))).normalized()
            across = grow.cross(Vector((chance.gauss(0, 1), chance.gauss(0, 1), chance.gauss(0, 1)))).normalized()
            size, bend = card * chance.uniform(0.7, 1.25), grow.cross(across) * 0.18
            first, flat = len(spots), across.cross(grow - bend).normalized()
            inside = flat.dot(spot + grow * size / 2 - centre) < 0
            if inside:  # a leaf looks out of the crown. With its normal behind the face it would be rendered black
                flat.negate()
            for up, sag in ((0, 0), (1, 1)) if simple else ((0, 0), (0.5, 0.3), (1, 1)):  # a bent leaf, not a flat board
                for side in (-0.5, 0.5):
                    spots.append(spot + (grow * up + across * side - bend * sag) * size)
                    uvs.append((side + 0.5, up))
                    away = (spots[-1] - centre).normalized()
                    away -= flat * min(0, away.dot(flat))
                    normals.append((away * rounded + flat * (1.01 - rounded)).normalized())
            faces += [(low + 2, low + 3, low + 1, low) if inside else (low, low + 1, low + 3, low + 2) for low in range(first, len(spots) - 2, 2)]
    crown = bpy.data.meshes.new(f"{name} leaves")
    crown.from_pydata(spots, [], faces)
    layer = crown.uv_layers.new(name="UVMap")
    for loop in crown.loops:
        layer.data[loop.index].uv = uvs[loop.vertex_index]
    crown.shade_smooth()
    crown.normals_split_custom_set_from_vertices(normals)
    return add(f"{name} wood", body, bark), add(f"{name} leaves", crown, leaf)


def tuft(name, material, blades=11, height=0.045, radius=0.05, seed=1):
    """One tuft of grass: bent blades of five corners each, to be repeated with `scatter`."""
    chance, spots, faces = random.Random(seed), [], []
    for _ in range(blades):
        turn, far = chance.uniform(0, 2 * math.pi), radius * math.sqrt(chance.random())
        root = Vector((math.cos(turn) * far, math.sin(turn) * far, 0))
        lean = Vector((chance.gauss(0, 0.45), chance.gauss(0, 0.45), 0))
        side = Vector((math.cos(turn), math.sin(turn), 0)) * chance.uniform(0.0011, 0.002)
        tall, first = height * chance.uniform(0.6, 1.25), len(spots)
        middle = root + Vector((0, 0, 0.55 * tall)) + lean * tall * 0.3
        spots += [root - side, root + side, middle - side * 0.8, middle + side * 0.8, root + Vector((0, 0, tall)) + lean * tall]
        faces += [(first, first + 1, first + 3, first + 2), (first + 2, first + 3, first + 4)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(spots, [], faces)
    mesh.shade_smooth()
    return add(name, mesh, material)


def footprints(items, grow=0.01):
    """The rectangle (x1, x2, y1, y2) under every object, for `avoid` in `scatter`. One for each stepping
    stone, instead of one for the whole path, lets the grass grow in the gaps."""
    bpy.context.view_layer.update()
    corners = [[item.matrix_world @ Vector(corner) for corner in item.bound_box] for item in items]
    return [tuple(round(edge(spot[axis] for spot in spots) + sign * grow, 4) for axis in (0, 1) for edge, sign in ((min, -1), (max, 1))) for spots in corners]


def scatter(child, area, count, avoid=(), scale=(0.7, 1.3), ground=0.0, seed=1, near=None):
    """Repeat one object over a rectangle (x1, x2, y1, y2), each copy with its own turn and size.

    `avoid` lists rectangles that stay empty; `footprints` makes them. `near` = (x, y, distance) puts more copies close to the
    camera, where they are seen. The copies share one mesh, so ten thousand cost little memory.
    """
    chance, spots, faces = random.Random(seed), [], []
    if "piece" in child.data.attributes:
        child.data.attributes.remove(child.data.attributes["piece"])  # each copy gets its own tone instead
    while len(faces) < count:
        x, y = chance.uniform(area[0], area[1]), chance.uniform(area[2], area[3])
        if any(a <= x <= b and c <= y <= d for a, b, c, d in avoid):
            continue
        if near and chance.random() > (near[2] / max(near[2], math.hypot(x - near[0], y - near[1]))) ** 1.5:
            continue
        half, turn, first = chance.uniform(*scale) / 2, chance.uniform(0, 2 * math.pi), len(spots)
        for corner in range(4):
            angle = turn + corner * math.pi / 2
            spots.append((x + math.cos(angle) * half * math.sqrt(2), y + math.sin(angle) * half * math.sqrt(2), ground))
        faces.append((first, first + 1, first + 2, first + 3))
    mesh = bpy.data.meshes.new(f"{child.name} places")
    mesh.from_pydata(spots, [], faces)
    places = add(f"{child.name} places", mesh)
    places.instance_type, places.use_instance_faces_scale = "FACES", True
    places.show_instancer_for_render = False
    child.parent = places
    return places


# Maquette and print ---------------------------------------------------------------------------


def _solid(item):
    """The finished shape of an object as a new mesh in world space, with its modifiers applied."""
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(item.evaluated_get(graph), depsgraph=graph)
    mesh.transform(item.matrix_world)
    return mesh


def cut_above(items, height, cap):
    """Take the building apart at a height. What stands higher disappears, and every cut wall gets a
    closed top in the `cap` material, the way an architect's model shows its section."""
    left = []
    bpy.context.view_layer.update()
    for item in items:
        levels = [(item.matrix_world @ Vector(corner)).z for corner in item.bound_box]
        if min(levels) >= height - 1e-6:
            bpy.data.objects.remove(item)
            continue
        if max(levels) > height + 1e-6:
            form, mesh = bmesh.new(), _solid(item)
            form.from_mesh(mesh)
            parts = form.verts[:] + form.edges[:] + form.faces[:]
            cut = bmesh.ops.bisect_plane(form, geom=parts, plane_co=(0, 0, height), plane_no=(0, 0, 1), clear_outer=True)
            rim = [part for part in cut["geom_cut"] if isinstance(part, bmesh.types.BMEdge)]
            mesh.materials.append(cap)
            for face in bmesh.ops.edgenet_fill(form, edges=rim)["faces"]:
                face.material_index = len(mesh.materials) - 1  # the operator ignores its own mat_nr
            form.to_mesh(mesh)
            form.free()
            item.modifiers.clear()
            item.data = mesh
            item.matrix_world = Matrix.Identity(4)
        left.append(item)
    return left


def studio(centre, width, brightness=1.0, paper=(0.55, 0.54, 0.52)):
    """A photo studio around a model: seamless paper, one large soft light, one weak light opposite."""
    centre, world = Vector(centre), bpy.data.worlds.new("studio")
    bpy.context.scene.world = world
    tree = _tree(world)
    air = tree.nodes.new("ShaderNodeBackground")
    air.inputs["Color"].default_value, air.inputs["Strength"].default_value = (*paper, 1), 0.12 * brightness
    tree.links.new(air.outputs[0], tree.nodes.new("ShaderNodeOutputWorld").inputs["Surface"])
    spots, faces, wide = [], [], 12 * width
    line = [(-wide, 0.0)] + [(4 * width + 3 * width * math.sin(turn), 3 * width * (1 - math.cos(turn))) for turn in (math.pi / 2 * step / 16 for step in range(17))] + [(7 * width, wide)]
    for index, (y, z) in enumerate(line):
        spots += [centre + Vector((-wide, y, z)), centre + Vector((wide, y, z))]
        if index:
            faces.append((2 * index - 2, 2 * index - 1, 2 * index + 1, 2 * index))
    sweep = bpy.data.meshes.new("paper")
    sweep.from_pydata(spots, [], faces)
    sweep.shade_smooth()
    add("paper", sweep, plain("paper", paper, 0.95))
    for name, place, size, power in (("key", (-1.3, -0.9, 1.5), 1.1, 1.0), ("fill", (1.6, -1.0, 0.8), 1.6, 0.12)):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        bpy.context.scene.collection.objects.link(light)
        light.location = centre + Vector(place) * width
        light.rotation_euler = (centre - light.location).to_track_quat("-Z", "Y").to_euler()
        light.data.size, light.data.energy = size * width, 60 * power * brightness * width**2


def print_report(items, scale, thinnest=1.0):
    """What a printer would refuse at 1:`scale`: open meshes, and walls below `thinnest` millimetres."""
    report = []
    for item in items:
        form, mesh = bmesh.new(), _solid(item)
        form.from_mesh(mesh)
        bmesh.ops.remove_doubles(form, verts=form.verts, dist=1e-6)
        bmesh.ops.triangulate(form, faces=form.faces)  # the middle of a curved face lies beside its surface
        still, wall = BVHTree.FromBMesh(form), math.inf
        for face in form.faces:
            hit = still.ray_cast(face.calc_center_median() - face.normal * 1e-5, -face.normal)
            if hit[0]:
                wall = min(wall, hit[3])
        gaps = sum(not edge.is_manifold for edge in form.edges)
        thin = round(1000 * wall / scale, 2)
        report.append({"part": item.name, "open_edges": gaps, "thinnest_mm": thin, "ok": not gaps and thin >= thinnest})
        form.free()
        bpy.data.meshes.remove(mesh)
    return report


def export_print(path, items, scale):
    """Write the parts as one STL in millimetres at 1:`scale`."""
    _select(items)
    bpy.ops.wm.stl_export(filepath=str(Path(path).resolve()), export_selected_objects=True, global_scale=1000 / scale, apply_modifiers=True)


# Web scene and game ---------------------------------------------------------------------------


def _select(items):
    for item in bpy.context.view_layer.objects:
        item.select_set(False)
    for item in items:
        item.select_set(True)
    bpy.context.view_layer.objects.active = items[0]


def joined(items, name):
    """One object from many, so that the browser draws it in one call per material. Hides the parts."""
    copies = [add(item.name, _solid(item)) for item in items]
    for item in items:
        item.hide_render = True
    _select(copies)
    if len(copies) > 1:
        bpy.ops.object.join()
    whole = bpy.context.view_layer.objects.active
    whole.name = whole.data.name = name
    if whole.data.uv_layers:  # nobody is marked when the first part had none, and pictures then show one colour
        whole.data.uv_layers[0].active = whole.data.uv_layers[0].active_render = True
    return whole


NARROW = 0.008  # metres: a face below this is smaller than a pixel of a light map, such as a rounded edge


def _without(mesh, choose):
    """Delete the faces that `choose` picks from a bmesh. Blender stores a normal relative to the faces
    around it, so the neighbours of a deleted face would look another way: they get their normals back."""
    mesh.attributes.new("kept", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", [part for corner in mesh.corner_normals for part in corner.vector])
    form = bmesh.new()
    form.from_mesh(mesh)
    bmesh.ops.delete(form, geom=choose(form), context="FACES")
    form.to_mesh(mesh)
    form.free()
    kept = mesh.attributes["kept"]
    normals = [corner.vector.copy() for corner in kept.data]
    mesh.attributes.remove(kept)
    if normals:
        mesh.normals_split_custom_set(normals)


def split(item, boxes, name):
    """Move the faces whose middle lies in one of the boxes (low, high) into an object of their own. The
    inner sides of a room need that: people stand much closer to them than to the house, so they need
    finer pixels in a map of their own."""
    other = add(name, item.data.copy())
    within = lambda face: any(all(a < b < c for a, b, c in zip(low, face.calc_center_median(), high)) for low, high in boxes)
    _without(item.data, lambda form: [face for face in form.faces if within(face)])
    _without(other.data, lambda form: [face for face in form.faces if not within(face)])
    return other


def drop_hidden(item, gap=0.01, joint=0.002, lip=0.007):
    """Delete each face that one other face covers at less than `gap`: undersides of planks, backs of
    tiles, books side by side. Nobody sees them, but they take most of a light map. Into a joint wider than
    `joint` one does look, from the side, and without its sides it is a black line: where it opens into the
    air, the rounded edge stays, and a strip `lip` metres deep below it. Returns how many faces were hidden."""
    still, count = BVHTree.FromPolygons([corner.co for corner in item.data.vertices], [face.vertices for face in item.data.polygons]), 0

    def cover(face):
        """How far away the covering face is, and its normal, or None. It has to be the same one everywhere, or
        the wall behind tiles would go, and one looked through their joints. But the side of a plank may face two."""
        middle, covers, slim = face.calc_center_median(), None, face.calc_area() < 0.1 * max(edge.calc_length() for edge in face.edges)
        for spot in (middle, *(corner.co.lerp(middle, 0.1) for corner in face.verts)):
            near = {index: (far, normal) for place, normal, index, far in still.find_nearest_range(spot, gap) if normal.dot(face.normal) < -0.9 and (place - spot).dot(face.normal) > -1e-4}
            covers = near if covers is None or (slim and near) else {index: found for index, found in covers.items() if index in near}
            if not covers:
                return None
        return min(covers.values(), key=lambda found: found[0])

    def opens(spot, out, along):
        """Whether a joint ends in the air here, and not in the ground or in another joint."""
        return out.length > 0.1 and not any(still.ray_cast(spot, way, 0.1)[0] for way in (out.normalized(), out.normalized() + along, out.normalized() - along))

    def choose(form):
        nonlocal count
        hidden, old, gone = {face: found for face in form.faces for found in [cover(face)] if found}, set(form.verts), []
        for face, (far, against) in hidden.items():
            middle, normal, longest = face.calc_center_median(), face.normal.copy(), max(face.edges, key=lambda edge: edge.calc_length())
            along, wide = (longest.verts[0].co - longest.verts[1].co).normalized(), face.calc_area() / longest.calc_length()
            if far > joint and wide < NARROW and opens(middle - against * far / 2, normal - against * normal.dot(against), along):
                continue
            gone.append(face)
            for strip in bmesh.ops.inset_individual(form, faces=[face], thickness=min(lip, 0.45 * wide), use_even_offset=True, use_interpolate=True)["faces"] if far > joint and wide > NARROW else ():
                one, two = next([corner.co for corner in edge.verts] for edge in strip.edges if old.issuperset(edge.verts))
                along, out = (two - one).normalized(), (one + two) / 2 - middle
                if not opens((one + two) / 2 + normal * far / 2, (out - along * out.dot(along)).normalized(), along):
                    gone.append(strip)
        count = len(hidden.keys() & set(gone))
        return gone

    _without(item.data, choose)
    return count


def light_map(item, path, size=2048, samples=64, margin=None, area=None, above=0.0, sun=None):
    """Store the light that reaches a joined object in an image, on a second UV map called LightMap.

    Writes linear light without the surface colour, as EXR with the noise removed. With `area`
    = (x1, x2, y1, y2) the map is a view from above, so that grass can read the light at its root.
    Use that for a lawn only: the side of a step would get the light of its top. `above` takes the light
    that many metres higher, where the blades are: in the evening a stone of 3 cm throws 15 cm of shadow
    on the ground, but not on them.

    `sun` is the direction to the sun. A rounded edge of 4 mm is far smaller than a pixel, but where it
    faces the sun it is the brightest line of the picture. With `sun` such edges leave the map, borrow the
    light of the face beside them, and a vertex colour says how much more of the sun they catch.
    Returns the size of one pixel on the surface in metres: about 0.02 suits a house, and more
    than 0.1 loses the shadows of windows. `margin` is the free space around each piece in pixels;
    left out, it is 4 for a map of 2048 and 2 for one of 1024.
    """
    mesh, margin = item.data, margin or max(2, round(size / 512))
    beside = _beside(mesh, Vector(sun).normalized()) if sun else {}
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")  # the light map must be the second one, or the browser reads the wrong map
    if area:  # seen from above, the highest face has to be written last
        form = bmesh.new()
        form.from_mesh(mesh)
        form.faces.sort(key=lambda face: max(corner.co.z for corner in face.verts) - (face.normal.z < 0))
        form.to_mesh(mesh)
        form.free()
    layer = mesh.uv_layers.new(name="LightMap")
    mesh.uv_layers.active = layer
    if area:
        for loop in mesh.loops:
            spot = mesh.vertices[loop.vertex_index].co
            layer.data[loop.index].uv = (spot.x - area[0]) / (area[1] - area[0]), (spot.y - area[2]) / (area[3] - area[2])
        pixel = (area[1] - area[0]) / size
    else:
        _select([item])
        bpy.context.tool_settings.mesh_select_mode = False, False, True
        mesh.polygons.foreach_set("select", [face.index not in beside for face in mesh.polygons])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), margin_method="FRACTION", island_margin=margin / size, rotate_method="AXIS_ALIGNED")
        bpy.ops.object.mode_set(mode="OBJECT")
        layer, used = mesh.uv_layers["LightMap"], 0.0
        for index in beside:
            for loop in mesh.polygons[index].loop_indices:
                layer.data[loop].uv = -1, -1  # outside, or it would be drawn over the others
        mesh.calc_loop_triangles()
        wide = [part for part in mesh.loop_triangles if part.polygon_index not in beside]
        for part in wide:
            one, two, three = (layer.data[loop].uv for loop in part.loops)
            used += abs((two.x - one.x) * (three.y - one.y) - (three.x - one.x) * (two.y - one.y)) / 2
        pixel = math.sqrt(sum(part.area for part in wide) / used) / size
    image = bpy.data.images.new(f"{item.name} light", size, size, float_buffer=True)
    height = item.location.z
    item.location.z = height + above
    _bake(item, samples, image, margin=2 * margin, margin_type="EXTEND" if beside else "ADJACENT_FACES")
    item.location.z = height
    if beside:
        _edges(mesh, layer.data, beside, Vector(sun).normalized(), 1 / size)
    image.file_format, image.filepath_raw = "OPEN_EXR", str(Path(path).resolve())
    image.save()
    clean(path)
    return pixel


def _beside(mesh, sun):
    """For each face narrower than NARROW the wide face beside it that looks most towards the sun,
    as numbers. From the wide faces inwards: a rounded edge has two rows of faces, and a corner more. Pieces
    without any wide face, such as a thin bar, are left out and keep a place of their own in the map."""
    corners, touching = mesh.vertices, {}
    waiting = {face.index for face in mesh.polygons if face.area < NARROW * max((corners[a].co - corners[b].co).length for a, b in face.edge_keys)}
    source = {face.index: face.index for face in mesh.polygons if face.index not in waiting}
    for face in mesh.polygons:
        for key in face.edge_keys:
            touching.setdefault(key, []).append(face.index)
    while waiting:
        found = {}
        for index in waiting:
            near = [source[other] for key in mesh.polygons[index].edge_keys for other in touching[key] if other in source]
            if near:
                found[index] = max(near, key=lambda other: (mesh.polygons[other].normal.dot(sun), other))
        if not found:
            break
        source.update(found)
        waiting -= found.keys()
    return {index: other for index, other in source.items() if index != other}


def _edges(mesh, places, beside, sun, pixel, reach=0.1):
    """Point each narrow face at the light, and the colour, of the wide face beside it. Its vertex colours
    say how much of that light this corner gets. Red is the sun: 32 of 255 for as much, more where a rounded
    edge faces it, 0 where something within `reach` metres stands in front. Green is the part of the sky that
    is not hidden within `reach`, which gets small in a joint."""
    colours = mesh.color_attributes.new(name="Edges", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    mesh.color_attributes.render_color_index = mesh.color_attributes.active_color_index
    values, flat = [32 / 255, 1, 0, 1] * len(mesh.loops), {}
    around = [Vector((math.sqrt(share) * math.cos(2.4 * step), math.sqrt(share) * math.sin(2.4 * step), math.sqrt(1 - share))) for step in range(24) for share in [(step + 0.5) / 24]]
    still = BVHTree.FromPolygons([corner.co for corner in mesh.vertices], [face.vertices for face in mesh.polygons])
    for index, other in beside.items():
        lender = mesh.polygons[other]
        if other not in flat:  # its place in the map as a function of the place in the room
            spots = [mesh.vertices[mesh.loops[loop].vertex_index].co for loop in lender.loop_indices]
            marks = [places[loop].uv.copy() for loop in lender.loop_indices]
            along = max(range(1, len(spots)), key=lambda number: (spots[number] - spots[0]).length)
            across = max(range(1, len(spots)), key=lambda number: (spots[number] - spots[0]).cross(spots[along] - spots[0]).length)
            flat[other] = spots[0], spots[along] - spots[0], spots[across] - spots[0], marks[0], marks[along] - marks[0], marks[across] - marks[0], sum(marks, Vector((0, 0))) / len(marks)
        begin, one, two, mark, first, second, middle = flat[other]
        area, high = one.cross(two).length_squared, lender.normal.dot(sun)
        for loop in mesh.polygons[index].loop_indices:
            spot, normal = mesh.vertices[mesh.loops[loop].vertex_index].co, mesh.corner_normals[loop].vector
            way = spot - begin
            place = mark + first * ((two.length_squared * way.dot(one) - one.dot(two) * way.dot(two)) / area) + second * ((one.length_squared * way.dot(two) - one.dot(two) * way.dot(one)) / area)
            places[loop].uv = [part + max(-pixel, min(pixel, centre - part)) for part, centre in zip(place, middle)]  # one pixel inwards
            off, turn = spot + normal * 0.0005, normal.to_track_quat("Z", "Y")
            values[4 * loop + 1] = sum(not still.ray_cast(off, turn @ ray, reach)[0] for ray in around) / len(around)
            if high > 0.02:
                values[4 * loop] = 0 if still.ray_cast(off, sun, reach)[0] else min(1, max(0, normal.dot(sun)) / high * 32 / 255)
    colours.data.foreach_set("color", values)


def colour_map(item, path, size=2048, samples=4, quality=85):
    """Store the painted colours of an object on the UV map that `light_map` made. A GLB file cannot
    carry procedural surfaces: without this, every plank and slab has the same colour in a browser."""
    image = bpy.data.images.new(f"{item.name} colour", size, size)
    _bake(item, samples, image, {"COLOR"}, margin=8)
    image.file_format, image.filepath_raw = "WEBP", str(Path(path).resolve())
    image.save(quality=quality)


def _bake(item, samples, image=None, passes=frozenset({"DIRECT", "INDIRECT"}), **options):
    _select([item])
    cycles, materials = bpy.context.scene.cycles, item.data.materials
    for material in materials if image else ():
        target = material.node_tree.nodes.new("ShaderNodeTexImage")
        target.image = image
        material.node_tree.nodes.active = target  # the bake writes into the active picture of each material
    where = {"uv_layer": "LightMap", "use_clear": True} if image else {"target": "VERTEX_COLORS"}
    # Metal only mirrors, so its light and its colour would both be stored as black
    metals = [(node.inputs["Metallic"], node.inputs["Metallic"].default_value) for material in materials if material for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"]
    for much, _ in metals:
        much.default_value = 0
    kept, cycles.samples = cycles.samples, samples
    bpy.ops.object.bake(type="DIFFUSE", pass_filter=set(passes), **where, **options)
    cycles.samples = kept
    for much, value in metals:
        much.default_value = value
    for material in materials if image else ():
        material.node_tree.nodes.remove(material.node_tree.nodes.active)


def clean(path):
    """Remove the noise from an EXR picture in place. A bake is not denoised by itself."""
    kept, scene = bpy.context.window.scene, bpy.data.scenes.new("clean")
    bpy.context.window.scene = scene
    group = bpy.data.node_groups.new("clean", "CompositorNodeTree")
    group.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    source, filtered, result = (group.nodes.new(kind) for kind in ("CompositorNodeImage", "CompositorNodeDenoise", "NodeGroupOutput"))
    source.image = bpy.data.images.load(str(Path(path).resolve()))
    group.links.new(source.outputs["Image"], filtered.inputs["Image"])
    group.links.new(filtered.outputs[0], result.inputs[0])
    scene.compositing_node_group = group
    scene.camera = bpy.data.objects.new("clean", bpy.data.cameras.new("clean"))
    scene.collection.objects.link(scene.camera)
    scene.render.engine, scene.cycles.samples = "CYCLES", 1
    scene.render.resolution_x, scene.render.resolution_y = source.image.size
    scene.render.image_settings.file_format, scene.render.filepath = "OPEN_EXR", str(Path(path).resolve())
    bpy.ops.render.render(write_still=True)
    bpy.data.images.remove(source.image)
    bpy.context.window.scene = kept
    bpy.data.scenes.remove(scene)


def _fill_cut_outs(materials):
    """The corner of a leaf card lies outside the leaf, where a bake finds no surface and no colour, and
    the tree turns black. Take the baked point as solid; shadows and bounced light still see the leaf."""
    changed = []
    for material in materials:
        tree = material.node_tree
        for link in list(tree.links):
            leaf, goal = link.from_node, link.to_socket
            if link.to_node.type != "OUTPUT_MATERIAL" or leaf.type != "BSDF_PRINCIPLED" or not leaf.inputs["Alpha"].is_linked:
                continue
            ray, solid, either = (tree.nodes.new(kind) for kind in ("ShaderNodeLightPath", "ShaderNodeBsdfPrincipled", "ShaderNodeMixShader"))
            for name in ("Subsurface Weight", "Subsurface Anisotropy", "Thin Wall"):
                solid.inputs[name].default_value = leaf.inputs[name].default_value
            tree.links.new(ray.outputs["Is Camera Ray"], either.inputs[0])
            tree.links.new(leaf.outputs[0], either.inputs[1])
            tree.links.new(solid.outputs[0], either.inputs[2])
            tree.links.new(either.outputs[0], goal)
            changed.append((tree, leaf.outputs[0], goal, (ray, solid, either)))
            break
    return changed


def _stored(light, scale):
    """Linear light, exposed like the photo, as 8 bits can hold it: log(1 + 1000 light / `scale`) / log(1001).
    One step is then about 3% of the light everywhere. With a square root it is 1% in the sun, but 6% on a
    dark ceiling, where compression turns the steps into bands of red and green."""
    import numpy as np

    share = np.clip(light * 2 ** bpy.context.scene.view_settings.exposure / scale, 0, 1)
    return (np.log1p(1000 * share) / math.log(1001)).astype(np.float32)


def corner_light(item, scale=6.0, samples=128, step=0.4):
    """Store the light in the corners of thin parts and plants, which are too small for a light map:
    a vertex colour, stored like a light map, because exported colours end at 1 and have only 8 bits.
    Edges longer than `step` metres are divided first, or a shadow in the middle would be lost. Corners
    that meet on a smooth surface share one light, which halves the noise. A corner that receives nothing
    lies inside another thing, such as the foot of a trunk below the ground, and would darken its face as
    far as the next corner: it takes the light of its neighbours."""
    import numpy as np

    form = bmesh.new()
    form.from_mesh(item.data)
    for _ in range(6):
        long = [edge for edge in form.edges if edge.calc_length() > step]
        if not long:
            break
        bmesh.ops.subdivide_edges(form, edges=long, cuts=1, use_grid_fill=True)
    form.to_mesh(item.data)
    form.free()
    light = item.data.color_attributes.new(name="Light", type="FLOAT_COLOR", domain="CORNER")
    item.data.color_attributes.active_color = light
    changed = _fill_cut_outs(item.data.materials)
    _bake(item, samples)
    for tree, source, goal, extra in changed:
        tree.links.new(source, goal)
        for node in extra:
            tree.nodes.remove(node)
    count = len(item.data.loops)
    values, normals, spots = np.empty(4 * count, np.float32), np.empty(3 * count, np.float32), np.empty(count, np.int32)
    light.data.foreach_get("color", values)
    item.data.corner_normals.foreach_get("vector", normals)
    item.data.loops.foreach_get("vertex_index", spots)
    _, group = np.unique(np.column_stack([spots, np.rint(normals.reshape(-1, 3) * 50).astype(np.int32)]), axis=0, return_inverse=True)
    group, much = group.ravel(), np.bincount(group.ravel())
    shared = np.column_stack([np.bincount(group, values[channel::4]) / much for channel in range(3)])
    begin, sides = np.empty(len(item.data.polygons), np.int32), np.empty(len(item.data.polygons), np.int32)
    item.data.polygons.foreach_get("loop_start", begin)
    item.data.polygons.foreach_get("loop_total", sides)
    after = np.arange(1, count + 1)
    after[begin + sides - 1] = begin
    here, there = np.concatenate([group, group[after]]), np.concatenate([group[after], group])  # both ends of every edge
    for _ in range(20):
        dark = shared.max(axis=1) < 1e-4 * scale / 2 ** bpy.context.scene.view_settings.exposure
        use = dark[here] & ~dark[there]
        found = np.bincount(here[use], minlength=len(shared))
        if not found.any():
            break
        for channel in range(3):
            shared[found > 0, channel] = np.bincount(here[use], shared[there[use], channel], len(shared))[found > 0] / found[found > 0]
    for channel in range(3):
        values[channel::4] = shared[group, channel]
    values = _stored(values, scale)
    values[3::4] = 1
    light.data.foreach_set("color", values)
    item.data.color_attributes.render_color_index = item.data.color_attributes.active_color_index


def web_light(source, path, scale=6.0, quality=90):
    """Turn linear light into a small picture with fine steps in the dark, see `_stored`. `web_kit.js`
    turns it back. Compression is careless with colour, which shows as pink and green patches on a grey
    stone, so the difference to green is stored twice as large. Three times would be better in daylight, but
    under a warm lamp the blue of dark corners would fall off the curve. Use quality 100, which is lossless,
    for a sky: compression shows as blocks in a smooth gradient.
    Returns how far up the curve the brightest thousandth of the pixels reaches. At 1 it is cut off, and
    a warm patch of sun loses its red: use a larger `scale`, about twice the brightest light."""
    import numpy as np

    linear = bpy.data.images.load(str(Path(source).resolve()))
    values = np.empty(linear.size[0] * linear.size[1] * 4, np.float32)
    linear.pixels.foreach_get(values)
    values = _stored(values, scale)
    for channel in (0, 2):
        values[channel::4] = values[1::4] + 2 * (values[channel::4] - values[1::4])
    values[3::4] = 0
    used = float(np.percentile(values.reshape(-1, 4).max(axis=1), 99.9))
    values[3::4] = 1
    small = bpy.data.images.new("web light", *linear.size)
    small.colorspace_settings.name = "Non-Color"
    small.pixels.foreach_set(np.clip(values, 0, 1))
    small.file_format, small.filepath_raw = "WEBP", str(Path(path).resolve())
    small.save(quality=quality)
    bpy.data.images.remove(linear)
    return used


def panorama(path, spot, width=1024, samples=64):
    """What can be seen from one point in every direction, for the reflections of a web scene. Write
    it as EXR and pass it through `web_light`. The middle looks along +X, as three.js expects."""
    scene = bpy.context.scene
    kept = scene.camera, scene.render.resolution_x, scene.render.resolution_y
    around = bpy.data.objects.new("panorama", bpy.data.cameras.new("panorama"))
    scene.collection.objects.link(around)
    around.data.type, around.data.panorama_type = "PANO", "EQUIRECTANGULAR"
    around.location, around.rotation_euler = spot, (math.pi / 2, 0, -math.pi / 2)
    scene.camera, scene.render.resolution_x, scene.render.resolution_y = around, width, width // 2
    picture(path, 100, samples)
    scene.camera, scene.render.resolution_x, scene.render.resolution_y = kept
    bpy.data.objects.remove(around)


def colour_table(path, size=32, low=-10.0, high=6.0):
    """Write what Blender's view transform and look do to every colour, as one PNG strip.
    A web scene or a video that uses this table has the colours of the rendered photo.

    Column = red + green * size, row = blue, dark at the bottom left; the input is log2(light)
    spread over `low` to `high`. The exposure is left out, because `web_light` already applies it.
    """
    view, render = bpy.context.scene.view_settings, bpy.context.scene.render
    exposure, view.exposure, noise_, render.dither_intensity = view.exposure, 0, render.dither_intensity, 0
    steps = [2 ** (low + (high - low) * step / (size - 1)) for step in range(size)]
    source = bpy.data.images.new("colours", size * size, size, float_buffer=True)
    source.pixels = [value for blue in steps for green in steps for red in steps for value in (red, green, blue, 1)]
    options = bpy.context.scene.render.image_settings
    kept = options.file_format, options.color_mode, options.color_depth
    options.file_format, options.color_mode, options.color_depth = "PNG", "RGB", "8"
    source.save_render(str(Path(path).resolve()), scene=bpy.context.scene)
    options.file_format = kept[0]  # first, because it decides which of the others are allowed
    options.color_mode, options.color_depth = kept[1:]
    view.exposure, render.dither_intensity = exposure, noise_
    bpy.data.images.remove(source)


def export_web(path, items, texture="WEBP"):
    """Write objects as GLB for the browser: both UV maps, vertex colours, no lights, no cameras."""
    _select(items)
    bpy.ops.export_scene.gltf(filepath=str(Path(path).resolve()), use_selection=True, export_apply=True, export_animations=False, export_image_format=texture, export_vertex_color="ACTIVE", export_all_vertex_colors=False)
