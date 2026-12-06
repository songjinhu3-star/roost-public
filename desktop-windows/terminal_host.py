"""Bridge a single desktop window to a local Windows pseudoconsole over stdio."""
import base64
import json
import os
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread

from winpty import PTY
from winpty.enums import Backend


def read_input(messages):
    try:
        for line in sys.stdin:
            messages.put(json.loads(line))
    finally:
        messages.put(None)


def main():
    # The desktop and WinGet executables can both appear on PATH. Prefer the
    # standalone Windows installation, which includes the background server.
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        codex_bin = Path(local_app_data) / "Programs/OpenAI/Codex/bin"
        if (codex_bin / "codex.exe").is_file():
            os.environ["PATH"] = str(codex_bin) + os.pathsep + os.environ.get("PATH", "")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    terminal = PTY(80, 24, backend=Backend.ConPTY)
    terminal.spawn(str(shell), cmdline=" -NoLogo -NoProfile", cwd=os.getcwd())
    messages = Queue()
    Thread(target=read_input, args=(messages,), daemon=True).start()
    while True:
        try:
            output = terminal.read(blocking=False)
        except Exception:
            if terminal.isalive():
                raise
            break
        if output:
            print(base64.b64encode(output.encode("utf-8")).decode("ascii"), flush=True)
        elif not terminal.isalive():
            break
        try:
            event = messages.get(timeout=0 if output else 0.015)
        except Empty:
            continue
        if event is None:
            break
        if event["type"] == "input":
            terminal.write(event["data"])
        elif event["type"] == "resize":
            terminal.set_size(max(2, min(1000, event["cols"])), max(1, min(500, event["rows"])))


if __name__ == "__main__":
    main()

