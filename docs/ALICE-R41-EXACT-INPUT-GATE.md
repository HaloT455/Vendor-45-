# ALICE V8 R41 — exact inputs, camera evidence, export gate

Target: Galaxy S8 Plus **dream2lte / Exynos 8895**, Vendor-45 only.
Do not import S10 Plus Vendor-55 or rebuild the Android 16 Test7 vendor
as if it were the user's running Android 17/One UI 9 vendor.

## Input identity

`docs/alice-r41-input-manifest.json` records the most recently inspected
pair. The current recorded vendor is **474431488 bytes**, hash
`82000109ffc275bea1ee1479b086948c3cd4e1b32bf8831e352772d50df38cee`.
An earlier vendor was 288538624 bytes with hash
`f7a116f5e20133edcffa2d07cc261de6fecac906c577100f7e9dc5292c63ff31`.
They are not interchangeable. The owner must confirm which is the
physically boot-tested vendor. The image bytes are not in either repo.
Do not commit or publicly distribute the proprietary raw vendor image.

On the owner's workstation, use the originals without modifying them:

```sh
sha256sum /path/to/bootold.img /path/to/vendor.img
python3 tools/alice_r41_verify_pair.py --boot /path/to/bootold.img --vendor /path/to/vendor.img > r41-pair-report.json
```

A matching report establishes exact file identity and header/component
hashes only, not source equivalence or hardware fitness. The script
does not install, mount, extract, repack, or change image data.
The original images must be retained separately for rollback.

## Camera evidence

Prior R37 watch: AF START requested frame 66, FOCUSED_LOCKED observed
frame 65 about 83 ms later, non-preview stream request about 5071 ms later.
RequestQueue 5102 WAIT_AE_AF_TRIGGER_STATE_CHANGED timed out. Frame
ordering prevents assuming the locked metadata corresponds to the
requested trigger; a partial vs total result delivery fault remains
a hypothesis. Do not fabricate AF/AE state or shorten the timeout.
The camera was reported fast in an earlier device test, but the exact
working modification has not been identified from the available evidence.

R40 was built from a different vendor and boot provenance. Its reported
SurfaceFlinger EGLConfig abort and recovery bootloop do not establish
a defect in the customer's original GPU driver. Preserve the known
working graphics stack, kernel configuration, DTB, OC policy, thermal,
charging, TEE, biometrics, radio and SELinux.

## CI scope

R41 exact-input guard runs regression tests and checks the manifest.
An Actions success in this workflow means only that the input guard passed;
it is **not a successful ROM build or camera fix**. No flash image is
emitted. In Vendor-45 the inherited Test7 workflow is excluded from
this branch. Older runs/artifacts remain unapproved.

Required before exporting a candidate: actual matching image bytes,
full EROFS extraction with original metadata, exact kernel-source
provenance, a demonstrated minimal camera-specific change, rollback
hashes and the device test matrix. No automatic flash.
