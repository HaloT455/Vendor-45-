#!/usr/bin/env python3
"""Compare the exact current EROFS vendor to the pinned November integration."""
import argparse
import json
from pathlib import Path
from collections import Counter

EXPECTED = "9eba0e98418de6619e0075a08c0325653d2339dc5b220461a88af2b1d8492a20"
META = ("type", "mode", "uid", "gid", "mtime", "mtime_nsec", "nlink", "xattrs")

def compare(current, baseline):
    if current["source_image_sha256"] != EXPECTED:
        raise ValueError("Wrong current input")
    now = {e["path"]: e for e in current["entries"]}
    old = {e["path"]: e for e in baseline["entries"]}
    result = []
    for path in sorted(now.keys() | old.keys()):
        a, b = now.get(path), old.get(path)
        if a is None:
            result.append({"path": path, "status": "baseline_only"})
        elif b is None:
            result.append({"path": path, "status": "current_only"})
        else:
            keys = META + (("sha256", "size") if a["type"] == "file" else
                          ("target",) if a["type"] == "symlink" else ())
            diff = [k for k in keys if a.get(k) != b.get(k)]
            if diff:
                result.append({"path": path, "status": "changed", "fields": diff,
                    "current_sha256": a.get("sha256"), "baseline_sha256": b.get("sha256"),
                    "current_size": a.get("size"), "baseline_size": b.get("size")})
    return {"current_sha256": current["source_image_sha256"],
            "baseline_source_sha256": baseline["source_image_sha256"],
            "current_entries": len(now), "baseline_entries": len(old),
            "counts": dict(Counter(x["status"] for x in result)),
            "unchanged": len(now.keys() & old.keys()) - sum(x["status"] == "changed" for x in result),
            "changes": result, "runtime_compatible": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("current", type=Path)
    p.add_argument("baseline", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    report = compare(json.loads(a.current.read_text()), json.loads(a.baseline.read_text()))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k != "changes"}, indent=2))
