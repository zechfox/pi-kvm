"""CH9329 UART framing and USB HID reports (no changes to chip flash)."""

import struct
import threading

import serial


MAX_PASTE_CHARS = 4096


def text_keypresses(text, caps_lock=False):
    """Validate a complete paste before typing, using the target's US layout."""
    if not isinstance(text, str) or not text or len(text) > MAX_PASTE_CHARS:
        raise ValueError(f"Paste must contain 1–{MAX_PASTE_CHARS} characters")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    plain = "1234567890-=[]\\;'`,./"
    shifted = '!@#$%^&*()_+{}|:"~<>?'
    usages = [*range(30, 40), 45, 46, 47, 48, 49, 51, 52, 53, 54, 55, 56]
    mapping = {char: (0, usage) for char, usage in zip(plain, usages)}
    mapping.update({char: (2, usage) for char, usage in zip(shifted, usages)})
    mapping.update({" ": (0, 44), "\t": (0, 43), "\n": (0, 40)})
    for index in range(26):
        mapping[chr(97 + index)] = (2 if caps_lock else 0, 4 + index)
        mapping[chr(65 + index)] = (0 if caps_lock else 2, 4 + index)
    for char in text:
        if char not in mapping:
            raise ValueError(
                f"Cannot type U+{ord(char):04X}. Paste supports English letters, "
                "numbers, US keyboard symbols, tabs and newlines."
            )
    return [mapping[char] for char in text]


class CH9329Error(Exception):
    pass


def packet(command, data=b""):
    frame = bytes((0x57, 0xAB, 0, command, len(data))) + data
    return frame + bytes((sum(frame) & 0xFF,))


def keyboard_report(modifiers, keys):
    if type(modifiers) is not int or not 0 <= modifiers <= 255:
        raise ValueError("Invalid keyboard modifiers")
    if not isinstance(keys, list) or len(keys) > 6:
        raise ValueError("A keyboard report supports at most six keys")
    if any(type(key) is not int or not 4 <= key <= 0xDF for key in keys):
        raise ValueError("Invalid keyboard usage")
    return bytes((modifiers, 0, *keys)) + bytes(6 - len(keys))


def mouse_report(x, y, buttons=0, wheel=0):
    for value, maximum in ((x, 4095), (y, 4095), (buttons, 7)):
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError("Invalid mouse coordinates or buttons")
    if type(wheel) is not int or not -127 <= wheel <= 127:
        raise ValueError("Invalid mouse wheel value")
    return struct.pack("<BBHHb", 2, buttons, x, y, wheel)


class CH9329:
    def __init__(self, device="/dev/serial0", baud=9600):
        self.device = device
        self.baud = baud
        self.port = None
        self.lock = threading.Lock()
        self.x = self.y = 2048
        self.last_error = None

    def _read_exact(self, size):
        result = self.port.read(size)
        if len(result) != size:
            raise CH9329Error("CH9329 response timed out; check UART wiring and power")
        return result

    def _command(self, command, data=b""):
        # Called with lock held, including the complete request/response exchange.
        try:
            if self.port is None:
                self.port = serial.Serial(
                    self.device, self.baud, timeout=0.35,
                    write_timeout=0.5, exclusive=True,
                )
            self.port.reset_input_buffer()
            self.port.write(packet(command, data))
            self.port.flush()
            header = self._read_exact(5)
            if header[:3] != b"\x57\xab\x00" or header[3] != command | 0x80:
                raise CH9329Error("Unexpected CH9329 response header")
            tail = self._read_exact(header[4] + 1)
            if (sum(header) + sum(tail[:-1])) & 255 != tail[-1]:
                raise CH9329Error("Invalid CH9329 response checksum")
            data = tail[:-1]
            if command != 1 and data != b"\x00":
                raise CH9329Error(f"CH9329 rejected command: {data.hex()}")
            self.last_error = None
            return data
        except (serial.SerialException, OSError, CH9329Error) as exc:
            self.last_error = str(exc)
            if self.port is not None:
                self.port.close()
                self.port = None
            raise CH9329Error(str(exc)) from exc

    def info(self):
        with self.lock:
            data = self._command(1)
            if len(data) != 8:
                raise CH9329Error("Invalid CH9329 information response")
            return {
                "connected": True,
                "usb_connected": data[1] == 1,
                "version": f"0x{data[0]:02x}",
                "keyboard_leds": data[2],
                "device": self.device,
                "baud": self.baud,
            }

    def keyboard(self, modifiers, keys):
        report = keyboard_report(modifiers, keys)
        with self.lock:
            self._command(2, report)

    def mouse(self, x, y, buttons=0, wheel=0):
        report = mouse_report(x, y, buttons, wheel)
        with self.lock:
            self._command(4, report)
            self.x, self.y = x, y

    def release(self):
        with self.lock:
            try:
                self._command(2, bytes(8))
            finally:
                # Keep the last absolute position when releasing mouse buttons.
                self._command(4, mouse_report(self.x, self.y))

    def close(self):
        with self.lock:
            if self.port is not None:
                self.port.close()
                self.port = None
