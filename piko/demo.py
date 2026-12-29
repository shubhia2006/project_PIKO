"""Demo brain: fixed commands mapped to tools. No model, no internet needed."""
import re

HELP = """Demo commands:
  time | system info
  list <folder>          read <file>
  make folder <path>     write <file> : <text>
  delete <path>          run <command>
  open chrome | open notepad | open <any installed app>
  open youtube | open gmail | open <site.com>
  search <words>         youtube <words>
  volume up | volume down | mute"""

SITES = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com",
         "whatsapp web": "web.whatsapp.com", "github": "github.com", "instagram": "instagram.com",
         "facebook": "facebook.com", "maps": "maps.google.com", "chatgpt": "chatgpt.com"}

RULES = [
    (r"(time|date|system info|battery)", "system_info", lambda m: {}),
    (r"list (.+)", "list_files", lambda m: {"path": m[1]}),
    (r"read (.+)", "read_file", lambda m: {"path": m[1]}),
    (r"make folder (.+)", "make_folder", lambda m: {"path": m[1]}),
    (r"write (.+?) : (.+)", "write_file", lambda m: {"path": m[1], "content": m[2]}),
    (r"delete (.+)", "delete_path", lambda m: {"path": m[1]}),
    (r"run (.+)", "run_command", lambda m: {"command": m[1]}),
    (r"search (.+)", "web_search", lambda m: {"query": m[1]}),
    (r"youtube (.+)", "web_search", lambda m: {"query": m[1], "site": "youtube"}),
    (r"open (\S+\.(?:com|org|net|in|io)(?:/\S*)?)", "open_url", lambda m: {"url": m[1]}),
    (rf"(?:open )?({'|'.join(SITES)})", "open_url", lambda m: {"url": SITES[m[1].lower()]}),
    (r"open (.+?)(?: app)?", "open_app", lambda m: {"name": m[1]}),
    (r"volume (up|down)", "press_keys", lambda m: {"keys": "volume" + m[1].lower()}),
    (r"mute", "press_keys", lambda m: {"keys": "volumemute"}),
]


class Demo:
    name = "local"

    def chat(self, messages, tools=None):
        last = messages[-1]
        if last["role"] == "tool":          # show what the tool returned
            return last["content"], [], {}
        text = re.sub(r"^(?:please |can you |piko )+", "", last["content"].strip(" .?!"),
                      flags=re.IGNORECASE)
        for pattern, tool, args in RULES:
            m = re.fullmatch(pattern, text, re.IGNORECASE)
            if m:
                return "", [{"id": "demo", "name": tool, "args": args(m)}], {
                    "role": "assistant", "content": ""}
        return HELP, [], {}

    def tool_result(self, call, text):
        return {"role": "tool", "content": text}
