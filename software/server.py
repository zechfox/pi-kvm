#!/usr/bin/env python3
"""Authenticated browser console for a USB capture device and a CH9329."""

import asyncio
import base64
import contextlib
import json
import logging
import os
from pathlib import Path
import secrets
import shutil
import struct
import time
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType, web

from hid import CH9329, CH9329Error, text_keypresses

LOG = logging.getLogger("pi-kvm")
ROOT = Path(__file__).resolve().parent
CONSOLE = web.AppKey("console", object)


class Console:
    def __init__(self):
        self.hid = CH9329(
            os.environ.get("KVM_SERIAL", "/dev/serial0"),
            int(os.environ.get("KVM_BAUD", "9600")),
        )
        self.username = os.environ.get("KVM_USER", "kvm")
        self.password = os.environ["KVM_PASSWORD"]
        if not self.password:
            raise ValueError("KVM_PASSWORD must not be empty")
        self.video_url = os.environ.get("KVM_VIDEO_URL", "http://127.0.0.1:8081")
        self.owner = None
        self.clients = set()
        self.last_input = 0
        self.hid_status = {"connected": False}
        self.power = {}
        self.control_lock = asyncio.Lock()
        self.paste_task = None
        self.paste_stop = None
        self.ocr_command = shutil.which("tesseract")
        self.ocr_language = os.environ.get("KVM_OCR_LANGUAGE", "eng")
        self.ocr_lock = asyncio.Lock()

    async def release(self):
        try:
            await asyncio.to_thread(self.hid.release)
        except CH9329Error as exc:
            LOG.warning("Could not release HID: %s", exc)

    async def drop_owner(self):
        # Always hold control_lock so a new owner cannot race the release report.
        if self.owner is not None:
            self.stop_paste()
            self.owner = None
            await self.release()

    def stop_paste(self):
        if self.paste_stop is not None:
            self.paste_stop.set()

    async def disconnect(self, ws):
        async with self.control_lock:
            if self.owner is ws:
                await self.drop_owner()
        self.clients.discard(ws)

    async def paste(self, ws, keypresses, stop):
        completed = 0
        error = None
        try:
            for modifiers, usage in keypresses:
                # Complete each press/release before a new owner or release can run.
                async with self.control_lock:
                    if self.owner is not ws or ws.closed or stop.is_set():
                        break
                    await asyncio.to_thread(self.hid.keyboard, modifiers, [usage])
                    await asyncio.to_thread(self.hid.keyboard, 0, [])
                    completed += 1
                if completed % 10 == 0 and not ws.closed:
                    await ws.send_json({
                        "type": "paste", "state": "progress",
                        "completed": completed, "total": len(keypresses),
                    })
                await asyncio.sleep(0)
        except CH9329Error as exc:
            error = str(exc)
        except ConnectionError:
            stop.set()
        finally:
            async with self.control_lock:
                if self.owner is ws:
                    await self.release()
                self.paste_task = None
                self.paste_stop = None
            if not ws.closed:
                with contextlib.suppress(ConnectionError):
                    await ws.send_json({
                        "type": "paste",
                        "state": "error" if error else ("complete" if completed == len(keypresses) else "cancelled"),
                        "completed": completed, "total": len(keypresses),
                        "message": error,
                    })

    async def monitor(self):
        tick = 0
        while True:
            async with self.control_lock:
                if self.owner is not None and time.monotonic() - self.last_input > 5:
                    previous = self.owner
                    await self.drop_owner()
                    with contextlib.suppress(ConnectionError):
                        await previous.send_json({"type": "control", "active": False})
            if tick % 3 == 0:
                try:
                    self.hid_status = await asyncio.to_thread(self.hid.info)
                except CH9329Error as exc:
                    self.hid_status = {"connected": False, "error": str(exc)}
                try:
                    proc = await asyncio.create_subprocess_exec(
                        "/usr/bin/vcgencmd", "get_throttled",
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    output, _ = await asyncio.wait_for(proc.communicate(), 2)
                    flags = int(output.decode().strip().split("=")[-1], 16)
                    self.power = {
                        "flags": hex(flags),
                        "undervoltage": bool(flags & 1),
                        "throttled": bool(flags & 4),
                    }
                except (OSError, ValueError, asyncio.TimeoutError):
                    self.power = {"available": False}
            tick += 1
            await asyncio.sleep(1)


@web.middleware
async def authentication(request, handler):
    console = request.app[CONSOLE]
    try:
        scheme, encoded = request.headers.get("Authorization", "").split(" ", 1)
        username, password = base64.b64decode(encoded, validate=True).decode().split(":", 1)
        authenticated = (
            scheme.lower() == "basic"
            and secrets.compare_digest(username.encode(), console.username.encode())
            and secrets.compare_digest(password.encode(), console.password.encode())
        )
    except (ValueError, UnicodeError):
        authenticated = False
    if not authenticated:
        raise web.HTTPUnauthorized(headers={"WWW-Authenticate": 'Basic realm="Pi KVM"'})
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        raise web.HTTPForbidden(text="Cross-site requests are not allowed")
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        raise web.HTTPForbidden(text="Origin does not match this console")
    return await handler(request)


async def security_headers(request, response):
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' blob:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        ),
    })


