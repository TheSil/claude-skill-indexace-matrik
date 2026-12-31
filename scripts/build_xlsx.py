#!/usr/bin/env python3
r"""Build an xlsx table from the main JSON of a book, or append it to an index in progress.

  python build_xlsx.py data.json -o krty.xlsx
  python build_xlsx.py data.json --review review.json -o krty.xlsx --overwrite
  python build_xlsx.py new.json -o index.xlsx --append
  python build_xlsx.py --template assets/template_deaths.xlsx --type death

The table is a derived output: correct the readings or the conversions, not the xlsx.
Requires openpyxl.
"""
import argparse
import re
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.worksheet.table import TableColumn

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (AGE_PARTS, BASE_COLUMNS, COLUMNS, DROPPED, EXPECTED_STATUS, MAX_PEOPLE,
                      MERGED, NUMERIC, PEOPLE_COLUMNS, SHARED, SHEET_NAMES, apply_review,
                      automatic_columns, check_format, columns_for, fail, load_json, print_list,
                      rows_by_type, utf8)

MAX_ROW = 1048576


def age_formula(row, columns):
    """Age in years. A question mark by a number is ignored ("6?" = 6), one alone gives "?"."""
    cells = {s: f"{get_column_letter(columns.index(s) + 1)}{row}" for s in "RMDH"}

    def number(s):
        return f'IF({cells[s]}="",0,VALUE(SUBSTITUTE({cells[s]},"?","")))'

    return (f'=IF(COUNTA({cells["R"]}:{cells["H"]})=0,"",IFERROR(ROUND('
            f'{number("R")}+{number("M")}/12+{number("D")}/365.25+{number("H")}/8766,4),"?"))')


def insert_age_formula(ws, row, columns):
    cell = ws.cell(row, columns.index("věk total") + 1, age_formula(row, columns))
    cell.number_format = "0.00"


def column_width(column):
    if column == "poznámka" or column in PEOPLE_COLUMNS:
        return 45
    if column in (*AGE_PARTS, "id"):
        return 6
    if column in ("datum", "záznam"):
        return 12
    if column in NUMERIC or column in EXPECTED_STATUS:
        return 10
    return 18


def new_sheet(wb, rec_type, columns):
    ws = wb.create_sheet(SHEET_NAMES[rec_type])
    for i, title in enumerate(columns, 1):
        cell = ws.cell(1, i, title)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="D9E1F2")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = column_width(title)
    ws.freeze_panes = "B2"
    add_rule(ws, 1, len(columns))
    return ws


def add_rule(ws, start, end):
    # FIND, not SEARCH: in SEARCH the question mark is a wildcard and would colour everything.
    # Down to the end of the sheet, so that the rule also covers rows added by hand.
    ws.conditional_formatting.add(
        f"{get_column_letter(start)}2:{get_column_letter(end)}{MAX_ROW}",
        FormulaRule(formula=[f'ISNUMBER(FIND("?",{get_column_letter(start)}2))'],
                    fill=PatternFill("solid", bgColor="FF7C80")))


def sheet_header(ws):
    header = [b.value for b in ws[1]]
    while header and header[-1] is None:
        header.pop()
    return header


def detect_type(ws, header):
    """By the sheet's name, otherwise by the best match of the header (at least a half)."""
    for rec_type, title in SHEET_NAMES.items():
        if ws.title == title:
            return rec_type
    hit = {t: len(set(s) & set(header)) / len(s) for t, s in COLUMNS.items()}
    rec_type = max(hit, key=hit.get)
    return rec_type if hit[rec_type] >= 0.5 else None


def is_known_column(rec_type, title):
    """A column that belongs to this type, also from an older index (godparents in one cell)."""
    person = re.fullmatch(r"(\w+) \d+ (jméno|příjmení|povolání)", str(title))
    return (title in COLUMNS[rec_type] or title == MERGED.get(rec_type)
            or title in DROPPED.get(rec_type, ())
            or bool(person) and person[1] == SHARED.get(rec_type, ("",))[0])


def header_errors(header, rec_type):
    errors = []
    missing = [s for s in BASE_COLUMNS[rec_type] if s not in header]
    unexpected = [str(h) for h in header if not is_known_column(rec_type, h)]
    twice = [str(h) for h, n in Counter(header).items() if n > 1]
    if missing:
        errors.append("missing columns: " + ", ".join(missing))
    if unexpected:
        errors.append("extra columns: " + ", ".join(unexpected))
    if twice:
        errors.append("repeated columns: " + ", ".join(twice))
    if not errors and header[0] != "id":
        errors.append("the first column must be id")
    return errors


