"""Protocol regression checks using published CH9329 wire frames."""

import unittest
from unittest.mock import patch

from hid import CH9329, CH9329Error, keyboard_report, mouse_report, packet, text_keypresses


class FakePort:
    def __init__(self, response):
        self.response = bytearray(response)
        self.sent = []
        self.closed = False

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.sent.append(data)

    def flush(self):
        pass

    def read(self, size):
        data = bytes(self.response[:size])
        del self.response[:size]
        return data

    def close(self):
        self.closed = True


class ProtocolTests(unittest.TestCase):
    def test_known_information_request(self):
        self.assertEqual(packet(1), bytes.fromhex("57 ab 00 01 00 03"))

    def test_keyboard_shift_and_release(self):
        self.assertEqual(
            packet(2, keyboard_report(2, [])),
            bytes.fromhex("57 ab 00 02 08 02 00 00 00 00 00 00 00 0e"),
        )
        self.assertEqual(keyboard_report(0, []), bytes(8))
        self.assertEqual(keyboard_report(1, [4, 5]), bytes.fromhex("01 00 04 05 00 00 00 00"))

    def test_paste_types_us_symbols_newlines_and_tabs(self):
        self.assertEqual(
            text_keypresses("aZ!_\\\r\n\t"),
            [(0, 4), (2, 29), (2, 30), (2, 45), (0, 49), (0, 40), (0, 43)],
        )
        self.assertEqual(len(text_keypresses("".join(chr(char) for char in range(32, 127)))), 95)
        self.assertEqual(text_keypresses("aA1!", caps_lock=True), [(2, 4), (0, 4), (0, 30), (2, 30)])

    def test_paste_rejects_unsupported_text_before_returning_any_keys(self):
        for text in ("", None, "a" * 4097, "echo hello\x00", "hello 你好", "a\b"):
            with self.subTest(text=str(text)[:30]), self.assertRaises(ValueError):
                text_keypresses(text)

    def test_absolute_mouse_and_signed_wheel(self):
        self.assertEqual(mouse_report(4095, 2048, 5, -1), bytes.fromhex("02 05 ff 0f 00 08 ff"))

    def test_invalid_reports_cannot_reach_the_uart(self):
        for modifiers, keys in ((256, []), (0, [1]), (0, [4] * 7), (True, [])):
            with self.subTest(modifiers=modifiers, keys=keys), self.assertRaises(ValueError):
                keyboard_report(modifiers, keys)
        for args in ((4096, 0), (0, -1), (1, 2, 8), (1, 2, 0, 128), (True, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                mouse_report(*args)

    def test_real_information_response(self):
        port = FakePort(bytes.fromhex("57 ab 00 81 08 38 01 00 00 00 00 00 00 c4"))
        with patch("hid.serial.Serial", return_value=port):
            device = CH9329()
            self.assertEqual(device.info()["usb_connected"], True)
        self.assertEqual(port.sent, [bytes.fromhex("57 ab 00 01 00 03")])

    def test_corrupt_or_missing_replies_close_the_port_for_recovery(self):
        for response in (
            b"", bytes.fromhex("57 ab 00 81 08"),
            bytes.fromhex("57 ab 00 81 08 38 01 00 00 00 00 00 00 ff"),
            bytes.fromhex("57 ab 00 82 01 00 85"),
        ):
            with self.subTest(response=response):
                port = FakePort(response)
                with patch("hid.serial.Serial", return_value=port):
                    device = CH9329()
                    with self.assertRaises(CH9329Error):
                        device.info()
                    self.assertTrue(port.closed)
                    self.assertIsNone(device.port)


if __name__ == "__main__":
    unittest.main()
