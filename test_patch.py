"""Offline tests for the 3.08 patch script. No firmware image is needed."""

import importlib.util
import struct
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parent / "patch" / "b1_308_patch.py"
spec = importlib.util.spec_from_file_location("b1_308_patch", MODULE_PATH)
patch = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = patch
spec.loader.exec_module(patch)


def synthetic_image():
    """An image with the same anchors as the real 3.08 build, and filler elsewhere."""
    data = bytearray(b"\x00" * patch.IMAGE_SIZE)
    for offset, value in patch.COEFFS:
        struct.pack_into("<f", data, offset, value)
    data[patch.DELAY_OFFSET] = patch.DELAY_FROM
    return data


class PatchTests(unittest.TestCase):
    def test_anchors_accept_a_matching_image(self):
        patch.verify(synthetic_image())

    def test_patch_touches_only_the_expected_bytes(self):
        before = synthetic_image()
        after = patch.apply_patch(before)
        changed = [i for i in range(len(before)) if before[i] != after[i]]

        self.assertEqual(len(changed), patch.EXPECTED_CHANGED_BYTES)
        self.assertEqual(after[patch.DELAY_OFFSET], patch.DELAY_TO)
        for offset, _ in patch.COEFFS:
            self.assertAlmostEqual(struct.unpack_from("<f", after, offset)[0], patch.TARGET_COEFF)

    def test_patch_is_idempotent_on_already_patched_data(self):
        once = patch.apply_patch(synthetic_image())
        twice = patch.apply_patch(once)
        self.assertEqual(bytes(once), bytes(twice))

    def test_wrong_anchor_is_rejected(self):
        data = synthetic_image()
        data[patch.DELAY_OFFSET] = 0x7C
        with self.assertRaises(SystemExit):
            patch.verify(data)

    def test_wrong_size_is_rejected(self):
        with self.assertRaises(SystemExit):
            patch.read_image(Path(__file__))


if __name__ == "__main__":
    unittest.main()