def rule_ranges(ws):
    """Areas of the conditional format that looks for a question mark."""
    ranges = []
    for area in ws.conditional_formatting:
        for rule in area.rules:
            formula_text = " ".join(rule.formula or []) + (rule.text or "")
            if rule.type in ("expression", "containsText") and "?" in formula_text:
                ranges += [o.bounds for o in area.sqref.ranges]
    return ranges


def sheet_columns(ws, rec_type):
    """Return (sheet columns, errors). Order does not matter, an older index may have fewer."""
    header = sheet_header(ws)
    errors = header_errors(header, rec_type)
    return (COLUMNS[rec_type] if errors else header), errors


def missing_columns(existing, rec_type, all_columns):
    """What to add to the sheet. Where godparents share one cell, they stay that way."""
    merged = MERGED.get(rec_type) in existing
    return [s for s in all_columns if s not in existing
            and not (merged and re.fullmatch(r"\w+ \d+ (jméno|příjmení|povolání)", s))]


def add_missing_columns(ws, rec_type, last, all_columns):
    """Append missing columns to an index in progress; return their names."""
    header = sheet_columns(ws, rec_type)[0]
    added, existing = missing_columns(header, rec_type, all_columns), len(header)
    if not added:
        return []
    for column in ws.iter_cols(min_col=existing + 1, max_col=existing + len(added)):
        occupied = [b.coordinate for b in column if b.value not in (None, "")]
        if occupied:
            fail(f"sheet {ws.title}: something is written to the right of the table "
                 f"({occupied[0]}) and is in the way of new columns; move it elsewhere. Nothing "
                 "was written")
    for i, title in enumerate(added, existing + 1):
        for r in range(1, last + 1):  # copy the look of the last existing column
            pattern, cell = ws.cell(r, existing), ws.cell(r, i)
            cell.font, cell.border = copy(pattern.font), copy(pattern.border)
            cell.alignment = copy(pattern.alignment)
            if r == 1:
                cell.fill = copy(pattern.fill)
        ws.cell(1, i, title)
        ws.column_dimensions[get_column_letter(i)].width = column_width(title)
    for t in ws.tables.values():
        c1, r1, c2, r2 = range_boundaries(t.ref)
        if r1 == 1 and c2 == existing:
            t.ref = f"{get_column_letter(c1)}1:{get_column_letter(existing + len(added))}{r2}"
            number = max(s.id for s in t.tableColumns)
            for title in added:
                number += 1
                t.tableColumns.append(TableColumn(id=number, name=title))
    return added


def ensure_rule(ws, columns, last):
    """Make the red rule cover all columns down to the new rows; return whether it was missing."""
    covered = {c for c1, r1, c2, r2 in rule_ranges(ws) if r1 <= 2 and r2 >= last
               for c in range(c1, c2 + 1)}
    missing = [c for c in range(1, len(columns) + 1) if c not in covered]
    for c in missing:
        if c - 1 not in missing:
            block_end = c
            while block_end + 1 in missing:
                block_end += 1
            add_rule(ws, c, block_end)
    return bool(missing)


def find_sheet(wb, rec_type, name):
    """The sheet to append to. A manual index may have any name, the header decides."""
    if name:
        if name not in wb.sheetnames:
            fail(f"there is no sheet '{name}' in the file; it has: {', '.join(wb.sheetnames)}")
        ws = wb[name]
    else:
        types = {w.title: detect_type(w, sheet_header(w)) for w in wb.worksheets}
        suitable = [n for n, t in types.items() if t == rec_type]
        if len(suitable) > 1:
            fail(f"there are more sheets of type {rec_type} ({', '.join(suitable)}); choose one "
                 "with --sheet")
        if not suitable:
            if any(types.values()):
                return None  # a workbook with an index of another type, a new sheet will be added
            fail(f"no sheet has the columns of type {rec_type} in its first row; "
                 "nothing was written")
        ws = wb[suitable[0]]
    errors = sheet_columns(ws, rec_type)[1]
    if errors:
        fail(f"sheet {ws.title}: {'; '.join(errors)}; nothing was written")
    return ws


def compare_with_index(ws, columns, last, records):
    """Warn where the new records differ from how the index has been kept so far."""
    old_rows = [dict(zip(columns, (b.value for b in ws[r]))) for r in range(2, last + 1)]
    warnings = []
    for orig in (s for s in columns if "(orig)" in s):
        modern = orig.replace("(orig)", "(moderně)")
        known = defaultdict(set)
        for row in old_rows:
            if row[orig] and row[modern] and "?" not in f"{row[orig]}{row[modern]}":
                known[str(row[orig])].add(str(row[modern]))
        for location, rec in records:
            o, n = str(rec.get(orig, "")), str(rec.get(modern, ""))
            if n and "?" not in o + n and o in known and n not in known[o]:
                warnings.append(f"{location}: {o} → {n}, but the index so far has "
                                f"{o} → {', '.join(sorted(known[o]))}")
    for column, label in (("obec", "place not in the index yet"),
                          ("snímek", "image already in the index")):
        existing = {str(row[column]) for row in old_rows if row[column] not in (None, "")}
        added = {str(rec[column]) for _, rec in records if rec.get(column) not in (None, "")}
        found = added & existing if column == "snímek" else (
            added - existing if existing else set())
        if found:
            warnings.append(f"{label}: {', '.join(sorted(found))}")
    return warnings


