"""Compare a reference picture of an interface with a screenshot and report where they differ.

Standard library only: no network, no subprocess. Only PNG is supported: 8-bit depth, colour
types 0, 2, 3, 4 and 6, non-interlaced, at most 40 megapixels, alpha composited over white.
JPEG and other formats are not supported; export a PNG first. Both images are divided into the
same grid, so different sizes are compared by relative position. The result is evidence about
pixels; it does not judge whether a difference matters.
Usage:
  python3 compare_screens.py REFERENCE.png ACTUAL.png [--grid 24] [--threshold 12]
      [--max-different 100] [--json]
Exit code: 0 when the different share of cells is at most --max-different, 1 when above it,
2 for input errors. On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
from collections import Counter
from itertools import accumulate
import json
from pathlib import Path
import struct
import sys
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
MAX_PIXELS = 40_000_000
MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_GRID = 200
MAX_ROWS = 2000
SAMPLES = 400
ASPECT_TOLERANCE = 0.02
MAX_REGIONS = 12
TOP_COLOURS = 6
MISSING_SHARE = 0.02
MISSING_DISTANCE = 48
LIMITS = ("Pixels are compared, not meaning; fonts, anti-aliasing and different viewport sizes add noise, "
          "and content, behaviour and states need separate checks.")


class ImageError(Exception):
    pass


class Image:
    """Unfiltered scanlines; pixels are converted to RGB over white only when a row is read."""

    def __init__(self, width, height, colour, lines, palette, transparent):
        self.width, self.height, self.colour = width, height, colour
        self.lines, self.palette, self.transparent = lines, palette, transparent

    def rgb_row(self, y):
        line, colour = self.lines[y], self.colour
        if colour == 3:
            return b"".join(map(self.palette.__getitem__, line))
        if colour in (0, 2):
            row = line
            if colour == 0:
                row = bytearray(self.width * 3)
                row[0::3] = row[1::3] = row[2::3] = line
            if self.transparent is not None:
                row = bytearray(row)
                for x in range(self.width):
                    if tuple(row[3 * x:3 * x + 3]) == self.transparent:
                        row[3 * x:3 * x + 3] = b"\xff\xff\xff"
            return row
        size = CHANNELS[colour]
        row = bytearray(self.width * 3)
        for channel in range(3):
            row[channel::3] = line[channel if colour == 6 else 0::size]
        alpha = line[size - 1::size]
        if alpha.count(255) != len(alpha):
            for x, a in enumerate(alpha):
                if a != 255:
                    for i in range(3 * x, 3 * x + 3):
                        row[i] = over_white(row[i], a)
        return row

    def pixel(self, x, y):
        return tuple(self.rgb_row(y)[3 * x:3 * x + 3])


def over_white(value, alpha):
    return (value * alpha + 255 * (255 - alpha) + 127) // 255


def chunks(data):
    position = len(SIGNATURE)
    while True:
        if position + 8 > len(data):
            raise ImageError("truncated PNG: no end chunk")
        length, kind = struct.unpack_from(">I4s", data, position)
        end = position + 8 + length
        if end + 4 > len(data):
            raise ImageError("truncated PNG: incomplete chunk")
        if zlib.crc32(data[position + 4:end]) != struct.unpack_from(">I", data, end)[0]:
            raise ImageError("corrupt PNG: checksum mismatch")
        yield kind, data[position + 8:end]
        if kind == b"IEND":
            return
        position = end + 4


def add_bytes(line, other):
    """Bytewise addition modulo 256 of two equal-length strings, done on whole integers."""
    size = len(line)
    low = int.from_bytes(b"\x7f" * size, "big")
    a, b = int.from_bytes(line, "big"), int.from_bytes(other, "big")
    return (((a & low) + (b & low)) ^ ((a ^ b) & (low ^ ((1 << 8 * size) - 1)))).to_bytes(size, "big")


def unfilter(kind, line, prior, step):
    if kind == 0:
        return line
    if kind == 2:
        return add_bytes(line, prior)
    out = bytearray(line)
    if kind == 1:
        for channel in range(step):
            out[channel::step] = bytes(accumulate(line[channel::step], lambda a, b: (a + b) & 255))
    elif kind == 3:
        for i in range(len(out)):
            left = out[i - step] if i >= step else 0
            out[i] = (out[i] + ((left + prior[i]) >> 1)) & 255
    elif kind == 4:
        for i in range(step):
            out[i] = (out[i] + prior[i]) & 255
        for i in range(step, len(out)):
            a, b, c = out[i - step], prior[i], prior[i - step]
            pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
            out[i] = (out[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
    else:
        raise ImageError("corrupt PNG: unknown filter type {}".format(kind))
    return bytes(out)


def decode(data):
    if not data.startswith(SIGNATURE):
        raise ImageError("not a PNG file (JPEG and other formats are not supported)")
    header = palette = alphas = None
    packed = []
    for kind, body in chunks(data):
        if header is None:
            if kind != b"IHDR" or len(body) != 13:
                raise ImageError("corrupt PNG: missing header")
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            alphas = body
        elif kind == b"IDAT":
            packed.append(body)
    width, height, depth, colour, compression, method, interlace = header
    if not width or not height or colour not in CHANNELS or compression or method:
        raise ImageError("corrupt or unsupported PNG header")
    if depth != 8:
        raise ImageError("unsupported PNG: {}-bit depth (only 8-bit)".format(depth))
    if interlace:
        raise ImageError("unsupported PNG: interlaced (Adam7); save it without interlacing")
    if width * height > MAX_PIXELS:
        raise ImageError("image is larger than 40 megapixels")
    step = CHANNELS[colour]
    stride = width * step
    expected = (stride + 1) * height
    try:
        stream = zlib.decompressobj()
        raw = stream.decompress(b"".join(packed), expected + 1)
    except zlib.error:
        raise ImageError("corrupt PNG: image data does not decompress")
    if len(raw) != expected or not stream.eof:
        raise ImageError("corrupt PNG: image data has the wrong length")
    lines, prior = [], bytes(stride)
    for start in range(0, expected, stride + 1):
        prior = unfilter(raw[start], raw[start + 1:start + 1 + stride], prior, step)
        lines.append(prior)
    table = transparent = None
    if colour == 3:
        if not palette or len(palette) % 3 or len(palette) > 768:
            raise ImageError("corrupt PNG: missing or bad palette")
        count = len(palette) // 3
        if any(max(line) >= count for line in lines):
            raise ImageError("corrupt PNG: pixel outside the palette")
        opacity = (alphas or b"")[:count].ljust(count, b"\xff")
        table = [bytes(over_white(v, opacity[i]) for v in palette[3 * i:3 * i + 3]) for i in range(count)]
    elif colour in (0, 2) and alphas is not None:
        if len(alphas) != 2 * step:
            raise ImageError("corrupt PNG: bad transparency chunk")
        values = struct.unpack(">{}H".format(step), alphas)
        transparent = values * 3 if colour == 0 else values
    return Image(width, height, colour, lines, table, transparent)


def load(path):
    try:
        with open(path, "rb") as stream:
            data = stream.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise ImageError("file is too large")
        return decode(data)
    except OSError as error:
        raise ImageError("{}: cannot read file ({})".format(path, error.strerror or error))
    except ImageError as error:
        raise ImageError("{}: {}".format(path, error))


def spans(size, parts):
    """Split `size` pixels into `parts` ranges, each at least one pixel wide."""
    return [(i * size // parts, max((i + 1) * size // parts, i * size // parts + 1)) for i in range(parts)]


def stride_for(width, height):
    step = max(1, int((width * height / SAMPLES) ** 0.5))
    while ((width + step - 1) // step) * ((height + step - 1) // step) > SAMPLES:
        step += 1
    return step


def sample(image, columns, rows):
    """Mean RGB of every cell (row by row) and a count of the sampled colours."""
    colours, means = Counter(), []
    across = spans(image.width, columns)
    widest = max(x1 - x0 for x0, x1 in across)
    for y0, y1 in spans(image.height, rows):
        step = stride_for(widest, y1 - y0)
        totals = [[0, 0, 0, 0] for _ in across]
        for y in range(y0 + min(step, y1 - y0) // 2, y1, step):
            row = image.rgb_row(y)
            for total, (x0, x1) in zip(totals, across):
                start, end = 3 * (x0 + min(step, x1 - x0) // 2), 3 * x1
                red, green, blue = (row[start + c:end:3 * step] for c in range(3))
                colours.update(zip(red, green, blue))
                total[0] += sum(red)
                total[1] += sum(green)
                total[2] += sum(blue)
                total[3] += len(red)
        means.extend(tuple(value / total[3] for value in total[:3]) for total in totals)
    return means, colours


def hex_colour(rgb):
    return "#" + "".join("{:02x}".format(int(value + 0.5)) for value in rgb)


def quantise(colours):
    """(mean colour, share) per 16-level bucket, largest first."""
    buckets = {}
    for rgb, count in colours.items():
        bucket = buckets.setdefault(tuple(value >> 4 for value in rgb), [0, 0, 0, 0])
        for channel in range(3):
            bucket[channel] += rgb[channel] * count
        bucket[3] += count
    total = sum(bucket[3] for bucket in buckets.values())
    entries = [(tuple(v / b[3] for v in b[:3]), b[3] / total) for b in buckets.values()]
    return sorted(entries, key=lambda entry: (-entry[1], entry[0]))


def swatches(entries):
    return [{"color": hex_colour(rgb), "share": round(share, 4)} for rgb, share in entries]


def components(cells, columns):
    """4-neighbour connected groups of cell indexes."""
    remaining = set(cells)
    for first in cells:
        if first not in remaining:
            continue
        remaining.remove(first)
        group, queue = [], [first]
        while queue:
            index = queue.pop()
            group.append(index)
            column = index % columns
            near = [index - columns, index + columns]
            near += [index - 1] if column else []
            near += [index + 1] if column + 1 < columns else []
            for other in near:
                if other in remaining:
                    remaining.remove(other)
                    queue.append(other)
        yield group


def average(colours):
    return tuple(sum(values) / len(colours) for values in zip(*colours))


def pixel_box(image, left, right, top, bottom, columns, rows):
    across, down = spans(image.width, columns), spans(image.height, rows)
    x, y = across[left][0], down[top][0]
    return {"x": x, "y": y, "width": across[right][1] - x, "height": down[bottom][1] - y}


def compare(reference, actual, grid=24, threshold=12):
    """Compare two decoded images; the result is the JSON report without the paths."""
    columns = min(grid, reference.width)
    rows = max(1, min(round(columns * reference.height / reference.width), reference.height, MAX_ROWS))
    before, before_colours = sample(reference, columns, rows)
    after, after_colours = sample(actual, columns, rows)
    deltas = [sum(abs(a - b) for a, b in zip(one, two)) / 3 for one, two in zip(before, after)]
    different = [i for i, delta in enumerate(deltas) if delta > threshold]
    found = []
    for group in components(different, columns):
        xs, ys = [i % columns for i in group], [i // columns for i in group]
        left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
        delta = sum(deltas[i] for i in group) / len(group)
        weight = (right - left + 1) * (bottom - top + 1) * delta
        found.append((-weight, top, left, {
            "position": {"x": round(left / columns, 4), "y": round(top / rows, 4),
                         "width": round((right - left + 1) / columns, 4), "height": round((bottom - top + 1) / rows, 4)},
            "reference_box": pixel_box(reference, left, right, top, bottom, columns, rows),
            "actual_box": pixel_box(actual, left, right, top, bottom, columns, rows),
            "reference_color": hex_colour(average([before[i] for i in group])),
            "actual_color": hex_colour(average([after[i] for i in group])),
            "difference": round(delta, 1),
        }))
    regions = [item[3] for item in sorted(found, key=lambda item: item[:3])]
    wanted, present = quantise(before_colours), quantise(after_colours)
    missing = [(rgb, share) for rgb, share in wanted if share >= MISSING_SHARE and not any(
        sum(abs(a - b) for a, b in zip(rgb, other)) <= MISSING_DISTANCE for other, _ in present)]
    shape = (actual.width / actual.height) / (reference.width / reference.height)
    return {
        "reference": {"width": reference.width, "height": reference.height},
        "actual": {"width": actual.width, "height": actual.height},
        "same_size": (reference.width, reference.height) == (actual.width, actual.height),
        "aspect_ratio_differs": abs(shape - 1) > ASPECT_TOLERANCE,
        "grid": {"columns": columns, "rows": rows},
        "threshold": threshold,
        "different_cells": len(different),
        "total_cells": len(deltas),
        "different_percent": round(100 * len(different) / len(deltas), 2),
        "regions": regions[:MAX_REGIONS],
        "more_regions": max(0, len(regions) - MAX_REGIONS),
        "palette": {"reference": swatches(wanted[:TOP_COLOURS]), "actual": swatches(present[:TOP_COLOURS]),
                    "missing_in_actual": swatches(missing)},
        "limits": LIMITS,
    }


def render(report):
    def size(side):
        return "{width}x{height}".format(**report[side])

    def colours(entries):
        return ", ".join("{} {:.0%}".format(e["color"], e["share"]) for e in entries) or "none"

    lines = ["reference {}, actual {} ({})".format(
        size("reference"), size("actual"), "same size" if report["same_size"] else "sizes differ")]
    if report["aspect_ratio_differs"]:
        lines.append("finding: aspect ratio differs by more than 2%; relative comparison is unreliable")
    lines.append("different: {different_percent}% ({different_cells} of {total_cells} cells, threshold {threshold:g})"
                 .format(**report))
    for number, region in enumerate(report["regions"], 1):
        where = "x {x:.0%} y {y:.0%} w {width:.0%} h {height:.0%}".format(**region["position"])
        boxes = ["{x},{y} {width}x{height}".format(**region[side]) for side in ("reference_box", "actual_box")]
        lines.append("{}. {} | px {} -> {} | {} -> {} | diff {}".format(
            number, where, boxes[0], boxes[1], region["reference_color"], region["actual_color"], region["difference"]))
    if report["more_regions"]:
        lines.append("and {} more regions".format(report["more_regions"]))
    palette = report["palette"]
    lines.append("reference colours: " + colours(palette["reference"]))
    lines.append("actual colours: " + colours(palette["actual"]))
    lines.append("missing in actual: " + colours(palette["missing_in_actual"]))
    lines.append(report["limits"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare a reference PNG with a screenshot PNG")
    parser.add_argument("reference", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--grid", type=int, default=24, help="columns, 1 to 200")
    parser.add_argument("--threshold", type=float, default=12, help="mean channel difference, 0 to 255")
    parser.add_argument("--max-different", type=float, default=100, help="percent of cells before exit code 1")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not (1 <= args.grid <= MAX_GRID and 0 <= args.threshold <= 255 and 0 <= args.max_different <= 100):
        parser.error("--grid is 1 to 200, --threshold 0 to 255, and --max-different 0 to 100")
    try:
        report = compare(load(args.reference), load(args.actual), args.grid, args.threshold)
    except ImageError as error:
        print("error: {}".format(error), file=sys.stderr)
        return 2
    for side, path in (("reference", args.reference), ("actual", args.actual)):
        report[side] = dict(path=str(path), **report[side])
    print(json.dumps(report, indent=2) if args.json else render(report))
    return 1 if 100 * report["different_cells"] / report["total_cells"] > args.max_different else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
