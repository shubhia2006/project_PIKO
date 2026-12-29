"""The settings window: every option in config.DEFAULTS can be edited here."""
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import config, hotkey, llm, llama_server, tools

# (key, label, kind, extra)
TABS = {
    "Model": [
        ("provider", "Brain to use", "choice", ["local", "groq", "gemini"]),
        ("local_model", "Local model (name or .gguf)", "text", None),
        ("model_dir", "Model folder", "folder", None),
        ("manage_server", "PIKO starts the model server", "bool", None),
        ("server_url", "Model server address", "text", None),
        ("llama_binary", "llama-server.exe (blank = auto)", "file", None),
        ("context_size", "Context size (tokens)", "int", (2048, 65536)),
        ("temperature", "Temperature", "float", (0.0, 1.5)),
        ("thinking", "Thinking mode (slower)", "bool", None),
        ("keep_alive", "Keep model in memory for", "text", None),
    ],
    "Cloud keys": [
        ("groq_api_key", "Groq API key", "secret", None),
        ("groq_model", "Groq model", "text", None),
        ("gemini_api_key", "Gemini API key", "secret", None),
        ("gemini_model", "Gemini model", "text", None),
        ("cloud_fallback", "If local model fails, use", "choice", ["off", "groq", "gemini"]),
    ],
    "Wake and voice": [
        ("hotkey", "Wake key", "hotkey", None),
        ("hold_seconds", "Hold for (seconds)", "float", (0.3, 10.0)),
        ("voice_input", "Listen after waking", "bool", None),
        ("voice_output", "Speak replies", "bool", None),
        ("whisper_model", "Speech model", "choice", ["tiny", "base", "small", "medium"]),
        ("voice_language", "Language (blank = auto, en, hi)", "text", None),
        ("listen_seconds", "Longest recording (s)", "int", (3, 60)),
    ],
    "Safety": [
        ("safety_mode", "Ask before acting", "choice", ["strict", "ask", "auto"]),
        ("max_steps", "Max steps per task", "int", (1, 100)),
        ("command_timeout", "Command timeout (s)", "int", (5, 600)),
        ("history_turns", "Remember last N requests", "int", (0, 30)),
    ],
}


