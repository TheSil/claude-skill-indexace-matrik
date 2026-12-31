#!/usr/bin/env python3
"""Check that a finished xlsx has the structure of a register index. Changes nothing.

  python check_xlsx.py krty.xlsx

ERROR = broken structure, CHECK = suspicious content for the scan to decide.
Exit code: 0 without errors, 1 with errors.
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (NUMERIC, SHEET_NAMES, COLUMNS, AGE_PARTS, GivenNames, automatic_columns, utf8,
                      check_rows)
from build_xlsx import missing_columns, rule_ranges, sheet_columns, detect_type


def check_sheet(ws, rec_type, names):
    columns, errors = sheet_columns(ws, rec_type)
    if errors:
        return 0, 0, errors + ["the content was not checked because of the header"], []

    to_check, records, hand_colored = [], [], []
    missing = missing_columns(columns, rec_type, COLUMNS[rec_type])
    if missing:
        to_check.append("older index without the columns " + ", ".join(missing)
                        + "; build_xlsx.py --append adds them")
    rule = rule_ranges(ws)
    uncovered = []
    ids = []
    auto = automatic_columns(columns)
    data_columns = [s for s in columns if s not in auto]
    empty, last = [], 1
    for r in range(2, ws.max_row + 1):
        cells = dict(zip(columns, ws[r]))
        # A row with just an id or a pre-filled formula is not a record.
        if all(cells[s].value in (None, "") for s in data_columns):
            empty.append(r)
            continue
        last = r
        rec = {}
        for s in columns:
            cell = cells[s]
            v, address = cell.value, cell.coordinate
            if cell.fill.fill_type and s != "id":
                hand_colored.append(address)
            if not any(c1 <= cell.column <= c2 and r1 <= r <= r2
                       for c1, r1, c2, r2 in rule):
                uncovered.append(address)
            if v in (None, "") or s in auto:
                continue
            if isinstance(v, str):
                if v.startswith("=") and cell.data_type == "f":
                    errors.append(f"{address}: {s} contains a formula")
                    continue
                if v != v.strip():
                    errors.append(f"{address}: {s} has a space at the beginning or the end")
                if v.startswith("#") and cell.data_type == "e":
                    errors.append(f"{address}: {s} contains the error value {v}")
                if s in NUMERIC and re.fullmatch(r"\s*\d+\s*", v):
                    errors.append(f"{address}: {s} = {v}: number stored as text")
                v = v.strip()
            elif isinstance(v, bool) or not isinstance(v, (int, float)):
                errors.append(f"{address}: {s} = {v}: must be text or a number "
                              "(did Excel turn it into a date?)")
                continue
            elif s not in NUMERIC:
                to_check.append(f"{address}: {s} = {v}: number in a text column")
            rec[s] = int(v) if isinstance(v, float) and v.is_integer() else v
        ids.append((r, cells["id"].value))
        if "věk total" in auto:
            errors += age_errors(cells, r)
        records.append((f"row {r}", rec))

    gaps = [r for r in empty if r < last]
    if gaps:
        errors.append("empty rows between records: " + ", ".join(map(str, gaps[:10])))
    errors += id_errors(ids)
    if not rule:
        errors.append("missing conditional formatting for '?'")
    elif uncovered:
        errors.append(f"the rule for '?' does not cover {len(uncovered)} cells, "
                      f"e.g. {', '.join(uncovered[:5])}")
    if hand_colored:
        to_check.append(f"cells coloured by hand ({len(hand_colored)}): "
                        f"{', '.join(hand_colored[:5])}; red should come only from the rule")

    uncertain = sum("?" in str(v) for _, rec in records for v in rec.values())
    content, conversions, unknown = check_rows(records, rec_type, names)
    content += [f"given name not in the table: {s} ({', '.join(m[:5])})" 
                for s, m in unknown.items()]
    to_check += [f"given name not normalized: {p} ({n}×)" for p, n in conversions.items()]
    return len(records), uncertain, errors, to_check + content


def age_errors(cells, r):
    ages = [cells[s] for s in AGE_PARTS]
    total = cells["věk total"]
    is_filled = any(b.value not in (None, "") for b in ages)
    if total.value in (None, ""):
        return [f"{total.coordinate}: missing the věk total formula"] if is_filled else []
    if total.data_type != "f":
        return [f"{total.coordinate}: věk total is a fixed value instead of a formula"]
    links = set(re.findall(r"\$?([A-Z]{1,3})\$?(\d+)", str(total.value)))
    expected = {(get_column_letter(b.column), str(r)) for b in ages}
    if links != expected:
        return [f"{total.coordinate}: the věk total formula does not refer to R, M, D, H of its "
                "row"]
    return []


def id_errors(ids):
    errors = []
    invalid = [r for r, i in ids if not isinstance(i, int) or isinstance(i, bool)]
    if invalid:
        errors.append("id missing or not an integer in rows: "
                      + ", ".join(map(str, invalid[:10])))
    valid = [i for r, i in ids if r not in invalid]
    repeated = [i for i, n in Counter(valid).items() if n > 1]
    if repeated:
        errors.append("repeated ids: " + ", ".join(map(str, repeated[:10])))
    elif not invalid and valid != list(range(1, len(valid) + 1)):
        errors.append("ids are not a continuous series 1, 2, 3… in row order")
    return errors


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file", nargs="+", type=Path)
    a = p.parse_args()
    names = GivenNames()

    error_total = 0
    for file in a.file:
        if not file.is_file():
            sys.exit(f"ERROR: file does not exist: {file}")
        wb = load_workbook(file)
        recognized = 0
        for ws in wb.worksheets:
            rec_type = detect_type(ws, [b.value for b in ws[1]])
            if not rec_type:
                print(f"{file.name} / {ws.title}: not a register index, skipped")
                continue
            recognized += 1
            count, uncertain, errors, to_check = check_sheet(ws, rec_type, names)
            if ws.title != SHEET_NAMES[rec_type]:
                to_check.insert(0, f"the sheet is not named {SHEET_NAMES[rec_type]}")
            state = "structure ok" if not errors else f"errors: {len(errors)}"
            print(f"{file.name} / {ws.title} ({rec_type}): {state}, "
                  f"records: {count}, uncertain cells: {uncertain}")
            for text in errors:
                print(f"  ERROR: {text}")
            for text in to_check:
                print(f"  CHECK: {text}")
            error_total += len(errors)
        if not recognized:
            print(f"ERROR: {file.name} has no sheet with a register index")
            error_total += 1
    sys.exit(1 if error_total else 0)


if __name__ == "__main__":
    main()
