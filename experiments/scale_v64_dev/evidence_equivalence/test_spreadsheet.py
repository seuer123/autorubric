import unittest

from spreadsheet import parse_a1, witnesses


def event(tool, call, receipt, params, payload):
    return {"tool": tool, "call_pos": call, "receipt_pos": receipt,
            "call_address": f"s{call:04d}", "receipt_address": f"s{receipt:04d}" if receipt else None,
            "outcome": "structured_result" if receipt else "unbound_receipt", "parameters": params, "payload": payload}


def write(range_name="'Rollup'!A:B", updated="Rollup!A5:B5"):
    return event("gridwell_sheets_append_spreadsheet_values", 1, 2,
                 {"spreadsheet_id": "X", "range": range_name, "values": [[True, 5]]},
                 {"id": "X", "updatedRange": updated, "updatedRows": 1, "updatedColumns": 2})


def read(result_range="Rollup!A1:D20", values=None):
    return event("gridwell_sheets_get_spreadsheet_values", 5, 6,
                 {"spreadsheet_id": "X", "range": "'Rollup'!A1:D20"},
                 {"range": result_range, "majorDimension": "ROWS", "values": values if values is not None else [[], [], [], [], [True, 5, "other scope"]]})


class Ranges(unittest.TestCase):
    def test_quoted_sheet_and_broad_readback(self):
        span = parse_a1("'A! quote''s'!$A$16:$H$16")
        self.assertEqual(span.sheet, "A! quote's")
        self.assertEqual(span.top, 16)
        self.assertIsNone(parse_a1("A5:B5"))
        outcome = witnesses([write(), read()])[0]["observations"]["after"]
        self.assertEqual(outcome["observed_cell_count"], 2)

    def test_incomplete_read_or_wrong_value_type(self):
        for row in (read(values=[[], [], [], [], [True]]), read(values=[[], [], [], [], [1, 5]]),
                    read(values=[[], [], [], [], [True, 5.0]]), read(result_range="Else!A:D")):
            self.assertEqual(witnesses([write(), row])[0]["observations"], {})

    def test_intervening_unknown_or_overlap_blocks(self):
        overlap = event("gridwell_sheets_update_spreadsheet_values", 3, 4,
                        {"spreadsheet_id": "X", "range": "Rollup!A5"}, None)
        unknown = event("gridwell_sheets_clear_spreadsheet_values", 3, None, None, None)
        for blocked in [overlap, unknown]:
            self.assertEqual(witnesses([write(), blocked, read()])[0]["observations"], {})
        self.assertEqual(witnesses([write(), read()], omitted_ranges=[(3, 4)])[0]["observations"], {})

    def test_disjoint_write_is_not_blocking(self):
        other = event("gridwell_sheets_update_spreadsheet_values", 3, 4,
                      {"spreadsheet_id": "X", "range": "Rollup!A4:B4"}, None)
        self.assertIn("after", witnesses([write("Rollup!A1:B4"), other, read()])[0]["observations"])


if __name__ == "__main__":
    unittest.main()
