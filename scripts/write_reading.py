#!/usr/bin/env python3
"""Turn a reader's short lines (standard input) into readings/0012.json and check it.

  python write_reading.py readings/0012.json <<'END'          the scan comes from progress.json
  python write_reading.py readings/0012.json --scan scans/0012.jpg <<'END'
  python write_reading.py readings/0012.json --update <<'END'  replace only the records given

The lines are described in references/format.md, samples are in assets/. A record with a bad
line is left out and reported, the others are saved; send it again with --update.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (RELATIONSHIPS, check_reading, fail, load_json, utf8)

ROLES = {"birth": {"child": 0, "father": 0, "mother": 0, "godparent": "godparents"},
         "marriage": {"groom": 0, "bride": 0, "witness": "witnesses"},
         "death": {"deceased": 0}}
FLAGS = {"died", "wife_of_previous", "uncertain"}
DATES = {"birth_date", "baptism_date", "date", "death_date", "burial_date"}
RECORD = {"folio", "place", "house_number", "cause_of_death", *DATES}
PERSON = {"maiden_surname", "alias", "occupation", "place", "house_number", "marital_status",
          "sex", "relationship_text"}
UNITS = {"y": "years", "m": "months", "d": "days", "h": "hours"}
NUMBER = r"\d+(?:\.\d+)?"


def number(text):
    if not re.fullmatch(NUMBER, text):
        return text
    return float(text) if "." in text else int(text)


def segments(line):
    return [x.strip() for x in re.split(r"\s\|(?:\s|$)", line)]


def pair(text, name):
    """"key rest" → (key, rest)."""
    k, _, value = text.partition(" ")
    if not k:
        raise ValueError(f"{name}: nothing between two |")
    return k, value.strip()


def crops(text, columns):
    """"18-31", "3-49.5:18-31"; more pieces with a comma, one on another scan with @file."""
    result = []
    for piece in text.split(","):
        area, _, scan = piece.strip().partition("@")
        m = re.fullmatch(rf"(?:({NUMBER})-({NUMBER}):)?({NUMBER})-({NUMBER})", area)
        if not m:
            raise ValueError(f"crop '{piece}': write y0-y1 or x0-x1:y0-y1 in percent")
        x0, x1 = (m[1], m[2]) if m[1] else columns or (None, None)
        if x0 is None:
            raise ValueError("crop: the page line has no 'x', write x0-x1:y0-y1")
        result.append({**dict(zip(("x0", "y0", "x1", "y1"), map(number, (x0, m[3], x1, m[4])))),
                       **({"scan": scan} if scan else {})})
    return result


class Record:
    """One record being put together; people are nested by the number of dashes."""

    def __init__(self, line, page):
        first, *others = segments(line)
        m = re.fullmatch(r"#(\d+) (\w+) (.+)", first)
        if not m or m[2] not in ROLES:
            raise ValueError("a record starts with '#1 birth 18-31' (birth, marriage or death)")
        self.data = {"id": int(m[1]), "type": m[2], "page": page["page"]}
        if "folio" in page:
            self.data["folio"] = page["folio"]
        self.data["crop"] = crops(m[3], page.get("x"))
        self.other, self.path = [], []
        for text in others:
            self.field(*pair(text, "record"))

    def put(self, holder, name, text, path):
        """Store a value; {a; b} after it are its other possible readings."""
        m = re.fullmatch(r"(.*?)\s*\{(.*)\}", text)
        if m:
            text = m[1]
            self.other += [{"field": path + name, "reading": x.strip()} for x in m[2].split(";")]
        if not text:
            raise ValueError(f"{name}: empty value; leave the field out")
        if name in holder:
            raise ValueError(f"{name} is there twice")
        holder[name] = text

    def field(self, name, value):
        d = self.data
        if name in RECORD:
            self.put(d, name, value, "")
        elif name == "note":
            d.setdefault("notes", []).append(value)
        elif name == "annotation":
            written, _, date = value.partition(" = ")
            d.setdefault("annotations", []).append({"written": written,
                                                    **({"date": date} if date else {})})
        elif name == "entry_state":
            kind, _, reason = value.partition(" = ")
            d[name] = {"kind": kind, "reason": reason}
        elif name == "multiple_birth":
            count, _, written = value.partition(" = ")
            d[name] = {"count": number(count), **({"written": written} if written else {})}
        elif name in ("siblings", "uncertain") and "multiple_birth" in d:
            d["multiple_birth"][name] = value.replace(",", " ").split() if value else True
        elif name == "other":  # for what has no place of its own, such as an age
            field, _, reading = value.partition(" = ")
            self.other.append({"field": field, "reading": reading})
        else:
            raise ValueError(f"unknown field '{name}' of a record")

    def person(self, line):
        dashes = re.match(r"-*", line)[0]
        first, *others = segments(line[len(dashes):].strip())
        role, names = pair(first, "person")
        if dashes:
            if len(self.path) < len(dashes):
                raise ValueError("a relative (-) must stand below the person it belongs to")
            del self.path[len(dashes):]
            if role.rstrip("?") not in RELATIONSHIPS and role != "?":
                raise ValueError(f"unknown relationship '{role}'")
            path, holder = self.path[-1]
            listed = holder.setdefault("relatives", [])
            o, path = {"id": len(listed) + 1, "relationship": role}, f"{path}.relatives"
        else:
            roles = ROLES[self.data["type"]]
            if role not in roles:
                raise ValueError(f"unknown word '{role}'; people here: {', '.join(roles)}, "
                                 "relatives start with -")
            if roles[role]:
                path = roles[role]
                listed = self.data.setdefault(path, [])
                o = {"id": len(listed) + 1}
            else:
                o, path, listed = {}, role, None
                if role in self.data:
                    raise ValueError(f"{role} is there twice")
                self.data[role] = o
            self.path = []
        if listed is not None:
            listed.append(o)
            path += f"[{o['id']}]"
        self.path.append((path, o))
        given, *surname = re.split(r"(?:^|\s)/(?:\s|$)", names)
        if len(surname) > 1:
            raise ValueError("only one / between the given name and the surname")
        for name, value in (("given_name", given), ("surname", "".join(surname))):
            if value.strip():
                self.put(o, name, value.strip(), path + ".")
        for text in others:
            name, value = pair(text, role)
            if name in FLAGS and not value:
                o[name] = True
            elif name == "legitimate":
                o[name] = {"true": True, "false": False}.get(value, value)
            elif name == "age":
                self.age(o, value, path)
            elif name in PERSON:
                self.put(o, name, value, path + ".")
            else:
                raise ValueError(f"unknown field '{name}' of a person")

    def age(self, o, value, path):
        """"hebd: 1 = 7d", "An: 6 = 6y 3m"; an uncertain number is 6?y."""
        written, sign, numbers = value.rpartition("=") if "=" in value else (value, "", "")
        o["age"] = {}
        if written.strip():
            self.put(o["age"], "written", written.strip(), f"{path}.age.")
        for piece in numbers.split():
            if not re.fullmatch(r"[\d.?]+[ymdh]", piece):
                raise ValueError(f"age '{piece}': write numbers as 6y 3m 7d 12h")
            o["age"][UNITS[piece[-1]]] = number(piece[:-1])

    def result(self):
        if self.other:
            self.data["other_readings"] = self.other
        return self.data


def parse(text):
    """Return (reading without the scan, errors); a record with an error is left out."""
    data, errors, page, rec, failed = {"pages": [], "records": []}, [], None, None, False

    def finish():
        if rec and not failed:
            data["records"].append(rec.result())

    for i, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            if line[0] in "#!" or re.match(r"(page|reason) ", line):
                finish()
                rec, new_record, failed = None, line[0] == "#", False
                if line[0] == "!":
                    data.setdefault("remarks", []).append(line[1:].strip())
                elif line.startswith("reason "):
                    data["reason"] = line[7:].strip()
                elif new_record:
                    if page is None:
                        raise ValueError("the first line must be 'page left | folio 48 | count 7 "
                                         "| x 3-49.5'")
                    rec = Record(line, page)
                else:
                    fields = dict(pair(x, "page") for x in segments(line))
                    unknown = set(fields) - {"page", "folio", "count", "x"}
                    if unknown or "count" not in fields:
                        raise ValueError("page line: page left | folio 48 | count 7 | x 3-49.5")
                    page = {**fields, "x": fields["x"].split("-") if "x" in fields else None}
                    data["pages"].append({k: number(v) if k == "count" else v
                                          for k, v in fields.items() if k != "x"})
            elif rec:
                rec.person(line)
            elif not failed:
                raise ValueError("a person without a record")
        except ValueError as e:
            errors.append(f"line {i}: {e}\n      {line[:100]}")
            failed = True
    finish()
    return data, errors


def scan_entry(a):
    """What the reading says about its scan: file, size and position."""
    from prepare_scan import pages
    progress = load_json("progress.json")[0] or {}
    entry = next((s for s in progress.get("scans", []) if s["id"] == a.reading.stem), None)
    if a.scan:
        path, entry = a.scan, {"file": a.scan.name}
        entry.update({"pdf_page": a.pdf_page} if a.pdf_page else {})
    elif entry:
        path = Path(progress["scans_folder"]) / entry["file"]
    else:
        fail(f"scan {a.reading.stem} is not in progress.json, give --scan FILE")
    if not path.is_file():
        fail(f"scan does not exist: {path}")
    page = entry.get("pdf_page")
    _, img = next(iter(pages(path, {page} if page else None)))
    return {**{k: v for k, v in entry.items() if k != "id"},
            "width": img.width, "height": img.height}


def merge(old, new):
    """Replace or add the records and pages of a repeated input; the rest stays."""
    side = ["left", "right", "full"]
    for p in new["pages"]:
        old["pages"] = [x for x in old["pages"] if x["page"] != p["page"]] + [p]
    old["pages"].sort(key=lambda p: side.index(p["page"]) if p["page"] in side else 9)
    for rec in new["records"]:
        same = [i for i, x in enumerate(old["records"]) if x["id"] == rec["id"]]
        if same:
            old["records"][same[0]] = rec
            continue
        place = (side.index(rec["page"]), rec["crop"][0]["y0"])
        i = next((i for i, x in enumerate(old["records"])
                  if (side.index(x["page"]), x["crop"][0]["y0"]) > place), len(old["records"]))
        old["records"].insert(i, rec)
    if "remarks" in new:
        old["remarks"] = list(dict.fromkeys(old.get("remarks", []) + new["remarks"]))
    if "reason" in new:
        old["reason"] = new["reason"]
    return old


def main():
    utf8()
    sys.stdin.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("reading", type=Path, help="readings/0012.json")
    p.add_argument("--scan", type=Path, help="scan file, when there is no progress.json")
    p.add_argument("--pdf-page", type=int)
    p.add_argument("--update", action="store_true",
                   help="replace or add only the records in the input")
    a = p.parse_args()
    if a.reading.exists() and not a.update:
        fail(f"{a.reading} exists already. To send some records again use --update; one field is "
             "corrected with correct.py")
    if a.update and not a.reading.exists():
        fail(f"{a.reading} does not exist yet, leave out --update")
    new, errors = parse(sys.stdin.read())
    if a.update:
        old, error = load_json(a.reading)
        if error:
            fail(f"{a.reading}: {error}")
        data = merge(old, new)
    else:
        data = {"format": "register-reading/1", "scan": scan_entry(a), **new}
    a.reading.parent.mkdir(parents=True, exist_ok=True)
    a.reading.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8", newline="\n")
    invalid, to_check = check_reading(data)
    print(f"{a.reading.name}: records: {len(data['records'])}"
          + (f", errors: {len(errors) + len(invalid)}" if errors or invalid else ", ok"))
    for text in errors:
        print(f"  ERROR: {text}")
    if errors:
        print("  The records with a bad line were not saved, send only them again with --update.")
    for text in invalid:
        print(f"  ERROR: {text}")
    for text in to_check:
        print(f"  CHECK: {text}")
    sys.exit(1 if errors or invalid else 0)


if __name__ == "__main__":
    main()
