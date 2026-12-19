#!/usr/bin/env python3
"""Read-only R41 image intake, filesystem extraction and camera evidence.
No HAL execution, patched image, or flash operation.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from alice_r41_verify_pair import BOOT, VENDOR, digest, verify_pair

SYMBOL_PATTERN = re.compile(
    r'm_pushPartialResult|processCaptureResult|processResult|sendPartial|'
    r'update.*(?:Af|Ae|AF|AE)|notify.*(?:Af|Ae|AF|AE)|'
    r'get.*(?:Af|Ae)(?:State|Trigger)|partialResultCount', re.I)
CAMERA_PATH = re.compile(r'camera|exynos.*(?:fimc|is)|camx', re.I)
GRAPHICS_PATH = re.compile(r'(^|/)(egl|hwcomposer|gralloc|libGLES|libEGL|libMali)|mali|composer|mapper|allocator', re.I)


def unpack_exact(archive, work, specs=(BOOT, VENDOR)):
    expected = {x['filename']: x for x in specs}
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) != len(expected) or {x.filename for x in members} != set(expected):
            raise ValueError('ZIP must contain exactly bootold.img and vendor.img at root')
        for entry in members:
            spec = expected[entry.filename]
            mode = entry.external_attr >> 16
            if stat.S_IFMT(mode) not in (0, stat.S_IFREG) or entry.is_dir() or entry.file_size != spec['bytes']:
                raise ValueError('ZIP entry size/type mismatch: ' + entry.filename)
            dest = work / entry.filename
            h = hashlib.sha256()
            count = 0
            with z.open(entry) as src, dest.open('xb') as out:
                while chunk := src.read(1024*1024):
                    count += len(chunk)
                    if count > spec['bytes']:
                        raise ValueError('Uncompressed input exceeds pinned size')
                    h.update(chunk)
                    out.write(chunk)
            if count != spec['bytes'] or h.hexdigest() != spec['sha256']:
                raise ValueError('ZIP entry SHA-256 mismatch: ' + entry.filename)
    return work / specs[0]['filename'], work / specs[1]['filename']


def run_tool(argv, output, required=True, timeout=180):
    with output.open('w', encoding='utf-8') as f:
        try:
            p = subprocess.run([str(x) for x in argv], stdout=f, stderr=subprocess.STDOUT,
                               timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as ex:
            f.write(str(ex) + '\n')
            if required:
                raise
            return False
    if p.returncode != 0 and required:
        raise RuntimeError(f'{Path(argv[0]).name} failed; see {output.name}')
    return p.returncode == 0


def inspect_kernel(boot_path, pair, out):
    segment = pair['boot']['components']['kernel']
    with boot_path.open('rb') as f:
        f.seek(segment['offset'])
        kernel = f.read(segment['bytes'])
    banners = sorted(set(x.decode('ascii', 'replace') for x in
                         re.findall(rb'Linux version [\x20-\x7e]{1,300}', kernel)))[:10]
    report = {'linux_version_candidates': banners, 'ikconfig_found': False}
    start = kernel.find(b'IKCFG_ST')
    if start >= 0:
        end = kernel.find(b'IKCFG_ED', start + 8)
        if end >= 0:
            import io
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(kernel[start+8:end])) as f:
                    cfg = f.read(4*1024*1024 + 1)
                if len(cfg) <= 4*1024*1024 and b'CONFIG_' in cfg:
                    (out / 'kernel.config').write_bytes(cfg)
                    report['ikconfig_found'] = True
                    report['ikconfig_sha256'] = hashlib.sha256(cfg).hexdigest()
            except (OSError, EOFError):
                pass
    (out / 'kernel-evidence.json').write_text(json.dumps(report, indent=2) + '\n')


def inventory(root, out, objdump):
    camera = []
    inventory = []
    elf_dir = out / 'camera-elf'
    elf_dir.mkdir()
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            inventory.append({'path': rel, 'type': 'symlink', 'target': os.readlink(p)})
            continue
        if not p.is_file():
            continue
        st = p.stat()
        record = {'path': rel, 'bytes': st.st_size, 'sha256': digest(p)}
        if CAMERA_PATH.search(rel):
            record['category'] = 'camera'
            camera.append(record)
        elif GRAPHICS_PATH.search(rel):
            record['category'] = 'graphics'
        inventory.append(record)
        if record.get('category') != 'camera' or not p.name.endswith('.so'):
            continue
        with p.open('rb') as f:
            if f.read(4) != b'\x7fELF':
                continue
        name = hashlib.sha256(rel.encode()).hexdigest()[:12] + '-' + p.name
        dst = elf_dir / (name + '.txt')
        ok = run_tool(['readelf', '-W', '-h', '-d', '-s', '-n', p], dst, required=False)
        record['elf_report'] = 'camera-elf/' + dst.name
        record['elf_report_ok'] = ok
        if ok and objdump:
            symbols = set()
            for line in dst.read_text(errors='replace').splitlines():
                fields = line.split()
                if (len(fields) >= 8 and fields[3] == 'FUNC' and fields[6] != 'UND'
                    and SYMBOL_PATTERN.search(fields[7])):
                    symbols.add(fields[7].split('@', 1)[0])
            for idx, symbol in enumerate(sorted(symbols)[:20]):
                dis = elf_dir / (name + f'.{idx}.asm')
                run_tool([objdump, '--disassemble-symbols=' + symbol, '--demangle', p], dis, required=False)
    (out / 'vendor-file-hashes.json').write_text(json.dumps(inventory, indent=2) + '\n')
    (out / 'camera-file-hashes.json').write_text(json.dumps(camera, indent=2) + '\n')
    return len(inventory), len(camera)


def audit(archive, output, fsck, dump, objdump):
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='alice-r41-') as td:
        work = Path(td)
        boot, vendor = unpack_exact(archive, work)
        pair = verify_pair(boot, vendor)
        (output / 'pair-report.json').write_text(json.dumps(pair, indent=2) + '\n')
        inspect_kernel(boot, pair, output)
        run_tool([dump, '-s', vendor], output / 'erofs-superblock.txt')
        extract = work / 'vendor-tree'
        extract.mkdir()
        run_tool([fsck, '--extract=' + str(extract), vendor],
                 output / 'erofs-extract.txt', timeout=900)
        count, cameras = inventory(extract, output, objdump)
        if not count or not cameras:
            raise ValueError('No camera-containing vendor tree extracted')
        summary = {'status': 'BASELINE_EXTRACTED_READ_ONLY', 'files_and_links': count,
                   'camera_files': cameras, 'patch_applied': False,
                   'boot_rebuilt': False, 'vendor_rebuilt': False,
                   'source_equivalence_verified': False, 'flash_ready': False}
        (output / 'audit-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        print(json.dumps(summary, indent=2))


class TestIntake(unittest.TestCase):
    def test_good_zip_and_reject_wrong_entry(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            specs = tuple(dict(filename=n, bytes=len(b), sha256=hashlib.sha256(b).hexdigest())
                          for n,b in [('bootold.img',b'abc'),('vendor.img',b'def')])
            archive = root/'x.zip'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('bootold.img',b'abc'); z.writestr('vendor.img',b'def')
            work = root/'good'; work.mkdir()
            a,b = unpack_exact(archive,work,specs)
            self.assertEqual((a.read_bytes(),b.read_bytes()),(b'abc',b'def'))
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('bootold.img',b'abc'); z.writestr('vendor.img',b'bad')
            work = root/'bad'; work.mkdir()
            with self.assertRaises(ValueError): unpack_exact(archive,work,specs)
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('../bootold.img',b'abc'); z.writestr('vendor.img',b'def')
            with self.assertRaises(ValueError): unpack_exact(archive,work,specs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--zip', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--fsck', default='fsck.erofs')
    p.add_argument('--dump', default='dump.erofs')
    p.add_argument('--objdump', default=shutil.which('llvm-objdump'))
    p.add_argument('--selftest', action='store_true')
    a = p.parse_args()
    if a.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestIntake)).wasSuccessful() else 1
    if not a.zip or not a.output:
        p.error('--zip and --output required')
    audit(a.zip, a.output, a.fsck, a.dump, a.objdump)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
