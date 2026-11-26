#!/usr/bin/env python3
"""Create byte-exact file deltas against immutable Test7, with SHA256 records."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

from inventory_erofs import sha256


def create(tree, manifest_path, reference, reference_manifest, output):
    manifest = json.loads(manifest_path.read_text())
    original = json.loads(reference_manifest.read_text())
    originals = {e["path"]: e for e in original["entries"]}
    hashes = {e["sha256"]: e["path"] for e in original["entries"] if e["type"] == "file"}
    output.mkdir(parents=True, exist_ok=False)
    payloads = output / "payloads"
    payloads.mkdir()
    entries = [e for e in manifest["entries"] if e["type"] == "file"]

    def encode(item):
        index, entry = item
        name = entry["path"]
        source = tree / name
        if sha256(source) != entry["sha256"]:
            raise ValueError("Target tree differs from manifest: " + name)
        if entry["sha256"] in hashes:
            old = hashes[entry["sha256"]]
            if sha256(reference / old) != entry["sha256"]:
                raise ValueError("Reference tree differs: " + old)
            return name, {"method": "copy", "reference": old, "reference_sha256": entry["sha256"]}
        prior = originals.get(name)
        payload_name = f"payloads/{index:04d}"
        full = source.read_bytes()
        encoded, method = full, "full"
        if prior and prior["type"] == "file" and len(full) > 64:
            if sha256(reference / name) != prior["sha256"]:
                raise ValueError("Reference tree differs: " + name)
            patch = payloads / f"temporary-{index:04d}"
            subprocess.run(["xdelta3", "-e", "-D", "-s", str(reference / name),
                            str(source), str(patch)], check=True)
            delta = patch.read_bytes()
            patch.unlink()
            if len(delta) < len(full):
                encoded, method = delta, "vcdiff"
        (output / payload_name).write_bytes(encoded)
        record = {"method": method, "payload": payload_name}
        if method == "vcdiff":
            record.update(reference=name, reference_sha256=prior["sha256"])
        return name, record

    records = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for count, (name, record) in enumerate(pool.map(encode, enumerate(entries)), 1):
            records[name] = record
            if count % 100 == 0:
                print(f"Encoded {count}/{len(entries)} real source files", flush=True)
    archive = output / "payloads.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        for payload in sorted(payloads.iterdir()):
            info = zipfile.ZipInfo("payloads/" + payload.name, date_time=(1980, 1, 1, 0, 0, 0))
            zipped.writestr(info, payload.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    parts = []
    with archive.open("rb") as stream:
        index = 0
        while data := stream.read(512 * 1024):
            name = f"payloads.part-{index:04d}"
            (output / name).write_bytes(data)
            parts.append({"name": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
            index += 1
    receipt = {"schema": 1, "reference_commit": "d5748652ddf1eb4cdc18d2f51cbbde8f6fd16170",
               "reference_image_sha256": original["source_image_sha256"],
               "source_base_image_sha256": manifest["source_base_image_sha256"],
               "archive_sha256": sha256(archive), "parts": parts, "files": records,
               "runtime_tested": False}
    (output / "bundle.json").write_text(json.dumps(receipt, indent=2) + "\n")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"archive_bytes": archive.stat().st_size, "parts": len(parts),
                      "methods": {m: sum(r["method"] == m for r in records.values()) for m in ("copy", "vcdiff", "full")}}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tree", "manifest", "reference", "reference-manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    create(args.tree, args.manifest, args.reference, args.reference_manifest, args.output)
