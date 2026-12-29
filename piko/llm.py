"""Chat backends: local llama.cpp, Groq, Gemini. Standard library only."""
import json
import urllib.error
import urllib.request

from . import config, demo, llama_server

CLOUD_URLS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}


class LLMError(Exception):
    pass


def post_json(url, body, headers=None, timeout=600):
    req = urllib.request.Request(url, json.dumps(body).encode(), {
        "Content-Type": "application/json", "User-Agent": "PIKO/1.0", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:400]
        raise LLMError(f"HTTP {exc.code}: {detail}") from None
    except (OSError, ValueError) as exc:
        raise LLMError(f"Could not reach the model: {exc}") from None


def parse_args(raw):
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


class Cloud:
    """Groq and Gemini both speak the OpenAI chat format."""

    def __init__(self, cfg, name):
        self.cfg, self.name = cfg, name

    def chat(self, messages, tools=None):
        key = config.api_key(self.cfg, self.name)
        if not key:
            raise LLMError(f"No {self.name} API key. Add it in Settings > Cloud keys.")
        return self._send(CLOUD_URLS[self.name], messages, tools, self.cfg[f"{self.name}_model"],
                          {"Authorization": f"Bearer {key}"}, 120)

    def _send(self, url, messages, tools, model, headers, timeout):
        body = {"model": model, "messages": messages,
                "temperature": float(self.cfg["temperature"])}
        if tools:
            body["tools"] = tools
        data = post_json(url, body, headers, timeout)
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError):
            raise LLMError(f"Unexpected reply: {str(data)[:300]}") from None
        raw = {"role": "assistant", "content": msg.get("content") or ""}
        calls = []
        if msg.get("tool_calls"):
            # sent back unchanged: Gemini attaches signatures it needs to see again
            raw["tool_calls"] = msg["tool_calls"]
            for i, c in enumerate(msg["tool_calls"]):
                calls.append({"id": c.get("id") or str(i), "name": c["function"]["name"],
                              "args": parse_args(c["function"].get("arguments"))})
        return (msg.get("content") or "").strip(), calls, raw

    def tool_result(self, call, text):
        return {"role": "tool", "tool_call_id": call["id"], "content": text}

    def see(self, prompt, png_b64):
        return self.chat([{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_b64}"}}]}])[0]


class Local(Cloud):
    """llama-server also speaks the OpenAI chat format, on this PC."""
    name = "local"

    def __init__(self, cfg):
        self.cfg = cfg

    def chat(self, messages, tools=None):
        try:
            llama_server.ensure_running(self.cfg)
        except RuntimeError as exc:
            raise LLMError(str(exc)) from None
        url = self.cfg["server_url"].rstrip("/") + "/v1/chat/completions"
        return self._send(url, messages, tools, self.cfg["local_model"], {}, 600)


def make(cfg, provider=None):
    provider = provider or cfg["provider"]
    if provider == "demo":
        return demo.Demo()
    return Local(cfg) if provider == "local" else Cloud(cfg, provider)
