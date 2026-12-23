"""Shared, content-addressed experiment plan and one fresh episode per job."""

import hashlib
import importlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

PACKAGE = Path(__file__).parent
COUNTS = {"tau": 165, "coding": 500, "web": 812}
SOURCES = {
    "tau": "https://github.com/sierra-research/tau-bench",
    "coding": "https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified",
    "web": "https://github.com/web-arena-x/webarena",
}


def adapter(domain):
    return importlib.import_module(f".{domain}", __package__)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf8")


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encode(value))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def validate_tasks(domain, tasks):
    if len(tasks) != COUNTS[domain] or len({t["id"] for t in tasks}) != len(tasks):
        raise ValueError(f"{domain} requires exactly {COUNTS[domain]} distinct tasks")
    for task in tasks:
        if set(task) != {"id", "goal", "policy", "tools", "payload"}:
            raise ValueError("Unexpected public task fields")
        if not all(isinstance(task[k], str) and task[k] for k in ("id", "policy", "goal")):
            raise ValueError("Missing public task text")
        if not isinstance(task["tools"], list) or not isinstance(task["payload"], dict):
            raise ValueError("Invalid task tools or environment identity")


def prepare(domain, options, path):
    tasks = list(adapter(domain).prepare(options))
    validate_tasks(domain, tasks)
    bundle = dict(domain=domain, source=SOURCES[domain], tasks=tasks, sha256=digest(tasks))
    if path.exists() and read(path) != bundle:
        raise ValueError("Manifest changed. Use a fresh --data directory.")
    write(path, bundle)
    return bundle


def validate_spec(spec):
    if spec.get("api", "openai") not in ("openai", "dashscope"):
        raise ValueError("Use openai or dashscope as the API format")
    if not isinstance(spec["model"], str) or not spec["model"].strip():
        raise ValueError("Provide a serving model ID")
    returned = spec.get("response_model", spec["model"])
    if not isinstance(returned, str) or not returned.strip():
        raise ValueError("Provide an exact response model ID")
    if not 0 <= spec["temperature"] <= 2:
        raise ValueError("Invalid temperature")
    for flag in ("send_seed", "enable_thinking"):
        if flag in spec and not isinstance(spec[flag], bool):
            raise ValueError(f"{flag} must be boolean")


def positive_int(n):
    return type(n) is int and n > 0


class Study:
    def __init__(self, domain, plan, bundle):
        self.domain = domain
        self.tasks = bundle["tasks"]
        validate_tasks(domain, self.tasks)
        self.manifest = digest(self.tasks)
        if bundle["domain"] != domain or self.manifest != bundle["sha256"]:
            raise ValueError("Wrong or corrupted manifest")
        self.models = plan["models"]
        seen = set()
        roles = set()
        for name, spec in self.models.items():
            if name in {"simulator", "multi", "local"} or not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name):
                raise ValueError("Invalid model alias")
            validate_spec(spec)
            if spec["model"] in seen or not positive_int(spec.get("repeats", 1)):
                raise ValueError("Use one alias per model and set repeats for independent runs")
            seen.add(spec["model"])
            roles.add(spec["role"])
        if roles != {"support", "query"}:
            raise ValueError("Reserve separate support and query models")
        self.simulator = plan["simulator"] if domain == "tau" else None
        if domain == "tau":
            if not isinstance(self.simulator, dict) or not self.simulator:
                raise ValueError("Configure a fixed customer simulator")
            validate_spec(self.simulator)
        self.limits = plan["limits"][domain]
        for field in ("max_steps", "context_chars", "max_tokens"):
            if not positive_int(self.limits[field]):
                raise ValueError(f"Invalid {field}")
        self.seed = plan["seed"]
        code = {p: hashlib.sha256((PACKAGE / p).read_bytes()).hexdigest()
                for p in ("protocol.py", "client.py", "collector.py", "__main__.py", domain + ".py")}
        self.identity = digest(dict(manifest=self.manifest, plan=plan, code=code, domain=domain))

    def jobs(self, index, model=None):
        task_id = self.tasks[index]["id"]
        for alias, spec in self.models.items():
            if model and alias != model:
                continue
            for repeat in range(1, spec.get("repeats", 1) + 1):
                key = f"{self.domain}-{index:04}-{alias}-{repeat}"
                # Match first attempts across models. Vary independent repetitions.
                seed = int(digest([self.seed, task_id, repeat])[:8], 16) % (2**31)
                yield dict(id=key, study=self.identity, task_id=task_id, alias=alias,
                           model=spec["model"], role=spec["role"], repeat=repeat, seed=seed)


