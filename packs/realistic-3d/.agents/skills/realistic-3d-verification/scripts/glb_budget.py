#!/usr/bin/env python3
"""Compare a web scene with a size budget: download, triangles, draw calls, texture memory.

Reads .glb and .gltf files plus loose images (PNG, JPEG, WebP, KTX2, HDR, EXR). Standard
library only: no network, no 3D program, and nothing is written.

Why texture memory is counted separately: a WebP, JPEG, or PNG file is unpacked to four bytes
per pixel on the graphics card, whatever its size on disk. A small download can still be too
large for a phone.

  python3 glb_budget.py house.glb lightmap.webp sky.webp [--max-mb 5] [--max-triangles 600000]
                        [--max-draws 200] [--max-texture-mb 128] [--json]

Draw calls and texture memory are estimates from the files. Shadows, reflections, transmission,
and post-processing add passes that only the running scene can show. 1 MB is 1,000,000 bytes.

Exit code: 0 every limit passes, 1 a limit fails, 2 something could not be read or measured.
"""

import argparse
import base64
import json
from pathlib import Path
import re
import struct
import sys
from urllib.parse import unquote

MB = 1000000.0
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".ktx2", ".hdr", ".exr"}
MODEL_SUFFIXES = {".glb", ".gltf"}
LIMITS = (("download_mb", "max_mb", 5.0), ("triangles", "max_triangles", 600000),
          ("draw_calls", "max_draws", 200), ("texture_mb", "max_texture_mb", 128.0))
# A texture can name several files; a viewer that supports the extension loads that one.
TEXTURE_SOURCES = ("KHR_texture_basisu", "EXT_texture_webp", "EXT_texture_avif")
KTX2_MAGIC = b"\xabKTX 20\xbb\r\n\x1a\n"
MIPMAPS = 4.0 / 3.0


class Unreadable(ValueError):
    """The file is not something this tool can measure."""


# ---- image sizes ----