def extend_table(ws, new_last, columns):
    """Stretch the Excel table, or the sheet's filter; Excel cannot open a file with both."""
    for t in ws.tables.values():
        c1, r1, c2, r2 = range_boundaries(t.ref)
        if r1 == 1:
            t.ref = f"{get_column_letter(c1)}1:{get_column_letter(c2)}{max(r2, new_last)}"
            if t.autoFilter:
                t.autoFilter.ref = t.ref
            return
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{new_last}"


def last_row(ws, columns):
    """Last row with a record; rows with just an id or an age formula do not count."""
    data_columns = [i for i, s in enumerate(columns, 1) if s not in automatic_columns(columns)]
    for r in range(ws.max_row, 1, -1):
        if any(ws.cell(r, i).value not in (None, "") for i in data_columns):
            return r
    return 1


def create_template(rec_type, output):
    wb = Workbook()
    wb.remove(wb.active)
    columns = COLUMNS[rec_type]
    ws = new_sheet(wb, rec_type, columns)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}1"
    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)


def write_rows(records, rec_type, output, append, sheet_name=None, backup=True):
    people_count = max((i for _, rec in records for i in range(1, MAX_PEOPLE + 1)
                        if rec_type in SHARED
                        and any(s.startswith(f"{SHARED[rec_type][0]} {i} ") for s in rec)),
                       default=0)
    all_columns = columns_for(rec_type, people_count)
    warnings = []
    exists = output.exists()
    ws = None
    if exists:
        if output.suffix.lower() != ".xlsx":
            fail(f"{output.name}: only an .xlsx can be appended to; save the file in that format")
        wb = load_workbook(output)
        ws = find_sheet(wb, rec_type, sheet_name)
        with zipfile.ZipFile(output) as archive:
            if any(n.startswith("xl/charts/") for n in archive.namelist()):
                warnings.append("the file contains charts, saving loses them; "
                                "they are in the backup")
    else:
        wb = Workbook()
        wb.remove(wb.active)
    if ws is None:
        ws = new_sheet(wb, rec_type, all_columns)
    if any(t.totalsRowCount for t in ws.tables.values()):
        fail(f"the table on sheet {ws.title} has a totals row; turn it off in Excel "
             "and append again")
    last = last_row(ws, sheet_columns(ws, rec_type)[0])
    new_columns = add_missing_columns(ws, rec_type, last, all_columns)
    columns = sheet_columns(ws, rec_type)[0]
    if new_columns:
        warnings.append(f"sheet {ws.title}: columns added to an older index: "
                        + ", ".join(new_columns))
    if ensure_rule(ws, columns, last + len(records)) and not new_columns:
        warnings.append(f"sheet {ws.title}: added the missing red rule for '?'")

    auto = automatic_columns(columns)
    data_columns = [(i, s) for i, s in enumerate(columns, 1) if s not in auto]
    # Columns added later are empty in older rows, and notes are worded differently.
    compared = [(i, s) for i, s in data_columns if s in BASE_COLUMNS[rec_type] and s != "poznámka"]
    existing_rows = Counter(
        tuple(str(ws.cell(r, i).value or "") for i, _ in compared)
        for r in range(2, last + 1))
    identical = [location for location, rec in records
                 if existing_rows[tuple(str(rec.get(s) or "") for _, s in compared)]]
    if append and len(identical) == len(records):
        return None, [f"sheet {ws.title}: all appended records are already there, "
                      "it was left unchanged"]
    if identical:
        warnings.append("the same record is already in the file: " + ", ".join(identical[:10]))
    warnings += compare_with_index(ws, columns, last, records)

    numbers = [ws.cell(r, 1).value for r in range(2, last + 1)]
    # Rows added by hand may lack an id, so the number of rows counts too.
    next_id = max([c for c in numbers if isinstance(c, int)] + [last - 1]) + 1
    for offset, (_, rec) in enumerate(records):
        r = last + 1 + offset
        ws.cell(r, 1, next_id + offset)
        for i, column in data_columns:
            if column in rec:
                cell = ws.cell(r, i, rec[column])
                if isinstance(rec[column], str):
                    cell.data_type = "s"  # text beginning with "=" is not a formula
        if "věk total" in auto:
            insert_age_formula(ws, r, columns)
        if last > 1:  # look of the last row, but without manual fills
            for i in range(1, len(columns) + 1):
                pattern, cell = ws.cell(last, i), ws.cell(r, i)
                cell.font, cell.border = copy(pattern.font), copy(pattern.border)
                cell.alignment = copy(pattern.alignment)
                if columns[i - 1] not in auto:
                    cell.number_format = pattern.number_format
    extend_table(ws, last + len(records), columns)
    output.parent.mkdir(parents=True, exist_ok=True)
    if exists and backup:
        shutil.copy2(output, output.with_name(f"{output.stem}_backup.xlsx"))
    try:
        wb.save(output)
    except PermissionError:
        fail(f"cannot write to {output}; it is probably open in Excel, close it")
    return last - 1, warnings


