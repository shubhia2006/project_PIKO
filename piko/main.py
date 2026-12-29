import argparse
import ctypes
import importlib
import os
import platform

from . import agent, config, llama_server


def check(cfg):
    print(f"System : {platform.system()} {platform.release()}, Python {platform.python_version()}")
    print(f"Models : {config.model_path(cfg)}")
    print(f"llama  : {llama_server.find_binary(cfg) or 'NOT FOUND - winget install llama.cpp'}")
    print(f"Wake   : hold {cfg['hotkey']} for {cfg['hold_seconds']}s")
    for module in ("tkinter", "pynput", "pyautogui", "pywinauto", "PIL", "pyperclip", "psutil",
                   "send2trash"):
        try:
            importlib.import_module(module)
            print(f"  ok      {module}")
        except Exception as exc:
            print(f"  MISSING {module}: {exc}")


def main():
    parser = argparse.ArgumentParser(prog="piko")
    parser.add_argument("--cli", action="store_true", help="use the terminal instead of the window")
    parser.add_argument("--download-model", action="store_true", help="download the model into model/")
    parser.add_argument("--check", action="store_true", help="diagnose the installation")
    parser.add_argument("--demo", action="store_true", help="basic commands without a model")
    args = parser.parse_args()
    if os.name == "nt":             # keep screenshot and click coordinates in step
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass
    cfg = config.load()
    if args.demo:
        cfg["provider"] = "demo"
    try:
        if args.check:
            check(cfg)
        elif args.download_model:
            llama_server.ensure_running(cfg, lambda m: print(m, end="\r", flush=True))
            print(f"Done. Model stored in {config.model_path(cfg)}")
        elif args.cli:
            bot = agent.Agent(cfg, agent.UI())
            while True:
                task = input("\nyou> ").strip()
                if task in ("exit", "quit"):
                    break
                if task:
                    print("piko>", bot.run(task))
        else:
            from .app import App
            App(cfg).run()
    except (KeyboardInterrupt, EOFError):
        print()
    except (RuntimeError, OSError) as exc:
        raise SystemExit(f"PIKO: {exc}")
    finally:
        llama_server.stop()
