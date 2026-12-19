# ALICE V8 / S8 Plus — R39 camera evidence and paired-branch CI

## Device / source selection
- **Target hardware:** Samsung Galaxy S8 Plus `dream2lte`, Exynos 8895.
- **Kernel repository:** `HaloT455/dream2lte-45`, reference `work/a17-ui9-r2-paired-20261216`.
- **Vendor repository:** `HaloT455/Vendor-45-`, reference `work/a17-ui9-r2-paired-20261216`.
- **Do not use:** `Vendor-55` (S10 Plus project), Exynos 9820 kernels or Samsung S9 Exynos 9810 patches.
- This vendor tree is a *reconstructed binary filesystem*, not HAL source code.

## Observed on the LIVE A17 ROM (R37 capture, 19 December 2026)
The R37 camera metadata watch reported:
- `android.control.afTrigger=[START]` requested at timestamp `173219670432817 ns` (frame 66).
- `android.control.afState=[FOCUSED_LOCKED]` returned at `173219753719317 ns` (frame 65), **83.2865 ms** later.
- First observed non-preview output-stream request, stream ID 2, at `173224741761891 ns` (frame 192), **5071.3291 ms** after trigger.
- Samsung Camera log recorded `Blocking request timeout! : WAIT_AE_AF_TRIGGER_STATE_CHANGED` and `afterExecute ... (5102)` at 15:49:14.538.

**Interpretation:** A real AF locked state was visible to CameraService before the eventual non-preview capture. That contradicts the simple claim that the physical AF motor took five seconds. It does not prove that the vendor HAL, partial result handling, Camera2, or the app callback was at fault. Frame 65/66 ordering is as recorded and must not be silently rewritten.

## Important generation mismatch
The paired vendor branch has `source/newdat-unified/inputs.json` naming **One UI 8 / Android 16**, and `tools/check_newdat_contract.py` still expects an SDK 36 camera-feature overlay. The live ALICE V8 system is **Android 17 (SDK 37)**. Existing R39 CI can reconstruct the prior vendor baseline for offline comparison **only**; it is not a repaired or compatibility-validated image.

## What R39 actually changes
- Adds a deterministic, read-only AF/AE timing parser and self-tests.
- Adds a GitHub Actions pipeline to check those tests and regenerate the pinned vendor baseline with original camera binaries unchanged.
- Does not modify camera HAL, Camera2, system APK, kernel, boot image, ramdisk, DTBO, thermal, CPU OC, charging, radio, TEE, iris/fingerprint or SELinux.
- Explicitly labels any generated image `UNTESTED` and **NOT FLASH READY**.

## Before an actual fix can be certified
The precise callback/result consumed by Samsung Camera must be traced, and a change must show the 5102 wait disappearing without breaking touch focus, zoom 2/4/8x, video, flash or SELinux Enforcing. The camera app's original signature should be preserved. Current reports cannot establish physical correctness, and no blind HAL metadata injection or arbitrary timeout shortening is acceptable.
