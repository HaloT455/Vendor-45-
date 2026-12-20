#!/usr/bin/env python3
"""NG02 read-only compatibility audit of the user-tested R42A pair.

Input tree must be extracted from the verified original vendor by fsck.erofs.
No kernel/vendor is repacked; this cannot prove source equivalence or bootability.
"""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import unittest
import tempfile

BOOT_SHA = "e4231a9e5e76a05477ef9b316a2d2086f366b2b81fb06bd6d97383dff477303f"
VENDOR_SHA = "29fe3a437f42dd430c3d722f6e97c717b4eb263782994e90ddbf558bb5ce09bc"
CAMERA_SHA = "858349c3cb3a938653dc99cd804232678930470c097696d358ec1f9bbaeb8b40"
KEYS = (
    "CONFIG_LOCALVERSION", "CONFIG_LOCALVERSION_AUTO", "CONFIG_MODULES",
    "CONFIG_MODVERSIONS", "CONFIG_MODULE_SIG", "CONFIG_MODULE_SIG_FORCE",
    "CONFIG_IKCONFIG", "CONFIG_KSU", "CONFIG_KSU_LSM_SECURITY_HOOKS",
    "CONFIG_PSI", "CONFIG_PSI_DEFAULT_DISABLED", "CONFIG_MEMCG",
    "CONFIG_MEMCG_SWAP", "CONFIG_MEMCG_SWAP_ENABLED", "CONFIG_ZRAM",
    "CONFIG_ZRAM_DEF_COMP_LZ4KD", "CONFIG_CRYPTO_LZ4KD",
    "CONFIG_RBIN", "CONFIG_ION_RBIN_HEAP",
    "CONFIG_LRU_GEN", "CONFIG_LRU_GEN_ENABLED", "CONFIG_ANDROID_LOW_MEMORY_KILLER",
    "CONFIG_ANDROID_SIMPLE_LMK", "CONFIG_CPU_FREQ_GOV_ENERGYAWARE",
    "CONFIG_CPU_FREQ_DEFAULT_GOV_ENERGYAWARE", "CONFIG_SECURITY_SELINUX",
    "CONFIG_SECURITY_SELINUX_DEVELOP", "CONFIG_ALWAYS_PERMISSIVE",
    "CONFIG_EROFS_FS", "CONFIG_EROFS_FS_ZIP", "CONFIG_EROFS_FS_SECURITY",
)

def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()

def require(path, length, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != length:
        raise ValueError("Unexpected input type/size: " + str(path))
    if sha(path) != digest:
        raise ValueError("Input hash mismatch: " + str(path))

def config_map(raw):
    result = {}
    for line in raw.decode("ascii", "strict").splitlines():
        m = re.fullmatch(r"(CONFIG_[A-Za-z0-9_]+)=(.*)", line)
        n = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
        if m or n:
            key, value = (m[1], m[2]) if m else (n[1], "n")
            if key in result:
                raise ValueError("Duplicate config key: " + key)
            result[key] = value
    return result

def embedded_config(kernel):
    # Real kernel stores IKCFG_ST + gzip(config) + IKCFG_ED.
    a = kernel.find(b"IKCFG_ST")
    b = kernel.find(b"IKCFG_ED", a + 8) if a >= 0 else -1
    if a < 0 or b < 0:
        return None
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(kernel[a+8:b])) as f:
            raw = f.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            return None
        config = config_map(raw)
        if len(config) < 100 or config.get("CONFIG_IKCONFIG") != "y":
            return None
        return raw
    except (OSError, EOFError, UnicodeError, ValueError):
        return None

def boot_report(path):
    boot = path.read_bytes()
    if boot[:8] != b"ANDROID!":
        raise ValueError("Not legacy Samsung Android boot")
    k, _, r, _, s, _, _, p, d, _ = struct.unpack_from("<10I", boot, 8)
    if (p, k, r, d) != (2048, 38132072, 700389, 231424):
        raise ValueError("Boot layout differs from original")
    cmd = boot[64:576].split(b"\0", 1)[0].decode("ascii")
    if cmd != ("androidboot.hardware=samsungexynos8895 "
               "cpufreq_energy_aware.auto_oc=0 cpufreq_energy_aware.allow_oc=0"):
        raise ValueError("Unexpected original boot command line")
    components = {}
    offset = p
    for name, size in (("kernel", k), ("ramdisk", r), ("second", s), ("dtb", d)):
        data = boot[offset:offset + size]
        if len(data) != size:
            raise ValueError("Truncated component " + name)
        components[name] = {"size": size, "sha256": hashlib.sha256(data).hexdigest()}
        if name == "kernel":
            kernel = data
        if name == "dtb" and not data.startswith(b"DTBH"):
            raise ValueError("Not Samsung DTBH")
        offset += (size + p - 1) // p * p
    raw = embedded_config(kernel)
    config = config_map(raw) if raw else {}
    banner = re.search(rb"Linux version ([^\x00\n ]{1,128})", kernel)
    report = {"components": components, "cmdline": cmd,
              "kernel_release_candidate": banner[1].decode("ascii", "replace") if banner else None,
              "ikconfig_found": raw is not None,
              "ikconfig_sha256": hashlib.sha256(raw).hexdigest() if raw else None,
              "config": {key: config.get(key) for key in KEYS}}
    return report, raw

