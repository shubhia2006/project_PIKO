"""Runs without a real model: a fake model server scripts the replies."""
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["PIKO_DATA_DIR"] = str(Path(TMP) / "data")

from piko import agent, apps, config, demo, hotkey, safety  # noqa: E402

REPLIES, REQUESTS = [], []


class Fake(BaseHTTPRequestHandler):
    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"status": "ok"})

    def do_POST(self):
        REQUESTS.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._send({"choices": [{"message": REPLIES.pop(0)}]})

    def log_message(self, *a):
        pass


def call(name, **args):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


DONE = {"role": "assistant", "content": "done"}


class Quiet(agent.UI):
    def __init__(self, allow=False):
        self.allow, self.asked = allow, []

    def log(self, text):
        pass

    def confirm(self, text):
        self.asked.append(text)
        return self.allow


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        REPLIES.clear()
        REQUESTS.clear()
        self.cfg = config.load()
        self.cfg["server_url"] = f"http://127.0.0.1:{self.server.server_port}"

    def run_agent(self, *replies, allow=False):
        REPLIES.extend(replies)
        ui = Quiet(allow)
        return agent.Agent(self.cfg, ui).run("test"), ui

    def last_result(self):
        return REQUESTS[-1]["messages"][-1]["content"]

    def test_tool_runs_and_result_returns_to_model(self):
        path = Path(TMP) / "note.txt"
        answer, ui = self.run_agent(call("write_file", path=str(path), content="hi"), DONE)
        self.assertEqual(answer, "done")
        self.assertEqual(path.read_text(), "hi")
        self.assertEqual(ui.asked, [])
        self.assertIn("Saved", self.last_result())

    def test_refused_command_does_not_run(self):
        mark = Path(TMP) / "ran"
        _, ui = self.run_agent(call("run_command", command=f"echo x > '{mark}'"), DONE)
        self.assertEqual(len(ui.asked), 1)
        self.assertFalse(mark.exists())

    def test_approved_command_runs(self):
        self.run_agent(call("run_command", command="echo hello123"), DONE, allow=True)
        self.assertIn("hello123", self.last_result())

    def test_destructive_command_blocked_without_asking(self):
        _, ui = self.run_agent(call("run_command", command="format c: /q"), DONE, allow=True)
        self.assertEqual(ui.asked, [])
        self.assertIn("never does it", self.last_result())

    def test_cannot_read_own_keys(self):
        config.save(dict(self.cfg, groq_api_key="secret123"))
        self.run_agent(call("read_file", path=str(config.CONFIG_PATH)), DONE)
        self.assertNotIn("secret123", json.dumps(REQUESTS[-1]))
        config.CONFIG_PATH.unlink()

    def test_disabled_tool_is_refused(self):
        self.cfg["disabled_tools"] = ["run_command"]
        _, ui = self.run_agent(call("run_command", command="echo no"), DONE, allow=True)
        self.assertIn("not available", self.last_result())

    def test_empty_reply_is_retried(self):
        answer, _ = self.run_agent({"role": "assistant", "content": ""}, DONE)
        self.assertEqual(answer, "done")

    def test_step_limit(self):
        self.cfg["max_steps"] = 2
        answer, _ = self.run_agent(call("wait", seconds=0), call("wait", seconds=0))
        self.assertIn("step limit", answer)


class DemoTests(unittest.TestCase):
    def test_demo_runs_a_command_without_a_model(self):
        cfg = dict(config.load(), provider="demo")
        path = Path(TMP) / "demo.txt"
        bot = agent.Agent(cfg, Quiet())
        bot.run(f"write {path} : hello")
        self.assertEqual(path.read_text(), "hello")
        self.assertIn("hello", bot.run(f"read {path}"))
        self.assertIn("Demo commands", bot.run("help"))


class AppTests(unittest.TestCase):
    def test_demo_maps_sites_and_apps(self):
        def first(text):
            call = demo.Demo().chat([{"role": "user", "content": text}])[1][0]
            return call["name"], list(call["args"].values())[0]
        self.assertEqual(first("open youtube"), ("open_url", "youtube.com"))
        self.assertEqual(first("please open Chrome"), ("open_app", "Chrome"))

    def test_app_name_matching(self):
        found = {"Google Chrome": "a", "Uninstall Zoom": "b", "WhatsApp": "c"}
        self.assertEqual(apps.best_match("chrome", found), "Google Chrome")
        self.assertEqual(apps.best_match("whatsapp", found), "WhatsApp")
        self.assertIsNone(apps.best_match("zoom", found))


class UnitTests(unittest.TestCase):
    def test_hold_wakes_only_when_held(self):
        hits = []
        d = hotkey.HoldDetector("ctrl_r", 0.1, lambda: hits.append(1))
        d.press("ctrl_r")
        d.release("ctrl_r")
        time.sleep(0.2)
        self.assertEqual(hits, [])
        d.press("ctrl_r")
        d.press("ctrl_r")
        time.sleep(0.3)
        self.assertEqual(hits, [1])

    def test_other_key_cancels(self):
        hits = []
        d = hotkey.HoldDetector("ctrl_r", 0.1, lambda: hits.append(1))
        d.press("ctrl_r")
        d.press("c")
        time.sleep(0.2)
        self.assertEqual(hits, [])

    def test_blocked_commands(self):
        for bad in ("format c:", "diskpart", "rm -rf ~", "del /s /q C:\\*",
                    "Remove-Item -Recurse -Force C:\\"):
            self.assertIsNotNone(safety.blocked_reason("run_command", {"command": bad}), bad)
        for ok in ("Get-Date", "del notes.txt", "Get-ChildItem C:\\Users"):
            self.assertIsNone(safety.blocked_reason("run_command", {"command": ok}), ok)

    def test_confirmation_rules(self):
        need = safety.needs_confirmation
        self.assertTrue(need("ask", "run_command", {}))
        self.assertTrue(need("auto", "run_command", {}, tainted=True))
        self.assertTrue(need("auto", "type_text", {}, window="x [WindowsTerminal.exe]"))
        self.assertTrue(need("ask", "open_app", {"name": "C:\\x\\a.bat"}))
        self.assertTrue(need("auto", "write_file", {"path": "a.ps1"}))
        self.assertTrue(need("ask", "press_keys", {"keys": "Windows+R"}))
        self.assertTrue(need("strict", "click", {}))
        self.assertFalse(need("ask", "read_file", {}))
        self.assertFalse(need("ask", "open_app", {"name": "notepad"}))


if __name__ == "__main__":
    unittest.main()
