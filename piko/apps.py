"""Find and start installed Windows apps. Standard library only."""
import json
import os
import subprocess

BUILTIN = {"notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe",
           "paint": "mspaint.exe", "file explorer": "explorer.exe", "explorer": "explorer.exe",
           "settings": "ms-settings:", "camera": "microsoft.windows.camera:"}
NICKNAMES = {"chrome": "google chrome", "edge": "microsoft edge", "vs code": "visual studio code",
             "vscode": "visual studio code", "word": "word", "excel": "excel"}


def best_match(want, apps):
    """apps is {name: id}. Exact name first, then the shortest name containing the words."""
    want = NICKNAMES.get(want, want)
    names = {n.lower(): n for n in apps if "uninstall" not in n.lower()}
    if want in names:
        return names[want]
    found = [n for n in names if f" {want} " in f" {n} "]
    return names[min(found, key=len)] if found else None


def installed():
    """Everything in the Start menu, including Microsoft Store apps."""
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json"],
        capture_output=True, encoding="utf-8", errors="replace", timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    items = json.loads(done.stdout or "[]")
    items = [items] if isinstance(items, dict) else items
    return {i["Name"]: i["AppID"] for i in items}


def launch(name):
    """Start an app by name. Returns what was opened, or None if not found."""
    want = name.lower().strip()
    if want in BUILTIN:
        os.startfile(BUILTIN[want])
        return want
    apps = installed()
    found = best_match(want, apps)
    if found:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + apps[found]])
    return found
