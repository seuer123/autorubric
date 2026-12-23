"""Worker-local Chat Completions transport. No credentials in the plan or result files."""

import json
import math
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RequestError(RuntimeError):
    """A public error message safe for worker progress output."""


class Budget:
    """One locked worker directory. Keep the reservation even on disconnect."""

    def __init__(self, directory: Path, limit: float):
        self.path = directory / "requests.jsonl"
        if not math.isfinite(limit) or limit < 0:
            raise ValueError("Invalid worker budget")
        self.limit = limit
        self.reserved = 0.0
        if self.path.exists():
            with self.path.open(encoding="utf8") as f:
                self.reserved = math.fsum(json.loads(row)["reserved_usd"] for row in f)

    def reserve(self, name, amount, job):
        if round(self.reserved + amount, 12) > self.limit:
            raise RequestError("Worker budget exhausted. Check requests.jsonl and --budget-usd.")
        item = dict(job=job, model=name, reserved_usd=amount, time=time.time())
        with self.path.open("a", encoding="utf8") as f:
            f.write(json.dumps(item) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self.reserved += amount


class Chat:
    def __init__(self, name, spec, connection, budget, max_tokens):
        self.name = name
        self.spec = spec
        self.budget = budget
        self.max_tokens = max_tokens
        base = connection["base_url"].rstrip("/")
        if "{WorkspaceId}" in base:
            raise ValueError("Set your Model Studio workspace endpoint in worker.json")
        url = urlsplit(base)
        if not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("Use a plain endpoint base URL and a separate key_env")
        loopback = url.hostname in {"127.0.0.1", "localhost", "::1"}
        if url.scheme != "https" and not (loopback and url.scheme == "http"):
            raise ValueError("Use HTTPS or a loopback endpoint, e.g. via an SSH tunnel")
        self.url = base + "/chat/completions"
        self.opener = build_opener(ProxyHandler({}), NoRedirect()) if loopback else build_opener(NoRedirect())
        self.headers = {"Content-Type": "application/json"}
        key_name = connection.get("key_env")
        if key_name:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key_name) or not os.getenv(key_name):
                raise ValueError(f"Set the configured key environment variable for {name}")
            self.headers["Authorization"] = "Bearer " + os.environ[key_name]
        self.reserve = float(connection.get("reserve_usd", 0))
        if not math.isfinite(self.reserve) or self.reserve < 0:
            raise ValueError("Invalid reserve_usd")
        if not loopback and (not key_name or self.reserve <= 0 or budget.limit <= 0):
            raise ValueError("Remote API requires key_env, positive reserve_usd and --budget-usd")
        self.calls = []

    def complete(self, messages, job, seed):
        payload = dict(model=self.spec["model"], messages=messages, max_tokens=self.max_tokens,
                       temperature=self.spec["temperature"], stream=False)
        if self.spec.get("send_seed"):
            payload["seed"] = seed
        if "enable_thinking" in self.spec:
            if self.spec.get("api") == "dashscope":
                payload["enable_thinking"] = self.spec["enable_thinking"]
            else:
                payload["chat_template_kwargs"] = {"enable_thinking": self.spec["enable_thinking"]}
        request = Request(self.url, data=json.dumps(payload).encode(), headers=self.headers)
        started = time.monotonic()
        if self.reserve:
            self.budget.reserve(self.name, self.reserve, job)
        try:
            with self.opener.open(request, timeout=180) as resp:
                raw = resp.read(4_000_001)
        except HTTPError as e:
            raise RequestError(f"{self.name}: HTTP {e.code}") from None
        except (TimeoutError, URLError, OSError):
            raise RequestError(f"{self.name}: connection failure") from None
        try:
            if len(raw) > 4_000_000:
                raise RequestError("Oversize response")
            result = json.loads(raw)
            if result.get("model") != self.spec.get("response_model", self.spec["model"]):
                raise RequestError(f"{self.name}: missing or unexpected response model ID")
            choice = result["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise RequestError(f"{self.name}: missing text response")
            if choice.get("finish_reason") not in {"stop", "length", None}:
                raise RequestError(f"{self.name}: response unavailable")
            # Keep incomplete reasoning and partial commands out of the environment and the log.
            content = re.sub(r"^\s*(?:<think>.*?</think>\s*)+", "", content, flags=re.DOTALL).strip()
            incomplete = choice.get("finish_reason") == "length" or not content or content.startswith("<think>")
            if incomplete and self.name == "simulator":
                raise RequestError("Incomplete customer reply. Check template and output limit.")
            usage = result.get("usage") or {}
            tokens = {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                      if isinstance(usage.get(k), int)}
            self.calls.append(dict(model=result.get("model"), usage=tokens,
                                   finish=choice.get("finish_reason"),
                                   incomplete=incomplete,
                                   seconds=round(time.monotonic() - started, 3),
                                   seed=payload.get("seed")))
        except (ValueError, LookupError, AttributeError, TypeError):
            raise RequestError(f"{self.name}: malformed Chat Completions response") from None
        return "[incomplete model output]" if incomplete else content