class SettingsWindow(tk.Toplevel):
    def __init__(self, master, cfg, on_save):
        super().__init__(master)
        self.title("PIKO Settings")
        self.geometry("660x540")
        self.cfg, self.on_save, self.vars = dict(cfg), on_save, {}
        self.events = queue.Queue()
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Save", command=self._save).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        ttk.Button(bar, text="Reset to defaults", command=self._reset).pack(side="left")
        self.book = book = ttk.Notebook(self)
        book.pack(fill="both", expand=True, padx=10, pady=10)
        for title, rows in TABS.items():
            frame = ttk.Frame(book, padding=12)
            frame.columnconfigure(1, weight=1)
            book.add(frame, text=title)
            for i, row in enumerate(rows):
                self._row(frame, i, *row)
            if title == "Model":
                self._model_buttons(frame, len(rows))
            if title == "Safety":
                ttk.Label(frame, wraplength=580, text=(
                    "strict: confirm every change.\nask: confirm commands, deletes, moves, "
                    "overwrites and risky keys.\nauto: asks much less. Use with care.")).grid(
                        row=len(rows), column=0, columnspan=3, sticky="w", pady=10)
        self._tools_tab(book)
        self._personal_tab(book)
        self.after(150, self._poll)

    # ---- building
    def _row(self, frame, i, key, label, kind, extra):
        ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
        value = self.cfg[key]
        if kind == "bool":
            var = tk.BooleanVar(self, value=value)
            ttk.Checkbutton(frame, variable=var).grid(row=i, column=1, sticky="w")
        else:
            var = tk.StringVar(self, value=str(value))
            if kind == "choice":
                widget = ttk.Combobox(frame, textvariable=var, values=extra, state="readonly")
            else:
                widget = ttk.Entry(frame, textvariable=var, show="*" if kind == "secret" else "")
            widget.grid(row=i, column=1, sticky="ew")
            if kind in ("folder", "file"):
                ask = filedialog.askdirectory if kind == "folder" else filedialog.askopenfilename
                ttk.Button(frame, text="Browse", command=lambda v=var, a=ask: v.set(
                    a(parent=self) or v.get())).grid(row=i, column=2, padx=4)
            if kind == "secret":
                ttk.Button(frame, text="Show", command=lambda w=widget: w.config(
                    show="" if str(w.cget("show")) else "*")).grid(row=i, column=2, padx=4)
            if kind == "hotkey":
                ttk.Button(frame, text="Detect key", command=self._detect).grid(row=i, column=2, padx=4)
        self.vars[key] = (var, kind, extra)

    def _model_buttons(self, frame, row):
        bar = ttk.Frame(frame)
        bar.grid(row=row, column=0, columnspan=3, sticky="w", pady=(12, 4))
        ttk.Button(bar, text="Download model",
                   command=lambda: self._background(self._download)).pack(side="left")
        ttk.Button(bar, text="Test connection",
                   command=lambda: self._background(self._test)).pack(side="left", padx=6)
        self.status = ttk.Label(frame, text="", wraplength=580)
        self.status.grid(row=row + 1, column=0, columnspan=3, sticky="w")

    def _tools_tab(self, book):
        frame = ttk.Frame(book, padding=12)
        book.add(frame, text="Abilities")
        ttk.Label(frame, text="Untick anything PIKO must never do:").grid(
            row=0, column=0, columnspan=3, sticky="w")
        self.tool_vars = {}
        for i, name in enumerate(tools.REGISTRY):
            var = tk.BooleanVar(self, value=name not in self.cfg["disabled_tools"])
            ttk.Checkbutton(frame, text=name.replace("_", " "), variable=var).grid(
                row=1 + i // 3, column=i % 3, sticky="w", padx=8, pady=2)
            self.tool_vars[name] = var

    def _personal_tab(self, book):
        frame = ttk.Frame(book, padding=12)
        book.add(frame, text="Personalise")
        ttk.Label(frame, text="Extra instructions for PIKO").pack(anchor="w")
        self.instructions = tk.Text(frame, height=7, wrap="word")
        self.instructions.insert("1.0", self.cfg["custom_instructions"])
        self.instructions.pack(fill="both", expand=True)
        ttk.Label(frame, text="App nicknames, one per line:  nickname = app name or full path").pack(
            anchor="w", pady=(8, 0))
        self.aliases = tk.Text(frame, height=7)
        self.aliases.insert("1.0", "\n".join(f"{k} = {v}" for k, v in self.cfg["app_aliases"].items()))
        self.aliases.pack(fill="both", expand=True)

    # ---- actions
    def collect(self):
        new = dict(self.cfg)
        for key, (var, kind, extra) in self.vars.items():
            value = var.get()
            if kind in ("int", "float"):
                try:
                    value = (int if kind == "int" else float)(value)
                except ValueError:
                    raise ValueError(f"{key} must be a number.") from None
                if not extra[0] <= value <= extra[1]:
                    raise ValueError(f"{key} must be between {extra[0]} and {extra[1]}.")
            elif kind != "bool":
                value = value.strip()
            new[key] = value
        new["disabled_tools"] = [n for n, v in self.tool_vars.items() if not v.get()]
        new["custom_instructions"] = self.instructions.get("1.0", "end").strip()
        aliases = {}
        for line in self.aliases.get("1.0", "end").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if k.strip() and v.strip():
                    aliases[k.strip().lower()] = v.strip()
        new["app_aliases"] = aliases
        return new

    def _checked(self):
        try:
            return self.collect()
        except ValueError as exc:
            messagebox.showerror("PIKO", str(exc), parent=self)
            return None

    def _save(self):
        new = self._checked()
        if new:
            config.save(new)
            self.on_save(new)
            self.destroy()

    def _reset(self):
        if messagebox.askyesno("PIKO", "Reset every setting, including API keys?", parent=self):
            config.save(dict(config.DEFAULTS))
            self.on_save(config.load())
            self.destroy()

    def _background(self, job):
        cfg = self._checked()
        if not cfg:
            return

        def work():
            try:
                job(cfg)
            except Exception as exc:
                self.events.put(("status", f"Failed: {exc}"))
        threading.Thread(target=work, daemon=True).start()

    def _download(self, cfg):
        llama_server.ensure_running(cfg, lambda m: self.events.put(("status", m)))
        self.events.put(("status", f"Model ready in {config.model_path(cfg)}"))

    def _test(self, cfg):
        self.events.put(("status", "Testing (the first load can take a minute)..."))
        reply = llm.make(cfg).chat([{"role": "user", "content": "Say OK"}])[0]
        self.events.put(("status", f"Connected. Model says: {reply[:100]}"))

    def _detect(self):
        try:
            from pynput import keyboard
        except Exception as exc:
            messagebox.showerror("PIKO", f"Key detection unavailable: {exc}", parent=self)
            return
        messagebox.showinfo("PIKO", "Click OK with the mouse, then press the key you want.\n"
                            "If nothing changes when you press Fn, your laptop does not send it "
                            "to Windows; pick another key.", parent=self)

        def pressed(key):
            self.events.put(("key", hotkey.key_name(key)))
            return False
        keyboard.Listener(on_press=pressed).start()

    def _poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "status":
                self.status.config(text=value)
            elif value:
                self.vars["hotkey"][0].set(value)
        self.after(150, self._poll)
