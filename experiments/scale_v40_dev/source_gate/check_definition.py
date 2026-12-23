"""Compare the released evaluation specification with the linked harness task."""

import ast
from hashlib import sha256
import json
from pathlib import Path
from difflib import SequenceMatcher


HERE = Path(__file__).resolve().parent
REF = HERE / "static_reference"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def review():
    root = HERE / "definition.lock.json"
    files = json.loads(root.read_text())["files"]
    for row in files:
        assert digest(HERE / row["file"]) == row["sha256"]
    released = json.loads((REF / "released_task_spec.json").read_text())
    pinned = json.loads((REF / "meta.json").read_text())
    old = released["instruction"].splitlines()
    current = (REF / "description.md").read_text().splitlines()
    differences = [{"opcode": op, "release_lines": [a+1, b], "harness_lines": [c+1, d]}
                   for op, a, b, c, d in SequenceMatcher(a=old, b=current, autojunk=False).get_opcodes() if op != "equal"]
    tree = ast.parse((REF / "verify.py").read_text())
    main = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == "verify")
    assigned = {t.id: x.value for x in ast.walk(main) if isinstance(x, ast.Assign)
                for t in x.targets if isinstance(t, ast.Name)}
    counts = ast.literal_eval(assigned["expected_stats"])
    result = {"definition_lock_sha256": digest(root), "exact_released_vs_harness_instruction": old == current,
              "same_released_and_harness_verifier_text": released["verify"].strip() == (REF / "verify.py").read_text().strip(),
              "all_metadata_fields_match": all(released[k] == v for k, v in pinned.items()),
              "changed_instruction_locations": differences, "fixture_state_content_inline": pinned["meta_data"]["stateContent"] is not None,
              "pinned_expected_summary": counts,
              "scope_differences": ["The released instruction describes clothing except the hat as already packed. The linked harness description asks the agent to mark those items packed.",
                                    "Both target the same structural summary and SIM Card / Wallet checks. Both point to the same verifier text for this task.",
                                    "The verifier inspects a window after the Packing List heading. This does not establish immediate placement or independently certify the original task's full runtime state."],
              "rule": "Bind actual archived public request to the released spec where possible, separately observe the runtime initial state and evaluate against cited receipts. Do not automatically substitute the linked harness description. The verifier is parsed statically, never run."}
    out = HERE / "definition_check.json"
    payload = (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if out.exists():
        assert out.read_bytes() == payload
    else:
        with out.open("xb") as file:
            file.write(payload)
    print("Definition match: metadata", result["all_metadata_fields_match"], "verifier",
          result["same_released_and_harness_verifier_text"], "instruction", result["exact_released_vs_harness_instruction"], flush=True)


if __name__ == "__main__":
    review()
