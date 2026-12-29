"""Everything PIKO can do on the computer. Add your own with the @tool decorator."""
import base64
import ctypes
import datetime
import io
import ipaddress
import os
import platform
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from . import apps, config

WINDOWS = os.name == "nt"
REGISTRY = {}
MAX_OUTPUT = 3000
NEEDS_DESKTOP = {"open_app", "type_text", "press_keys", "click", "scroll", "click_element",
                 "ui_elements", "read_screen", "close_window"}


def tool(description, **params):
    """params: name="type: help"; a trailing '?' on the type means optional."""
    def wrap(fn):
        props, required = {}, []
        for key, spec in params.items():
            kind, help_text = spec.split(":", 1)
            if kind.endswith("?"):
                kind = kind[:-1]
            else:
                required.append(key)
            props[key] = {"type": kind, "description": help_text.strip()}
        REGISTRY[fn.__name__] = {"fn": fn, "schema": {"type": "function", "function": {
            "name": fn.__name__, "description": description,
            "parameters": {"type": "object", "properties": props, "required": required}}}}
        return fn
    return wrap


def schemas(cfg):
    return [t["schema"] for n, t in REGISTRY.items() if n not in cfg["disabled_tools"]]


def truthy(value):
    return str(value).lower() == "true"


def _gui():
    try:
        import pyautogui
    except Exception as exc:
        raise RuntimeError(f"Mouse/keyboard control is unavailable: {exc}") from None
    pyautogui.FAILSAFE = True       # push the mouse into a corner to abort
    pyautogui.PAUSE = 0.1
    return pyautogui


def full_path(p):
    return Path(os.path.expandvars(str(p))).expanduser().resolve()


def _private(p):
    """PIKO's own settings hold API keys; the file tools never touch them."""
    data = config.DATA_DIR.resolve()
    if p == data or data in p.parents:
        raise RuntimeError("PIKO's settings folder is off limits to the assistant.")
    return p