def _jpeg_size(data):
    index = 2
    while index + 9 <= len(data):
        if data[index] != 0xFF:
            raise Unreadable("damaged JPEG")
        marker = data[index + 1]
        if marker == 0xFF or 0xD0 <= marker <= 0xD8 or marker == 0x01:
            index += 1 if marker == 0xFF else 2
            continue
        length = struct.unpack(">H", data[index + 2:index + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[index + 5:index + 9])
            return width, height
        index += 2 + length
    raise Unreadable("JPEG without a size")


def _webp_size(data):
    kind = data[12:16]
    if kind == b"VP8X":
        return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
    if kind == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
    if kind == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    raise Unreadable("unknown WebP layout")


def _exr_size(data):
    index = 8
    while index < len(data) and data[index] != 0:
        name_end = data.index(b"\0", index)
        kind_end = data.index(b"\0", name_end + 1)
        size = struct.unpack("<i", data[kind_end + 1:kind_end + 5])[0]
        value = data[kind_end + 5:kind_end + 5 + size]
        if data[index:name_end] == b"dataWindow":
            left, top, right, bottom = struct.unpack("<4i", value)
            return right - left + 1, bottom - top + 1
        index = kind_end + 5 + size
    raise Unreadable("EXR without a data window")


def image_memory(data):
    """(width, height, format name, estimated bytes on the graphics card)."""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            (width, height), name = struct.unpack(">II", data[16:24]), "PNG"
        elif data[:2] == b"\xff\xd8":
            (width, height), name = _jpeg_size(data), "JPEG"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            (width, height), name = _webp_size(data), "WebP"
        elif data[:12] == KTX2_MAGIC:
            vk_format, _, width, height, _, layers, faces, levels = struct.unpack("<8I", data[12:44])
            height, count = max(height, 1), max(levels, 1)
            if vk_format:                       # a real GPU format: the file states every level's size
                size = sum(struct.unpack("<Q", data[96 + 24 * i:104 + 24 * i])[0] for i in range(count))
                return width, height, "KTX2", size if levels else int(size * MIPMAPS)
            # Basis Universal is converted on the device; count one byte per pixel, the larger case.
            return width, height, "KTX2 (Basis)", int(width * height * max(layers, 1) * max(faces, 1)
                                                      * (MIPMAPS if levels != 1 else 1))
        elif data[:2] == b"#?":
            match = re.search(rb"\n[-+]Y (\d+) [-+]X (\d+)\n", data[:65536])
            if not match:
                raise Unreadable("HDR without a size")
            height, width = int(match.group(1)), int(match.group(2))
            return width, height, "HDR", width * height * 8        # half float, no mipmaps
        elif data[:4] == b"\x76\x2f\x31\x01":
            width, height = _exr_size(data)
            return width, height, "EXR", width * height * 8
        else:
            raise Unreadable("unsupported image format")
    except (struct.error, ValueError, IndexError) as error:
        raise error if isinstance(error, Unreadable) else Unreadable("damaged image")
    if not width or not height:
        raise Unreadable("image without a size")
    return width, height, name, int(width * height * 4 * MIPMAPS)


# ---- glTF ----

def read_model(path):
    """(document, binary chunk) from a .glb or .gltf file."""
    data = path.read_bytes()
    binary = b""
    try:
        if data[:4] == b"glTF":
            version, _ = struct.unpack("<II", data[4:12])
            if version != 2:
                raise Unreadable("glTF version {} is not supported".format(version))
            index, text = 12, None
            while index + 8 <= len(data):
                length, kind = struct.unpack("<I4s", data[index:index + 8])
                chunk = data[index + 8:index + 8 + length]
                if len(chunk) < length:
                    raise Unreadable("the file is cut off")
                if kind == b"JSON" and text is None:
                    text = chunk
                elif kind == b"BIN\0" and not binary:
                    binary = chunk
                index += 8 + length
            document = json.loads((text or b"").decode("utf-8"))
        else:
            document = json.loads(data.decode("utf-8"))
    except (struct.error, UnicodeDecodeError, ValueError) as error:
        raise error if isinstance(error, Unreadable) else Unreadable("not a glTF 2.0 file")
    if not isinstance(document, dict) or "asset" not in document:
        raise Unreadable("not a glTF 2.0 file")
    return document, binary


def drawn_nodes(document):
    """Every node of the default scene, once per appearance."""
    nodes = document.get("nodes", [])
    scenes = document.get("scenes", [])
    if scenes:
        roots = scenes[document.get("scene", 0)].get("nodes", [])
    else:
        children = {child for node in nodes for child in node.get("children", [])}
        roots = [index for index in range(len(nodes)) if index not in children]
    stack, seen = list(roots), set()
    while stack:
        index = stack.pop()
        if index in seen:
            raise Unreadable("a node has two parents")
        seen.add(index)
        yield nodes[index]
        stack.extend(nodes[index].get("children", []))


def texture_indexes(value, key=""):
    """Indexes of the textures a material uses, including those inside extensions."""
    if isinstance(value, dict):
        if key.endswith("Texture") and isinstance(value.get("index"), int):
            yield value["index"]
        for name, item in value.items():
            yield from texture_indexes(item, name)


def geometry(document):
    """(triangles, draw calls, materials in use) for the default scene."""
    accessors, meshes = document.get("accessors", []), document.get("meshes", [])
    triangles, draws, materials = 0, 0, set()
    for node in drawn_nodes(document):
        if "mesh" not in node:
            continue
        instancing = node.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes", {})
        copies = accessors[next(iter(instancing.values()))]["count"] if instancing else 1
        for primitive in meshes[node["mesh"]]["primitives"]:
            source = primitive.get("indices", primitive.get("attributes", {}).get("POSITION"))
            count = accessors[source]["count"] if source is not None else 0
            mode = primitive.get("mode", 4)
            if mode == 4:
                triangles += copies * (count // 3)
            elif mode in (5, 6):
                triangles += copies * max(count - 2, 0)
            draws += 1
            if "material" in primitive:
                materials.add(primitive["material"])
    return triangles, draws, materials


def used_images(document, materials):
    images = set()
    for material in materials:
        for index in texture_indexes(document["materials"][material]):
            texture = document["textures"][index]
            extensions = texture.get("extensions", {})
            source = next((extensions[name]["source"] for name in TEXTURE_SOURCES if name in extensions),
                          texture.get("source"))
            if source is not None:
                images.add(source)
    return images


def linked_file(path, uri):
    """The file next to the model that a relative address names, or None for anything else."""
    if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", uri):
        return None
    target = (path.parent / unquote(uri)).resolve()
    folder = path.parent.resolve()
    return target if folder in target.parents and target.is_file() else None


def image_bytes(document, binary, path, image):
    uri = image.get("uri")
    if uri is None:
        view = document["bufferViews"][image["bufferView"]]
        buffer = document["buffers"][view["buffer"]]
        if "uri" in buffer:
            target = linked_file(path, buffer["uri"])
            source = target.read_bytes() if target else _data_uri(buffer["uri"])
        else:
            source = binary
        start = view.get("byteOffset", 0)
        return source[start:start + view["byteLength"]]
    target = linked_file(path, uri)
    return target.read_bytes() if target else _data_uri(uri)


def _data_uri(uri):
    if not uri.startswith("data:") or "," not in uri:
        raise Unreadable("linked file not found next to the model: {}".format(uri[:80]))
    head, body = uri.split(",", 1)
    return base64.b64decode(body) if head.endswith(";base64") else unquote(body).encode("latin-1")


# ---- report ----

def measure(paths):
    """Totals for the given files, the largest textures, and anything that could not be read."""
    downloads, textures, unread, unused = {}, [], [], []
    triangles = draws = 0
    has_model = False

    def add_texture(name, data):
        try:
            width, height, kind, size = image_memory(data)
            textures.append({"name": name, "width": width, "height": height, "format": kind, "mb": size / MB})
        except Unreadable as error:
            unread.append({"file": name, "metric": "texture_mb", "reason": str(error)})

    loose = {}
    for path in paths:
        resolved = path.resolve()
        if resolved in downloads:
            continue
        downloads[resolved] = path.stat().st_size
        suffix = path.suffix.lower()
        if suffix not in MODEL_SUFFIXES:
            loose[resolved] = path
            continue
        has_model = True
        document, binary = read_model(path)
        try:
            count, calls, materials = geometry(document)
            wanted = used_images(document, materials)
            triangles, draws = triangles + count, draws + calls
            images = document.get("images", [])
            for item in document.get("buffers", []) + [images[index] for index in sorted(wanted)]:
                if "uri" not in item or item["uri"].startswith("data:"):
                    continue
                target = linked_file(path, item["uri"])
                if target:
                    downloads.setdefault(target, target.stat().st_size)
                    loose.pop(target, None)
                else:
                    unread.append({"file": path.name, "metric": "download_mb",
                                   "reason": "linked file not found next to the model: {}".format(item["uri"][:80])})
            for index, image in enumerate(images):
                label = "{}: image {}{}".format(path.name, index, " ({})".format(image["name"]) if image.get("name") else "")
                if index not in wanted:
                    if "uri" not in image or image["uri"].startswith("data:"):
                        unused.append(label)
                    continue
                try:
                    data = image_bytes(document, binary, path, image)
                except Unreadable as error:
                    unread.append({"file": label, "metric": "texture_mb", "reason": str(error)})
                    continue
                add_texture(label, data)
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise Unreadable("{}: the model refers to something that does not exist ({})".format(
                path.name, type(error).__name__))
    for path in loose.values():
        add_texture(path.name, path.read_bytes())
    textures.sort(key=lambda item: -item["mb"])
    return {"files": len(downloads), "has_model": has_model, "download_mb": sum(downloads.values()) / MB,
            "triangles": triangles, "draw_calls": draws, "texture_mb": sum(item["mb"] for item in textures),
            "textures": textures, "unused_images": unused, "unread": unread}


def judge(measured, limits):
    """One row per limit. A value over the limit fails even when some files could not be read."""
    rows = []
    for metric, limit in limits:
        missing = [item for item in measured["unread"] if item["metric"] == metric]
        if metric in ("triangles", "draw_calls") and not measured["has_model"]:
            status = "NOT RUN"
        elif measured[metric] > limit:
            status = "FAIL"
        else:
            status = "BLOCKED" if missing else "PASS"
        rows.append({"metric": metric, "status": status, "value": measured[metric], "limit": limit})
    return rows


def exit_code(rows):
    states = {row["status"] for row in rows}
    return 1 if "FAIL" in states else 2 if "BLOCKED" in states else 0


def render(measured, rows):
    names = {"download_mb": "download", "triangles": "triangles", "draw_calls": "draw calls", "texture_mb": "texture memory"}
    lines = ["{} file(s)".format(measured["files"])]
    for row in rows:
        unit = " MB" if row["metric"].endswith("_mb") else ""
        form = "{:,.2f}{}" if unit else "{:,.0f}{}"
        lines.append("{:<8} {:<15} {} of {}".format(row["status"], names[row["metric"]], form.format(row["value"], unit),
                                                    form.format(row["limit"], unit)))
    if measured["textures"]:
        lines.append("Largest textures (estimated graphics memory):")
        lines += ["  {:>7.2f} MB  {}x{} {}  {}".format(item["mb"], item["width"], item["height"], item["format"], item["name"])
                  for item in measured["textures"][:5]]
    lines += ["Not used by the scene, but downloaded: " + name for name in measured["unused_images"]]
    lines += ["Could not measure {}: {}".format(item["file"], item["reason"]) for item in measured["unread"]]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("files", nargs="+", type=Path, metavar="FILE")
    for metric, option, default in LIMITS:
        parser.add_argument("--" + option.replace("_", "-"), type=type(default), default=default, metavar="N",
                            help="limit for {} (default {:g})".format(metric, default))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        for path in args.files:
            if path.suffix.lower() not in MODEL_SUFFIXES | IMAGE_SUFFIXES:
                raise Unreadable("{}: expected a .glb, .gltf, or image file".format(path.name))
        measured = measure(args.files)
    except (OSError, Unreadable) as error:
        print("Cannot measure: {}".format(error), file=sys.stderr)
        return 2
    rows = judge(measured, [(metric, getattr(args, option)) for metric, option, _ in LIMITS])
    if args.json:
        print(json.dumps(dict(measured, limits=rows), indent=2))
    else:
        print(render(measured, rows))
    return exit_code(rows)


if __name__ == "__main__":
    sys.exit(main())
