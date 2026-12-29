"""Check that everything is installed in .venv and downloaded."""
import importlib
import sys

from . import config, llama_server

MODULES = ["tkinter", "pynput", "pyautogui", "pyperclip", "psutil", "PIL", "send2trash",
           "faster_whisper", "sounddevice", "numpy", "pyttsx3"]
if sys.platform == "win32":
    MODULES.append("pywinauto")


def main():
    cfg, bad = config.load(), []

    def report(ok, what, detail=""):
        print(f"  {'ok     ' if ok else 'MISSING'} {what} {detail}")
        if not ok:
            bad.append(what)

    report(sys.prefix == str(config.ROOT / ".venv") or sys.prefix != sys.base_prefix,
           "virtual environment", sys.prefix)
    for name in MODULES:
        try:
            importlib.import_module(name)
            report(True, name)
        except Exception as exc:
            report(False, name, str(exc))
    report(bool(llama_server.find_binary(cfg)), "llama.cpp (llama-server)")
    report(llama_server._marker(cfg).exists() or cfg["local_model"].endswith(".gguf"),
           "language model", cfg["local_model"])
    if "--speech" in sys.argv:
        try:
            from faster_whisper import WhisperModel
            WhisperModel(cfg["whisper_model"], device="cpu", compute_type="int8",
                         download_root=str(config.model_path(cfg) / "whisper"))
            report(True, "speech model")
        except Exception as exc:
            report(False, "speech model", str(exc))
    print("Everything is ready." if not bad else "Not ready: " + ", ".join(bad))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
