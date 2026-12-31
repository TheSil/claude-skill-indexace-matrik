#!/usr/bin/env python3
"""Check the skill's JSON by its "format": reading, main data, review or dictionary. Read-only.

  python check_json.py readings/0012.json
  python check_json.py readings --scans scans/
  python check_json.py dictionary.json review.json data.json

ERROR = must be fixed, CHECK = look at the scan again. Exit code 1 on error.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (FORMATS, load_json, uncertain_fields, check_format, json_files, utf8,
                      check_reading, check_dictionary)


def size_error(data, folder):
    """Crop percentages only make sense against the right scan."""
    from PIL import Image, ImageOps
    scan = data["scan"]
    path = folder / scan["file"]
    if not path.is_file():
        return [f"scan {scan['file']} is not in folder {folder}"]
    if path.suffix.lower() == ".pdf":
        return []
    with Image.open(path) as img:
        dimensions = ImageOps.exif_transpose(img).size
    if dimensions != (scan["width"], scan["height"]):
        return [f"the scan is {dimensions[0]}×{dimensions[1]} px, recorded "
                f"{scan['width']}×{scan['height']}"]
    return []


NEARBY = 10  # also scribes this many scans before and after the chunk; a hand changes gradually


def print_for_reader(data, scans):
    """One item per line, without forms, places and people: those would bias the reading."""
    numbers = [int(c) for c in re.findall(r"\d+", scans)]
    for field in "rules", "scribes", "abbreviations", "notes":
        entries = data.get(field) or []
        if field == "scribes" and numbers:
            everything = len(entries)
            entries = [x for x in entries
                       if any(int(x.get("from") or 0) - NEARBY <= c
                              <= int(x.get("to") or 10**6) + NEARBY for c in numbers)]
            field += f" (near your scans, {len(entries)} of {everything})"
        print(f"{field}:")
        for x in entries:
            print(" ", json.dumps(x, ensure_ascii=False))


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", nargs="+", help=".json files or folders")
    p.add_argument("--scans", type=Path,
                   help="folder of scans; checks the image size of readings too")
    p.add_argument("--for-reader", nargs="?", const="", metavar="SCANS",
                   help="print only what a reader may see before reading; "
                   "with scans (0012,0013) only the scribes near them")
    a = p.parse_args()
    if a.for_reader is not None:
        for file in json_files(a.input):
            print_for_reader(load_json(file)[0] or {}, a.for_reader)
        return
    failed = 0
    for file in json_files(a.input):
        data, error = load_json(file)
        format_ = data.get("format") if isinstance(data, dict) else None
        to_check = []
        if error:
            errors = [error]
        elif format_ == "register-reading/1":
            errors, to_check = check_reading(data)
        elif format_ == "register-dictionary/1":
            errors = check_dictionary(data)
        elif format_ in FORMATS:
            errors = check_format(data, format_)
        else:
            errors = ["unknown format; expected " + ", ".join(FORMATS)]
        if a.scans and not errors and format_ == "register-reading/1":
            errors += size_error(data, a.scans)
        label = f"ok ({format_})"
        if not errors and "records" in data:
            uncertain_count = sum(len(uncertain_fields(rec)) for rec in data["records"])
            label += f", records: {len(data['records'])}, uncertain fields: {uncertain_count}"
        print(f"{file.name}: " + (f"errors: {len(errors)}" if errors else label))
        for text in errors:
            print(f"  ERROR: {text}")
        for text in to_check:
            print(f"  CHECK: {text}")
        failed += bool(errors)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
