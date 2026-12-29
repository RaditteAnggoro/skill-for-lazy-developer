#!/usr/bin/env python3
"""From a scene to a clip: serve a page, collect its frames, make the MP4, look for flicker. And compare
two pictures of one view: before and after a detail, or the browser with the photo.

    python frames.py serve page/ --frames shots/      # http://127.0.0.1:8360/, saves what `record` sends
    python frames.py encode shots/ clip.mp4 --fps 24
    python frames.py check clip.mp4 --seconds 8 --size 1080x1920 --fps 24
    python frames.py compare before.png after.png --difference what-changed.png

Uses only the standard library. All but `serve` need FFmpeg: on the PATH, named with --ffmpeg, or
from the Python package imageio-ffmpeg. The server answers this computer only, hides names that start
with a dot, and writes nothing but numbered PNG files into the --frames folder.
"""

import argparse
import functools
import http.server
import json
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

LARGEST = 64 * 1024 * 1024
TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".glb": "model/gltf-binary", ".webp": "image/webp", ".wasm": "application/wasm"}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **TYPES}

    def __init__(self, *args, frames=None, **options):
        self.frames = frames
        super().__init__(*args, **options)

    def refused(self):
        """Other sites and hidden files. A page elsewhere could otherwise reach this server by name."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        hidden = any(part.startswith(".") for part in self.path.split("?")[0].replace("%2e", ".").replace("%2E", ".").split("/"))
        if host not in ("127.0.0.1", "localhost") or hidden:
            self.send_error(403)
            return True
        return False

    def do_GET(self):
        if not self.refused():
            super().do_GET()

    def do_HEAD(self):
        if not self.refused():
            super().do_HEAD()

    def do_PUT(self):
        name = re.fullmatch(r"/(?:.*/)?frames/(\d{1,6}\.png)", self.path)
        size = int(self.headers.get("Content-Length") or 0)
        if self.refused():
            return
        if not self.frames or not name or not 8 < size <= LARGEST:
            self.send_error(400, "Only frames/0000.png, at most 64 MB, with --frames")
            return
        picture = self.rfile.read(size)
        if not picture.startswith(b"\x89PNG\r\n\x1a\n"):
            self.send_error(400, "Not a PNG file")
            return
        Path(self.frames, name.group(1)).write_bytes(picture)
        self.send_response(204)
        self.end_headers()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *_):
        pass


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # with the usual 5, a page that asks for many files at once loses some


def serve(page, frames, port):
    if frames:
        Path(frames).mkdir(parents=True, exist_ok=True)
    handler = functools.partial(Handler, directory=str(Path(page).resolve()), frames=frames)
    server = Server(("127.0.0.1", port), handler)
    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
    return server


def find_ffmpeg(named=None):
    found = named or shutil.which("ffmpeg")
    if not found:
        try:
            import imageio_ffmpeg

            found = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            raise SystemExit("FFmpeg not found. Install it, name it with --ffmpeg, or: pip install imageio-ffmpeg==0.8.2")
    return found


def numbered(folder):
    """The pictures of a clip in order. A missing number would shift everything after it."""
    files = sorted((path for path in Path(folder).glob("*.png") if path.stem.isdigit()), key=lambda path: int(path.stem))
    if not files:
        raise SystemExit(f"No numbered PNG files in {folder}")
    first, digits = int(files[0].stem), len(files[0].stem)
    missing = sorted(set(range(first, first + len(files))) - {int(path.stem) for path in files})
    if missing or int(files[-1].stem) != first + len(files) - 1:
        raise SystemExit(f"Frames are missing, first at {missing[0] if missing else first + len(files)}")
    return files, first, digits


def encode(folder, out, fps=24, quality=16, size=None, ffmpeg=None):
    """H.264 that plays everywhere, with the colours marked as what they are."""
    files, first, digits = numbered(folder)
    width, height = (int(part) for part in size.split("x")) if size else (None, None)
    steps = [f"scale={width}:{height}:flags=area"] if size else []
    steps.append("scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,format=yuv420p")
    command = [find_ffmpeg(ffmpeg), "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", str(first)]
    command += ["-i", str(Path(folder, f"%0{digits}d.png")), "-vf", ",".join(steps)]
    command += ["-c:v", "libx264", "-preset", "slow", "-crf", str(quality), "-movflags", "+faststart"]
    command += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", str(out)]
    subprocess.run(command, check=True)
    return {"frames": len(files), "seconds": round(len(files) / fps, 3), "file": str(out), "bytes": Path(out).stat().st_size}


def measure(clip, ffmpeg=None):
    """Brightness of every frame, and how much each one differs from the one before."""
    command = [find_ffmpeg(ffmpeg), "-hide_banner", "-i", str(clip), "-vf", "signalstats,metadata=print:file=-", "-an", "-f", "null", "-"]
    done = subprocess.run(command, capture_output=True, text=True, check=True)
    bright = [float(value) for value in re.findall(r"signalstats\.YAVG=([\d.]+)", done.stdout)]
    change = [float(value) for value in re.findall(r"signalstats\.YDIF=([\d.]+)", done.stdout)]
    shape = re.search(r"Video:.*?(\d{2,5})x(\d{2,5}).*?([\d.]+) fps", done.stderr)
    return bright, change, (int(shape.group(1)), int(shape.group(2)), float(shape.group(3)))


def check(clip, seconds=None, size=None, fps=None, ffmpeg=None):
    """Find what an eye notices in one steady shot: a flash, a frozen frame, a jump. A cut between two
    shots is a jump too, so check every shot before joining them."""
    bright, change, (width, height, rate) = measure(clip, ffmpeg)
    flash = [abs(bright[i] - (bright[i - 1] + bright[i + 1]) / 2) for i in range(1, len(bright) - 1)]
    problems, moving = [], statistics.median(change[1:] or [0])
    if flash and max(flash) > max(1.0, 0.2 * moving):  # a fast turn changes the brightness a little, too
        problems.append(f"brightness jumps at frame {flash.index(max(flash)) + 1} by {max(flash):.1f} of 255")
    for index in range(1, len(change)):
        near = [change[other] for other in range(max(1, index - 3), min(len(change), index + 4)) if other != index]
        usual = statistics.median(near) if near else 0.0
        if usual > 0.2 and change[index] < 0.1 * usual:
            problems.append(f"frame {index} repeats the one before")
        elif change[index] > 1.5 * usual + 0.5:  # a steady move stays below 1.05
            problems.append(f"frame {index} jumps: it differs by {change[index]:.1f}, its neighbours by {usual:.1f}")
    if seconds and abs(len(bright) / rate - seconds) > 0.5 / rate:
        problems.append(f"lasts {len(bright) / rate:.2f} s instead of {seconds} s")
    if size and size != f"{width}x{height}":
        problems.append(f"is {width}x{height} instead of {size}")
    if fps and abs(rate - fps) > 0.01:
        problems.append(f"runs at {rate} fps instead of {fps}")
    return {"clip": str(clip), "size": f"{width}x{height}", "fps": rate, "frames": len(bright), "largest_flash": round(max(flash, default=0), 2), "usual_change": round(moving, 2), "problems": problems, "ok": not problems}


def pixels(picture, width, height, ffmpeg=None):
    """A picture as red, green, and blue numbers, made smaller by averaging, and its real size."""
    command = [find_ffmpeg(ffmpeg), "-hide_banner", "-i", str(picture), "-frames:v", "1", "-vf", f"scale={width}:{height}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    done = subprocess.run(command, capture_output=True)
    shape = re.search(rb"Video:.*?(\d{2,5})x(\d{2,5})", done.stderr)
    if done.returncode or not shape or len(done.stdout) != width * height * 3:
        raise SystemExit(f"Cannot read {picture}")
    return done.stdout, (int(shape.group(1)), int(shape.group(2)))


def compare(before, after, areas="4x5", width=540, height=675, difference=None, ffmpeg=None):
    """How much two pictures of one view differ, from 0 to 255, in all and area by area, row by row from
    the top left. `differs` is the average distance of single values; `brighter` compares the averages,
    which is the fair number for grass and leaves, where no blade stands in the same place."""
    columns, rows = (int(part) for part in areas.split("x"))
    (one, first), (two, second) = (pixels(name, width, height, ffmpeg) for name in (before, after))
    if abs(first[0] * second[1] / (first[1] * second[0]) - 1) > 0.01:
        raise SystemExit(f"Not the same view: {before} has {first[0]}x{first[1]} pixels, {after} {second[0]}x{second[1]}")
    table, total = [], 0
    for row in range(rows):
        for column in range(columns):
            left, right = (3 * (width * part // columns) for part in (column, column + 1))
            lines = [slice(3 * width * line + left, 3 * width * line + right) for line in range(height * row // rows, height * (row + 1) // rows)]
            count = sum(line.stop - line.start for line in lines)
            apart = sum(abs(a - b) for line in lines for a, b in zip(one[line], two[line]))
            change = sum(sum(two[line]) - sum(one[line]) for line in lines)
            total += apart
            table.append({"row": row + 1, "column": column + 1, "differs": round(apart / count, 1), "brighter": round(change / count, 1)})
    if difference:  # black where nothing changed, four times as strong where something did
        command = [find_ffmpeg(ffmpeg), "-y", "-loglevel", "error"]
        for name in (before, after):
            command += ["-i", str(name)]
        scale = f"scale={width}:{height}:flags=area,format=gbrp"
        command += ["-filter_complex", f"[0]{scale}[a];[1]{scale}[b];[a][b]blend=all_mode=difference,lutrgb=r=4*val:g=4*val:b=4*val", "-frames:v", "1", str(difference)]
        subprocess.run(command, check=True)
    return {"before": str(before), "after": str(after), "differs": round(total / len(one), 1), "areas": table}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("serve", help="serve a folder on this computer and save the frames it sends")
    one.add_argument("page")
    one.add_argument("--frames")
    one.add_argument("--port", type=int, default=8360)
    two = commands.add_parser("encode", help="numbered pictures to MP4")
    two.add_argument("folder")
    two.add_argument("out")
    two.add_argument("--fps", type=float, default=24)
    two.add_argument("--quality", type=int, default=16, help="lower is better and larger; 16 to 20 is usual")
    two.add_argument("--size", help="for example 1080x1920, when the pictures are larger")
    three = commands.add_parser("check", help="length, size, flashes, frozen frames, jumps")
    three.add_argument("clip")
    three.add_argument("--seconds", type=float)
    three.add_argument("--size")
    three.add_argument("--fps", type=float)
    four = commands.add_parser("compare", help="how much two pictures of one view differ, area by area")
    four.add_argument("before")
    four.add_argument("after")
    four.add_argument("--areas", default="4x5", help="columns x rows")
    four.add_argument("--difference", help="also save a picture that shows where")
    for command in (two, three, four):
        command.add_argument("--ffmpeg")
    options = parser.parse_args(argv)
    if options.command == "serve":
        try:
            serve(options.page, options.frames, options.port).serve_forever()
        except KeyboardInterrupt:
            return 0
    if options.command == "encode":
        print(json.dumps(encode(options.folder, options.out, options.fps, options.quality, options.size, options.ffmpeg), indent=2))
        return 0
    if options.command == "compare":
        result = compare(options.before, options.after, options.areas, difference=options.difference, ffmpeg=options.ffmpeg)
        print(f"differs by {result['differs']} of 255; in each area: differs / brighter")
        for row in range(1, 1 + max(area["row"] for area in result["areas"])):
            print("   ".join(f"{area['differs']:5.1f} /{area['brighter']:+6.1f}" for area in result["areas"] if area["row"] == row))
        return 0
    result = check(options.clip, options.seconds, options.size, options.fps, options.ffmpeg)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
