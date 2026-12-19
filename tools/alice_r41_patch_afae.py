#!/usr/bin/env python3
"""R41 experimental camera-only partial metadata routing (ARM32).
Keep sensor state/algorithm and all other HAL callbacks unchanged.
Never applies to an APK, kernel, 64-bit HAL, or a different library.
"""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import unittest
from pathlib import Path

ORIGINAL = "54a410bfbf94455668fbd5a8f286ad08d330a5555ae676f35d8b903f8132966b"
# R7 is 0x10007 (AF_MODE). The old slots look up legacy int32 IDs but
# invoke the uint8 CameraMetadata::update overload. Modern core2 instead
# needs the actual byte-valued AF_TRIGGER and AE_MODE.
# Keep all five original AF/AWB mode and AE/AF/AWB state copies.
PATCH = (
    (0x7bfd8, "07f11a04", "07f10204", "AF_TRIGGER_ID -> AF_TRIGGER"),
    (0x7c006, "07f11704", "a7f10404", "AE_PRECAPTURE_ID -> AE_MODE"),
)
def digest(b):
    return hashlib.sha256(b).hexdigest()

def map_exec(b, va, size):
    assert b[:7] == b'\x7fELF\x01\x01\x01', "expected ELF32 little-endian"
    assert struct.unpack_from('<H', b, 18)[0] == 40, "expected ARM"
    phoff = struct.unpack_from('<I', b, 28)[0]
    es, n = struct.unpack_from('<HH', b, 42)
    assert es == 32 and n > 0 and phoff + es*n <= len(b)
    matches = []
    for i in range(n):
        typ, off, vaddr, _, filesz, memsz, flags, _ = struct.unpack_from('<8I', b, phoff+i*es)
        if typ == 1 and flags & 1 and vaddr <= va and va+size <= vaddr+filesz:
            pos = off + va-vaddr
            assert pos+size <= len(b)
            matches.append(pos)
    assert len(matches) == 1, "address not uniquely mapped executable file bytes"
    return matches[0]

def patch(b):
    assert digest(b) == ORIGINAL, "not the exact R41 32-bit library"
    out = bytearray(b)
    records = []
    for addr, oldhex, newhex, reason in PATCH:
        old, new = bytes.fromhex(oldhex), bytes.fromhex(newhex)
        pos = map_exec(b, addr, len(old))
        assert b[pos:pos+len(old)] == old, "opcode mismatch"
        out[pos:pos+len(new)] = new
        records.append(dict(va=hex(addr), offset=hex(pos), old=oldhex, new=newhex, reason=reason))
    expected = {int(x['offset'],16)+i for x in records for i,(a,c) in enumerate(zip(bytes.fromhex(x['old']),bytes.fromhex(x['new']))) if a != c}
    assert len(out)==len(b) and {i for i,(a,c) in enumerate(zip(b,out)) if a!=c} == expected
    return bytes(out), records

def disassemble(objdump, path):
    return subprocess.check_output([objdump,'-d','--triple=thumbv7a-linux-android','--demangle',
        '--start-address=0x7bec4','--stop-address=0x7c05c',str(path)],text=True)

def verify_asm(text, patched):
    # Confirm the function and exact instruction semantics, not merely file bytes.
    assert 'ExynosCamera3Request::get3AAResultMeta()' in text
    expected = ((0x7bfd8,'add.w','0x2'),(0x7c006,'sub.w','0x4')) if patched else (
        (0x7bfd8,'add.w','0x1a'),(0x7c006,'add.w','0x17'))
    for va, op, imm in expected:
        line = next((l for l in text.splitlines() if re.match(r'\s*'+format(va,'x')+':',l)), '')
        assert re.search(re.escape(op)+r'\s+r4,\s*r7,\s*#(?:'+imm+'|'+str(int(imm,16))+r')\b',line), line

class Tests(unittest.TestCase):
    def test_reject_wrong_hash(self):
        with self.assertRaises(AssertionError):
            patch(b'wrong')
    def test_mapping(self):
        b=bytearray(256); b[:7]=b'\x7fELF\x01\x01\x01'; struct.pack_into('<H',b,18,40)
        struct.pack_into('<I',b,28,52); struct.pack_into('<HH',b,42,32,1)
        struct.pack_into('<8I',b,52,1,128,0x1000,0,64,64,5,4)
        self.assertEqual(map_exec(b,0x1008,4),136)
        with self.assertRaises(AssertionError): map_exec(b,0x1040,4)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path); p.add_argument('--output',type=Path)
    p.add_argument('--report',type=Path); p.add_argument('--objdump',default='llvm-objdump')
    p.add_argument('--selftest',action='store_true')
    a=p.parse_args()
    if a.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if not(a.input and a.output and a.report): p.error('input, output and report required')
    assert a.input.resolve()!=a.output.resolve() and not a.output.exists()
    original=a.input.read_bytes()
    updated, records=patch(original)
    before=disassemble(a.objdump,a.input); verify_asm(before,False)
    a.output.write_bytes(updated)
    try:
        after=disassemble(a.objdump,a.output); verify_asm(after,True)
    except Exception:
        a.output.unlink()
        raise
    a.report.write_text(json.dumps(dict(status='EXPERIMENTAL_NOT_DEVICE_TESTED', input_sha256=digest(original),
        output_sha256=digest(updated),patch=records,af_ae_state_modified=False,boot_modified=False),indent=2)+'\n')
    a.report.with_suffix('.before.txt').write_text(before)
    a.report.with_suffix('.after.txt').write_text(after)
    print(a.report.read_text())
    return 0

if __name__=='__main__':
    raise SystemExit(main())
