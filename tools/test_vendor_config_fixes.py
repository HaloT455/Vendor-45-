#!/usr/bin/env python3
"""Check camera init changes while preserving the immutable Test7 radio payload."""
import fnmatch
import hashlib
import json
from pathlib import Path
import subprocess

from compare_reference_port import PATTERNS

root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / "metadata/vendor-image-manifest.json").read_text())
entries = {e["path"]: e for e in manifest["entries"]}
assert entries["etc/init"]["type"] == "directory"
assert entries["etc/init"]["mode"] == 0o755, "/vendor/etc/init mode must be 0755"
config = (root / "metadata/vendor_fs_config").read_text()
assert "vendor/etc/init 0 2000 0755\n" in config
assert "vendor/etc/init 0 2000 0000\n" not in config
rc = (root / "vendor/etc/init/alice-camera-test7.rc").read_text()
assert "property:ro.product.vendor.device=dream2lte" in rc
assert "property:ro.build.version.sdk=36" in rc
assert "property:ro.build.fingerprint=" not in rc
assert "mount none /vendor/etc/alice-test7/camera-feature.xml /system/cameradata/camera-feature.xml bind" in rc
assert (root / "vendor/etc/alice-test7/camera-feature.xml").is_file()
baseline_commit = "d5748652ddf1eb4cdc18d2f51cbbde8f6fd16170"
baseline = json.loads(subprocess.check_output(
    ["git", "show", baseline_commit + ":metadata/vendor-image-manifest.json"],
    cwd=root, text=True))
original = {e["path"]: e for e in baseline["entries"]}
patterns = PATTERNS["radio"] + ["build.prop", "lib*/android.hardware.radio*.so"]

def radio_path(path):
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)

expected_radio = {p for p in original if radio_path(p)}
actual_radio = {p for p in entries if radio_path(p)}
disk_radio = {p.relative_to(root / "vendor").as_posix()
              for p in (root / "vendor").rglob("*")
              if radio_path(p.relative_to(root / "vendor").as_posix())}
assert expected_radio and expected_radio == actual_radio == disk_radio, "radio paths changed"
for path in sorted(expected_radio):
    assert entries[path] == original[path], "radio metadata changed: " + path
    entry = original[path]
    file = root / "vendor" / path
    if entry["type"] == "file":
        assert file.is_file() and not file.is_symlink(), path
        assert hashlib.sha256(file.read_bytes()).hexdigest() == entry["sha256"], "radio bytes changed: " + path
    elif entry["type"] == "symlink":
        assert file.is_symlink() and file.readlink().as_posix() == entry["target"], path
print(f"PASS: Test7 camera init and {len(expected_radio)} unchanged radio entries; Dual SIM deferred")