async def index(request):
    return web.FileResponse(ROOT / "static" / "index.html")


async def video(request):
    console = request.app[CONSOLE]
    endpoint = "/stream" if request.path == "/stream" else "/snapshot"
    try:
        async with console.http.get(console.video_url + endpoint) as upstream:
            if upstream.status != 200:
                raise web.HTTPBadGateway(text="Video capture is unavailable")
            response = web.StreamResponse(headers={
                "Content-Type": upstream.headers.get("Content-Type", "image/jpeg"),
                "X-Accel-Buffering": "no",
            })
            await response.prepare(request)
            async for chunk in upstream.content.iter_chunked(65536):
                await response.write(chunk)
            return response
    except (ClientError, asyncio.TimeoutError):
        raise web.HTTPBadGateway(text="Video capture is unavailable")
    except ConnectionError:
        return response


async def status(request):
    console = request.app[CONSOLE]
    video_status = {"online": False}
    try:
        async with console.http.get(console.video_url + "/state", timeout=ClientTimeout(total=2)) as upstream:
            data = await upstream.json()
            video_status = data.get("result", {})
    except (ClientError, ValueError, asyncio.TimeoutError):
        pass
    return web.json_response({
        "hid": console.hid_status,
        "video": video_status,
        "power": console.power,
        "controller_connected": console.owner is not None,
        "ocr": {"available": console.ocr_command is not None, "language": console.ocr_language},
    })


async def ocr(request):
    console = request.app[CONSOLE]
    if not console.ocr_command:
        raise web.HTTPServiceUnavailable(text="Text recognition is unavailable. Install tesseract-ocr on the Pi.")
    if request.content_type != "image/png":
        raise web.HTTPBadRequest(text="Select an image area to recognize")
    image = await request.read()
    if len(image) < 33 or image[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise web.HTTPBadRequest(text="Expected a PNG image")
    width, height = struct.unpack(">II", image[16:24])
    if not (0 < width <= 4096 and 0 < height <= 4096 and width * height <= 8388608):
        raise web.HTTPBadRequest(text="Selected image is too large")
    if console.ocr_lock.locked():
        raise web.HTTPConflict(text="Text recognition is busy. Try again in a moment.")
    async with console.ocr_lock:
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                console.ocr_command, "stdin", "stdout", "-l", console.ocr_language, "--psm", "6",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "OMP_THREAD_LIMIT": "1"},
            )
            output, errors = await asyncio.wait_for(proc.communicate(image), 30)
            if proc.returncode:
                LOG.warning("Text recognition failed: %s", errors.decode(errors="replace")[:500])
                raise web.HTTPUnprocessableEntity(text="Could not read this image. Check the OCR language and select a clearer area.")
            return web.json_response({"text": output.decode("utf-8", errors="replace").strip()})
        except asyncio.TimeoutError:
            raise web.HTTPGatewayTimeout(text="Text recognition timed out. Select a smaller area.")
        except OSError:
            raise web.HTTPServiceUnavailable(text="Text recognition could not start. Check the Pi installation.")
        finally:
            if proc is not None and proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.communicate()


