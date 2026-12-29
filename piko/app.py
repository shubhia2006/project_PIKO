"""Main window. Only the Tk thread touches widgets; other threads post to a queue."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from . import agent, config, hotkey, llama_server, voice
from .settings_window import SettingsWindow

BG, PANEL, FG, MUTED, ACCENT = "#10141c", "#1a2130", "#e6edf3", "#8b98a9", "#4cc2ff"


class ConfirmDialog(tk.Toplevel):
    """Shows the whole action in a scrollable box. 'No' is the default."""
    def __init__(self, master, text, on_answer):
        super().__init__(master)
        self.title("PIKO - allow this action?")
        self.geometry("480x300")
        self.attributes("-topmost", True)
        self.on_answer = on_answer
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", padx=10, pady=10)
        no = ttk.Button(bar, text="No", command=lambda: self.answer(False))
        no.pack(side="right")
        ttk.Button(bar, text="Yes, allow", command=lambda: self.answer(True)).pack(side="right", padx=6)
        box = tk.Text(self, wrap="word")
        scroll = ttk.Scrollbar(self, command=box.yview)
        box.config(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        box.pack(fill="both", expand=True, padx=(10, 0), pady=(10, 0))
        box.insert("1.0", text)
        box.config(state="disabled")
        self.protocol("WM_DELETE_WINDOW", lambda: self.answer(False))
        self.bind("<Escape>", lambda e: self.answer(False))
        self.bind("<Return>", lambda e: self.answer(False))
        no.focus_force()

    def answer(self, value):
        self.destroy()
        self.on_answer(value)


class App(agent.UI):
    def __init__(self, cfg=None):
        self.cfg = cfg or config.load()
        self.events = queue.Queue()
        self.agent = agent.Agent(self.cfg, self)
        self.busy, self.settings, self.keys, self.dialog = False, None, None, None
        self.root = tk.Tk()
        self.root.title("PIKO")
        self.root.geometry("540x600")
        self.root.configure(bg=BG)
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.root.iconify)
        self._start_hotkey()
        self.root.after(100, self._poll)

    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=12, pady=10)
        tk.Label(top, text="PIKO", font=("Segoe UI", 18, "bold"), bg=BG, fg=ACCENT).pack(side="left")
        ttk.Button(top, text="Quit", command=self.quit).pack(side="right")
        ttk.Button(top, text="Settings", command=self.open_settings).pack(side="right", padx=6)
        self.status = tk.Label(self.root, text="", bg=BG, fg=MUTED, anchor="w")
        self.status.pack(fill="x", padx=12)
        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=12, pady=12)
        for text, command in (("Stop", self.stop), ("Mic", self.listen), ("Send", self.submit)):
            ttk.Button(bottom, text=text, command=command, width=6).pack(side="right", padx=(6, 0))
        self.entry = ttk.Entry(bottom, font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.submit())
        self.chat = tk.Text(self.root, bg=PANEL, fg=FG, wrap="word", bd=0, padx=10, pady=10,
                            font=("Segoe UI", 10), state="disabled")
        self.chat.pack(fill="both", expand=True, padx=12, pady=6)
        self.chat.tag_config("you", foreground=ACCENT)
        self.chat.tag_config("log", foreground=MUTED)

    def _write(self, text, tag=None):
        self.chat.config(state="normal")
        self.chat.insert("end", text + "\n", tag or ())
        self.chat.config(state="disabled")
        self.chat.see("end")

    def _ready_text(self):
        provider = self.cfg["provider"]
        brain = {"local": self.cfg["local_model"], "demo": "DEMO (type help)"}.get(
            provider, f"{provider} (cloud)")
        return f"Ready  |  {brain}  |  hold {self.cfg['hotkey']} for {self.cfg['hold_seconds']}s"

    def _start_hotkey(self):
        if self.keys:
            self.keys.stop()
        try:
            self.keys = hotkey.Hotkey(self.cfg, lambda: self.events.put(("wake", None)))
            self.keys.start()
            self.status.config(text=self._ready_text())
        except Exception as exc:
            self.keys = None
            self.status.config(text=f"Wake key unavailable: {exc}")

    # ---- agent.UI, called from the worker thread
    def log(self, text):
        self.events.put(("log", text))

    def confirm(self, text):
        done, answer = threading.Event(), []
        self.events.put(("confirm", (text, done, answer)))
        while not done.wait(0.2):
            if self.agent.cancel.is_set():
                return False
        return answer[0]

    def before_desktop(self):
        """Get PIKO's own window out of the way so keys reach the right app."""
        done = threading.Event()
        self.events.put(("hide", done))
        done.wait(3)
        time.sleep(0.6)

    # ---- user actions
    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()
        self.entry.focus_set()

    def submit(self, text=None):
        text = (text or self.entry.get()).strip()
        if not text or self.busy:
            return
        self.entry.delete(0, "end")
        self._write(f"You: {text}", "you")
        self.busy = True
        self.status.config(text="Working...  (Stop, or push the mouse into a screen corner)")
        threading.Thread(target=self._work, args=(text,), daemon=True).start()

    def _work(self, text):
        try:
            answer = self.agent.run(text)
        except Exception as exc:
            answer = f"Something went wrong: {exc}"
        self.events.put(("answer", answer))
        if self.cfg["voice_output"]:
            try:
                voice.speak(answer)
            except Exception as exc:
                self.log(f"Speech output failed: {exc}")

    def listen(self):
        if self.busy:
            return
        self.busy = True
        self.status.config(text="Listening...")

        def work():
            try:
                self.events.put(("heard", voice.listen(self.cfg)))
            except Exception as exc:
                self.log(f"Voice input failed: {exc} (see requirements-voice.txt)")
                self.events.put(("heard", ""))
        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        self.agent.cancel.set()
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.destroy()

    def open_settings(self):
        if self.busy:
            return
        if self.settings and self.settings.winfo_exists():
            self.settings.lift()
            return
        self.settings = SettingsWindow(self.root, self.cfg, self._saved)

    def _saved(self, new):
        self.cfg.clear()
        self.cfg.update(new)
        llama_server.stop()        # restart with the new folder or address
        self._start_hotkey()

    def _poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "wake":
                self.show()
                if self.cfg["voice_input"]:
                    self.listen()
            elif kind == "log":
                self._write(value, "log")
            elif kind == "hide":
                self.root.withdraw()
                self.root.update()
                value.set()
            elif kind == "confirm":
                text, done, answer = value

                def answered(yes, done=done, answer=answer):
                    answer.append(yes)
                    done.set()
                self.show()
                self.dialog = ConfirmDialog(self.root, text, answered)
            elif kind == "heard":
                self.busy = False
                self.status.config(text=self._ready_text())
                if value:
                    self.submit(value)
            elif kind == "answer":
                self.busy = False
                self.show()
                self._write(f"PIKO: {value}")
                self.status.config(text=self._ready_text())
        self.root.after(100, self._poll)

    def quit(self):
        self.agent.cancel.set()
        if self.keys:
            self.keys.stop()
        llama_server.stop()
        self.root.destroy()

    def run(self):
        self._write("Hi, I am PIKO. Type a task below, or hold your wake key.")
        self.entry.focus_set()
        self.root.mainloop()
