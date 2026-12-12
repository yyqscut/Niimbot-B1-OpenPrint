"""Offline tests. No serial package or printer is required."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from b1_probe import ProbeError, probe, select_port


class FakePort:
    def __init__(self):
        self.replies = [
            "55 55 C2 01 03 C0 AA AA",
            "55 55 48 02 10 00 5A AA AA",
            "55 55 49 02 03 08 40 AA AA",
            "55 55 4C 02 03 01 4C AA AA",
            "55 55 41 01 05 45 AA AA",
            "55 55 DD 0D 00 00 00 00 00 00 00 00 00 00 04 00 00 D4 AA AA",
        ]
        self.sent = []
        self.buffer = b""

    def write(self, request):
        self.sent.append(request)
        self.buffer += bytes.fromhex(self.replies.pop(0))
        return len(request)

    def read(self, size):
        size = min(size, 2)  # Fragment the payload and trailer.
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data


class ProbeTests(unittest.TestCase):
    def test_autodetect_requires_one_match(self):
        other = SimpleNamespace(device="other", vid=0x3513, pid=3)
        b1 = SimpleNamespace(device="test", vid=0x3513, pid=2)
        self.assertEqual(select_port([other, b1]), "test")
        for ports in ([other], [b1, b1]):
            with self.assertRaises(ProbeError):
                select_port(ports)

    def test_status_and_read_only_requests(self):
        port = FakePort()
        self.assertEqual(probe(port), {
            "Model": "NIIMBOT B1", "Firmware": "3.08", "Hardware": "3.01",
            "Density": "5/5", "Lid": "closed", "Paper": "present", "Roll RFID": "not read",
        })
        self.assertEqual(port.sent, [
            bytes.fromhex("035555c10101c1aaaa"),
            bytes.fromhex("555540010849aaaa"),
            bytes.fromhex("555540010948aaaa"),
            bytes.fromhex("555540010c4daaaa"),
            bytes.fromhex("555540010140aaaa"),
            bytes.fromhex("5555dc0101dcaaaa"),
        ])

    def test_status_flags_are_independent(self):
        port = FakePort()
        port.replies[-1] = "55 55 DD 0D 00 00 00 00 00 00 00 00 00 01 04 01 01 D5 AA AA"
        result = probe(port)
        self.assertEqual(result["Lid"], "open")
        self.assertEqual(result["Paper"], "absent")
        self.assertEqual(result["Roll RFID"], "read")

    def test_other_model_stops_before_status_queries(self):
        port = FakePort()
        port.replies[1] = "55 55 48 01 11 58 AA AA"
        with self.assertRaisesRegex(ProbeError, "identify"):
            probe(port)
        self.assertEqual(len(port.sent), 2)

    def test_invalid_replies(self):
        for index, reply, reason in [
            (0, "55 55 DB 01 07 DD AA AA", "printer error 0x07"),
            (0, "55 55 C2 01 03 C1 AA AA", "checksum"),
            (0, "55 55 C2 01 03 C0 AA 00", "terminator"),
            (0, "55 55 C4 01 01 C4 AA AA", "unexpected reply"),
            (4, "55 55 41 01 06 46 AA AA", "density"),
            (5, "55 55 DD 01 00 DC AA AA", "heartbeat"),
        ]:
            with self.subTest(reply=reply):
                port = FakePort()
                port.replies[index] = reply
                with self.assertRaisesRegex(ProbeError, reason):
                    probe(port)

    def test_partial_reply_times_out_without_retry(self):
        port = FakePort()
        port.replies[0] = "55 55 C2 01"
        with patch("b1_probe.monotonic", side_effect=[0, 0, 0, 0, 0, 2.1]):
            with self.assertRaisesRegex(ProbeError, "timed out"):
                probe(port)
        self.assertEqual(len(port.sent), 1)


if __name__ == "__main__":
    unittest.main()