async def websocket(request):
    console = request.app[CONSOLE]
    ws = web.WebSocketResponse(heartbeat=10, max_msg_size=32768, compress=False)
    await ws.prepare(request)
    console.clients.add(ws)
    await ws.send_json({"type": "connected"})
    try:
        async for message in ws:
            if message.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(message.data)
                if not isinstance(data, dict):
                    raise ValueError("Expected an input object")
                kind = data.get("type")
                async with console.control_lock:
                    if kind == "claim":
                        if console.owner is not None and console.owner.closed:
                            await console.drop_owner()
                        if console.owner not in (None, ws):
                            raise ValueError("Another browser is controlling the target")
                        if console.owner is None:
                            await console.release()
                        console.owner = ws
                        console.last_input = time.monotonic()
                        await ws.send_json({"type": "control", "active": True})
                        continue
                    if console.owner is not ws:
                        raise ValueError("Enable control before sending input")
                    console.last_input = time.monotonic()
                    if kind == "ping":
                        await ws.send_json({"type": "pong"})
                        continue
                    if kind == "yield":
                        await console.drop_owner()
                        await ws.send_json({"type": "control", "active": False})
                        continue
                    if kind == "release":
                        console.stop_paste()
                        await asyncio.to_thread(console.hid.release)
                    elif kind == "paste":
                        # Validate the entire text before releasing keys or typing anything.
                        text_keypresses(data.get("text"))
                        if console.paste_task is not None:
                            raise ValueError("A paste is already in progress")
                        info = await asyncio.to_thread(console.hid.info)
                        keypresses = text_keypresses(data["text"], bool(info.get("keyboard_leds", 0) & 2))
                        await console.release()
                        console.paste_stop = asyncio.Event()
                        await ws.send_json({"type": "paste", "state": "started", "total": len(keypresses), "completed": 0})
                        console.paste_task = asyncio.create_task(console.paste(ws, keypresses, console.paste_stop))
                        continue
                    elif kind == "keyboard":
                        if console.paste_task is not None:
                            raise ValueError("Wait for the paste to finish or stop it before sending input")
                        await asyncio.to_thread(console.hid.keyboard, data.get("modifiers", 0), data.get("keys", []))
                    elif kind == "mouse":
                        if console.paste_task is not None:
                            raise ValueError("Wait for the paste to finish or stop it before sending input")
                        await asyncio.to_thread(
                            console.hid.mouse, data.get("x"), data.get("y"),
                            data.get("buttons", 0), data.get("wheel", 0),
                        )
                    else:
                        raise ValueError("Unknown input command")
                    await ws.send_json({"type": "ack", "command": kind})
            except (ValueError, TypeError, CH9329Error) as exc:
                await ws.send_json({"type": "error", "message": str(exc)})
    except ConnectionError:
        # A navigation can close the transport while a USB report is in flight.
        pass
    finally:
        # aiohttp can cancel this handler on transport loss while a paste holds
        # control_lock. Finish releasing ownership even if that cancellation
        # arrives while cleanup is waiting for the in-flight USB report.
        await asyncio.shield(console.disconnect(ws))
    return ws


async def lifecycle(app):
    console = app[CONSOLE]
    console.http = ClientSession(timeout=ClientTimeout(total=None, sock_connect=3, sock_read=15))
    task = asyncio.create_task(console.monitor())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    for ws in list(console.clients):
        await ws.close(code=1001, message=b"Console stopping")
    console.stop_paste()
    if console.paste_task is not None:
        await console.paste_task
    await console.release()
    console.hid.close()
    await console.http.close()


async def shutdown(app):
    for ws in list(app[CONSOLE].clients):
        await ws.close(code=1001, message=b"Console stopping")


def create_app():
    app = web.Application(middlewares=[authentication], client_max_size=4 * 1024 * 1024)
    app[CONSOLE] = Console()
    app.on_response_prepare.append(security_headers)
    app.on_shutdown.append(shutdown)
    app.cleanup_ctx.append(lifecycle)
    app.router.add_get("/", index)
    app.router.add_get("/api/status", status)
    app.router.add_post("/api/ocr", ocr)
    app.router.add_get("/ws", websocket)
    app.router.add_get("/stream", video)
    app.router.add_get("/snapshot", video)
    app.router.add_static("/static/", ROOT / "static", show_index=False)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    web.run_app(
        create_app(), host=os.environ.get("KVM_HOST", "10.0.0.11"),
        port=int(os.environ.get("KVM_PORT", "8080")), access_log=None,
    )
