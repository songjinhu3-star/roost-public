"""Serve the sidebar terminal through the owner's private Tailscale Serve proxy."""
import asyncio
import base64
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

from aiohttp import web, WSMsgType
import psutil


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DESKTOP = ROOT / "desktop-windows"
PORT = 18182
ASSETS = {"/": HERE / "index.html", "/terminal.js": HERE / "terminal.js"}
for asset in ("xterm.js", "xterm.css", "addon-fit.js"):
    ASSETS["/vendor/" + asset] = DESKTOP / "terminal" / "vendor" / asset


def from_serve(peer, local):
    """Check the PID of the connected peer before trusting identity headers."""
    if not peer or not local or peer[0] != "127.0.0.1":
        return False
    service_pid = psutil.win_service_get("Tailscale").pid()
    if not service_pid:
        return False
    service = psutil.Process(service_pid)
    # Windows runs the network engine as a second tailscaled.exe under the service.
    proxy_pids = {service_pid}
    proxy_pids.update(p.pid for p in service.children() if p.name().lower() == "tailscaled.exe")
    return any(
        row.pid in proxy_pids and row.laddr == peer and row.raddr == local
        for row in psutil.net_connections(kind="tcp4")
    )


ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
HISTORY_BYTES = 1024 * 1024
MAX_SESSIONS = 32


class TerminalSession:
    def __init__(self, process):
        self.process = process
        self.history = bytearray()
        self.base = 0
        self.changed = asyncio.Event()
        self.client = None
        self.ended = False
        self.reader = asyncio.create_task(self.read_output())

    async def read_output(self):
        try:
            while line := await self.process.stdout.readline():
                self.history.extend(base64.b64decode(line))
                excess = len(self.history) - HISTORY_BYTES
                if excess > 0:
                    while self.history[excess] & 0xc0 == 0x80:
                        excess += 1
                    del self.history[:excess]
                    self.base += excess
                self.changed.set()
        finally:
            self.ended = True
            self.changed.set()

    async def send_output(self, ws, offset):
        end = self.base + len(self.history)
        if not self.base <= offset <= end:
            offset = self.base
        await ws.send_json({"state": "ready", "offset": offset})
        replay_until = end
        while self.client is ws:
            self.changed.clear()
            if offset < self.base:
                offset = self.base
                replay_until = self.base + len(self.history)
                await ws.send_json({"state": "history", "offset": offset})
                continue
            if replay_until is not None and offset >= replay_until:
                await ws.send_json({"state": "synced"})
                replay_until = None
            index = offset - self.base
            if index < len(self.history):
                length = 65536 if replay_until is None else min(65536, replay_until - offset)
                chunk = bytes(self.history[index:index + length])
                await ws.send_bytes(chunk)
                offset += len(chunk)
            elif self.ended:
                await ws.send_json({"state": "ended"})
                return
            else:
                await self.changed.wait()

    async def receive_input(self, ws):
        async for frame in ws:
            if self.client is not ws or frame.type != WSMsgType.TEXT:
                return
            try:
                event = json.loads(frame.data)
            except ValueError:
                return
            if not isinstance(event, dict):
                return
            kind = event.get("type")
            if kind == "ping":
                await ws.send_json({"state": "pong"})
                continue
            if self.ended:
                continue
            if kind == "input" and isinstance(event.get("data"), str):
                message = {"type": kind, "data": event["data"]}
            elif kind == "resize" and all(type(event.get(k)) is int for k in ("cols", "rows")):
                message = {"type": kind, "cols": event["cols"], "rows": event["rows"]}
            else:
                return
            self.process.stdin.write(json.dumps(message).encode("ascii") + b"\n")
            await self.process.stdin.drain()

    async def close(self):
        client, self.client = self.client, None
        if client is not None and not client.closed:
            await client.close(code=4000)
        self.process.stdin.close()
        if self.process.returncode is None:
            try:
                await asyncio.wait_for(self.process.wait(), timeout=3)
            except TimeoutError:
                if self.process.returncode is None:
                    self.process.kill()
                await self.process.wait()
        await asyncio.gather(self.reader, return_exceptions=True)