def distinct_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated action field")
    return fields


def action_json(text):
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json").strip()
    action = json.loads(text, object_pairs_hook=distinct_fields)
    encode(action)  # Reject non-finite numbers and unpaired surrogates before execution.
    if not isinstance(action, dict):
        raise ValueError("Expected one action object")
    return action


class ContextLimit(RuntimeError):
    """An observation cannot fit even after dropping all earlier turns."""


def transcript(messages, limit):
    # Freeze system, initial goal/observation and the latest returned observation.
    kept = messages.copy()
    size = sum(len(m["content"]) for m in kept)
    dropped = 0
    while size > limit and len(kept) > 4:
        size -= len(kept[2]["content"]) + len(kept[3]["content"])
        del kept[2:4]
        dropped += 1
    if size > limit:
        raise ContextLimit("Context too small for initial and latest observations")
    return kept, dropped


def episode(study, task, job, options, agent, simulator):
    seed = job["seed"]
    agent.calls.clear()
    if simulator:
        simulator.calls.clear()
        customer_seed = int(digest([study.seed, job["task_id"], "customer"])[:8], 16)

    def user_chat(messages):
        return simulator.complete(messages, job["id"], (customer_seed + len(simulator.calls)) % (2**31))

    steps = []
    dropped_pairs = []
    invalid = 0
    status = "step_limit"
    with adapter(study.domain).open_env(task, options, user_chat, seed) as env:
        initial = env.start()
        messages = [dict(role="system", content=env.prompt), dict(role="user", content=initial)]
        steps.append(dict(id="s0", role="user", content=initial))
        for turn in range(study.limits["max_steps"]):
            try:
                context, dropped = transcript(messages, study.limits["context_chars"])
            except ContextLimit:
                if turn == 0:
                    raise
                status = "context_limit"
                break
            dropped_pairs.append(dropped)
            text = agent.complete(context, job["id"], (seed + turn) % (2**31))
            messages.append(dict(role="assistant", content=text))
            event = dict(id=f"s{len(steps)}", role="assistant", content=text)
            steps.append(event)
            try:
                action = action_json(text)
                observation, done = env.act(action)
                if study.domain == "tau":
                    if action["name"] != "respond":
                        event.update(tool_name=action["name"], arguments=action["arguments"])
                else:
                    event.update(tool_name=action["action"],
                                 arguments={k: v for k, v in action.items() if k != "action"})
            except ValueError:
                invalid += 1
                observation = "Invalid action. Return one JSON object matching the available actions."
                done = False
            messages.append(dict(role="user", content=observation))
            response = dict(id=f"s{len(steps)}", role="user", content=observation)
            if "tool_name" in event:
                response.update(role="tool", tool_name=event["tool_name"])
            steps.append(response)
            if done:
                status = "finished"
                break
        artifacts = env.artifacts()
        prompt_hash = digest(env.prompt)
    return dict(job=job, status=status, steps=steps, artifacts=artifacts,
                prompt_sha256=prompt_hash, invalid_actions=invalid, dropped_pairs=dropped_pairs,
                calls=agent.calls.copy(), simulator_calls=simulator.calls.copy() if simulator else [])
