#!/usr/bin/env python3
"""Read-only input gate for the S8+ R2 Android 17 integration.
This does not authorize flashing or claim VINTF/SELinux compatibility.
"""
import argparse
import gzip
import hashlib
import json
import re
import struct
from pathlib import Path

BOOT_SHA = "cec0fd2e82fc082619dccca9e5255b4a3a4c447c21de48019ee24821f674fd29"
RAMDISK_SHA = "0acad424dbd7eb133c8d315fad4e112a3cc1fb8991b5dafcf2949092035466a2"
DTB_SHA = "2b13ccd59aa01caa43f1dad94d647649f511a37463cdd356d745ddc939d026e3"
KERNEL_SHA = "bbdb1dcd206cd267fbf2c7f847d3bb4e0cde195f0c0738ff77eae0faf1779537"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def audit_boot(path):
    data = path.read_bytes()
    if len(data) != 41943040 or data[:8] != b"ANDROID!":
        raise ValueError("Expected full 40 MiB Samsung boot v0 partition")
    ks, _, rs, _, ss, _, _, page, ds, _ = struct.unpack_from("<10I", data, 8)
    if page != 2048:
        raise ValueError("Unexpected boot page size")
    align = lambda n: (n + page - 1) // page * page
    rp = page + align(ks)
    dp = rp + align(rs) + align(ss)
    if dp + ds > len(data):
        raise ValueError("Truncated boot")
    kernel, ramdisk, dtb = data[page:page+ks], data[rp:rp+rs], data[dp:dp+ds]
    if dtb[:4] != b"DTBH":
        raise ValueError("Unexpected DT layout")
    a = kernel.index(b"IKCFG_ST") + 8
    z = kernel.index(b"IKCFG_ED", a)
    cfg = set(gzip.decompress(kernel[a:z]).decode().splitlines())
    required = {
        'CONFIG_LOCALVERSION="-Alice-S8P-LP-R2-KSU-LZ4KD"',
        'CONFIG_CPU_FREQ_ENERGY_AWARE_ONLY=y',
        'CONFIG_ZRAM_DEF_COMP_LZ4KD=y',
        'CONFIG_PSI=y',
        'CONFIG_EROFS_FS=y',
        'CONFIG_SECURITY_SELINUX=y',
        '# CONFIG_ALWAYS_PERMISSIVE is not set',
        '# CONFIG_LRU_GEN is not set',
    }
    checks = {"boot": sha(data) == BOOT_SHA, "kernel": sha(kernel) == KERNEL_SHA,
              "ramdisk": sha(ramdisk) == RAMDISK_SHA, "dtb": sha(dtb) == DTB_SHA,
              "required_config": not (required - cfg)}
    return {"sha256": sha(data), "checks": checks, "missing_config": sorted(required-cfg),
            "pass": all(checks.values())}

def audit_vendor(path, transfer):
    import brotli
    lines = transfer.read_text().splitlines()
    if len(lines) != 5 or lines[:4] != ["4", "115984", "0", "0"] or lines[4] != "new 2,0,115984":
        raise ValueError("Unexpected transfer list; this gate only supports the supplied single full new range")
    expected = 115984 * 4096
    dec = brotli.Decompressor()
    count = 0
    digest = hashlib.sha256()
    prefix = bytearray()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            digest.update(chunk)
            out = dec.process(chunk)
            count += len(out)
            if count > expected:
                raise ValueError("Decoded data exceeds transfer range")
            if len(prefix) < 4096:
                prefix.extend(out[:4096-len(prefix)])
    erofs = len(prefix) >= 1028 and prefix[1024:1028] == bytes.fromhex("e2e1f5e0")
    finished = dec.is_finished()
    return {"compressed_sha256": digest.hexdigest(), "decoded_bytes": count,
            "expected_bytes": expected, "brotli_finished": finished, "erofs_magic": erofs,
            "pass": finished and count == expected and erofs}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--boot", type=Path, required=True)
    p.add_argument("--vendor-br", type=Path, required=True)
    p.add_argument("--transfer", type=Path, required=True)
    a = p.parse_args()
    report = {}
    for name, func, args in (("boot", audit_boot, (a.boot,)), ("vendor", audit_vendor, (a.vendor_br,a.transfer))):
        try:
            report[name] = func(*args)
        except Exception as e:
            report[name] = {"pass": False, "error": str(e)}
    report["input_gate_pass"] = all(x["pass"] for x in report.values())
    report["flash_ready"] = False
    print(json.dumps(report, indent=2))
    return 0 if report["input_gate_pass"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
