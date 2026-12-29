#!/usr/bin/env python3
"""Check that every media file has a recorded origin and license, and print the credits.

The register is a JSON file you keep next to the assets. Standard library only: no network,
and nothing is written.

  python3 asset_register.py check register.json --assets assets/ [--non-commercial] [--json]
  python3 asset_register.py credits register.json [--all] [--json]

Register format (`file` is relative to the assets folder; `*` matches any text, folders included):

  {"assets": [{"file": "textures/oak_*.webp", "title": "Oak veneer", "author": "Name",
               "source": "https://example.com/oak", "license": "CC-BY-4.0",
               "retrieved": "2026-01-31", "changes": "resized, converted to WebP"}]}

The check compares recorded facts with a list of known licenses. It is not legal advice and
cannot tell whether a recorded fact is true.

Exit code: 0 passes, 1 a file or an entry needs attention, 2 the register cannot be read.
"""

import argparse
from datetime import datetime
from fnmatch import fnmatchcase
import json
from pathlib import Path
import sys

MEDIA = {
    ".glb", ".gltf", ".fbx", ".obj", ".blend", ".usd", ".usda", ".usdc", ".usdz", ".stl", ".3mf", ".ply", ".spz", ".splat",
    ".png", ".jpg", ".jpeg", ".webp", ".avif", ".ktx2", ".tif", ".tiff", ".tga", ".hdr", ".exr", ".psd",
    ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".mp4", ".webm", ".mov", ".bvh", ".ttf", ".otf", ".woff", ".woff2",
}
# license: (needs credit, allows commercial use, allows changes, note)
SHARE_ALIKE = "share-alike: an adapted version must carry the same license"
LICENSES = {
    "CC0-1.0": (False, True, True, ""),
    "PDM-1.0": (False, True, True, "public domain mark: confirm it also applies in your country"),
    "CC-BY-3.0": (True, True, True, ""),
    "CC-BY-4.0": (True, True, True, ""),
    "CC-BY-SA-3.0": (True, True, True, SHARE_ALIKE),
    "CC-BY-SA-4.0": (True, True, True, SHARE_ALIKE),
    "CC-BY-NC-4.0": (True, False, True, ""),
    "CC-BY-NC-SA-4.0": (True, False, True, SHARE_ALIKE),
    "CC-BY-ND-4.0": (True, True, False, ""),
    "CC-BY-NC-ND-4.0": (True, False, False, ""),
    "MIT": (True, True, True, "keep the copyright and license text with the files"),
    "BSD-3-Clause": (True, True, True, "keep the copyright and license text with the files"),
    "Apache-2.0": (True, True, True, "keep the license text and any NOTICE file"),
    "OFL-1.1": (True, True, True, "a changed font must not keep a reserved font name"),
    "ODbL-1.0": (True, True, True, "map data: a derived database must be offered under the same license"),
}
CREATIVE_COMMONS = {name: "https://creativecommons.org/licenses/{}/{}/".format(*name[3:].lower().rsplit("-", 1))
                    for name in LICENSES if name.startswith("CC-BY")}
# Assets that no public license covers. Each needs its own evidence.
SPECIAL = {
    "LicenseRef-Own": ((), "made by the project"),
    "LicenseRef-Purchased": (("source", "proof", "terms"), "bought: `proof` says where the receipt is kept"),
    "LicenseRef-Terms": (("source", "terms"), "covered by a service's own terms: `terms` is the address of that page"),
    "LicenseRef-Permission": (("source", "proof"), "written permission: `proof` says where it is kept"),
    "LicenseRef-Generated": (("source", "terms"), "made by an AI service: `terms` is the page of the plan that was used"),
}
REQUIRED = ("file", "title", "source", "license", "retrieved")


class BadRegister(ValueError):
    pass


def load(path):
    try:
        register = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise BadRegister("{} is not valid JSON: {}".format(path.name, error))
    assets = register.get("assets") if isinstance(register, dict) else None
    if not isinstance(assets, list) or not all(isinstance(item, dict) for item in assets):
        raise BadRegister('{} needs an "assets" list of objects'.format(path.name))
    return assets


def text(entry, key):
    value = entry.get(key)
    return value.strip() if isinstance(value, str) else ""


