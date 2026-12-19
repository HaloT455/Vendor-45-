#!/usr/bin/env python3
"""Verify both exact R41 input images; read-only audit, never builds or flashes."""
import argparse
import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

BOOT = dict(filename='bootold.img', bytes=39067648, sha256='e4231a9e5e76a05477ef9b316a2d2086f366b2b81fb06bd6d97383dff477303f')
VENDOR = dict(filename='vendor.img', bytes=288538624, sha256='f7a116f5e20133edcffa2d07cc261de6fecac906c577100f7e9dc5292c63ff31')
OLDER_VENDOR = '82000109ffc275bea1ee1479b086948c3cd4e1b32bf8831e352772d50df38cee'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verify_identity(path, spec):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f'{path}: regular input file required')
    size = path.stat().st_size
    sha = digest(path)
    if size != spec['bytes'] or sha != spec['sha256']:
        raise ValueError(f'{path.name}: unapproved input; got {size} bytes SHA256 {sha}; expected {spec["bytes"]} bytes SHA256 {spec["sha256"]}')
    return {'bytes': size, 'sha256': sha}


def align(n, page):
    return (n + page - 1) // page * page


def segment_hash(f, offset, size):
    f.seek(offset)
    hasher = hashlib.sha256()
    remaining = size
    while remaining:
        block = f.read(min(remaining, 1024 * 1024))
        if not block:
            raise ValueError('truncated boot component')
        hasher.update(block)
        remaining -= len(block)
    return {'offset': offset, 'bytes': size, 'sha256': hasher.hexdigest()}


def inspect_boot(path):
    with path.open('rb') as f:
        h = f.read(2048)
        if len(h) != 2048 or h[:8] != b'ANDROID!':
            raise ValueError('invalid Samsung legacy boot header')
        kernel, ka, ramdisk, ra, second, sa, tags, page, dt, _ = struct.unpack_from('<10I', h, 8)
        if page != 2048 or not kernel or not ramdisk or not dt:
            raise ValueError('unexpected legacy boot component layout')
        cmdline = h[64:576].split(b'\x00', 1)[0].decode('ascii', 'strict')
        components = {}
        offset = page
        for name, size in [('kernel', kernel), ('ramdisk', ramdisk), ('second', second), ('dt', dt)]:
            if offset + size > path.stat().st_size:
                raise ValueError(f'{name}: component exceeds image size')
            components[name] = segment_hash(f, offset, size)
            offset += align(size, page)
        return {'format': 'Samsung legacy Android boot', 'page_size': page, 'cmdline_primary': cmdline, 'load_addresses': {'kernel': ka, 'ramdisk': ra, 'second': sa, 'tags': tags}, 'components': components, 'trailing_bytes_after_aligned_components': path.stat().st_size - offset}


def inspect_vendor(path):
    with path.open('rb') as f:
        f.seek(1024)
        h = f.read(128)
    if len(h) != 128 or h[:4] != bytes.fromhex('e2e1f5e0'):
        raise ValueError('expected raw EROFS vendor')
    return {'format': 'EROFS', 'superblock_offset': 1024, 'superblock_first_128_sha256': hashlib.sha256(h).hexdigest(), 'magic_verified': True, 'filesystem_contents_verified': False}


def verify_pair(boot, vendor):
    a = verify_identity(boot, BOOT)
    b = verify_identity(vendor, VENDOR)
    a.update(inspect_boot(boot))
    b.update(inspect_vendor(vendor))
    if a['components']['kernel']['bytes'] != 38132072 or a['components']['ramdisk']['bytes'] != 700389 or a['components']['dt']['bytes'] != 231424:
        raise ValueError('boot layout differs from recorded R41 baseline')
    if a['cmdline_primary'] != 'androidboot.hardware=samsungexynos8895 cpufreq_energy_aware.auto_oc=0 cpufreq_energy_aware.allow_oc=0':
        raise ValueError('boot command line differs from recorded R41 input')
    return {'status': 'EXACT_RECORDED_INPUTS_VERIFIED', 'target': 'dream2lte / Exynos8895', 'boot': a, 'vendor': b, 'older_vendor_sha256_excluded': OLDER_VENDOR, 'vendor_device_provenance_requires_owner_confirmation': True, 'source_equivalence_verified': False, 'camera_fix_verified': False, 'flash_ready': False}


class TestGuard(unittest.TestCase):
    def test_wrong_hash_and_size(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'bootold.img'
            p.write_bytes(b'abc')
            with self.assertRaises(ValueError):
                verify_identity(p, BOOT)
            self.assertEqual(verify_identity(p, {'bytes': 3, 'sha256': hashlib.sha256(b'abc').hexdigest()} )['bytes'], 3)
            with self.assertRaises(ValueError):
                verify_identity(p, {'bytes': 3, 'sha256': '0' * 64})
    def test_no_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'image'; p.write_bytes(b'x')
            q = Path(td) / 'link'; q.symlink_to(p)
            with self.assertRaises(ValueError):
                verify_identity(q, {'bytes': 1, 'sha256': digest(p)})
    def test_boot_segments_and_truncation(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'boot'
            h = bytearray(2048); h[:8] = b'ANDROID!'
            struct.pack_into('<10I', h, 8, 1, 0, 2, 0, 0, 0, 0, 2048, 3, 0)
            p.write_bytes(h + b'a' + bytes(2047) + b'bc' + bytes(2046) + b'def' + bytes(2045))
            r = inspect_boot(p)
            self.assertEqual(r['components']['dt']['sha256'], hashlib.sha256(b'def').hexdigest())
            p.write_bytes(h)
            with self.assertRaises(ValueError): inspect_boot(p)
    def test_vendor_magic(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'vendor.img'
            p.write_bytes(bytes(1152))
            with self.assertRaises(ValueError): inspect_vendor(p)
            p.write_bytes(bytes(1024) + bytes.fromhex('e2e1f5e0') + bytes(124))
            self.assertTrue(inspect_vendor(p)['magic_verified'])
    def test_previous_vendor_disallowed(self):
        self.assertNotEqual(OLDER_VENDOR, VENDOR['sha256'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--boot', type=Path)
    p.add_argument('--vendor', type=Path)
    p.add_argument('--selftest', action='store_true')
    args = p.parse_args()
    if args.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestGuard)).wasSuccessful() else 1
    if not args.boot or not args.vendor:
        p.error('--boot and --vendor required together')
    try:
        result = verify_pair(args.boot, args.vendor)
    except (OSError, ValueError, struct.error) as e:
        p.exit(1, f'R41 refused: {e}\n')
    print(json.dumps(result, indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
