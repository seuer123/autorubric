"""Object-bound spreadsheet evidence from exact, complete native tool observations."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
import re


READ = "gridwell_sheets_get_spreadsheet_values"
WRITE = frozenset({"gridwell_sheets_append_spreadsheet_values", "gridwell_sheets_update_spreadsheet_values"})
VISIBLE_RESPONSE = {"structured_result", "explicit_success"}
A1 = re.compile(r"(?P<sheet>'(?:[^']|'')+'|[^'!]+)!\$?(?P<left>[A-Z]{1,4})\$?(?P<top>[1-9]\d*)?"
                r"(?::\$?(?P<right>[A-Z]{1,4})\$?(?P<bottom>[1-9]\d*)?)?", re.I | re.ASCII)
MUTATION = re.compile(r"(?:^|_)(?:add|append|batch_update|clear|copy|create|delete|edit|insert|move|rename|replace|set|sort|update)(?:_|$)")
READ_VERB = re.compile(r"(?:^|_)(?:get|list|read|search)(?:_|$)")


def digest(value):
    blob = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(blob).hexdigest()


def column_number(label):
    answer = 0
    for c in label.upper():
        answer = answer * 26 + ord(c) - ord("A") + 1
    return answer


@dataclass(frozen=True)
class Rectangle:
    sheet: str
    top: int
    left: int
    bottom: int | None
    right: int

    def overlaps(self, other):
        return (self.sheet == other.sheet and max(self.left, other.left) <= min(self.right, other.right)
                and (self.bottom is None or self.bottom >= other.top)
                and (other.bottom is None or other.bottom >= self.top))

    def includes(self, actual):
        return (actual.bottom is not None and self.sheet == actual.sheet and self.top <= actual.top
                and self.left <= actual.left <= actual.right <= self.right
                and (self.bottom is None or actual.bottom <= self.bottom))

    def identity(self, book):
        return book, self.sheet, self.top, self.left, self.bottom, self.right


def parse_a1(value):
    """Accept a sheet-qualified rectangle or explicit/open-ended column range."""
    if not isinstance(value, str) or len(value) > 300:
        return None
    match = A1.fullmatch(value)
    if not match:
        return None
    sheet = match["sheet"]
    if sheet.startswith("'"):
        sheet = sheet[1:-1].replace("''", "'")
    top = int(match["top"] or "1")
    left = column_number(match["left"])
    right = column_number(match["right"] or match["left"])
    if match["right"]:
        bottom = int(match["bottom"]) if match["bottom"] else None
    else:
        if not match["top"]:
            return None
        bottom = top
    if not sheet or left > right or (bottom is not None and top > bottom):
        return None
    return Rectangle(sheet, top, left, bottom, right)


def workbook(fields):
    x = fields.get("spreadsheet_id")
    y = fields.get("spreadsheetId")
    if x is not None and y is not None and x != y:
        return None
    key = x if x is not None else y
    return key if isinstance(key, str) and 0 < len(key) <= 256 else None


def response_targets_book(payload, book):
    return all(payload.get(k) in (None, book) for k in ("spreadsheetId", "spreadsheet_id", "id"))


def scalar(x):
    return x is None or type(x) in (bool, int, str) or type(x) is float and isfinite(x)


def valid_matrix(rows):
    return isinstance(rows, list) and all(isinstance(row, list) and all(map(scalar, row)) for row in rows)


def read_cells(payload, actual):
    """Slice only witnessed cells. Open-ended A1 syntax is not evidence of padded cells."""
    covered = parse_a1(payload.get("range"))
    rows = payload.get("values")
    if covered is None or not covered.includes(actual) or not valid_matrix(rows):
        return None
    if payload.get("majorDimension", "ROWS") != "ROWS":
        return None
    before = actual.top - covered.top
    through = actual.bottom - covered.top + 1
    start_col = actual.left - covered.left
    stop_col = actual.right - covered.left + 1
    if through > len(rows) or any(len(row) < stop_col for row in rows[before:through]):
        return None
    return [row[start_col:stop_col] for row in rows[before:through]]


def same_cells(written, observed):
    return len(written) == len(observed) and all(
        len(x) == len(y) and all(type(a) is type(b) and a == b for a, b in zip(x, y))
        for x, y in zip(written, observed)
    )


def write_cells(row):
    if row["tool"] not in WRITE or not row["receipt_pos"] or row["outcome"] not in VISIBLE_RESPONSE:
        return None
    args, payload = row["parameters"], row["payload"]
    if not isinstance(args, dict) or not isinstance(payload, dict):
        return None
    book = workbook(args)
    written = args.get("values")
    actual = parse_a1(payload.get("updatedRange"))
    if not book or not response_targets_book(payload, book) or actual is None or actual.bottom is None or not valid_matrix(written):
        return None
    requested = parse_a1(args.get("range"))
    if requested is None or requested.sheet != actual.sheet or not requested.left <= actual.left <= actual.right <= requested.right:
        return None
    if row["tool"] == "gridwell_sheets_update_spreadsheet_values" and not requested.includes(actual):
        return None
    if row["tool"] == "gridwell_sheets_append_spreadsheet_values" and actual.top < requested.top:
        return None
    height = actual.bottom - actual.top + 1
    width = actual.right - actual.left + 1
    if len(written) != height or not all(len(row) == width for row in written):
        return None
    if payload.get("updatedRows", height) != height or payload.get("updatedColumns", width) != width:
        return None
    if args.get("majorDimension", "ROWS") != "ROWS":
        return None
    return book, actual, written


def live_mutation(row, book, actual):
    """A clipped same-book write is a temporal blocker even when no effect is certain."""
    name = row["tool"]
    if not name.startswith("gridwell_sheets_"):
        if name not in {"gridwell_drive_update_file_metadata_or_content", "gridwell_drive_delete_file"}:
            return False
        args = row["parameters"]
        return isinstance(args, dict) and (args.get("fileId") or args.get("file_id")) == book
    if READ_VERB.search(name) and not MUTATION.search(name):
        return False
    args = row["parameters"]
    if not isinstance(args, dict):
        return True
    observed_book = workbook(args)
    if observed_book and observed_book != book:
        return False
    # A broad append input may expand when its destination is computed. Only
    # an actual matched write-response rectangle can safely allow that write.
    confirmed = write_cells(row)
    if confirmed is not None:
        return confirmed[0] == book and confirmed[1].overlaps(actual)
    requested = parse_a1(args.get("range")) if name == "gridwell_sheets_update_spreadsheet_values" else None
    return requested is None or requested.overlaps(actual)


def uncertain_transition(rows, write, book, actual, start, end, omitted_ranges):
    if any(a <= end and start <= b for a, b in omitted_ranges):
        return True
    for row in rows:
        if row is write or row["call_pos"] >= end:
            continue
        if row["receipt_pos"] is not None and row["receipt_pos"] <= start:
            continue
        if live_mutation(row, book, actual):
            return True
    return False


def anchor(event):
    return {k: event[k] for k in ("tool", "call_address", "receipt_address", "outcome")}


def witnesses(rows, omitted_ranges=()):
    output = []
    for writer in rows:
        captured = write_cells(writer)
        if captured is None:
            continue
        book, actual, values = captured
        links = {}
        for read in rows:
            args, payload = read["parameters"], read["payload"]
            if read["tool"] != READ or not read["receipt_pos"] or read["outcome"] not in VISIBLE_RESPONSE:
                continue
            if not isinstance(args, dict) or not isinstance(payload, dict) or workbook(args) != book:
                continue
            requested = parse_a1(args.get("range"))
            if not response_targets_book(payload, book) or requested is None or not requested.includes(actual):
                continue
            observed = read_cells(payload, actual)
            if observed is None:
                continue
            binding = {**anchor(read), "returned_fields": ["range", "values"], "returned_range": payload["range"],
                       "typed_cell_values_sha256": digest(observed), "observed_cell_count": sum(map(len, observed))}
            if read["receipt_pos"] < writer["call_pos"] and not uncertain_transition(
                    rows, writer, book, actual, read["receipt_pos"], writer["call_pos"], omitted_ranges):
                links["before"] = binding
            if writer["receipt_pos"] < read["call_pos"] and "after" not in links and same_cells(values, observed) and not uncertain_transition(
                    rows, writer, book, actual, writer["receipt_pos"], read["receipt_pos"], omitted_ranges):
                links["after"] = {**binding, "all_cells_equal_to_writer_with_original_types": True}
        output.append({"family": "spreadsheet_cells", "target_sha256": digest(actual.identity(book)),
                       "write": anchor(writer), "written_range": writer["payload"]["updatedRange"],
                       "written_cell_values_sha256": digest(values), "observations": links})
    return output
