# ALICE Aware NextGen NG02 — integration contract

Target: Galaxy S8+ dream2lte / Exynos8895, isolated work/alice-aware-nextgen.
Never use Vendor-55 or a Galaxy S10+ kernel with these images.

## Verified R42A baseline

Private compatibility audit run 50588546351 checked the original boot and
R42A vendor hashes, preserved R41 patched camera library and both R42A frame
pacing properties. Original boot's embedded IKCONFIG confirms PSI, memory
cgroups + swap, ZRAM with LZ4KD, SELinux, EROFS security and Energy Aware.
MGLRU is disabled in this specific working boot: its source remains present,
but enabling it requires independent stability evidence. Boot cmdline explicitly
sets both auto_oc and allow_oc to 0. No changes to charging, thermal control,
AF/AE, low memory killer strategy or vendor binary are part of NG02.

The exact vendor fstab specifies logical ZRAM capacity 3435970560 bytes
(approximately 3.2 GiB), not preallocated physical RAM. The baseline vendor
has no visible ro.lmk.* build.prop override; system/product may supply one.
Do not infer lmkd behavior from vendor alone, or change ZRAM size from its
logical capacity alone.

One legacy Hyper path references policy4/schedutil/freqvar_upscale_ratio.
Energy Aware does not expose a schedutil governor in this config. An orphan
mapping is not evidence of an active write or cause of lag. Do not invent a
replacement node or delete camera/thermal hints. Verify consumers and units.

## NG02 policy

Kernel branch: https://github.com/HaloT455/dream2lte-45/tree/work/alice-aware-nextgen
Source commit e13e9a6ffa78fda8f7c0320e9e8efe2b31339042.
The two functional changes bound peer sample age in both directions and
reconstruct expired idle history directly; a clock rollback resets the old
epoch. No new OPP, frequency floor, DTS power value or threshold changed.

The private build gate reuses the extracted original config, rejects any
configuration-symbol drift, requires exact kernel release and identical DTBH,
reuses original ramdisk/cmdline/footer, and pairs only with R42A vendor.
No claim of runtime bootability or exact historical source equivalence from
configuration and DTB alone. Do not replace originals.

## Pressure-guided stability evaluation

The Android userspace lmkd uses PSI events, swap utilization and refaults
rather than free RAM alone:
https://source.android.com/docs/core/perf/lmkd

A single observer avoids creating a second app-killing policy:
`python3 tools/collect-nextgen.py --label R42A --seconds 30 --out R42A.json`.
Run under matched workloads. Repeat after an independently verified candidate.
It reads counters only, never changes governor, system settings, lmkd or zram.
A missing permission is missing evidence, and zero frames are invalid as a
jank percentage. Compare memory full/some stalls, direct-reclaim and swap
deltas with actual surface frame counters. Retain raw result privately.

Next policy decisions depend on evidence:
- More refaults + direct reclaim + memory full stalls: isolate reclaim churn.
- High IO stalls with no memory pressure: isolate storage/IO path.
- High frame misses without memory/IO pressure: inspect CPU/GPU/display path.
- Battery duration: matched real-world duty-cycle and standby tests; no
  extrapolation from a single instantaneous current reading.

One-day battery is a device-test target, not a builder guarantee.
