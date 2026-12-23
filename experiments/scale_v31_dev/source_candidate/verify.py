from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
read = lambda name: json.loads((HERE/name).read_bytes())
def main():
    for name, sha in read("delivery.lock.json")["files"].items():
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest() == sha
    plan=read("registration.lock.json")
    for name, sha in plan["prior_bindings"].items():
        assert hashlib.sha256((HERE.parents[1]/name).read_bytes()).hexdigest()==sha
    e=read("evidence.json")
    s=read("export_shape.json")
    p=read("public_contract.json")
    assert e["task_catalog"]["author_marked_new_ids"]==list(map(str,range(114,124)))
    assert s["chosen_id"]==plan["chosen_only"]=="120"
    assert len(s["protected_original_ids_never_opened"])==38 and "tau-retail-114" in s["protected_original_ids_never_opened"]
    assert set(e["task_catalog"]["predeclared_witness"]["coarse_description_terms_present"])=={"delivered","exchange"}
    assert len(e["structure"]["outer_retail_slots"])==6
    assert e["structure"]["build_directory_files"]==107 and e["structure"]["published_blobs_under_documented_inner_run_dir"]==0
    assert len(p["submissions"])==7 and p["renderer"]["maps_tuple_to_id_reward_at_line"]==533
    assert s["example_eval_tasks_row_shapes"]==[{"types":["str","number"],"count":134}]
    assert s["chosen_task_summary_rows_if_first_column_task_id"]==1 and s["official_grade_values_decoded"]==0
    assert e["new_tasks_with_3_support_plus_independent_query_verified"]==0
    print("OK. Source/registration locks, 38 protected IDs, 10 catalog IDs, six retail build slots, 7 submission schemas and 134 field pairs verified.")


if __name__=="__main__":
    main()
