#!/usr/bin/env python3
"""Check a library of 3D assets with levels of detail against the data file that lists them.

Standard library only. Reads files, uses no network, and writes only the file named after `stamp ... --out`.

  python3 library_check.py check data-aset.json --assets aset-glb/ [--kind kendaraan] [--json]
  python3 library_check.py stamp data-aset.json --assets aset-glb/ --out data-aset.json

The data file is {"aset": [{"jenis": "kendaraan", "kunci": "skutik_2022", "berkas": ["..._lod0.glb", ...],
"segitiga": [40867, 12448, 4546], "lisensi": "LicenseRef-Own", "sumber": "...", "sha256": ["...", ...]}]}.
English names work as well: assets, kind, key, files, triangles, license, source.

`check` reports missing, damaged, and changed files; triangles that differ from the record or grow with the
distance; no license, or one that forbids a game; no source; pictures larger than the level needs; and lamps
or plates of the near level that a farther level has lost. `stamp` records the SHA-256 of every file.

It reads names and numbers. It cannot see a wrong colour: compare the levels as pictures for that.

Exit code: 0 passes, 1 an asset needs attention, 2 the data file cannot be read.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from glb_budget import Unreadable, geometry, image_bytes, image_memory, read_model, used_images  # noqa: E402

ENGLISH = {"aset": "assets", "jenis": "kind", "kunci": "key", "berkas": "files", "segitiga": "triangles",
           "lisensi": "license", "sumber": "source"}
FORBIDDEN = re.compile(r"-N[CD]\b")
LONGEST_SIDE = (2048, 1024, 512, 256)
# What a player notices when it disappears: materials of the near level, and what may stand for them farther away
ROLES = (("front lamp", r"nyala_(utama|kuningan)|head_?lamp", r"nyala_(utama|kuningan|depan)|head_?lamp"),
         ("rear lamp", r"nyala_(belakang|rem)|(tail|brake)_?lamp", r"nyala_(belakang|rem)|(tail|brake)_?lamp"),
         ("number plate", r"pelat|(number_?)?plate", r"pelat|(number_?)?plate"))


def field(entry, name, default=None):
    return entry.get(name, entry.get(ENGLISH.get(name, name), default))


def read_level(path):
    """(triangles, names of the materials in use, longest side of a picture) of one model file."""
    try:
        document, binary = read_model(path)
        triangles, _, used = geometry(document)
        names = [document["materials"][index].get("name", "") for index in used]
        sides = [max(image_memory(image_bytes(document, binary, path, document["images"][index]))[:2])
                 for index in used_images(document, used)]
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise Unreadable("the description of the model is damaged") from error
    return triangles, names, max(sides, default=0)


def check_asset(entry, assets):
    """Everything wrong with one asset, one sentence each."""
    names, problems, levels = field(entry, "berkas") or [], [], []
    recorded, sums = field(entry, "segitiga") or [], entry.get("sha256") or []
    if not names:
        problems.append("no files recorded")
    for place, name in enumerate(names):
        path = assets / name
        if assets.resolve() not in path.resolve().parents:
            problems.append("{}: outside the folder with assets".format(name))
        elif not path.is_file():
            problems.append("{}: missing".format(name))
        else:
            try:
                levels.append(read_level(path))
            except Unreadable as error:
                problems.append("{}: {}".format(name, error))
            if place < len(sums) and sums[place] != hashlib.sha256(path.read_bytes()).hexdigest():
                problems.append("{}: changed since it was recorded".format(name))
    if len(levels) == len(names) > 1:           # a single file holds all levels: the counts below do not apply
        near = levels[0][1]
        for place, (name, (triangles, materials, side)) in enumerate(zip(names, levels)):
            if place < len(recorded) and recorded[place] != triangles:
                problems.append("{}: {} triangles, recorded {}".format(name, triangles, recorded[place]))
            if place and triangles > levels[place - 1][0]:
                problems.append("{}: more triangles than the nearer level".format(name))
            if side > LONGEST_SIDE[min(place, 3)]:
                problems.append("{}: picture of {} pixels, this level needs {}".format(name, side, LONGEST_SIDE[min(place, 3)]))
            for label, wanted, accepted in ROLES:
                if any(re.match(wanted, one) for one in near) and not any(re.match(accepted, one) for one in materials):
                    problems.append("{}: the {} of the near level is gone".format(name, label))
    license_name = field(entry, "lisensi")
    if not license_name:
        problems.append("no license recorded")
    elif FORBIDDEN.search(license_name):
        problems.append("{} forbids a changed version or commercial use".format(license_name))
    if license_name != "LicenseRef-Own" and not field(entry, "sumber"):
        problems.append("no source recorded")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "stamp"):
        command = commands.add_parser(name)
        command.add_argument("data", type=Path)
        command.add_argument("--assets", type=Path, required=True)
        if name == "check":
            command.add_argument("--kind")
            command.add_argument("--json", action="store_true")
        else:
            command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.data.read_text(encoding="utf-8"))
        entries = field(document, "aset")
        if args.command == "stamp":
            for entry in entries:
                entry["sha256"] = [hashlib.sha256((args.assets / name).read_bytes()).hexdigest() for name in field(entry, "berkas")]
            args.out.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print("stamped {} asset(s)".format(len(entries)))
            return 0
        entries = [entry for entry in entries if not args.kind or field(entry, "jenis") == args.kind]
        if not entries:
            raise ValueError("no asset of this kind is listed")
        report = [{"asset": "{}/{}".format(field(entry, "jenis"), field(entry, "kunci")), "problems": check_asset(entry, args.assets)} for entry in entries]
    except (OSError, ValueError, TypeError, AttributeError) as error:
        print("BLOCKED: {}: {}".format(args.data, error), file=sys.stderr)
        return 2
    failed = [row for row in report if row["problems"]]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for row in failed:
            for problem in row["problems"]:
                print("FAIL {}: {}".format(row["asset"], problem))
        print("{}: {} asset(s), {} with problems".format("FAIL" if failed else "PASS", len(report), len(failed)))
        print("NOT RUN: colour. Compare neighbouring levels as pictures")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
