"""Run from the autorubric project, with PYTHONPATH=. or a provided unpacked release."""
from pathlib import Path
from unittest.mock import patch
import collections, hashlib, json, re, sys, tarfile
from trajectory_pipeline import coding
from trajectory_pipeline.protocol import digest

root = Path(__file__).resolve().parent
archive = root / 'tasks-3d07b46.tar.gz'
manifest = Path(sys.argv[1]) if len(sys.argv)>1 else root.parent / 'collection_release/manifests/coding.json'
data = json.loads(manifest.read_bytes())
opts = json.loads((root.parent/'collection_release/sources.json').read_bytes())['coding']
tasks = {row['id']:row for row in coding.prepare(opts)}
assert list(tasks.values()) == data['tasks']
assert data["sha256"] == digest(data["tasks"])
assert len(tasks) == 500
assert len({t["payload"]["repo"] for t in tasks.values()}) == 12
found = collections.defaultdict(set)
with tarfile.open(archive, mode="r:gz") as tar:
    for member in tar:
        p = Path(member.name)
        case = p.parent.name
        if case not in tasks or p.name not in ("task.yaml", "Dockerfile"):
            continue
        buf = tar.extractfile(member).read().decode("utf-8")
        pld = tasks[case]["payload"]
        found[p.name].add(case)
        if p.name=="task.yaml":
            row = dict(line.split(": ",1) for line in buf.splitlines() if ": " in line)
            assert row["repo"] == pld["repo"]
            assert row["base_commit"] == pld["base_commit"]
            assert row["instance_id"] == case
            assert row["split"] == "test"
            assert "- SWE-bench/SWE-bench_Verified" in buf
            replies = [b"id", b"image", f'head\n{pld["base_commit"]}\nSWE-bench\ntree\n'.encode(), b"id"]
            with patch.object(coding, "_docker", side_effect=replies) as run:
                with coding.open_env(tasks[case], {}, None, 0) as env:
                    assert env.start().endswith(tasks[case]['goal'])
                launch = run.call_args_list[0].args
                assert "docker.io/" + row['image'] in launch, (case,row["image"])
                assert '--network' in launch and launch[launch.index('--network')+1] == 'none'
        else:
            assert f'git reset --hard {pld["base_commit"]}' in buf,case
            assert 'git commit --allow-empty -am SWE-bench' in buf,case
            assert 'source /opt/miniconda3/bin/activate' in buf,case
            assert '-p /opt/miniconda3' in buf,case
            assert 'WORKDIR /testbed' in buf,case
            assert 'conda activate testbed' in buf,case
assert set(tasks) == found['task.yaml'] == found['Dockerfile']
print(json.dumps(dict(manifest=data["sha256"], cases=len(tasks), projects=len({t['payload']['repo'] for t in tasks.values()}), 
  yaml=len(found['task.yaml']), dockerfiles=len(found['Dockerfile']), revision=coding.REVISION,
  task_archive=hashlib.sha256(archive.read_bytes()).hexdigest(), live_docker=False)))
