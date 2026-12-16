#!/usr/bin/env python3
"""Normalize only the two vendor zram0 fstabs on a verified S8+ image."""
import argparse
import hashlib
import json
import re
from pathlib import Path

SOURCE_SHA = "9eba0e98418de6619e0075a08c0325653d2339dc5b220461a88af2b1d8492a20"
SIZE = 3435970560  # floor(3.2 * 2**30 / 4096) * 4096, matches R2 ramdisk
STREAMS = 4
TARGETS = ("etc/fstab.samsungexynos8895", "etc/fstab.ramplus")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def normalize(data):
    lines = data.decode("utf-8").splitlines(keepends=True)
    count = 0
    for i, line in enumerate(lines):
        m = re.fullmatch(r"(\s*/dev/block/zram0\s+\S+\s+swap\s+\S+\s+)([^\s#]+)([^\r\n]*)(\r?\n)?", line)
        if not m:
            continue
        count += 1
        flags = m[2].split(",")
        # Remove only size/stream overrides and automatic sizing; preserve all
        # unrelated fs_mgr flags. Do not change mounts or swap trigger order.
        flags = [f for f in flags if f and f.split("=", 1)[0] not in
                 ("zramsize", "max_comp_streams", "auto_configure")]
        flags += [f"zramsize={SIZE}", f"max_comp_streams={STREAMS}"]
        lines[i] = m[1] + ",".join(flags) + m[3] + (m[4] or "")
    if count != 1:
        raise ValueError(f"Expected exactly one zram0 swap entry, got {count}")
    return "".join(lines).encode("utf-8")

def self_test():
    for flags in ("zramsize=2684354560,max_comp_streams=8",
                  "zramsize=2147483648,auto_configure",
                  "zramsize=2147483648,auto_configure=1,wait"):
        old = ("# unchanged\n/dev/a /system erofs ro wait\n"
               "/dev/block/zram0 none swap defaults " + flags + "\n").encode()
        new = normalize(old)
        assert new.startswith(b"# unchanged\n/dev/a /system erofs ro wait\n")
        assert b"zramsize=3435970560,max_comp_streams=4" in new
        assert b"auto_configure" not in new
        assert (b",wait," in new or b" wait," in new) == ("wait" in flags)
        assert normalize(new) == new
    for bad in (b"", b"/dev/block/zram0 none swap defaults zramsize=1\n"*2):
        try:
            normalize(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid input accepted")
    print("ZRAM normalization tests passed")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--tree", type=Path)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--output-manifest", type=Path)
    a = p.parse_args()
    if a.self_test:
        self_test()
        return
    if not all((a.tree, a.manifest, a.output_manifest)):
        p.error("tree, manifest and output-manifest required")
    if a.output_manifest.exists() or a.manifest.resolve() == a.output_manifest.resolve():
        raise ValueError("Refusing to overwrite input manifest")
    from build_vendor import verify_source
    manifest = json.loads(a.manifest.read_text())
    if manifest["source_image_sha256"] != SOURCE_SHA:
        raise ValueError("Wrong source image")
    verify_source(manifest, root=a.tree)
    entries = {e["path"]: e for e in manifest["entries"]}
    pending = []
    for rel in TARGETS:
        path = a.tree / rel
        if not path.resolve().is_relative_to(a.tree.resolve()) or path.is_symlink():
            raise ValueError("Unsafe target: " + rel)
        old = path.read_bytes()
        e = entries[rel]
        if e["type"] != "file" or sha(old) != e["sha256"]:
            raise ValueError("Unexpected file content: " + rel)
        new = normalize(old)
        pending.append((path, e, new, sha(old)))
    for path, e, new, old_sha in pending:
        path.write_bytes(new)
        e["size"], e["sha256"] = len(new), sha(new)
        print(json.dumps({"path": e["path"], "before": old_sha, "after": e["sha256"]}))
    verify_source(manifest, root=a.tree)
    a.output_manifest.write_text(json.dumps(manifest, indent=2)+"\n")
    print("Both vendor fstabs normalized; boot R2 already matches. Runtime swap validation still required.")

if __name__ == "__main__":
    main()