def session_routes(app):
    sessions = {}
    starting = asyncio.Lock()

    async def discard(identifier, expected=None):
        session = sessions.get(identifier)
        if session and (expected is None or expected is session):
            del sessions[identifier]
            await session.close()

    async def session(request):
        identifier = request.query.get("id", "")
        raw_offset = request.query.get("offset", "0")
        if not ID.fullmatch(identifier) or not re.fullmatch(r"[0-9]{1,16}", raw_offset):
            raise web.HTTPBadRequest()
        offset = int(raw_offset)
        create = request.query.get("create") == "1"
        ws = web.WebSocketResponse(heartbeat=35, max_msg_size=256 * 1024, compress=False)
        await ws.prepare(request)
        async with starting:
            shell = sessions.get(identifier)
            if shell and shell.ended and request.query.get("reset") == "1":
                await discard(identifier, shell)
                shell = None
            if shell is None and create and len(sessions) < MAX_SESSIONS:
                process = await asyncio.create_subprocess_exec(
                    sys.executable, "-u", str(DESKTOP / "terminal_host.py"), cwd=ROOT,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    env={**os.environ, "PYTHONUTF8": "1"}, creationflags=subprocess.CREATE_NO_WINDOW,
                    limit=2**20,
                )
                shell = sessions[identifier] = TerminalSession(process)
            if shell is None:
                await ws.send_json({"state": "limit" if create else "expired"})
                await ws.close()
                return ws
            previous, shell.client = shell.client, ws
            if previous is not None and previous is not ws:
                asyncio.create_task(previous.close(code=4001))

        tasks = [asyncio.create_task(shell.receive_input(ws)), asyncio.create_task(shell.send_output(ws, offset))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if shell.client is ws:
                # A detached client may return any time while the gateway is running.
                shell.client = None
            await ws.close()
        return ws

    async def close_session(request):
        identifier = request.match_info["id"]
        if not ID.fullmatch(identifier):
            raise web.HTTPBadRequest()
        async with starting:
            await discard(identifier)
        return web.Response(status=204)

    async def shutdown(_app):
        await asyncio.gather(*(discard(identifier) for identifier in list(sessions)))

    app.router.add_get("/session", session)
    app.router.add_post("/session/{id}/close", close_session)
    app.on_shutdown.append(shutdown)


def application():
    settings = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and key in {"NOTES_TAILSCALE_LOGIN", "NOTES_TAILSCALE_HOST"}:
            settings[key] = value.strip().strip("\"'")
    host = settings["NOTES_TAILSCALE_HOST"]
    owner = settings["NOTES_TAILSCALE_LOGIN"]
    config = json.loads((ROOT / "static/terminal-gateway.local.json").read_text(encoding="utf-8-sig"))
    gateway, parent = (urlsplit(config[k]) for k in ("url", "appOrigin"))
    if (not owner or not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", host)
            or any(u.hostname != host or u.scheme != "https" or u.username or u.password
                   or u.path not in {"", "/"} or u.query or u.fragment for u in (gateway, parent))
            or gateway.netloc == parent.netloc):
        raise ValueError("Invalid tailnet terminal origins or owner")

    @web.middleware
    async def authorize(request, handler):
        transport = request.transport
        if (not transport or request.host not in {host, gateway.netloc}
                or request.headers.getall("Tailscale-User-Login", []) != [owner]
                or not await asyncio.to_thread(from_serve, transport.get_extra_info("peername"),
                                               transport.get_extra_info("sockname"))):
            raise web.HTTPForbidden()
        if (request.path == "/session" or request.path.startswith("/session/")) and request.headers.getall("Origin", []) != ["https://" + gateway.netloc]:
            raise web.HTTPForbidden()
        return await handler(request)

    async def asset(request):
        return web.FileResponse(ASSETS[request.path], headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Origin-Agent-Cluster": "?1",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                f"connect-src 'self' wss://{gateway.netloc}; frame-ancestors https://{parent.netloc}; "
                "form-action 'none'; base-uri 'none'",
        })

    app = web.Application(middlewares=[authorize])
    for path in ASSETS:
        app.router.add_get(path, asset)
    session_routes(app)
    return app


if __name__ == "__main__":
    if ctypes.windll.shell32.IsUserAnAdmin():
        raise SystemExit("Start the terminal as the ordinary desktop user.")
    web.run_app(application(), host="127.0.0.1", port=PORT, print=None, access_log=None)
