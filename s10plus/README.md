# ALice S10+ vendor reconstruction

Target SM-G975F / beyond2lte (vendor property beyond2) / Exynos 9820.
Vendor SDK/VNDK 31, firmware G975FXXSGHWC1.

## Source and status

The canonical input is the supplied TWRP-style TAR vendor.erofs.win, not a raw image.
SHA256: ae73cec04470a755c6cb4fb0861ad6b84424bc362aa09de0fc6377e8a39c1ef6.
Size 1144602112 bytes; 1538 files, 188 symlinks, 94 directories.
All 1820 entries include RHT.security.selinux.
The uploaded split archive was incomplete/inconsistent; verify your original TAR against the hash before import. Do not substitute another vendor.

The tool and provenance are committed. Binary vendor tree and manifest are not yet in Git. No physical build or boot has been verified. Original root metadata, raw filesystem superblock and AVB metadata are absent from TAR. No claim of byte-identical reconstruction.

## Import and publish the full editable tree

On Linux with Python 3.11+, Git, and the original archive:

```sh
git clone -b work/s10plus-vendor-reconstruction-20261216 https://github.com/HaloT455/Vendor-45-.git ALice-S10Plus
cd ALice-S10Plus
# Extract the complete original archive using 7z if needed.
sha256sum /path/to/vendor.erofs.win
python3 s10plus/vendor_tool.py import /path/to/vendor.erofs.win
python3 s10plus/vendor_tool.py verify
git add s10plus/vendor s10plus/manifest.json
git commit -m "Import pinned Galaxy S10+ vendor binary baseline"
git push origin work/s10plus-vendor-reconstruction-20261216
```

Git stores the regular files and symlinks; manifest stores Android UID/GID/mode/mtime and SELinux labels. The largest observed regular file is below GitHub's 100 MiB/file limit. Keep an immutable reference commit before changes. Never treat the checked-out host permission bits as Android metadata.

## Build an image

The source fstab.exynos9820 declares /vendor ext4 despite the backup filename. Confirm the currently booted filesystem, active boot ramdisk fstab, kernel EROFS support and actual partition size on your device before choosing EROFS. Read-only checks (root where required):

```sh
adb shell 'mount | grep " /vendor "'
adb shell su -c 'blockdev --getsize64 /dev/block/by-name/vendor'
```

Install erofs-utils 1.8.6. Use the real partition size, not a guessed value:

```sh
python3 s10plus/vendor_tool.py build --confirm-erofs --partition-bytes ACTUAL_BYTES
```

Output s10plus/out/vendor.img and vendor.report.json. The builder checks all paths, file hashes and symlinks after extraction; on-image UID/GID/modes/xattrs are not independently verified yet. Output is raw unsigned EROFS. Do not flash until mount compatibility, metadata and size are checked. EXT4 generation is not implemented.

For intentional file-content changes use --allow-changes for verify/build. Path, symlink or Android metadata changes require explicit manifest updates. Keep native Samsung HAL and RIL blobs unless a specific bug and compatible replacement are verified.

## Open source references (not drop-in firmware)

- https://github.com/LineageOS/android_device_samsung_exynos9820-common/tree/lineage-19.1
- https://github.com/TheMuppets/proprietary_vendor_samsung_beyond2lte
- https://github.com/HaloT455/android_kernel_samsung_exynos9820

These are references, not recovered Samsung HAL C/C++ source. S8+ is untouched.
