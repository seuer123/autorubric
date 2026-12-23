"""Run without a hosted WebArena deployment or model endpoint."""

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from trajectory_pipeline import web


class BrowserTests(unittest.TestCase):
    def test_url_tokens_and_fragment_redaction(self):
        url = "http://map.test/path?access_token=one&form_key=two&query=demo#token=three"
        self.assertEqual(web._visible(url, {"__MAP__": "http://map.test"}),
                         "__MAP__/path?access_token=[redacted]&form_key=[redacted]&query=demo#token=[redacted]")

    def test_error_pages_and_recoverable_tab_metadata(self):
        browser = Mock()
        browser.context.pages = [browser.page]
        browser.page.url = "http://map.test/"
        initial = ({"text": "Tab {idx}\n\n[1] RootWebArea"}, {"fail_error": ""})
        env = web.WebEnvironment({"goal": "demo"}, browser, Mock(), {"__MAP__": "http://map.test"},
                                 initial, None)
        for code in (404, 429, 503):
            browser.page.evaluate.return_value = code
            with self.assertRaisesRegex(RuntimeError, f"HTTP {code}"):
                env.start()
        browser.page.evaluate.return_value = 200
        self.assertIn("Tab 0 (current)\n\n[1]", env.start())
        browser.step.return_value = initial[0], 1, False, False, initial[1]
        browser.page.evaluate.return_value = 404
        self.assertFalse(env.act({"action": "go_back"})[1])
        browser.page.evaluate.return_value = 503
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            env.act({"action": "go_back"})

    def test_check_each_login_and_fail_on_expired_session(self):
        api = Mock()
        login = api.auto_login
        login.SITES = ["gitlab", "reddit"]
        login.URLS = ["http://gitlab.test/me", "http://reddit.test/preferences"]
        login.KEYWORDS = ["", "Delete"]
        login.EXACT_MATCH = [True, True]
        login.is_expired.side_effect = [False, True]
        with patch.dict(sys.modules, browser_env=api), self.assertRaises(RuntimeError):
            web._login("/session", login.SITES)
        self.assertEqual(login.is_expired.call_count, 2)
        login.is_expired.assert_called_with(Path("/session/gitlab.reddit_state.json"),
                                            login.URLS[1], keyword="Delete", url_exact=True)

    def test_only_id_actions_and_local_targets(self):
        sites = {"__MAP__": "http://map.test:3000"}
        api = Mock()
        web._translate({"action": "goto", "url": "__MAP__/demo"}, sites, api, 1)
        api.create_goto_url_action.assert_called_once_with("http://map.test:3000/demo")
        for action in [
            {"action": "click", "id": True}, {"action": "click", "id": "3] click [1"},
            {"action": "goto", "url": "https://external.test/"},
            {"action": "goto", "url": "__MAP__@external.test"},
            {"action": "tab_focus", "index": -1}, {"action": "close_tab"},
            {"action": "stop", "answer": "OK", "pw_code": "hidden"},
            {"action": "evaluate"}, {"action": []},
        ]:
            with self.subTest(action=action), self.assertRaises(ValueError):
                web._translate(action, sites, api, 1)

    def test_private_state_and_reset_order(self):
        raw = json.dumps([dict(task_id=1, intent="Open a page", start_url="__SHOPPING__",
                               intent_template_id=1, storage_state="./.auth/shopping_state.json",
                               eval={"answer": "private_answer"})]).encode()
        urls = {site: f"http://{site.lower().replace('_', '-')}.test"
                for site in (*web.SITES, "HOMEPAGE")}
        api = Mock()
        browser = api.ScriptBrowserEnv.return_value
        browser.context.pages = [browser.page]
        browser.page.url = urls["SHOPPING"] + "/key/" + "a" * 32
        browser.reset.return_value = ({"text": "Page 1"}, {"fail_error": ""})
        order = []

        def run(command, task_id, snapshot_id=""):
            order.append(command[0])
            self.assertEqual(task_id, "web-1")

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, urls, clear=True), \
                patch.object(web, "CONFIG_SHA256", hashlib.sha256(raw).hexdigest()), \
                patch.object(web, "_hook", run), patch.dict(sys.modules, browser_env=api):
            path = Path(folder) / "raw.json"
            path.write_bytes(raw)
            opts = {"config": path, "reset": ["/reset"], "snapshot": ["/snapshot"]}
            task, = web.prepare(opts)
            self.assertNotIn("private_answer", json.dumps(task))
            self.assertNotIn(".auth", json.dumps(task))
            with web.open_env(task, opts, None, 123) as env:
                self.assertEqual(order, ["/reset", sys.executable])
                observation = env.start()
                self.assertIn("__SHOPPING__/key/[redacted]", observation)
                self.assertNotIn(urls["SHOPPING"], observation)
                self.assertTrue(env.act({"action": "stop", "answer": "OK"})[1])
                browser.step.assert_not_called()
                artifacts = env.artifacts()
                self.assertRegex(artifacts["snapshot_id"], r"^[0-9a-f]{32}$")
                self.assertEqual(order[-1], "/snapshot")
                config = Path(browser.reset.call_args.kwargs["options"]["config_file"])
            self.assertFalse(config.exists())
            browser.close.assert_called_once()

    @unittest.skipUnless(os.environ.get("WEBARENA_DIR"), "Set WEBARENA_DIR to test all 812 inputs")
    def test_pinned_tasks(self):
        tasks = list(web.prepare({}))
        self.assertEqual([task["id"] for task in tasks], [f"web-{i}" for i in range(812)])
        sites = {f"__{name}__": f"http://localhost:{8110+i}" for i, name in enumerate(web.SITES)}
        for task in tasks:
            for url in task["payload"]["start_url"].split(" |AND| "):
                self.assertEqual(web._visible(web._expand(url, sites), sites), url)
