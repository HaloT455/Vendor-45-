#!/usr/bin/env python3
"""Import the pinned S10+ vendor TAR and rebuild an editable EROFS image."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile
from collections import Counter

ROOT = Path(__file__).resolve().parent
SOURCE_SHA = "ae73cec04470a755c6cb4fb0861ad6b84424bc362aa09de0fc6377e8a39c1ef6"
EXPECTED = {"file": 1538, "symlink": 188, "dir": 94}

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe(name):
    p = PurePosixPath(name.lstrip("/"))
    if not p.parts or ".." in p.parts:
        raise ValueError("invalid path: " + name)
    return p.as_posix()

def validate(entries):
    by = {e["path"]: e for e in entries}
    if len(by) != len(entries):
        raise ValueError("duplicate paths")
    for path, e in by.items():
        if safe(path) != path or e["type"] not in ("file", "dir", "symlink"):
            raise ValueError("unsupported path/type: " + path)
        for parent in PurePosixPath(path).parents:
            if str(parent) != "." and by.get(str(parent), {}).get("type") != "dir":
                raise ValueError("missing/non-directory parent: " + path)
    return by

def inventory(archive):
    entries = []
    with tarfile.open(archive, "r:*") as t:
        for m in t:
            kind = "file" if m.isfile() else "dir" if m.isdir() else "symlink" if m.issym() else "unsupported"
            e = dict(path=safe(m.name), type=kind, mode=m.mode, uid=m.uid,
                     gid=m.gid, mtime=m.mtime, selinux=m.pax_headers.get("RHT.security.selinux") or m.pax_headers.get("SCHILY.xattr.security.selinux"))
            if not e["selinux"]:
                raise ValueError("missing SELinux label: " + e["path"])
            if kind == "file":
                with t.extractfile(m) as f:
                    e.update(size=m.size, sha256=hashlib.file_digest(f,"sha256").hexdigest())
            elif kind == "symlink":
                e["target"] = m.linkname
            entries.append(e)
    validate(entries)
    return entries

def import_backup(archive, tree, manifest):
    if digest(archive) != SOURCE_SHA:
        raise ValueError("backup SHA256 differs from the received TAR")
    if tree.exists() or manifest.exists():
        raise FileExistsError("refusing to overwrite vendor tree or manifest")
    entries = inventory(archive)
    if Counter(e["type"] for e in entries) != EXPECTED:
        raise ValueError("unexpected inventory")
    tree.mkdir(parents=True)
    with tarfile.open(archive, "r:*") as t:
        members = {safe(m.name):m for m in t}
        for e in entries:
            if e["type"] == "dir":
                (tree/e["path"]).mkdir(parents=True, exist_ok=True)
        for e in entries:
            p = tree/e["path"]
            if e["type"] == "file":
                with t.extractfile(members[e["path"]]) as src, p.open("xb") as dst:
                    shutil.copyfileobj(src,dst)
                if digest(p) != e["sha256"]:
                    raise ValueError("import mismatch: "+e["path"])
                p.chmod(0o755 if e["mode"] & 0o111 else 0o644)
        for e in entries:
            if e["type"] == "symlink":
                (tree/e["path"]).symlink_to(e["target"])
    manifest.write_text(json.dumps(entries, indent=2)+"\n")
    print("Imported",len(entries),"entries; pinned source SHA256",SOURCE_SHA)

def check(tree, entries, allow=False):
    by=validate(entries)
    actual={str((Path(d)/n).relative_to(tree)) for d,ds,fs in os.walk(tree,followlinks=False) for n in ds+fs}
    if actual != set(by):
        raise ValueError("path mismatch: "+str(actual ^ set(by)))
    changed=[]
    for path,e in by.items():
        p=tree/path
        if e["type"]=="file":
            if p.is_symlink() or not p.is_file():
                raise ValueError(path)
            if digest(p)!=e["sha256"]:
                changed.append(path)
        elif e["type"]=="dir":
            if p.is_symlink() or not p.is_dir():
                raise ValueError(path)
        elif not p.is_symlink() or os.readlink(p)!=e["target"]:
            raise ValueError(path)
    if changed and not allow:
        raise ValueError("changed files: "+str(changed))
    return changed

def pack(tree, entries, dest):
    # TAR lacks original root metadata; explicit reconstruction assumption.
    root=dict(path=".",type="dir",mode=0o755,uid=0,gid=0,mtime=0,selinux="u:object_r:vendor_file:s0")
    with tarfile.open(dest,"w",format=tarfile.PAX_FORMAT) as t:
        for e in [root]+sorted(entries,key=lambda e:(e["path"].count("/"),e["path"])):
            p=tree/e["path"]
            m=tarfile.TarInfo(e["path"])
            m.mode,m.uid,m.gid,m.mtime=e["mode"],e["uid"],e["gid"],e["mtime"]
            m.pax_headers["SCHILY.xattr.security.selinux"]=e["selinux"]
            if e["type"]=="dir":
                m.type=tarfile.DIRTYPE
            elif e["type"]=="symlink":
                m.type,m.linkname=tarfile.SYMTYPE,e["target"]
            else:
                m.size=p.stat().st_size
                with p.open("rb") as f:
                    t.addfile(m,f)
                continue
            t.addfile(m)

def build(args, entries):
    if not args.confirm_erofs:
        raise ValueError("Confirm active boot supports mounting /vendor as EROFS first")
    if args.partition_bytes <= 0:
        raise ValueError("partition size must be positive")
    output=args.output.resolve()
    if output.exists() or output.with_suffix(".report.json").exists():
        raise FileExistsError(output)
    changed=check(args.tree,entries,args.allow_changes)
    output.parent.mkdir(parents=True,exist_ok=True)
    version=subprocess.check_output(["mkfs.erofs","-V"],text=True,stderr=subprocess.STDOUT)
    if "1.8.6" not in version:
        raise ValueError("Use pinned erofs-utils 1.8.6: "+version)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        tmp=Path(temp)
        tar=tmp/"vendor.tar"
        img=tmp/"vendor.img"
        pack(args.tree,entries,tar)
        subprocess.run(["mkfs.erofs","--tar=f","-zlz4hc,level=12",str(img),str(tar)],check=True)
        if img.stat().st_size>args.partition_bytes:
            raise ValueError("image exceeds actual partition")
        extracted=tmp/"check"
        subprocess.run(["fsck.erofs","--no-preserve-owner","--no-preserve-perms","--extract="+str(extracted),str(img)],check=True)
        check(extracted,entries,True)
        for e in entries:
            if e["type"]=="file" and digest(extracted/e["path"])!=digest(args.tree/e["path"]):
                raise ValueError("rebuilt data mismatch: "+e["path"])
        report=dict(source_tar_sha256=SOURCE_SHA,entries=len(entries),changed_files=changed,
                    image_sha256=digest(img),image_bytes=img.stat().st_size,
                    partition_bytes=args.partition_bytes,content_verified=True,
                    on_image_metadata_verified=False,runtime_tested=False,unsigned=True)
        shutil.move(img,output)
        output.with_suffix(".report.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report,indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tree",type=Path,default=ROOT/"vendor")
    p.add_argument("--manifest",type=Path,default=ROOT/"manifest.json")
    s=p.add_subparsers(dest="command",required=True)
    i=s.add_parser("import")
    i.add_argument("archive",type=Path)
    v=s.add_parser("verify")
    v.add_argument("--allow-changes",action="store_true")
    b=s.add_parser("build")
    b.add_argument("--output",type=Path,default=ROOT/"out/vendor.img")
    b.add_argument("--partition-bytes",type=int,required=True)
    b.add_argument("--allow-changes",action="store_true")
    b.add_argument("--confirm-erofs",action="store_true")
    a=p.parse_args()
    if a.command=="import":
        import_backup(a.archive,a.tree,a.manifest)
    else:
        entries=json.loads(a.manifest.read_text())
        if a.command=="verify":
            print(json.dumps({"entries":len(entries),"changed_files":check(a.tree,entries,a.allow_changes)}))
        else:
            build(a,entries)

if __name__=="__main__":
    main()
