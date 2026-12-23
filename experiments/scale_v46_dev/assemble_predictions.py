"""Retain registered Q1/Q2 identities when joining persisted single-Query model responses."""

import bootstrap
from cohort import HERE, need, read


def assemble():
    bootstrap.configure()
    import experiment
    experiment.activate()
    lib, engine = experiment.lib, experiment.ENGINE
    lib.verify("evaluation_inputs")
    positions = read(HERE / "score_index.json")
    need(len(positions) == len({(r["task"], r["query"], r["arm"]) for r in positions}) == 80, "Frozen scoring positions changed")
    rows = []
    for row in positions:
        output, reason = engine.outcome("score", row["score_id"])
        marks = output["judgments"] if output else [{"endpoint": ep, "state": None, "evidence": [], "reason": None} for ep in ("C", "R")]
        need({v["endpoint"] for v in marks} == {"C", "R"}, "Prediction endpoints changed")
        missing = row["generation_missing"] or ("query_material_missing" if row["query_missing"] else reason)
        for model in marks:
            # Every prompt contains a single anonymized Query called current. That name
            # cannot replace the research position in a cross-Query join.
            query = model.get("query")
            need(query in (None, "current"), "Unexpected response-local Query alias")
            decision = {k: model[k] for k in ("endpoint", "state", "evidence", "reason")}
            rows.append({**row, **decision, "response_query_alias": query, "missing": missing,
                         "report_proof_supplied": bool(output and isinstance(output.get("report_claim_proof"), dict))})
    need(len(rows) == len({(r["task"], r["arm"], r["query"], r["endpoint"]) for r in rows}) == 160, "A frozen position was dropped")
    lib.save(HERE / "predictions.json", rows)
    lib.save(HERE / "score_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in positions]))
    lib.lock("predictions", [HERE / "evaluation_inputs.lock.json", HERE / "predictions.json", HERE / "score_costs.json",
                             HERE / "assemble_predictions.py", *engine.stage_files("score")])
    print("Predictions sealed", len(rows), "positions from the original saved model replies", flush=True)


if __name__ == "__main__":
    assemble()
