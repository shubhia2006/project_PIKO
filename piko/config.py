"""Settings: defaults, load, save. Stored in data/config.json inside the project."""
import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PIKO_DATA_DIR", ROOT / "data"))
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULTS = {
    # model
    "provider": "local",            # local | groq | gemini
    "local_model": "bartowski/Qwen_Qwen3.5-4B-GGUF:Q4_K_M",  # or a .gguf file
    "model_dir": "model",           # relative paths are inside the PIKO folder
    "manage_server": True,          # start llama-server using model_dir
    "server_url": "http://127.0.0.1:11435",
    "llama_binary": "",             # empty = find automatically
    "context_size": 8192,
    "temperature": 0.2,
    "thinking": False,
    "keep_alive": "10m",
    # cloud (optional)
    "groq_api_key": "",
    "groq_model": "openai/gpt-oss-20b",
    "gemini_api_key": "",
    "gemini_model": "gemini-3.8-flash",
    "cloud_fallback": "off",        # off | groq | gemini  (used only if local fails)
    # wake
    "hotkey": "ctrl_r",             # ctrl_r | f9 | vk:<code> ...
    "hold_seconds": 3.0,
    # voice
    "voice_input": False,
    "voice_output": False,
    "whisper_model": "base",
    "voice_language": "",           # empty = auto detect
    "listen_seconds": 12,
    # safety
    "safety_mode": "ask",           # strict | ask | auto
    "max_steps": 20,
    "command_timeout": 60,
    "disabled_tools": [],
    # personalisation
    "custom_instructions": "",
    "app_aliases": {},
    "history_turns": 6,
}


def load():
    cfg = copy.deepcopy(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in saved.items() if k in DEFAULTS})
        except (ValueError, OSError) as exc:
            print(f"PIKO: could not read settings ({exc}); using defaults.")
    model = cfg["local_model"]      # old Ollama names such as "qwen3.5:4b" no longer work
    if "/" not in model and not model.lower().endswith(".gguf"):
        cfg["local_model"] = DEFAULTS["local_model"]
    if cfg["provider"] == "demo":   # demo lasts for one run only
        cfg["provider"] = "local"
    return cfg


def save(cfg):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


def model_path(cfg):
    p = Path(cfg["model_dir"]).expanduser()
    return p if p.is_absolute() else ROOT / p


def api_key(cfg, provider):
    return os.environ.get(f"{provider.upper()}_API_KEY") or cfg.get(f"{provider}_api_key", "")