def check_entry(entry, commercial=True):
    """(problems, notes) for one register entry."""
    problems, notes = [], []
    license_id = text(entry, "license")
    own = license_id == "LicenseRef-Own"
    required = ("file", "title", "license") if own else REQUIRED
    problems += ["`{}` is empty".format(key) for key in required if not text(entry, key)]
    if text(entry, "source") and not own and not text(entry, "source").startswith(("https://", "http://")):
        problems.append("`source` must be the web address of the asset")
    if text(entry, "retrieved"):
        try:
            datetime.strptime(text(entry, "retrieved"), "%Y-%m-%d")
        except ValueError:
            problems.append("`retrieved` must be a date such as 2026-01-31")
    if license_id in LICENSES:
        credit, allows_commercial, allows_changes, note = LICENSES[license_id]
        if credit and not text(entry, "author"):
            problems.append("{} requires credit, and `author` is empty".format(license_id))
        if commercial and not allows_commercial:
            problems.append("{} does not allow commercial use".format(license_id))
        if not allows_changes:
            problems.append("{} does not allow a changed version; resizing, converting, or relighting may count".format(license_id))
        if note:
            notes.append(note)
    elif license_id in SPECIAL:
        needed, note = SPECIAL[license_id]
        problems += ["{} needs `{}`".format(license_id, key) for key in needed if key not in REQUIRED and not text(entry, key)]
        if license_id == "LicenseRef-Generated":
            notes.append("rights to generated output depend on the plan and the country")
    elif license_id:
        problems.append("license `{}` is not in the known list; read its terms, then record it as "
                        "LicenseRef-Terms with the address of those terms".format(license_id))
    return problems, notes


def media_files(folder):
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*")
                  if path.is_file() and path.suffix.lower() in MEDIA
                  and not any(part.startswith(".") for part in path.relative_to(folder).parts))


def check(assets, folder=None, commercial=True):
    problems, notes, covered = [], [], {}
    names = media_files(folder) if folder else []
    for number, entry in enumerate(assets, 1):
        pattern = text(entry, "file")
        label = pattern or "entry {}".format(number)
        found, extra = check_entry(entry, commercial)
        problems += [{"item": label, "problem": item} for item in found]
        notes += [{"item": label, "note": item} for item in extra]
        if folder and pattern:
            matches = [name for name in names if fnmatchcase(name, pattern)]
            if not matches:
                problems.append({"item": label, "problem": "no file matches this entry"})
            for name in matches:
                covered.setdefault(name, []).append(label)
    for name in names:
        if name not in covered:
            problems.append({"item": name, "problem": "no recorded origin or license"})
        elif len(covered[name]) > 1:
            problems.append({"item": name, "problem": "covered by more than one entry: {}".format(", ".join(covered[name]))})
    return {"status": "FAIL" if problems else "PASS", "entries": len(assets),
            "files": len(names) if folder else None, "problems": problems, "notes": notes}


def credit_line(entry):
    license_id = text(entry, "license")
    name = license_id
    if license_id in CREATIVE_COMMONS:
        name = "{} ({})".format(license_id.replace("CC-BY", "CC BY").replace("-4.0", " 4.0").replace("-3.0", " 3.0"),
                                CREATIVE_COMMONS[license_id])
    parts = ['"{}"'.format(text(entry, "title") or text(entry, "file"))]
    if text(entry, "author"):
        parts.append("by " + text(entry, "author"))
    line = " ".join(parts) + ", " + name + "."
    if text(entry, "source").startswith("http"):
        line += " Source: " + text(entry, "source") + "."
    if text(entry, "changes"):
        line += " Changes: " + text(entry, "changes").rstrip(".") + "."
    return line


def needs_credit(entry):
    known = LICENSES.get(text(entry, "license"))
    return known[0] if known else entry.get("credit") is True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    checker = commands.add_parser("check", help="find media without a recorded origin and license")
    checker.add_argument("register", type=Path)
    checker.add_argument("--assets", type=Path, help="folder whose media files must all be recorded")
    checker.add_argument("--non-commercial", action="store_true", help="accept licenses that forbid commercial use")
    checker.add_argument("--json", action="store_true")
    printer = commands.add_parser("credits", help="print the credit lines the licenses require")
    printer.add_argument("register", type=Path)
    printer.add_argument("--all", action="store_true", help="also list assets that need no credit")
    printer.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        assets = load(args.register)
        if args.command == "check" and args.assets and not args.assets.is_dir():
            raise BadRegister("no such folder: {}".format(args.assets))
    except (OSError, BadRegister) as error:
        print("Cannot check: {}".format(error), file=sys.stderr)
        return 2

    if args.command == "credits":
        lines = [credit_line(entry) for entry in assets if args.all or needs_credit(entry)]
        silent = 0 if args.all else len(assets) - len(lines)
        if args.json:
            print(json.dumps({"credits": lines, "without_required_credit": silent}, indent=2))
        else:
            print("\n".join(lines) if lines else "No recorded license requires a credit line.")
            if silent:
                print("{} more asset(s) need no credit; list them with --all.".format(silent))
        return 0

    report = check(assets, args.assets, commercial=not args.non_commercial)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("{}: {} entr{}{}, {} problem(s)".format(
            report["status"], report["entries"], "y" if report["entries"] == 1 else "ies",
            "" if report["files"] is None else ", {} media file(s)".format(report["files"]), len(report["problems"])))
        for item in report["problems"]:
            print("  {}: {}".format(item["item"], item["problem"]))
        for item in report["notes"]:
            print("  note, {}: {}".format(item["item"], item["note"]))
        if args.assets is None:
            print("  NOT RUN: files were not compared with the register; add --assets FOLDER")
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
