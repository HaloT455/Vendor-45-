#!/usr/bin/env python3
"""Regression checks against the actual ARM32/ARM64 Test7 camera blobs."""
import unittest

from probe_vendor_compat import VENDOR, dependency_candidates, elf_abi, elf_info


class VendorElfAbiTest(unittest.TestCase):
    def test_camera_hal_exports_android_module_symbol(self):
        for directory, expected in (("lib", (1, 1, 40)), ("lib64", (2, 1, 183))):
            with self.subTest(directory=directory):
                path = VENDOR / directory / "hw/camera.universal8895.so"
                self.assertEqual(elf_abi(path), expected)
                info = elf_info(path, [])
                self.assertTrue(info["camera_hal_module_exported"])
                self.assertEqual(info["camera_hal_module_symbol"], "HMI")

    def test_other_bitness_cannot_resolve_dependency(self):
        names = ["lib/libexynoscamera3.so", "lib64/libexynoscamera3.so"]
        for name in names:
            with self.subTest(name=name):
                abi = elf_abi(VENDOR / name)
                self.assertEqual(dependency_candidates(VENDOR, names, abi), [name])
        self.assertEqual(dependency_candidates(VENDOR, names, (2, 1, 62)), [])


if __name__ == "__main__":
    unittest.main()
