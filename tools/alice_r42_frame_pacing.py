#!/usr/bin/env python3
"""R42A: explicit SurfaceFlinger backpressure policy on the verified R41 vendor."""
import argparse
import hashlib
import json
import re
from pathlib import Path

LEGACY = b"debug.sf.disable_backpressure"
GL = b"debug.sf.enable_gl_backpressure"
BASE_VENDOR = "6cc95974f2e8e0358ce21603e0e737d6ae1888dfc298bbc51f42e26423bf4b77"
CAMERA = "858349c3cb3a938653dc99cd804232678930470c097696d358ec1f9bbaeb8b40"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def prop_lines(data, name):
    return [i for i,l in enumerate(data.splitlines()) if re.match(rb"[ \t]*" + re.escape(name) + rb"[ \t]*=", l)]

def patch(data):
    if len(prop_lines(data, LEGACY)) != 1 or prop_lines(data, GL):
        raise ValueError("expected one legacy property and no GPU backpressure override")
    pattern = rb"(?m)^" + re.escape(LEGACY) + rb"=1(\r?\n|$)"
    match = re.search(pattern, data)
    if not match:
        raise ValueError("unexpected legacy property value/format")
    ending = match.group(1)
    sep = ending or b"\n"
    replacement = LEGACY + b"=0" + sep + GL + b"=1" + ending
    out = data[:match.start()] + replacement + data[match.end():]
    if len(prop_lines(out, LEGACY)) != 1 or len(prop_lines(out, GL)) != 1:
        raise ValueError("unexpected duplicate after patch")
    if out[:match.start()] != data[:match.start()] or out[match.start()+len(replacement):] != data[match.end():]:
        raise ValueError("unrelated data changed")
    return out

def selftest():
    for end in (b"\n", b"\r\n", b""):
        source = b"ro.test=hi\n" + LEGACY + b"=1" + end
        expected = b"ro.test=hi\n" + LEGACY + b"=0" + (end or b"\n") + GL + b"=1" + end
        if patch(source) != expected:
            raise AssertionError("line ending or byte preservation")
    for source in (b"", LEGACY+b"=0\n", LEGACY+b"=1\n"+LEGACY+b"=1\n",
                   LEGACY+b"=1\n"+GL+b"=0\n", LEGACY+b"=1\n "+GL+b" = 1\n"):
        try:
            patch(source)
        except ValueError:
            continue
        raise AssertionError("unexpected input accepted")
    print("R42A patch selftest PASS")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--vendor", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    if not all((args.tree, args.vendor, args.report)):
        parser.error("require --tree --vendor --report")
    if digest(args.vendor) != BASE_VENDOR:
        raise ValueError("wrong R41 vendor input")
    lib = args.tree/"lib/libexynoscamera3.so"
    if digest(lib) != CAMERA:
        raise ValueError("R41 camera fix absent")
    prop = args.tree/"build.prop"
    if not prop.is_file() or prop.is_symlink():
        raise ValueError("unexpected build.prop")
    for p in args.tree.rglob("*.prop"):
        if p == prop or p.is_symlink() or not p.is_file():
            continue
        data = p.read_bytes()
        if prop_lines(data, LEGACY) or prop_lines(data, GL):
            raise ValueError("conflicting vendor property: "+str(p))
    before = prop.read_bytes()
    after = patch(before)
    prop.write_bytes(after)
    report = {"status":"EXPERIMENTAL_DEVICE_UNTESTED", "base_vendor_sha256":BASE_VENDOR,
              "camera_sha256":CAMERA, "changed_file":"build.prop",
              "original_sha256":sha(before),"candidate_sha256":sha(after),
              "changes":{"debug.sf.disable_backpressure":["1","0"],
                         "debug.sf.enable_gl_backpressure":[None,"1"]},
              "limitation":"Samsung SurfaceFlinger read path is not verified; modern AOSP ignores legacy key and defaults GL backpressure on. Candidate may be a no-op. No other settings changed."}
    args.report.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__ == "__main__":
    main()
