#!/usr/bin/env python3
"""Apply only previously reviewed S8+ board-specific configuration overlays."""
import argparse
import copy
import json
from pathlib import Path
from build_vendor import verify_source
from inventory_erofs import sha256

EXPECTED = "9eba0e98418de6619e0075a08c0325653d2339dc5b220461a88af2b1d8492a20"
LED = "etc/init/lights-default-sec.rc"
LED_OLD = "e83fb7a55d9d5938c90d35ee8b67e3d4a518df1a4fd7ded49cd58ae43532ae0b"
LED_NEW = "de34cf16c1ff84f4c2e1759b4c4ef378be3524f833b9d585013855781043b6f4"
GPIO = "usr/keylayout/gpio_keys.kl"
GPIO_SHA = "bbd5680e10b82b8110232d95b2bd3aa732183f8173106c62b9e9ae689a8be8cb"

def port(tree, manifest, donor_tree, donor):
    if manifest["source_image_sha256"] != EXPECTED:
        raise ValueError("Unexpected current source")
    verify_source(manifest, root=tree)
    e = {x["path"]: x for x in manifest["entries"]}
    d = {x["path"]: x for x in donor["entries"]}
    if e["etc/init"]["mode"] != 0 or e["etc/init"]["type"] != "directory":
        raise ValueError("Unexpected init directory mode")
    if e[LED]["sha256"] != LED_OLD:
        raise ValueError("Current LED init differs from reviewed old payload")
    for path, expected in [(LED, LED_NEW), (GPIO, GPIO_SHA)]:
        p = donor_tree / path
        if p.is_symlink() or not p.is_file() or sha256(p) != expected:
            raise ValueError("Donor checksum mismatch: " + path)
    for path in ("usr", "usr/keylayout", GPIO):
        if path in e or (tree/path).exists() or (tree/path).is_symlink():
            raise ValueError("Refusing to overwrite current GPIO paths: " + path)
    e["etc/init"]["mode"] = 0o755
    payload = (donor_tree/LED).read_bytes()
    (tree/LED).write_bytes(payload)
    e[LED]["size"] = len(payload)
    e[LED]["sha256"] = sha256(tree/LED)
    next_nid = max(x["nid"] for x in e.values()) + 1
    for path in ("usr", "usr/keylayout", GPIO):
        entry = copy.deepcopy(d[path])
        entry["nid"] = next_nid
        next_nid += 1
        p = tree/path
        if entry["type"] == "directory":
            p.mkdir()
        elif entry["type"] == "file":
            p.write_bytes((donor_tree/path).read_bytes())
        else:
            raise ValueError("Unexpected donor file type")
        e[path] = entry
    e["."]["nlink"] += 1
    manifest["entries"] = sorted(e.values(), key=lambda x: x["path"])
    verify_source(manifest, root=tree)
    return manifest

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tree", required=True, type=Path)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--donor-tree", required=True, type=Path)
    p.add_argument("--donor-manifest", required=True, type=Path)
    p.add_argument("--output-manifest", required=True, type=Path)
    a = p.parse_args()
    if a.output_manifest.exists():
        raise ValueError("Refusing to overwrite manifest")
    result = port(a.tree, json.loads(a.manifest.read_text()), a.donor_tree,
                  json.loads(a.donor_manifest.read_text()))
    a.output_manifest.write_text(json.dumps(result, indent=2)+"\n")
    print("Applied scoped init/LED/GPIO overlay. No native HAL replaced.")