def _run(argv, timeout=60):
    done = subprocess.run(argv, capture_output=True, text=True, errors="replace",
                          timeout=timeout, stdin=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.returncode, (done.stdout + done.stderr).strip()


def foreground():
    """Handle of the window that will receive keystrokes."""
    return ctypes.windll.user32.GetForegroundWindow() if WINDOWS else None


def focus(handle):
    if WINDOWS and handle:
        ctypes.windll.user32.SetForegroundWindow(handle)
        time.sleep(0.3)


def active_window():
    """'Title [process.exe]' of the foreground window."""
    if not WINDOWS:
        return ""
    hwnd = foreground()
    title = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(hwnd, title, 512)
    try:
        import psutil
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return f"{title.value} [{psutil.Process(pid.value).name()}]"
    except Exception:
        return title.value


# ---------------------------------------------------------------- apps and web
@tool("Open an application, file or folder by name or path.", name="string: app name or path")
def open_app(ctx, name):
    target = ctx.cfg["app_aliases"].get(name.lower().strip(), name).strip()
    path = Path(os.path.expandvars(target)).expanduser()
    if path.is_absolute() and path.exists():
        os.startfile(str(path))
    elif not WINDOWS:
        raise RuntimeError("Opening apps by name works on Windows only.")
    elif found := apps.launch(target):
        target = found
    else:
        pg = _gui()                 # last resort: Start menu search
        pg.press("win")
        time.sleep(0.8)
        _type(target)
        time.sleep(1.0)
        pg.press("enter")
    time.sleep(1.5)
    return f"Opened {target}. Check the active window before typing."


def _check_url(url):
    if "://" not in url:
        url = "https://" + url
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise RuntimeError("Only http/https addresses are allowed.")
    return url


@tool("Open a web address in the default browser.", url="string: the address")
def open_url(ctx, url):
    url = _check_url(url)
    webbrowser.open(url)
    time.sleep(1.5)
    return f"Opened {url}"


@tool("Search Google or YouTube in the browser.", query="string: search words",
      site="string?: google or youtube")
def web_search(ctx, query, site="google"):
    base = ("https://www.youtube.com/results?search_query=" if site == "youtube"
            else "https://www.google.com/search?q=")
    webbrowser.open(base + urllib.parse.quote_plus(query))
    time.sleep(1.5)
    return f"Searching {site} for {query}"


def _public_host(url):
    host = urllib.parse.urlparse(url).hostname
    for info in socket.getaddrinfo(host, None):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise RuntimeError("Local and private network addresses cannot be fetched.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public_host(_check_url(newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@tool("Download a web page and return its text.", url="string: the address")
def fetch_page(ctx, url):
    url = _check_url(url)
    _public_host(url)
    opener = urllib.request.build_opener(_SafeRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 PIKO"})
    with opener.open(req, timeout=20) as r:
        html = r.read(600_000).decode(errors="replace")
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# ------------------------------------------------------------ keyboard / mouse
def _type(text):
    pg = _gui()
    if text.isascii():
        pg.write(text, interval=0.02)
        return
    import pyperclip                # pyautogui cannot type Hindi, emoji, etc.
    old = pyperclip.paste()
    pyperclip.copy(text)
    pg.hotkey("ctrl", "v")
    time.sleep(0.3)
    pyperclip.copy(old)


@tool("Type text into the focused window.", text="string: text to type",
      press_enter="boolean?: press Enter afterwards")
def type_text(ctx, text, press_enter=False):
    _type(text)
    if truthy(press_enter):
        _gui().press("enter")
    return "Typed."


@tool("Press a key or shortcut, e.g. enter, ctrl+s, alt+tab, volumeup, playpause.",
      keys="string: keys joined with +", times="integer?: repeat count")
def press_keys(ctx, keys, times=1):
    pg = _gui()
    alias = {"control": "ctrl", "windows": "win", "return": "enter"}
    combo = [alias.get(k, k) for k in keys.lower().replace(" ", "").split("+") if k]
    bad = [k for k in combo if k not in pg.KEYBOARD_KEYS]
    if bad or not combo:
        raise RuntimeError(f"Unknown key: {bad or keys}")
    for _ in range(max(1, min(int(times), 50))):
        pg.hotkey(*combo)
    return f"Pressed {keys}."


@tool("Click at screen pixel coordinates. Prefer click_element.", x="integer: x",
      y="integer: y", button="string?: left or right", double="boolean?: double click")
def click(ctx, x, y, button="left", double=False):
    _gui().click(int(x), int(y), clicks=2 if truthy(double) else 1,
                 button=button if button in ("left", "right") else "left")
    return "Clicked."


@tool("Scroll the mouse wheel.", amount="integer: positive is up, negative is down")
def scroll(ctx, amount):
    _gui().scroll(max(-30, min(30, int(amount))) * 120)
    return "Scrolled."


def _window_elements():
    if not WINDOWS:
        raise RuntimeError("Element lists work on Windows only.")
    import comtypes
    comtypes.CoInitialize()         # each worker thread needs this
    from pywinauto import Desktop
    window = Desktop(backend="uia").window(handle=foreground())
    found = []
    for el in window.descendants():
        try:
            text = el.window_text().strip()
            if text and el.is_visible():
                found.append((text[:60], el.element_info.control_type, el))
        except Exception:
            continue
        if len(found) >= 80:
            break
    return found


@tool("List the buttons, fields and links in the active window.")
def ui_elements(ctx):
    return "\n".join(f"{kind}: {text}" for text, kind, _ in _window_elements()) or "Nothing found."


@tool("Click a control in the active window by its visible name.", name="string: control text")
def click_element(ctx, name):
    items = _window_elements()
    want = name.lower().strip()
    matches = ([i for i in items if i[0].lower() == want]
               or [i for i in items if want and want in i[0].lower()])
    if not matches:
        raise RuntimeError(f"No control named '{name}'. Call ui_elements to see names.")
    matches[0][2].click_input()
    return f"Clicked {matches[0][0]}."


@tool("Look at the screen and answer a question about what is visible.",
      question="string: what to look for")
def read_screen(ctx, question):
    from PIL import ImageGrab
    image = ImageGrab.grab().convert("RGB")
    real_w, real_h = image.size
    image.thumbnail((1280, 1280))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    prompt = (f"Screenshot is {image.width}x{image.height} pixels; the real screen is "
              f"{real_w}x{real_h}. {question} If giving a position, use real screen pixels.")
    return ctx.llm.see(prompt, base64.b64encode(buf.getvalue()).decode())


# ----------------------------------------------------------------- windows
@tool("List titles of open windows.")
def list_windows(ctx):
    if not WINDOWS:
        raise RuntimeError("Window lists work on Windows only.")
    import pygetwindow
    return "\n".join(t for t in pygetwindow.getAllTitles() if t.strip())


@tool("Close the active window.")
def close_window(ctx):
    title = active_window()
    _gui().hotkey("alt", "f4")
    return f"Sent close to: {title}"


# ------------------------------------------------------------------- files
@tool("List the contents of a folder.", path="string: folder, ~ means home")
def list_files(ctx, path):
    folder = _private(full_path(path))
    entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    lines = [p.name + ("/" if p.is_dir() else "") for p in entries[:200]]
    return f"{folder} ({len(entries)} items)\n" + "\n".join(lines)


@tool("Read a text file.", path="string: file path")
def read_file(ctx, path):
    with open(_private(full_path(path)), "r", encoding="utf-8", errors="replace") as f:
        return f.read(MAX_OUTPUT)


@tool("Create a text file, overwrite it, or append to it.", path="string: file path",
      content="string: text", append="boolean?: add to the end")
def write_file(ctx, path, content, append=False):
    target = _private(full_path(path))
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a" if truthy(append) else "w", encoding="utf-8") as f:
        f.write(content)
    return f"Saved {target}"


@tool("Create a folder.", path="string: folder path")
def make_folder(ctx, path):
    target = _private(full_path(path))
    target.mkdir(parents=True, exist_ok=True)
    return f"Folder ready: {target}"


@tool("Move or rename a file or folder.", source="string: from", destination="string: to")
def move_path(ctx, source, destination):
    src, dst = _private(full_path(source)), _private(full_path(destination))
    final = dst / src.name if dst.is_dir() else dst
    if final.exists():
        raise RuntimeError("Something with that name is already there; choose another name.")
    return f"Moved to {shutil.move(str(src), str(final))}"


@tool("Send a file or folder to the Recycle Bin.", path="string: path")
def delete_path(ctx, path):
    target = _private(full_path(path))
    if target == Path.home() or target == Path(target.anchor) or target in config.ROOT.parents \
            or target == config.ROOT:
        raise RuntimeError("Refusing to delete that location.")
    from send2trash import send2trash
    send2trash(str(target))
    return f"Moved to Recycle Bin: {target}"


# ------------------------------------------------------------------ system
@tool("Run a PowerShell command and return the output.", command="string: the command")
def run_command(ctx, command):
    argv = (["powershell", "-NoProfile", "-NonInteractive", "-Command", command] if WINDOWS
            else ["/bin/sh", "-c", command])
    code, out = _run(argv, int(ctx.cfg["command_timeout"]))
    return f"exit code {code}\n{out}"


@tool("Get time, date, home folder, active window, battery, CPU and memory.")
def system_info(ctx):
    info = [f"Time: {datetime.datetime.now():%A %d %B %Y %H:%M}",
            f"OS: {platform.system()} {platform.release()}", f"Home: {Path.home()}",
            f"Active window: {active_window()}"]
    try:
        import psutil
        info.append(f"CPU: {psutil.cpu_percent(0.3)}%  RAM used: {psutil.virtual_memory().percent}%")
        battery = psutil.sensors_battery()
        if battery:
            info.append(f"Battery: {battery.percent:.0f}%"
                        f"{' charging' if battery.power_plugged else ''}")
    except ImportError:
        pass
    return "\n".join(info)


@tool("Read the clipboard text.")
def clipboard_read(ctx):
    import pyperclip
    return pyperclip.paste() or "(empty)"


@tool("Put text on the clipboard.", text="string: text")
def clipboard_write(ctx, text):
    import pyperclip
    pyperclip.copy(text)
    return "Copied."


@tool("Wait for something to load.", seconds="number: 0 to 30")
def wait(ctx, seconds):
    time.sleep(max(0, min(30, float(seconds))))
    return "Done waiting."