def forms_from_index(path):
    """Conversions that follow from an index in progress: unambiguous surnames and places."""
    known = defaultdict(set)
    for ws in load_workbook(path, data_only=True).worksheets:
        rec_type = detect_type(ws, sheet_header(ws))
        if not rec_type or sheet_columns(ws, rec_type)[1]:
            continue
        columns = sheet_columns(ws, rec_type)[0]
        for row in ws.iter_rows(min_row=2, max_col=len(columns), values_only=True):
            rec = {s: str(h) for s, h in zip(columns, row) if h not in (None, "")}
            for s, h in rec.items():
                modern = rec.get(s.replace("(orig)", "(moderně)"), "?")
                if "(orig)" in s and "?" not in h + modern:
                    known["surname", h].add((h, modern))
                elif s.startswith("obec") and "?" not in h:
                    known["place", h].add(("", h))
    return {k: h.pop() for k, h in known.items() if len(h) == 1}


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data", nargs="?", type=Path, help="main JSON of the book")
    p.add_argument("-o", "--output", type=Path, help="resulting .xlsx file")
    p.add_argument("--review", type=Path, help="apply corrections from the review (review.json)")
    p.add_argument("--append", action="store_true", help="add to an existing file")
    p.add_argument("--sheet", help="sheet to append to (otherwise recognized by its header)")
    p.add_argument("--overwrite", action="store_true",
                   help="replace an existing file (loses manual edits and other sheets)")
    p.add_argument("--template", type=Path, help="only create an empty template; needs --type")
    p.add_argument("--type", choices=COLUMNS)
    a = p.parse_args()

    if a.template:
        if not a.type:
            fail("--template needs --type")
        if a.template.exists() and not a.overwrite:
            fail(f"{a.template} already exists; use --overwrite")
        create_template(a.type, a.template)
        print(f"Written: {a.template}")
        return
    if not (a.data and a.output):
        fail("missing data.json or -o OUTPUT.xlsx")
    if a.append and a.overwrite:
        fail("--append and --overwrite cannot be combined")
    data, error = load_json(a.data)
    errors = [error] if error else check_format(data, "register-data/1")
    if errors:
        fail(f"{a.data}: " + "\n  ".join(errors[:20]))
    warnings = []
    if a.review:
        review, error = load_json(a.review)
        if error:
            fail(f"{a.review}: {error}")
        data, warnings, states = apply_review(data, review)
        print("Review: " + (", ".join(f"{s} {n}" for s, n in states.items()) or "nothing valid"))
    sheets = rows_by_type(data)
    if not sheets:
        print("No records, the xlsx was not changed.")
        return
    if a.sheet and len(sheets) > 1:
        fail("--sheet works only for data of a single type")
    existed = a.output.exists()
    if existed and not (a.append or a.overwrite):
        fail(f"{a.output} already exists; use --append or --overwrite")
    if existed and a.overwrite:
        shutil.copy2(a.output, a.output.with_name(f"{a.output.stem}_backup.xlsx"))
        a.output.unlink()
        existed = False
    recorded = False
    for rec_type, records in sheets.items():
        before, extra = write_rows(records, rec_type, a.output, existed, a.sheet,
                                   existed and not recorded)
        warnings += extra
        if before is None:
            continue
        recorded = True
        uncertain = sum("?" in str(v) for _, rec in records for s, v in rec.items()
                        if s not in AGE_PARTS)
        print(f"{SHEET_NAMES[rec_type]}: records {len(records)}, uncertain cells {uncertain}"
              + (f", appended to {before}" if before else ""))
    print_list("To check", warnings)
    print(f"Written: {a.output}" if recorded else "Nothing was written.")


if __name__ == "__main__":
    main()
