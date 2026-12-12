#!/usr/bin/env python3
"""Flash a B1 firmware image over USB serial.

The transfer sequence is the one the vendor app uses: start upgrade, send CRC, answer
chunk requests, verify, commit. The printer drives the transfer by asking for each chunk.

    python tools/flash_b1.py --image B1_3.08_patched.bin --confirm-flash

Flashing overwrites the running firmware. An interrupted transfer can leave the printer
unable to boot. Keep an unmodified image and read ../patch/README.md first.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import time
import zlib
from pathlib import Path

try:
    import serial
    from serial.tools import list_ports
except ImportError:  # pragma: no cover
    sys.exit("pyserial is required: python -m pip install pyserial")

MAX_IMAGE = 1024 * 1024
DEFAULT_CHUNK = 200

TX_START_UPGRADE = 0xF5
TX_FW_CRC = 0x91
TX_FW_CHUNK = 0x9B
TX_FW_NO_MORE = 0x9C
TX_FW_COMMIT = 0x92

RX_START_UPGRADE = 0xF6
RX_REQ_CRC = 0x90
RX_REQ_CHUNK = 0x9A
RX_CHECK_RESULT = 0x9D
RX_FW_RESULT = 0x9E

CRC32_CMDS = {0x90, 0x91, 0x92, 0x9A, 0x9B, 0x9C, 0x9D, 0x9E}


def pkt(cmd: int, data: bytes = b"") -> bytes:
    checksum = cmd ^ len(data)
    for value in data:
        checksum ^= value
    return b"\x55\x55" + bytes([cmd, len(data)]) + data + bytes([checksum]) + b"\xaa\xaa"


def pkt_crc32(cmd: int, chunk: int, data: bytes = b"") -> bytes:
    if len(data) > 0xFF:
        raise ValueError("payload too large for one frame")
    body = bytes([cmd]) + struct.pack(">H", chunk) + bytes([len(data)]) + data
    crc = zlib.crc32(body) & 0xFFFFFFFF
    return b"\x55\x55" + body + struct.pack(">I", crc) + b"\xaa\xaa"


def parse(buf: bytes):
    """Return (frames, remainder) for both frame layouts."""
    frames = []
    while True:
        start = buf.find(b"\x55\x55")
        if start < 0:
            return frames, b""
        if len(buf) < start + 4:
            return frames, buf[start:]

        cmd = buf[start + 2]
        if cmd in CRC32_CMDS:
            if len(buf) < start + 6:
                return frames, buf[start:]
            chunk = struct.unpack(">H", buf[start + 3:start + 5])[0]
            length = buf[start + 5]
            end = start + 6 + length + 4 + 2
            if len(buf) < end:
                return frames, buf[start:]
            body = buf[start + 2:start + 6 + length]
            crc = struct.unpack(">I", buf[start + 6 + length:start + 10 + length])[0]
            if (zlib.crc32(body) & 0xFFFFFFFF) == crc and buf[end - 2:end] == b"\xaa\xaa":
                frames.append((cmd, chunk, buf[start + 6:start + 6 + length]))
                buf = buf[end:]
            else:
                buf = buf[start + 2:]
        else:
            length = buf[start + 3]
            end = start + 4 + length + 1 + 2
            if len(buf) < end:
                return frames, buf[start:]
            data = buf[start + 4:start + 4 + length]
            checksum = cmd ^ length
            for value in data:
                checksum ^= value
            if buf[start + 4 + length] == checksum and buf[end - 2:end] == b"\xaa\xaa":
                frames.append((cmd, None, data))
                buf = buf[end:]
            else:
                buf = buf[start + 2:]


class B1:
    def __init__(self, port: str, baud: int = 115200):
        self.ser = serial.Serial(port, baud, timeout=0.05)
        self.buf = b""
        self.queue = []

    def close(self) -> None:
        try:
            self.ser.close()
        except Exception:
            pass

    def send(self, payload: bytes) -> None:
        self.ser.write(payload)
        self.ser.flush()

    def receive(self, timeout: float):
        if self.queue:
            return self.queue.pop(0)
        deadline = time.time() + timeout
        while time.time() < deadline:
            chunk = self.ser.read(4096)
            if not chunk:
                continue
            self.buf += chunk
            frames, self.buf = parse(self.buf)
            self.queue.extend(frames)
            if self.queue:
                return self.queue.pop(0)
        return None

    def transact(self, cmd: int, data: bytes = b"", expect=None, timeout: float = 3.0,
                 prefix: bytes = b""):
        self.send(prefix + pkt(cmd, data))
        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                return None
            frame = self.receive(remaining)
            if frame is None:
                return None
            if expect is None or frame[0] == expect:
                return frame


def find_port() -> str:
    matches = [p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x3513, 0x0002)]
    if not matches:
        sys.exit("No B1 found on USB (3513:0002). Use --port.")
    if len(matches) > 1:
        sys.exit("Several B1 ports found, pick one with --port: " + ", ".join(matches))
    return matches[0]


def read_version(printer: B1):
    frame = printer.transact(0x40, b"\x09", 0x49)
    if frame is None or len(frame[2]) != 2:
        return None
    return struct.unpack(">H", frame[2])[0]


def flash(printer: B1, image: bytes, chunk_size: int) -> bool:
    crc = zlib.crc32(image) & 0xFFFFFFFF
    total = (len(image) + chunk_size - 1) // chunk_size
    print(f"  crc32 0x{crc:08x}, {total} chunks of {chunk_size} B")

    print("[2] start upgrade")
    frame = printer.transact(TX_START_UPGRADE, bytes([3, 8]), RX_START_UPGRADE, timeout=5.0)
    if frame is None:
        print("    no response to the upgrade request")
        return False
    if frame[2] and frame[2][0] != 1:
        print("    printer rejected the upgrade")
        return False

    sent = set()
    committed = False
    started = time.time()
    last = time.time()
    print("[3] transfer")

    while time.time() - started < 900:
        if time.time() - last > 20:
            print("    20 s without a request from the printer")
            return False
        frame = printer.receive(1.0)
        if frame is None:
            continue
        cmd, chunk, data = frame
        last = time.time()

        if cmd == RX_REQ_CRC:
            printer.send(pkt_crc32(TX_FW_CRC, 0, struct.pack(">I", crc)))

        elif cmd == RX_REQ_CHUNK:
            if chunk >= total:
                printer.send(pkt_crc32(TX_FW_NO_MORE, 0, b"\x01"))
                continue
            block = image[chunk * chunk_size:(chunk + 1) * chunk_size]
            printer.send(pkt_crc32(TX_FW_CHUNK, chunk, block))
            sent.add(chunk)
            if chunk % 50 == 0 or chunk == total - 1:
                print(f"    chunk {chunk}/{total - 1} ({len(sent)}/{total})")

        elif cmd == RX_CHECK_RESULT:
            ok = bool(data) and data[0] == 1
            print(f"    verify: {'OK' if ok else 'FAIL'}")
            if not ok:
                return False
            if not committed:
                printer.send(pkt_crc32(TX_FW_COMMIT, 0, b"\x01"))
                committed = True

        elif cmd == RX_FW_RESULT:
            ok = bool(data) and data[0] == 1
            print(f"    result: {'SUCCESS' if ok else 'FAIL'}")
            return ok

        elif cmd == 0xDB:
            print(f"    printer error 0x{data[0]:02X}" if data else "    printer error")
            return False

    print("    timed out before the printer confirmed")
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--port", help="serial port, for example COM5")
    parser.add_argument("--confirm-flash", action="store_true",
                        help="required; acknowledges that flashing can brick the printer")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK)
    parser.add_argument("--allow-other-version", action="store_true",
                        help="skip the 3.08 version check")
    args = parser.parse_args()

    if not args.confirm_flash:
        sys.exit("Refused. Pass --confirm-flash only after reading patch/README.md.")

    image = args.image.read_bytes()
    if not image or len(image) > MAX_IMAGE:
        sys.exit(f"implausible image size: {len(image)} bytes")
    print(f"image  {args.image}  {len(image)} bytes")
    print(f"       sha256 {hashlib.sha256(image).hexdigest()}")

    port = args.port or find_port()
    print(f"port   {port}")

    printer = B1(port)
    try:
        frame = printer.transact(0xC1, b"\x01", 0xC2, prefix=b"\x03")
        if frame is None:
            sys.exit("printer did not answer. Wake it with the power button and retry.")

        version = read_version(printer)
        if version is None:
            sys.exit("could not read the firmware version")
        print(f"version {version >> 8}.{version & 0xFF:02d}")
        if version != 0x0308 and not args.allow_other_version:
            sys.exit("expected 3.08, refusing. Override with --allow-other-version at your own risk.")

        ok = flash(printer, image, args.chunk_size)
    finally:
        printer.close()

    if not ok:
        sys.exit("flash failed; the printer may need recovery")
    print("\nDone. The printer powers itself off. Press the power button to boot the new image.")


if __name__ == "__main__":
    main()
