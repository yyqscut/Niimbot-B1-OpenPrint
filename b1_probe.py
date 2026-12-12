"""Read basic NIIMBOT B1 status over a USB serial connection."""

import argparse
import sys
from time import monotonic


class ProbeError(Exception):
    """A device or protocol problem prevented a reliable reading."""


def select_port(ports):
    matches = [p.device for p in ports if (p.vid, p.pid) == (0x3513, 0x0002)]
    if not matches:
        raise ProbeError("No B1 USB port found (3513:0002). Check the cable or use --port.")
    if len(matches) > 1:
        raise ProbeError("Multiple B1 ports found. Use --port to select one of " + ", ".join(matches))
    return matches[0]


# Fixed requests only. Each entry gives the wire bytes and expected reply ID.
# The heartbeat includes a read-success flag, so no tag data is requested.
QUERIES = {
    "connect": (bytes.fromhex("03 55 55 C1 01 01 C1 AA AA"), 0xC2),
    "model":   (bytes.fromhex("55 55 40 01 08 49 AA AA"), 0x48),
    "firmware": (bytes.fromhex("55 55 40 01 09 48 AA AA"), 0x49),
    "hardware": (bytes.fromhex("55 55 40 01 0C 4D AA AA"), 0x4C),
    "density": (bytes.fromhex("55 55 40 01 01 40 AA AA"), 0x41),
    "status":  (bytes.fromhex("55 55 DC 01 01 DC AA AA"), 0xDD),
}


def query(port, name):
    request, expected = QUERIES[name]
    if port.write(request) != len(request):
        raise ProbeError(f"{name}: incomplete USB write")
    deadline = monotonic() + 2

    def receive(size):
        data = bytearray()
        while len(data) < size:
            if monotonic() >= deadline:
                raise ProbeError(f"{name}: timed out waiting for a complete reply")
            data.extend(port.read(size - len(data)))
        return bytes(data)

    # Tolerate leading bytes, then check the entire reply before using it.
    marker = b""
    while marker != b"UU":
        marker = marker[-1:] + receive(1)
    code, size = receive(2)
    payload = receive(size)
    checksum = code ^ size
    for value in payload:
        checksum ^= value
    if receive(3) != bytes([checksum, 0xAA, 0xAA]):
        raise ProbeError(f"{name}: invalid checksum or frame terminator")
    if code == 0xDB:
        detail = f" 0x{payload[0]:02X}" if payload else ""
        raise ProbeError(f"{name}: printer error{detail}")
    if code != expected:
        raise ProbeError(f"{name}: unexpected reply 0x{code:02X}")
    return payload


def probe(port):
    if query(port, "connect") not in (b"\x01", b"\x02", b"\x03"):
        raise ProbeError("Unrecognized handshake")
    if query(port, "model") not in (b"\x10", b"\x10\x00"):
        raise ProbeError("The connected device did not identify as a B1")

    result = {"Model": "NIIMBOT B1"}
    for field in ("firmware", "hardware"):
        version = query(port, field)
        if len(version) != 2:
            raise ProbeError(f"Invalid {field} version")
        result[field.capitalize()] = f"{version[0]}.{version[1]:02d}"
    density = query(port, "density")
    if len(density) != 1 or not 1 <= density[0] <= 5:
        raise ProbeError("Invalid density reading")
    result["Density"] = f"{density[0]}/5"

    status = query(port, "status")
    if len(status) != 13:
        raise ProbeError("Unsupported heartbeat format")
    result["Lid"] = {0: "closed", 1: "open"}.get(status[9], "unknown")
    result["Paper"] = {0: "present", 1: "absent"}.get(status[11], "unknown")
    result["Roll RFID"] = {0: "not read", 1: "read"}.get(status[12], "unknown")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="B1 serial port (default: detect by USB ID)")
    args = parser.parse_args()
    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        print("Install pyserial with: python -m pip install pyserial", file=sys.stderr)
        return 1

    try:
        device = args.port or select_port(list_ports.comports())
        with serial.Serial(device, 115200, timeout=0.1, write_timeout=2) as port:
            result = probe(port)
    except (OSError, ProbeError, ValueError) as exc:
        print(f"Probe failed: {exc}", file=sys.stderr)
        return 1
    for label, value in result.items():
        print(f"{label}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
