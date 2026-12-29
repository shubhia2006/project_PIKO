"""Run llama.cpp's llama-server, keeping model files inside PIKO/model/."""
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

_process = None
_command = None


def is_up(url):
    """True once the server answers AND the model has finished loading."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=2):
            return True
    except OSError:
        return False


def find_binary(cfg):
    name = "llama-server.exe" if os.name == "nt" else "llama-server"
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / name
    for c in (cfg.get("llama_binary"), config.ROOT / "bin" / name,
              shutil.which("llama-server"), winget):
        if c and Path(c).is_file():
            return str(c)
    return None


def idle_seconds(text):
    """'10m' -> 600. Returns 0 (never unload) if it cannot be read."""
    text = str(text).strip().lower()
    scale = {"s": 1, "m": 60, "h": 3600}.get(text[-1:])
    try:
        return max(0, int(float(text[:-1] if scale else text) * (scale or 1)))
    except (ValueError, OverflowError):
        return 0


def _marker(cfg):
    safe = "".join(c if c.isalnum() or c in ".-_" else "_" for c in cfg["local_model"])
    return config.model_path(cfg) / f".ready-{safe}"


def build_command(cfg, binary):
    parts = urllib.parse.urlparse(cfg["server_url"])
    if parts.hostname not in ("127.0.0.1", "localhost"):
        raise RuntimeError("PIKO can only start a server on 127.0.0.1. Fix the address in Settings.")
    model = cfg["local_model"]
    cmd = [binary, "--host", parts.hostname, "--port", str(parts.port or 8080),
           "-c", str(int(cfg["context_size"])), "--jinja",
           "--reasoning", "on" if cfg["thinking"] else "off"]
    if model.lower().endswith(".gguf"):        # a file you downloaded yourself
        path = Path(model).expanduser()
        path = path if path.is_absolute() else config.model_path(cfg) / path
        if not path.is_file():
            raise RuntimeError(f"Model file not found: {path}")
        cmd += ["-m", str(path)]
        projector = sorted(path.parent.glob("mmproj*.gguf"))   # needed for screenshots
        if projector:
            cmd += ["--mmproj", str(projector[0])]
    else:                                      # Hugging Face name, downloaded once
        cmd += ["-hf", model]
        if _marker(cfg).exists():
            cmd.append("--offline")
    idle = idle_seconds(cfg["keep_alive"])
    if idle:
        cmd += ["--sleep-idle-seconds", str(idle)]
    return cmd


def ensure_running(cfg, progress=None):
    """Start the server if needed. Raises RuntimeError with a readable message."""
    global _process, _command
    url = cfg["server_url"]
    ours = _process is not None and _process.poll() is None
    if not ours and is_up(url):
        return
    if not cfg["manage_server"]:
        if is_up(url):
            return
        raise RuntimeError(f"No model server at {url}. Start it, or let PIKO start one in Settings.")
    binary = find_binary(cfg)
    if not binary:
        raise RuntimeError("llama.cpp is not installed. Run: winget install llama.cpp")
    command = build_command(cfg, binary)
    # "--offline" appears after the first download and is not a reason to restart
    wanted = [a for a in command if a != "--offline"]
    if ours and wanted == _command and is_up(url):
        return
    stop()
    models = config.model_path(cfg)
    models.mkdir(parents=True, exist_ok=True)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    log = config.DATA_DIR / "llama-server.log"
    env = dict(os.environ, LLAMA_CACHE=str(models), HF_HUB_CACHE=str(models))
    with open(log, "wb") as out:
        _process = subprocess.Popen(command, env=env, stdout=out, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _command = wanted
    start = time.time()
    # the first run downloads several GB, so allow plenty of time while it is alive
    while time.time() - start < 3600:
        if _process.poll() is not None:
            raise RuntimeError(f"The model server stopped. See {log}")
        if is_up(url):
            _marker(cfg).touch()
            return
        if progress:
            progress(f"Downloading / loading the model... {int(time.time() - start)}s")
        time.sleep(1)
    stop()
    raise RuntimeError(f"The model server took too long to start. See {log}")


def stop():
    """Stop only the server PIKO started."""
    global _process, _command
    if _process and _process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(_process.pid), "/T", "/F"],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            _process.terminate()
        try:
            _process.wait(10)
        except subprocess.TimeoutExpired:
            _process.kill()
    _process = _command = None
