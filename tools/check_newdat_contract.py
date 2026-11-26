#!/usr/bin/env python3
"""Check the exact reviewed payload contract; no physical-device claims."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

from inventory_erofs import sha256
from probe_vendor_compat import elf_info

ROOT = Path(__file__).resolve().parents[1]


def check(tree):
    base = json.loads((ROOT / "source/newdat-unified/base-manifest.json").read_text())
    merged = json.loads((ROOT / "source/newdat-unified/manifest.json").read_text())
    original = {e["path"]: e for e in base["entries"]}
    current = {e["path"]: e for e in merged["entries"]}
    changed = {"etc/init/lights-default-sec.rc", "etc/fstab.samsungexynos8895"}
    protected = 0
    for path, entry in original.items():
        if entry["type"] == "file" and path not in changed:
            assert sha256(tree / path) == entry["sha256"], path
            protected += 1
    assert current["etc/init"]["mode"] == 0o755
    props = (tree / "build.prop").read_text()
    assert sha256(tree / "build.prop") == original["build.prop"]["sha256"]
    rc = (tree / "etc/init/alice-camera-test7.rc").read_text()
    assert "ro.product.vendor.device=dream2lte" in rc and "ro.build.version.sdk=36" in rc
    assert "ro.build.fingerprint=" not in rc
    ElementTree.parse(tree / "etc/alice-test7/camera-feature.xml")
    led = (tree / "etc/init/lights-default-sec.rc").read_text()
    for node in ("led_pattern", "led_blink"):
        assert "chown system system /sys/class/sec/led/" + node in led
        assert "chmod 0664 /sys/class/sec/led/" + node in led
    assert "zramsize=3435970560,max_comp_streams=4" in (tree / "etc/fstab.samsungexynos8895").read_text()
    assert "key 703 ASSIST" in (tree / "usr/keylayout/gpio_keys.kl").read_text()
    for directory in ("lib", "lib64"):
        module = tree / directory / "hw/camera.universal8895.so"
        assert elf_info(module, [])["camera_hal_module_exported"], str(module)
        raw = directory + "/hw/camera.vendor.universal8895.so"
        assert sha256(tree / raw) == original[raw]["sha256"]
    print(json.dumps({"verified": True, "protected_base_files": protected,
                      "camera_native_payloads_unchanged": True, "radio_changed": False,
                      "entries": len(current), "runtime_tested": False}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", required=True, type=Path)
    check(parser.parse_args().tree)
