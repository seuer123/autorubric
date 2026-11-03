"""Offline contract regressions for the strict-output wire format."""

import copy
import json
import unittest

from lab.schemas import normalize_answer, response_schema


def validate_subset(value, schema, root=None):
    """Small test-only interpreter for the exact supported schema vocabulary."""
    root = root or schema
    if "$ref" in schema:
        node = root
        for part in schema["$ref"].split("/")[1:]:
            node = node[part]
        return validate_subset(value, node, root)
    kind = schema["type"]
    if kind == "object":
        assert isinstance(value, dict)
        assert set(schema["required"]) <= set(value)
        if schema["additionalProperties"] is False:
            assert set(value) <= set(schema["properties"])
        for key, child in value.items():
            validate_subset(child, schema["properties"][key], root)
    elif kind == "array":
        assert isinstance(value, list)
        for child in value:
            validate_subset(child, schema["items"], root)
    elif kind == "string":
        assert isinstance(value, str)
        if "enum" in schema:
            assert value in schema["enum"]
    else:
        raise AssertionError("Unexpected schema vocabulary: " + kind)


def check_strict_objects(schema):
    allowed = {"type", "properties", "required", "additionalProperties", "items", "enum", "$defs", "$ref"}
    assert set(schema) <= allowed
    if schema.get("type") == "object":
        assert schema["additionalProperties"] is False
        assert schema["required"] == list(schema["properties"])
        for child in schema["properties"].values():
            check_strict_objects(child)
    if "items" in schema:
        check_strict_objects(schema["items"])
    for child in schema.get("$defs", {}).values():
        check_strict_objects(child)


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "requirements": [{"id": "R1"}, {"id": "R2"}],
            "criteria": [{"id": "C1"}, {"id": "C2"}],
            "trajectory": {"steps": [{"id": "e001"}, {"id": "e002"}]},
            "source_catalog": {"S1": {"text": "policy"}, "S2": {"text": "tool"}},
            "candidates": [{"id": "support-a"}, {"id": "support-b"}],
        }

    def test_all_phases_use_closed_required_objects(self):
        for phase in ("requirements", "requirements_correction", "support_annotation",
                      "rubric_generation", "rubric_check", "rubric_schema_correction",
                      "evaluation", "prompt_selection", "prompt_selection_correction"):
            with self.subTest(phase=phase):
                schema = response_schema(phase, self.data)
                check_strict_objects(schema)
                self.assertEqual(schema["type"], "object")
                json.dumps(schema)

    def test_support_missing_or_extra_requirement_is_rejected(self):
        schema = response_schema("support_annotation", self.data)
        feature = {"state": "unknown", "evidence": [], "path": ""}
        valid = {"features": {"R1": copy.deepcopy(feature), "R2": copy.deepcopy(feature)}}
        validate_subset(valid, schema)
        for invalid in ({"features": {"R1": feature}},
                        {"features": {**valid["features"], "R3": feature}},
                        {"requirements": valid["features"]}):
            with self.assertRaises(AssertionError):
                validate_subset(invalid, schema)

    def test_evaluation_requires_each_criterion_exactly_once_in_object(self):
        schema = response_schema("evaluation", self.data)
        item = {"state": "satisfied", "evidence": ["e001"], "reason": "observed"}
        valid = {"judgments": {"C1": copy.deepcopy(item), "C2": copy.deepcopy(item)}}
        validate_subset(valid, schema)
        for invalid in ({"judgments": {"C1": item}},
                        {"judgments": {**valid["judgments"], "C3": item}},
                        {"judgments": [{"criterion_id": "C1", **item}]},
                        {"criteria": valid["judgments"]}):
            with self.assertRaises(AssertionError):
                validate_subset(invalid, schema)

    def test_states_and_evidence_are_constrained(self):
        schema = response_schema("evaluation", self.data)
        base = {"judgments": {cid: {"state": "unknown", "evidence": [], "reason": "missing"}
                              for cid in ("C1", "C2")}}
        for field, value in (("state", "pass"), ("evidence", ["fabricated-event"]), ("evidence", [None])):
            invalid = copy.deepcopy(base)
            invalid["judgments"]["C1"][field] = value
            with self.assertRaises(AssertionError):
                validate_subset(invalid, schema)

    def test_correction_uses_catalog_ids_not_free_source_text(self):
        for phase, top in (("requirements_correction", "requirements"), ("rubric_schema_correction", "criteria")):
            schema = response_schema(phase, self.data)
            fields = schema["properties"][top]["items"]["properties"]
            self.assertNotIn("source", fields)
            self.assertNotIn("source_location", fields)
            self.assertEqual(fields["source_id"]["enum"], ["S1", "S2"])
            with self.assertRaises(AssertionError):
                validate_subset("S999", fields["source_id"])

    def test_checker_cannot_return_wrong_top_level(self):
        schema = response_schema("rubric_check", self.data)
        with self.assertRaises(AssertionError):
            validate_subset({"requirements": []}, schema)
        rules = schema["properties"]["criteria"]["items"]["properties"]["decision_rules"]
        self.assertEqual(set(rules["required"]), {"satisfied", "violated", "na", "unknown"})

    def test_nested_generation_requirements_and_candidate_ids(self):
        schema = response_schema("rubric_generation", {"task": {"requirements": self.data["requirements"]}})
        rid = schema["properties"]["criteria"]["items"]["properties"]["requirement_id"]
        self.assertEqual(rid["enum"], ["R1", "R2"])
        for phase in ("prompt_selection", "prompt_selection_correction"):
            schema = response_schema(phase, self.data)
            validate_subset({"selected_ids": ["support-a"], "reason": "fits"}, schema)
            with self.assertRaises(AssertionError):
                validate_subset({"selected_ids": ["query-a"], "reason": "fits"}, schema)

    def test_enum_definitions_do_not_expand_per_requirement(self):
        data = copy.deepcopy(self.data)
        data["requirements"] = [{"id": "R" + str(n)} for n in range(50)]
        data["trajectory"]["steps"] = [{"id": "e" + str(n)} for n in range(300)]
        schema = response_schema("support_annotation", data)
        def enum_count(node):
            if isinstance(node, dict):
                return len(node.get("enum", [])) + sum(enum_count(v) for k, v in node.items() if k != "enum")
            if isinstance(node, list):
                return sum(enum_count(v) for v in node)
            return 0
        self.assertEqual(enum_count(schema), 304)

    def test_invalid_dynamic_ids_fail_before_api(self):
        for phase, key, value in (("support_annotation", "requirements", []),
                                  ("evaluation", "criteria", [{"id": "C1"}, {"id": "C1"}]),
                                  ("requirements_correction", "source_catalog", {}),
                                  ("prompt_selection", "candidates", [{"id": None}])):
            data = copy.deepcopy(self.data);data[key] = value
            with self.assertRaises(ValueError):
                response_schema(phase, data)
        data = copy.deepcopy(self.data)
        data["trajectory"]["steps"] = [{"id": "e" + str(n)} for n in range(997)]
        with self.assertRaises(ValueError):
            response_schema("evaluation", data)

    def test_normalization_preserves_raw_and_is_idempotent(self):
        raw = {"judgments": {"C2": {"state": "na", "evidence": [], "reason": "not applicable"},
                              "C1": {"state": "violated", "evidence": ["e002"], "reason": "observed"}}}
        snapshot = copy.deepcopy(raw)
        normalized = normalize_answer("evaluation", raw)
        self.assertEqual([row["criterion_id"] for row in normalized["judgments"]], ["C2", "C1"])
        self.assertEqual(normalize_answer("evaluation", normalized), normalized)
        normalized["judgments"][1]["evidence"].append("e001")
        self.assertEqual(raw, snapshot)

    def test_normalization_rejects_ambiguous_or_malformed_legacy_output(self):
        row = {"criterion_id": "C1", "state": "unknown", "evidence": [], "reason": "missing"}
        for answer in ({"criteria": []}, {"judgments": [row, row]},
                       {"judgments": {"C1": {"state": "satisfied", "evidence": []}}},
                       {"judgments": {"C1": {"state": "pass", "evidence": [], "reason": "x"}}}):
            with self.assertRaises(ValueError):
                normalize_answer("evaluation", answer)

    def test_other_phases_are_unchanged_and_unknown_schema_is_none(self):
        raw = {"requirements": [{"source_id": "S1"}]}
        normalized = normalize_answer("requirements_correction", raw)
        self.assertEqual(normalized, raw)
        self.assertIsNot(normalized, raw)
        self.assertIsNone(response_schema("smoke", {}))


if __name__ == "__main__":
    unittest.main()
