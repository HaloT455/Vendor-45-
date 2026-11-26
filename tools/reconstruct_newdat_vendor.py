#!/usr/bin/env python3
"""Reconstruct the audited new.dat vendor tree from pinned Test7 file deltas.

The target manifest owns Android metadata. Host UID/GID/mode are never used
as replacement metadata. Every reference, patch part and output is hashed.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import zipfile

from build_vendor import verify_source
from inventory_erofs import sha256

ROOT = Path(__file__).resolve().parents[1]


def inside(root, name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("Invalid relative payload path: " + name)
    result = root / name
    if not result.resolve().is_relative_to(root.resolve()):
        raise ValueError("Payload escapes source root: " + name)
    return result


def reconstruct(reference, bundle, output):
    reference, bundle, output = reference.resolve(), bundle.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Refusing to overwrite existing source tree")
    receipt = json.loads((bundle / "bundle.json").read_text())
    manifest = json.loads((bundle / "manifest.json").read_text())
    records = receipt["files"]
    expected_files = {e["path"] for e in manifest["entries"] if e["type"] == "file"}
    if set(records) != expected_files:
        raise ValueError("Bundle payload paths do not match the image manifest")
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="newdat-source-", dir=output.parent) as temporary:
        temporary = Path(temporary)
        archive = temporary / "payloads.zip"
        digest = hashlib.sha256()
        with archive.open("xb") as destination:
            for part in receipt["parts"]:
                source = inside(bundle, part["name"])
                if source.is_symlink() or sha256(source) != part["sha256"]:
                    raise ValueError("Source bundle part checksum mismatch: " + part["name"])
                with source.open("rb") as stream:
                    while data := stream.read(1048576):
                        destination.write(data)
                        digest.update(data)
        if digest.hexdigest() != receipt["archive_sha256"]:
            raise ValueError("Source bundle ZIP checksum mismatch")
        with zipfile.ZipFile(archive) as payloads:
            wanted = {r["payload"] for r in records.values() if r["method"] != "copy"}
            if set(payloads.namelist()) != wanted or len(payloads.namelist()) != len(wanted):
                raise ValueError("Unexpected/duplicate source bundle ZIP members")
            for entry in sorted(manifest["entries"], key=lambda e: (e["path"].count("/"), e["path"])):
                name = entry["path"]
                if name == ".":
                    continue
                destination = inside(output, name)
                if entry["type"] == "directory":
                    destination.mkdir(exist_ok=True)
                elif entry["type"] == "symlink":
                    destination.symlink_to(entry["target"])
                else:
                    record = records[name]
                    if record["method"] in ("copy", "vcdiff"):
                        old = inside(reference, record["reference"])
                        if old.is_symlink() or sha256(old) != record["reference_sha256"]:
                            raise ValueError("Test7 reference checksum mismatch: " + name)
                    if record["method"] == "copy":
                        shutil.copyfile(old, destination)
                    elif record["method"] == "vcdiff":
                        patch = temporary / "file.vcdiff"
                        patch.write_bytes(payloads.read(record["payload"]))
                        # Compressed files are binary payloads too. Never let
                        # xdelta invoke gzip and rewrite their header/mtime.
                        subprocess.run(["xdelta3", "-d", "-D", "-R", "-s", str(old), str(patch), str(destination)], check=True)
                        patch.unlink()
                    elif record["method"] == "full":
                        destination.write_bytes(payloads.read(record["payload"]))
                    else:
                        raise ValueError("Unsupported source payload method")
                    if sha256(destination) != entry["sha256"]:
                        raise ValueError("Reconstructed data differs: " + name)
    verify_source(manifest, root=output)
    return {"verified": True, "entries": len(manifest["entries"]),
            "source_base_image_sha256": receipt["source_base_image_sha256"],
            "reference_commit": receipt["reference_commit"], "runtime_tested": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "source/newdat-unified")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(reconstruct(args.reference, args.bundle, args.output)))


if __name__ == "__main__":
    main()
