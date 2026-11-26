# ALice S8+ Exynos8895 — new.dat vendor integration

Target: One UI 8 / Android 16. Work branch: `work/s8plus-newdat-unified-20261126`.

The target starts from the real `vendor.new.dat.br` and transfer list recorded in
`source/newdat-unified/inputs.json`, not from the Test7 image. The decoded source
partition is 629,145,600 bytes, EROFS, SHA256
`70d580771c738320e06271e169f6777b2464eaada8626484cf42997dc71ed923`.
The original `baseline/test7` and its vendor tree remain the immutable binary
reference used to reconstruct the target through checksum-pinned file deltas.

## Reviewed changes

- Preserve 1,108 original base files byte-for-byte, including all native camera,
  light-service, RIL/modem, Wi-Fi, graphics, media and security binaries.
- Add the Test7 camera feature XML and its init mount, scoped to dream2lte and
  SDK 36. Retain the existing camera wrapper and its original 32/64-bit delegate
  blobs; their underlying camera libraries already match Test7.
- Bring over LED sysfs ownership/mode commands for `led_pattern` and `led_blink`.
- Add the supplied GPIO keylayout; key 703 matches the WINK key in the EGO DTB.
- Set `/vendor/etc/init` to 0755 in the image metadata.
- Match the vendor zram fstab to the EGO ramdisk: 3,435,970,560 bytes, four streams.
- Keep the new.dat radio properties and blobs. Dual SIM changes are deferred.

The complete path/metadata plan is `source/newdat-unified/merge-plan.json`.
There are 1,382 resulting entries, including 1,113 regular files.

## Reproduce

Install `xdelta3`, Python 3, `binutils` and `dpkg-dev`, then run:

```bash
python3 tools/setup_erofs.py
git worktree add --detach test7-reference d5748652ddf1eb4cdc18d2f51cbbde8f6fd16170
python3 tools/reconstruct_newdat_vendor.py --reference test7-reference/vendor --output out/newdat-tree
python3 tools/check_newdat_contract.py --tree out/newdat-tree
python3 tools/build_vendor.py --source-tree out/newdat-tree --manifest source/newdat-unified/manifest.json --output out/ALice_vendor.img
```

The `ALice new.dat base - verified vendor image` CI runs these checks and builds
the real image. Reconstruction validates every part, reference file and target
file checksum. The builder then re-extracts the image and verifies all file data,
symlinks, UID/GID, modes, timestamps, link counts and SELinux xattrs against the
target manifest. EROFS UUID, build time, block size and feature bits follow the
new.dat base. The output is a raw unsigned EROFS image; stale input AVB metadata
is not copied to changed firmware.

`source/boot` holds checksum-pinned ZIP parts of the actual supplied EGO boot,
not a generated ramdisk/header. The paired kernel CI uses that exact input.

This is offline build and filesystem verification. Physical boot, camera
capture/recording, LED notifications and userspace LMKD behavior require device
testing; a passing CI does not establish those runtime outcomes.
