# ALICE NEXUS NX02 — frozen vendor contract
Target: Galaxy S8+ dream2lte / Exynos8895. The tested NX01 private release
nexus-nx01-exact-50658880244 contains the exact R42A vendor, SHA-256
29fe3a437f42dd430c3d722f6e97c717b4eb263782994e90ddbf558bb5ce09bc,
474431488 bytes. Do not reconstruct from older vendor source dumps. Preserve
all Camera HAL binaries, frame pacing, TEE, SELinux and power HAL unchanged.
The NX02 build publishes this exact vendor paired with a freshly compiled
kernel. This branch is a source-side preservation/measurement contract, not
a claim that older source trees reproduce that binary.

The older source tree's wifi_brcm.rc writes .logtrace.info=1; the NX01
BCM4361 build path uses DHD_EXPORT_CNTL_FILE, where firmware logtrace is
controlled by /sys/wifi/logtrace instead of that file. Changing only the rc
file would not address the actual default. The NX02 kernel changes the
default from 1 to 0, retains the original opt-in and functional Wi-Fi events.
The policy is a controlled experiment, not a proven fix for periodic OOB IRQ.
No RC or proprietary binary changes. No new wakelock blockers or disabling
wakeup events. No change to AF/AE, RAM management or thermal limits.

Use tools/collect-nx02.sh before/after across the same >=60 min screen-off
workload; compare wakeup handshake counters, battery, elapsed time and
IRQ deltas. USB must be disconnected during the test. The new root-readable
sysfs node is a best-effort snapshot, not a suspend-control mechanism.
The snapshot itself wakes the device; it is not a continuous trace.
Keep NX01 boot and vendor for manual rollback. No automatic flashing.
