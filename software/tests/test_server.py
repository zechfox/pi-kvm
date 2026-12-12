"""Authentication and exclusive control tests without operating target hardware."""

import asyncio
import base64
import os
import struct
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import BasicAuth
from aiohttp.test_utils import AioHTTPTestCase

from server import CONSOLE, create_app


class FakeHID:
    def __init__(self):
        self.releases = 0
        self.reports = []

    def info(self):
        return {"connected": True, "usb_connected": True}

    def release(self):
        self.releases += 1

    def keyboard(self, modifiers, keys):
        self.reports.append((modifiers, keys))

    def close(self):
        pass


class ConsoleTests(AioHTTPTestCase):
    async def get_application(self):
        with patch.dict(os.environ, {"KVM_PASSWORD": "test-console-password"}):
            app = create_app()
        app[CONSOLE].hid = FakeHID()
        return app

    def auth(self):
        return BasicAuth("kvm", "test-console-password")

    async def test_authentication_covers_video_and_input(self):
        for path in ("/", "/snapshot", "/stream", "/api/status", "/ws", "/static/app.js", "/static/clipboard.js"):
            response = await self.client.get(path)
            self.assertEqual(response.status, 401, path)
        response = await self.client.get("/", auth=self.auth())
        self.assertEqual(response.status, 200)
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        response = await self.client.post("/api/ocr", data=b"image")
        self.assertEqual(response.status, 401)

    async def test_configured_password_is_used_without_a_minimum_length_override(self):
        with patch.dict(os.environ, {"KVM_PASSWORD": "local-pass"}):
            app = create_app()
        self.assertEqual(app[CONSOLE].password, "local-pass")
        with patch.dict(os.environ, {"KVM_PASSWORD": ""}), self.assertRaises(ValueError):
            create_app()

    async def test_cross_origin_input_is_rejected(self):
        response = await self.client.get("/ws", auth=self.auth(), headers={"Origin": "http://other.example"})
        self.assertEqual(response.status, 403)
        response = await self.client.post("/api/ocr", auth=self.auth(), headers={"Origin": "http://other.example"})
        self.assertEqual(response.status, 403)

    async def test_exclusive_control_and_release_on_disconnect(self):
        first = await self.client.ws_connect("/ws", auth=self.auth())
        second = await self.client.ws_connect("/ws", auth=self.auth())
        await first.receive_json()
        await second.receive_json()
        await second.send_json({"type": "keyboard", "keys": [4]})
        self.assertEqual((await second.receive_json())["type"], "error")
        await first.send_json({"type": "claim"})
        self.assertTrue((await first.receive_json())["active"])
        await second.send_json({"type": "claim"})
        self.assertEqual((await second.receive_json())["type"], "error")
        await first.send_json({"type": "keyboard", "modifiers": 2, "keys": [4]})
        self.assertEqual((await first.receive_json())["type"], "ack")
        self.assertEqual(self.app[CONSOLE].hid.reports, [(2, [4])])
        await first.close()
        # A new claim must observe the previous owner's completed release.
        await asyncio.sleep(0)
        await second.send_json({"type": "claim"})
        self.assertTrue((await second.receive_json())["active"])
        self.assertGreaterEqual(self.app[CONSOLE].hid.releases, 3)
        await second.send_json({"type": "yield"})
        self.assertFalse((await second.receive_json())["active"])
        await second.close()

    async def controller(self):
        ws = await self.client.ws_connect("/ws", auth=self.auth())
        await ws.receive_json()
        await ws.send_json({"type": "claim"})
        self.assertTrue((await ws.receive_json())["active"])
        return ws

    async def paste_result(self, ws):
        while True:
            result = await ws.receive_json(timeout=3)
            if result["type"] == "paste" and result["state"] not in ("started", "progress"):
                return result

    async def test_paste_sends_repeated_keys_with_releases_and_caps_lock(self):
        ws = await self.controller()
        hid = self.app[CONSOLE].hid
        with patch.object(hid, "info", return_value={"keyboard_leds": 2}):
            await ws.send_json({"type": "paste", "text": "aaA!\r\n"})
            result = await self.paste_result(ws)
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["completed"], 5)
        self.assertEqual(hid.reports, [
            (2, [4]), (0, []), (2, [4]), (0, []), (0, [4]), (0, []),
            (2, [30]), (0, []), (0, [40]), (0, []),
        ])
        await ws.close()

    async def test_paste_requires_ownership_and_validates_the_entire_text(self):
        ws = await self.client.ws_connect("/ws", auth=self.auth())
        await ws.receive_json()
        await ws.send_json({"type": "paste", "text": "a"})
        self.assertEqual((await ws.receive_json())["type"], "error")
        await ws.send_json({"type": "claim"})
        await ws.receive_json()
        for text in ("hello 你好", "a" * 4097, "", None):
            await ws.send_json({"type": "paste", "text": text})
            self.assertEqual((await ws.receive_json())["type"], "error")
        self.assertEqual(self.app[CONSOLE].hid.reports, [])
        await ws.close()

    async def test_paste_cancels_between_complete_keypresses(self):
        ws = await self.controller()
        console = self.app[CONSOLE]
        pressed = threading.Event()
        proceed = threading.Event()
        original_keyboard = console.hid.keyboard

        def blocked_keyboard(modifiers, keys):
            original_keyboard(modifiers, keys)
            if keys and not pressed.is_set():
                pressed.set()
                proceed.wait(2)

        with patch.object(console.hid, "keyboard", side_effect=blocked_keyboard):
            await ws.send_json({"type": "paste", "text": "a" * 100})
            self.assertTrue(await asyncio.to_thread(pressed.wait, 2))
            await ws.send_json({"type": "release"})
            proceed.set()
            result = await self.paste_result(ws)
        self.assertEqual(result["state"], "cancelled")
        self.assertLess(result["completed"], 100)
        self.assertEqual(console.hid.reports[-1], (0, []))
        count = len(console.hid.reports)
        await ws.send_json({"type": "ping"})
        while (await ws.receive_json())["type"] != "pong":
            pass
        self.assertEqual(len(console.hid.reports), count)
        await ws.close()

    async def test_disconnect_stops_paste_before_a_new_controller_types(self):
        first = await self.controller()
        console = self.app[CONSOLE]
        await first.send_json({"type": "paste", "text": "a" * 4096})
        self.assertEqual((await first.receive_json())["state"], "started")
        dropped = asyncio.Event()
        original_drop = console.drop_owner

        async def observed_drop():
            await original_drop()
            dropped.set()

        # The client close handshake can finish before server-side cleanup runs.
        with patch.object(console, "drop_owner", side_effect=observed_drop):
            await first.close()
            await asyncio.wait_for(dropped.wait(), 3)
        second = await self.controller()
        task = console.paste_task
        if task is not None:
            await task
        count = len(console.hid.reports)
        self.assertLess(count, 8192)
        await second.send_json({"type": "keyboard", "keys": [5]})
        self.assertEqual((await second.receive_json())["type"], "ack")
        self.assertEqual(console.hid.reports[count:], [(0, [5])])
        await second.close()

    async def test_closed_controller_is_released_before_a_new_claim(self):
        console = self.app[CONSOLE]
        console.owner = SimpleNamespace(closed=True)
        before = console.hid.releases
        ws = await self.controller()
        self.assertGreater(console.hid.releases, before)
        await ws.close()

    async def test_ocr_checks_image_and_returns_recognized_text(self):
        console = self.app[CONSOLE]
        console.ocr_command = "/test/tesseract"
        # A real 1×1 PNG, rather than an image-header-only fixture.
        image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=")
        process = AsyncMock()
        process.returncode = 0
        process.communicate.return_value = (b"hello target\n", b"")
        with patch("server.asyncio.create_subprocess_exec", return_value=process) as spawn:
            for data in (b"not a png", image[:16] + struct.pack(">II", 100000, 100000) + image[24:]):
                response = await self.client.post("/api/ocr", auth=self.auth(), data=data, headers={"Content-Type": "image/png"})
                self.assertEqual(response.status, 400)
            spawn.assert_not_called()
            response = await self.client.post("/api/ocr", auth=self.auth(), data=image, headers={"Content-Type": "image/png"})
            self.assertEqual(response.status, 200)
            self.assertEqual(await response.json(), {"text": "hello target"})
            process.communicate.assert_awaited_once_with(image)
            self.assertIn("eng", spawn.call_args.args)

    async def test_ocr_unavailable_and_busy_leave_hid_untouched(self):
        console = self.app[CONSOLE]
        console.ocr_command = None
        response = await self.client.post("/api/ocr", auth=self.auth())
        self.assertEqual(response.status, 503)
        console.ocr_command = "/test/tesseract"
        image = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 1, 1) + bytes(9)
        async with console.ocr_lock:
            response = await self.client.post("/api/ocr", auth=self.auth(), data=image, headers={"Content-Type": "image/png"})
        self.assertEqual(response.status, 409)
        self.assertEqual(console.hid.reports, [])

    async def test_ocr_timeout_kills_and_reaps_the_process(self):
        console = self.app[CONSOLE]
        console.ocr_command = "/test/tesseract"
        image = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 1, 1) + bytes(9)
        process = Mock(returncode=None)
        process.communicate = AsyncMock(side_effect=[asyncio.TimeoutError, (b"", b"")])
        with patch("server.asyncio.create_subprocess_exec", return_value=process):
            response = await self.client.post("/api/ocr", auth=self.auth(), data=image, headers={"Content-Type": "image/png"})
        self.assertEqual(response.status, 504)
        process.kill.assert_called_once()
        self.assertEqual(process.communicate.await_count, 2)
        self.assertFalse(console.ocr_lock.locked())