def properties(text):
    result = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#") or "=" not in line:
            continue
        key, val = (x.strip() for x in line.split("=", 1))
        if (key.startswith(("ro.lmk.", "ro.vendor.lmk.", "ro.config.")) and
            re.search(r"lmk|ram|memory|swap|zram|thrash", key, re.I)) or key in (
                "debug.sf.disable_backpressure", "debug.sf.enable_gl_backpressure"):
            result.setdefault(key, []).append(val)
    return result

def vendor_report(root):
    camera = root / "lib/libexynoscamera3.so"
    if camera.is_symlink() or not camera.is_file() or sha(camera) != CAMERA_SHA:
        raise ValueError("R41 camera library not preserved")
    prop = root / "build.prop"
    if prop.is_symlink() or not prop.is_file():
        raise ValueError("Missing real vendor/build.prop")
    props = properties(prop.read_text(errors="replace"))
    if props.get("debug.sf.disable_backpressure") != ["0"] or props.get("debug.sf.enable_gl_backpressure") != ["1"]:
        raise ValueError("R42A frame pacing settings differ")
    paths = list((root / "etc/init").rglob("*.rc")) + list((root / "etc").glob("fstab*"))
    mem_init = []
    for p in sorted(paths):
        if p.is_file() and not p.is_symlink():
            for n, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
                if not line.lstrip().startswith("#") and re.search(
                    r"zram|swappiness|/proc/pressure|/proc/sys/vm|lmkd|swap_free|thrashing|mem_boost_mode|am_app_launch|rbin", line, re.I):
                    mem_init.append({"file": str(p.relative_to(root)), "line": n, "text": line.strip()})
    modules = []
    for p in sorted(root.rglob("*.ko*")):
        if not p.is_file() or p.is_symlink() or not re.search(r"\.ko(?:\.(?:xz|gz|zst))?$", p.name):
            continue
        tag = None
        if p.suffix == ".ko" and p.stat().st_size <= 32 * 1024 * 1024:
            m = re.search(rb"(?:^|\x00)vermagic=([^\x00]{1,256})\x00", p.read_bytes())
            if m:
                tag = m[1].decode("ascii", "replace")
        modules.append({"file": str(p.relative_to(root)), "vermagic": tag})
    legacy = []
    for hyper in sorted((root / "etc/hyper").glob("*.json")):
        if not hyper.is_file() or hyper.is_symlink():
            continue
        for n, line in enumerate(hyper.read_text(errors="replace").splitlines(), 1):
            if re.search(r"/schedutil/|/cpu\.uclamp|/proc/sys/vm/|/sys/.*zram|mem_boost_mode|am_app_launch", line):
                legacy.append({"file": str(hyper.relative_to(root)), "line": n, "text": line.strip()})
    return {"camera_sha256": CAMERA_SHA, "properties": props,
            "memory_init": mem_init, "modules": modules, "legacy_hyper_paths": legacy}

class SelfTest(unittest.TestCase):
    def test_config(self):
        raw = b"CONFIG_IKCONFIG=y\n# CONFIG_LRU_GEN is not set\n" + b"".join(
            ("CONFIG_TEST_%d=y\n" % i).encode() for i in range(100))
        fake = b"prefixIKCFG_ST" + gzip.compress(raw) + b"IKCFG_EDsuffix"
        self.assertEqual(embedded_config(fake), raw)
        self.assertEqual(config_map(raw)["CONFIG_LRU_GEN"], "n")
        self.assertIsNone(embedded_config(b"IKCFG_STinvalidIKCFG_ED"))
        with self.assertRaises(ValueError):
            config_map(b"CONFIG_A=y\n# CONFIG_A is not set\n")

    def test_props_duplicate_kept(self):
        self.assertEqual(properties("debug.sf.disable_backpressure=0\n"
                                    "debug.sf.disable_backpressure=1\n"
                                    "ro.lmk.use_psi=true\nro.serialno=abc\n"),
                         {"debug.sf.disable_backpressure": ["0", "1"],
                          "ro.lmk.use_psi": ["true"]})

    def test_input_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "image"
            p.write_bytes(b"test")
            require(p, 4, hashlib.sha256(b"test").hexdigest())
            with self.assertRaises(ValueError):
                require(p, 4, "0" * 64)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--boot", type=Path)
    parser.add_argument("--vendor", type=Path)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(SelfTest)).wasSuccessful() else 1
    if not all((args.boot, args.vendor, args.tree, args.out)):
        parser.error("need --boot --vendor --tree --out")
    require(args.boot, 39067648, BOOT_SHA)
    require(args.vendor, 474431488, VENDOR_SHA)
    report, config = boot_report(args.boot)
    vendor = vendor_report(args.tree)
    release = report["kernel_release_candidate"]
    mismatch = [m for m in vendor["modules"] if not m["vermagic"] or
                not release or m["vermagic"].split()[0] != release]
    report = {"status": "EXACT_R42A_READ_ONLY",
              "boot_sha256": BOOT_SHA, "vendor_sha256": VENDOR_SHA,
              "boot": report, "vendor": vendor,
              "modules_unverified_or_mismatched": mismatch,
              "source_equivalence_verified": False, "flash_ready": False}
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "nextgen-pair-audit.json").write_text(json.dumps(report, indent=2) + "\n")
    if config:
        (args.out / "baseline.config").write_bytes(config)
    print(json.dumps(report, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
