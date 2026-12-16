# Verified current S8+ vendor intake, 2026-12-16

Supersedes the incomplete Brotli input described in earlier R2 integration notes.
The user supplied two Zstandard parts and a complete Zstandard file. Local
SHA-256 of both parts matches the user, the concatenation equals the complete
compressed file, and decoding succeeds.

Raw image: 629145600 bytes
SHA256: 9eba0e98418de6619e0075a08c0325653d2339dc5b220461a88af2b1d8492a20
Zstd: 373086571 bytes
SHA256: ee89526c88fd6df5953a1bb851739d9f5f238db9ee8d6305f04ceb526b5e6700
Part 00: 186543286 bytes, 8620a1143e993c318677628fb1eae884fd7e51fb04ca033543f7a30464d44db4
Part 01: 186543285 bytes, 3ab4f32e4c0dd3ac854b9e2a8db5224828a9fd53b7f6a7af686af2509d597525

Direct read-only EROFS directory/inode inventory: 1376 entries (1110 regular
files, 187 symlinks, 79 directories); 4096-byte blocks, 115984 filesystem
blocks. Full compressed-file extraction/fsck still pending on CI.
Do not confuse this raw hash with the November vendor base 70d58077.

Comparison against source/newdat-unified/manifest.json:
- etc/init has mode 000, old integrated manifest mode 0755.
- etc/init/lights-default-sec.rc is 146 bytes, exact old pre-merge hash
  e83fb7a55d9d5938c90d35ee8b67e3d4a518df1a4fd7ded49cd58ae43532ae0b.
- etc/init/alice-camera-test7.rc, etc/alice-test7/camera-feature.xml and
  usr/keylayout/gpio_keys.kl absent.
- Current vendor fstab 2405 bytes, SHA256
  5f4645b067e2f366991d9c2712c13986555119973930a801e8a71eab3593499b.
  Vendor mounts EROFS; zram 2684354560 bytes/8 streams.
- Current boot ramdisk fstab: zram 3435970560 bytes/4 streams.
- Current vendor etc/fstab.ramplus: 2147483648 bytes/auto_configure;
  init.ramplus.rc triggers swapon_all at sys.boot_completed=1.
  Resolve competing initialization by runtime evidence before changing.
- Current vendor policy version 33.0; vendor_sepolicy.cil 1732398 bytes
  vs prior 1732356. build.prop 6258 vs 6206. Content comparison pending.
- Existing graphics uses gralloc.exynos8895.so and hwcomposer.exynos8895.so
  (32/64-bit), allocator/mapper 2.0 and composer service 2.4. Do not
  blindly copy graphics blobs from other SoCs.
- Existing Samsung camera provider 4.0, health, power and thermal services;
  no .ko paths in the image. Presence does not prove hardware operation.
- Native policy, GPU/camera/radio/TEE and other compressed payload contents
  are not yet compared byte for byte.

CI must obtain the exact new input from an authorized private asset.
The chat attachment is not automatically an Actions runner input. The
preflight workflow validates and inspects it; it never publishes raw firmware
or asserts Android 17 runtime compatibility. Actual SYSTEM policy/VINTF and
native secilc validation remain blockers for the final paired build.
