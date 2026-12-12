#!/usr/bin/env python3
"""Reproduce the B1 3.08 print-quality and slow-mode patch on your own image.

This tool does not ship firmware. It takes a B1 3.08 image that you obtained
yourself, checks that it is the expected build, and writes a patched copy.
Both changes are data constants. No instruction bytes are modified.

Usage:
    python patch/b1_308_patch.py --input B1_3.08.bin --output B1_3.08_patched.bin
    python patch/b1_308_patch.py --input B1_3.08.bin --check
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

IMAGE_SIZE = 125016
BASE = 0x01010000

# SHA-256 of the unmodified 3.08 image this patch was developed against.
# A different hash is not fatal, but every anchor below still has to match.
KNOWN_SHA256 = "85023797d232ba5b9e892f42734546389839df685fb164c3dbb999f26dbdd719"

TARGET_COEFF = 400.0

# Print-energy coefficients, as file offsets with the value expected before patching.
COEFFS = [
    (0x02E0C, 74.4),
    (0x02E10, 60.0),
    (0x02E14, 60.8),
    (0x02E18, 120.0),
    (0x07604, 20.0),
    (0x07618, 50.0),
    (0x0761C, 30.0),
    (0x07620, 150.0),
    (0x07624, 100.0),
    (0x07628, 90.0),
    (0x07D50, 10.0),
    (0x07D54, 30.0),
    (0x07D58, 50.0),
    (0x07D5C, 120.0),
    (0x07D60, 100.0),
]

# Per-line delay used by the slow profile. 125 -> 40 gives 3.125x,
# which matches the measured 7.68 -> 22.97 mm/s.
DELAY_OFFSET = 0x04720
DELAY_FROM = 0x7D
DELAY_TO = 0x28

EXPECTED_CHANGED_BYTES = 32


def fail(message: str) -> "None":
    print("ERROR: " + message, file=sys.stderr)
    raise SystemExit(1)


def read_image(path: Path) -> bytearray:
    if not path.is_file():
        fail(f"{path} does not exist")
    data = bytearray(path.read_bytes())
    if len(data) != IMAGE_SIZE:
        fail(f"expected {IMAGE_SIZE} bytes, got {len(data)}. This is not a B1 3.08 image.")
    return data


def verify(data: bytes) -> None:
    digest = hashlib.sha256(data).hexdigest()
    print(f"input sha256 : {digest}")
    if digest != KNOWN_SHA256:
        print("note         : hash differs from the build this patch was developed on.")
        print("               Anchors are checked below and must all match.")

    problems = []
    for offset, expected in COEFFS:
        current = struct.unpack_from("<f", data, offset)[0]
        if abs(current - expected) > 0.01:
            problems.append(f"  0x{offset:05x}  expected {expected:g}, found {current:g}")
    if data[DELAY_OFFSET] != DELAY_FROM:
        problems.append(
            f"  0x{DELAY_OFFSET:05x}  expected 0x{DELAY_FROM:02x}, found 0x{data[DELAY_OFFSET]:02x}"
        )

    if problems:
        print("\nanchor check failed, refusing to patch:", file=sys.stderr)
        print("\n".join(problems), file=sys.stderr)
        raise SystemExit(1)
    print("anchors      : 15 coefficients and 1 delay byte match")


def apply_patch(data: bytearray) -> bytearray:
    out = bytearray(data)
    for offset, _ in COEFFS:
        struct.pack_into("<f", out, offset, TARGET_COEFF)
    out[DELAY_OFFSET] = DELAY_TO
    return out


def describe_diff(before: bytes, after: bytes) -> None:
    changed = [i for i in range(len(before)) if before[i] != after[i]]
    print(f"\nchanged bytes: {len(changed)} (expected {EXPECTED_CHANGED_BYTES})")

    allowed = {offset + k for offset, _ in COEFFS for k in range(4)}
    allowed.add(DELAY_OFFSET)
    stray = [i for i in changed if i not in allowed]
    if stray:
        fail("changes outside the intended regions at " + ", ".join(f"0x{i:05x}" for i in stray[:10]))

    print("\noffset    virtual     before            after")
    for offset, expected in COEFFS:
        old = struct.unpack_from("<f", before, offset)[0]
        new = struct.unpack_from("<f", after, offset)[0]
        print(f"0x{offset:05x}   0x{BASE + offset:08x}  {old:>12.3f}    {new:>12.3f}")
    print(
        f"0x{DELAY_OFFSET:05x}   0x{BASE + DELAY_OFFSET:08x}  "
        f"{before[DELAY_OFFSET]:>12d}    {after[DELAY_OFFSET]:>12d}   (per-line delay)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", required=True, type=Path, help="unmodified B1 3.08 image")
    parser.add_argument("--output", type=Path, help="where to write the patched image")
    parser.add_argument("--check", action="store_true", help="verify anchors only, write nothing")
    args = parser.parse_args()

    original = read_image(args.input)
    verify(original)

    if args.check:
        print("\ncheck only, nothing written")
        return

    if args.output is None:
        fail("--output is required unless --check is used")
    if args.output.resolve() == args.input.resolve():
        fail("--output must differ from --input")

    patched = apply_patch(original)
    describe_diff(bytes(original), bytes(patched))

    args.output.write_bytes(patched)
    print(f"\nwrote {args.output} ({len(patched)} bytes)")
    print(f"sha256       : {hashlib.sha256(patched).hexdigest()}")
    print("\nNext: review patch/README.md before flashing. Flashing can brick the printer.")


if __name__ == "__main__":
    main()
