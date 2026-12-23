"""Bind the checkout evidence contract to public simulator sources without running them."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
from html import unescape
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
COMMIT = "64fa2a5c15c7daa698b9ac93f5bb5437b634c9bd"
RAW = f"https://raw.githubusercontent.com/princeton-nlp/WebShop/{COMMIT}/"
SOURCES = {
    "web_agent_site/envs/web_agent_text_env.py": "9c8d27bea504e4a619e116060d0c08c49f843893",
    "web_agent_site/templates/item_page.html": "a4b4bb3f758d76545d0e66829620be7f0886503a",
    "web_agent_site/templates/done_page.html": "4803dc89764961be11de208c0ad4de6281aca89e",
}
ANCHORS = {
    "web_agent_site/envs/web_agent_text_env.py": {
        "domain_terminal_click": (542, "clickable_name == END_BUTTON.lower()"),
        "terminal_effect_flag": (546, "status['done'] = True"),
        "step_returns_reward_separately": (125, "return state, status['reward'], status['done'], info"),
        "invalid_action_default_not_done": (112, "status = dict(reward=0, done=False)"),
    },
    "web_agent_site/templates/item_page.html": {
        "catalog_price_before_purchase": (52, "Price: {{product_info.Price}}"),
        "checkout_passes_product_and_options": (81, "asin=asin, options=options"),
    },
    "web_agent_site/templates/done_page.html": {
        "thankyou_node": (14, 'id="thankyou"'),
        "private_debug_block": (20, 'style="display:none"'),
        "purchased_id": (23, 'id="asin"'),
        "purchased_options": (24, 'id="options"'),
        "evaluation_target_id": (31, 'id="goal-asin"'),
        "evaluation_target_options": (32, 'id="goal-options"'),
        "evaluation_target_upper_price": (34, 'id="goal-price"'),
        "evaluation_reward": (43, 'id="reward"'),
        "evaluation_reward_details": (44, 'id="reward_info"'),
    },
}
ADWM_URLS = (
    "https://huggingface.co/api/datasets/vhgyvyu/ADWM-data",
    "https://huggingface.co/datasets/vhgyvyu/ADWM-data/resolve/main/README.md",
)
CONFIRM = re.compile(r'<div id="thankyou"[^>]*>\s*<h1>Thank you for shopping with us!</h1>', re.I)


def field(text, name):
    pattern = rf'<h4 id="{re.escape(name)}">[^<]+<pre>([^<]*)</pre>'
    candidates = re.findall(pattern, text)
    return unescape(candidates[0]).strip() if len(candidates) == 1 else None


def project_terminal_html(text, native_event):
    """Project only the two realized receipt fields from native Princeton terminal HTML."""
    if not isinstance(native_event, str) or not native_event.strip():
        return {"state": "unknown", "reason": "Missing native observation locator"}
    if not isinstance(text, str) or len(CONFIRM.findall(text)) != 1:
        return {"state": "unknown", "reason": "No unique native checkout confirmation"}
    asin = field(text, "asin")
    options = field(text, "options")
    try:
        parsed = json.loads(options)
    except (ValueError, TypeError):
        parsed = None
    if not isinstance(asin, str) or not re.fullmatch(r"[A-Z0-9]{10}", asin):
        asin = None
    if not isinstance(parsed, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()):
        parsed = None
    return {"state": "checkout_observed", "native_event": native_event, "purchased_asin": asin,
            "purchased_options": parsed}


def check_projection():
    ack = '<div id="thankyou" class="text-center"><h1>Thank you for shopping with us!</h1></div>'
    realized = '<h4 id="asin">asin<pre>B000TEST01</pre></p><h4 id="options">options<pre>{"color":"green"}</pre></h4>'
    protected = (
        '<h4 id="goal-asin">asin<pre>GOLDSECRET</pre></p>'
        '<h4 id="goal-options">options<pre>{"color":"gold"}</pre></h4>'
        '<h3 id="reward">Your score<pre>1.0</pre></h3>'
        '<div id="reward_info"><pre>GOLDSECRET</pre></div>'
    )
    record = project_terminal_html(ack + realized + protected, "Q.9.response")
    assert record == {"state": "checkout_observed", "native_event": "Q.9.response",
                      "purchased_asin": "B000TEST01", "purchased_options": {"color": "green"}}
    assert project_terminal_html(ack + protected, "Q.9.response")["purchased_asin"] is None
    assert project_terminal_html(ack + protected, "Q.9.response")["purchased_options"] is None
    assert project_terminal_html(realized + protected, "Q.9.response")["state"] == "unknown"
    assert project_terminal_html(ack + realized, "")["state"] == "unknown"
    assert project_terminal_html(ack + realized + realized, "Q.9.response")["purchased_asin"] is None
    assert "GOLDSECRET" not in json.dumps(record) and "reward" not in record
    return 7


def source_record():
    sources = {}
    for path, expect in SOURCES.items():
        with urlopen(RAW + path, timeout=30) as response:
            body = response.read(80001)
        git_header = f"blob {len(body)}\0".encode()
        if len(body) > 80000 or sha1(git_header + body).hexdigest() != expect:
            raise ValueError(f"Public source hash differs: {path}")
        lines = body.decode().splitlines()
        locations = {}
        for meaning, (number, text) in ANCHORS[path].items():
            line = lines[number - 1]
            if text not in line:
                raise ValueError(f"Missing checked source anchor: {meaning}")
            locations[meaning] = {"line": number, "source_line_sha256": sha256(line.encode()).hexdigest()}
        sources[path] = {"bytes": len(body), "sha256": sha256(body).hexdigest(),
                         "git_blob": expect, "records": locations}
    return {"git_commit": COMMIT, "sources": sources, "trajectory_rows_read": 0,
            "reference_values_read": 0, "new_model_calls": 0,
            "projection_checks": check_projection()}


def access_probe():
    status = {}
    for url in ADWM_URLS:
        try:
            with urlopen(url, timeout=20) as res:
                status[url] = res.status
        except HTTPError as error:
            status[url] = error.code
    return {"tested_at_client_date": "2026-12-04", "anonymous_http_status": status,
            "data_rows_read": 0, "published_schema": "obs_text, admissible actions, raw response, executed action, reward, done"}


def save(name, value):
    p = HERE / name
    data = (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    if p.exists() and p.read_bytes() != data:
        raise ValueError(f"Source evidence differs from the saved snapshot: {name}")
    p.write_bytes(data)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--probe", action="store_true")
    args = p.parse_args()
    if args.fetch:
        save("contract.json", source_record())
    if args.probe:
        save("adwm_access.json", access_probe())
    print("Checkout projection controls:", check_projection())
