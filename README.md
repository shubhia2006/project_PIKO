# PIKO - local-first desktop assistant for Windows

-> sanju this side trying to commit change and raise a pr
we start this project 
![Panel members](WIN_20261227_23_46_12_Pro.jpg)
Hold a key, tell PIKO what to do, and it operates your computer. The brain is Qwen 3.5 4B
running on your own machine through llama.cpp. Groq and Gemini are optional.

## Install
1. Install **Python 3.10 or newer** (tick "Add Python to PATH").
2. **llama.cpp** runs the local model. `setup.bat` offers to install it (`winget install llama.cpp`), or
   extract a Windows release zip into `PIKO\bin` (not needed for cloud-only use)
3. Unzip, double-click `setup.bat`, then `run.bat`.

Setup downloads the model (a few GB) into `PIKO\model`. After that, local mode works offline.
Problems? Double-click `check.bat`.

## Wake key
Hold **Right Ctrl** for 3 seconds. Most laptops handle Fn inside the keyboard hardware, so
Windows never sees it. Settings > Wake and voice > **Detect key** shows whether yours does.

## Try
- "open notepad and write a leave application"
- "make a folder called Reports in my Documents"
- "search youtube for lofi music"
- "what is my battery level"

## Settings window
Model and model folder, Groq/Gemini keys, wake key, voice, safety mode, which abilities are
allowed, extra instructions and app nicknames.

## Old or slow laptop
Settings > Cloud keys: paste a Groq or Gemini key, then Model > Brain to use. In cloud mode your
requests and tool results (file text, screenshots) are sent to that company.
To stay local, try a smaller model such as `unsloth/Qwen3.5-2B-GGUF:Q4_K_M`.

## Safety - please read
- Default mode `ask` confirms commands, deletes, moves, overwrites and risky shortcuts.
- **Clicks and most typing are not confirmed in `ask` mode.** Use `strict` to confirm every change.
- A short list of destructive commands is refused. It is **not a sandbox**: read each
  confirmation before clicking Yes.
- To abort: press Stop, or push the mouse into a screen corner.
- API keys are saved unencrypted in `data\config.json`. **Delete `data` before sharing the folder.**

## Limits
A 4B model handles short, clear tasks. It can choose a wrong step on long multi-app jobs, and
clicking by screen position is unreliable. Windows running "as administrator" ignore PIKO's input.

## Layout
    piko/agent.py            think-act-observe loop
    piko/tools.py            what PIKO can do
    piko/safety.py           confirmation and block rules
    piko/llm.py              llama.cpp, Groq, Gemini
    piko/llama_server.py     starts llama-server using model/
    piko/hotkey.py           hold-to-wake
    piko/app.py              main window
    piko/settings_window.py  settings
    piko/voice.py            offline speech
    tests/                   python -m unittest discover tests
