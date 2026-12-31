#!/usr/bin/env python3
"""Correct one field in a reading, log it in corrections.csv and check the reading again.

  python correct.py readings 0012-3 "godparents[2].surname" Nowak --reason "crop 3, V as in Václav"
  python correct.py readings 0012-3 father.surname "Nowak?" --other Nowok --reason "o also possible"
  python correct.py readings 0012-3 father.occupation --delete --reason "belongs to the witness"
  python correct.py readings --batch fixes.txt      lines record;field;value;reason;other|other

In a batch an empty value deletes the field. A bad line is reported and the others are saved.

The number in brackets is the person's id. A new value without a question mark also drops
the other possible readings of that field.
"""
import argparse
import csv
import datetime
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import fail, load_json, set_field, get_field, utf8, check_reading

LOG = ["record", "field", "was", "now", "reason", "when"]


def batch(a):
    """Several corrections from a file; return how many lines failed."""
    invalid = 0
    with open(a.batch, encoding="utf-8-sig", newline="") as f:
        for r in csv.reader(f, delimiter=";", quoting=csv.QUOTE_NONE):
            if not any(map(str.strip, r)):
                continue
            r = [x.strip() for x in r] + [""] * (5 - len(r))
            try:
                if len(r) > 5 or not all(r[i] for i in (0, 1, 3)):
                    fail("a line must be record;field;value;reason;other|other, with no further ;")
                correct(argparse.Namespace(
                    readings=a.readings, record=r[0], field=r[1], value=r[2] or None,
                    delete=not r[2], reason=r[3], other=[j for j in r[4].split("|") if j]))
            except SystemExit as e:
                invalid += 1
                print(f"{r[0]} {r[1]}: {e}")
    return invalid


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("readings", type=Path, help="folder of readings")
    p.add_argument("record", nargs="?", help="record id, e.g. 0012-3")
    p.add_argument("field", nargs="?", help="path to the field")
    p.add_argument("value", nargs="?")
    p.add_argument("--other", action="append", default=[],
                   help="another possible reading; may be repeated")
    p.add_argument("--delete", action="store_true", help="remove the field")
    p.add_argument("--reason")
    p.add_argument("--batch", type=Path, metavar="FILE", help="several corrections at once")
    a = p.parse_args()
    if a.batch:
        if a.record or a.delete or a.other or a.reason:
            p.error("--batch has everything in the file")
        sys.exit(1 if batch(a) else 0)
    if not (a.record and a.field and a.reason):
        p.error("missing record, field or --reason")
    correct(a)


def correct(a):
    """One correction; an error ends the script, in a batch only its line."""
    if (a.value is None) != a.delete:
        fail("give a new value, or --delete")
    scan, _, number = a.record.rpartition("-")
    file = a.readings / f"{scan}.json"
    data, error = load_json(file)
    if error:
        fail(f"{file}: {error}")
    rec = next((x for x in data["records"] if str(x["id"]) == number), None)
    if rec is None:
        fail(f"{file}: there is no record {number}")
    original_errors = set(check_reading(json.loads(json.dumps(data)))[0])
    was = get_field(rec, a.field)
    if isinstance(was, (dict, list)) and not a.delete:
        fail(f"{a.field} is not a simple value, be more specific")
    if was is None and a.delete:
        fail(f"{a.field} is not in the record")
    if a.delete and a.field.endswith("]"):
        fail("delete a whole person directly in the reading file")
    other = [j for j in rec.pop("other_readings", []) if j["field"] != a.field]
    other += [{"field": a.field, "reading": j} for j in a.other]
    if other:
        rec["other_readings"] = other

    # text, number or yes/no: the format decides, not the current value
    options = [a.value]
    if a.value in ("true", "false"):
        options = [a.value == "true"]
    elif re.fullmatch(r"\d+(\.\d+)?", a.value or ""):
        options.append(float(a.value) if "." in a.value else int(a.value))
    for new_value in options:
        set_field(rec, a.field, new_value)
        errors = [c for c in check_reading(json.loads(json.dumps(data)))[0]
                  if c not in original_errors]
        if not errors:
            break
    if errors:
        fail("the correction would break the format, nothing was saved:\n  " + "\n  ".join(errors))
    file.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
    log = a.readings.resolve().parent / "corrections.csv"
    is_new = not log.exists()
    with open(log, "a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        if is_new:
            w.writerow(LOG)
        w.writerow([a.record, a.field, was, new_value, a.reason,
                    datetime.datetime.now().isoformat(" ", "minutes")])
    print(f"{a.record} {a.field}: {was} → {'deleted' if a.delete else new_value}")


if __name__ == "__main__":
    main()
