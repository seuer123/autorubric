# Native comparison receipts in named evidence tables

All 32 historical scoring requests for the eight previously exposed v30 ORO shopping tasks now fit the shared 160,000-byte prompt limit. The preceding v30 structured dictionary fit 28, and the original registered scoring view fit 20. The largest case, TF8-composed-504741, contains 516 events, 88 comparison receipts and 425 product rows. With the existing four rubrics its complete requests occupy 156,001–156,172 bytes. This study measured serialization and exact recovery. It did not measure whether a judge interprets the tables correctly.

## How to read an event

The chronologically ordered event list retains each native ID. A dialogue row has the original role and public text. A structured row points to the named tool table and its zero-based row. For example, a call event for search uses a search_call table, and the corresponding observation uses a search_receipt table. Every table declares its ordered native fields, any fixed fields and the columns that vary. Explicit lookups carry the original product IDs, field values, catalog fact names and values, and product variants. Each comparison event links its complete ordered observations to that particular event. Product rows remain distinct when one ID occurs with different facts or variants. Search and filter observations retain their already-registered projected content and omission counts.

The representation changes the container for all structured calls and responses, together with the comparison receipts. Exact restoration refers to the full, pre-existing v30 evidence view. This does not reconstruct the previously omitted contents of other catalog searches. A grader consuming this format needs the entire query object, including its table guide and tables. The events array alone omits those values.

## Capacity and verification

The three originally over-limit tasks gave these complete prompt ranges across the four old rubrics.

| Task | Original bytes | v30 dictionary | Named tables |
|---|---:|---:|---:|
| TF8-composed-504221 | 224,175–224,373 | 154,754–154,952 | 100,854–101,052 |
| TF8-composed-506082 | 193,484–193,651 | 142,521–142,688 | 89,326–89,493 |
| TF8-composed-504741 | 342,360–342,531 | 228,518–228,689 | 156,001–156,172 |

The same frozen codec then processed the other five tasks. All eight canonical original Query UTF-8 strings matched exactly after decoding. The verifier separately joined all 274 compare receipts and 1,302 observed product rows to native calls and events. The 2,016 native event addresses and all ordered legacy fields were preserved. For the 20 originally runnable positions it also rebuilt the complete before/after worker prompt. For the 12 originally oversized positions, it used their frozen complete-prompt byte counts and the exact serialized change to the one Query field. All four arm-specific instruction/rubric overheads were included. The codec adds an explicit table-reading guide to the input and charges it to every position.

Run `python3 -B cohort.py` from this directory for the full offline verification. `python3 -B verify.py` reproduces the initial three-task check with an additional synthetic test of repeated IDs, changing product state, typed nulls/booleans/numbers, varying key order and literal escape-like strings. The library exports `tables.transform(original_view)` and `tables.restore(table_view)`. Only already enrolled ORO views and static source/preflight bindings are required. `query/<task>.json` is the complete new Query. `cohort_results.json` records all 32 positions; `cohort_validation.json` records source checks by task. The v30 source provenance and its third-party licensing limitations still apply.
