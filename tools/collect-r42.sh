#!/usr/bin/env bash
# Manual controlled A/B; does not change settings, flash, stop apps or clear logs.
set -euo pipefail
label=${1:-}
case "$label" in R41|R42A) ;; *) echo "Usage: bash collect-r42.sh R41|R42A [seconds]"; exit 2;; esac
seconds=${2:-30}
[[ "$seconds" =~ ^[0-9]+$ ]] && (( seconds >= 15 && seconds <= 90 )) || exit 2
out="ALICE-$label-$(date +%Y%m%d-%H%M%S)"
pkg=com.sec.android.app.launcher
adb get-state | grep -qx device
mkdir "$out"
adb shell getprop ro.product.device > "$out/device.txt"
adb shell uname -r >> "$out/device.txt"
adb shell getenforce >> "$out/device.txt"
grep -q dream2lte "$out/device.txt" || echo "Device name may be spoofed; confirm this is S8+."
grep -q Enforcing "$out/device.txt" || { echo "SELinux must be Enforcing"; exit 3; }
snapshot() {
  local phase="$1"
  {
    for key in debug.sf.disable_backpressure debug.sf.enable_gl_backpressure debug.sf.auto_latch_unsignaled debug.sf.use_phase_offsets_as_durations ro.surface_flinger.vsync_event_phase_offset_ns; do
      printf '%s=' "$key"
      adb shell getprop "$key"
    done
    adb shell dumpsys thermalservice | grep -Ei 'status|temperature' || true
    adb shell cat /proc/meminfo | grep -Ei 'MemAvailable|SwapTotal|SwapFree' || true
    adb shell cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io || true
    adb shell dumpsys cpuinfo | head -35 || true
    adb shell dumpsys SurfaceFlinger | grep -Ei 'missed.*frame|frame.*missed|app phase|SF phase|app duration|SF duration|backpressure|active mode|client composition' | head -70 || true
  } > "$out/$phase.txt" 2>&1
  adb shell 'su -c sh' > "$out/gpu-$phase.txt" 2>&1 <<'EOF' || true
for f in /sys/kernel/gpu/gpu_freq_table /sys/kernel/gpu/gpu_min_clock /sys/kernel/gpu/gpu_max_clock /sys/kernel/gpu/gpu_clock /sys/kernel/gpu/gpu_busy /sys/devices/platform/13900000.mali/dvfs_time_in_state /sys/devices/platform/13900000.mali/dvfs_table /sys/devices/platform/13900000.mali/clock /sys/devices/platform/13900000.mali/utilization; do
    if [ -r "$f" ]; then echo "=== $f"; cat "$f"; fi
done
for p in /sys/devices/system/cpu/cpufreq/policy*; do
    for f in scaling_governor scaling_cur_freq stats/time_in_state; do
        if [ -r "$p/$f" ]; then echo "=== $p/$f"; cat "$p/$f"; fi
    done
done
EOF
}
echo "Close DevCheck, wait for phone to cool, use the same brightness and resolution each run."
echo "Open home screen. After START, repeat the same swipe/recents gestures for $seconds seconds."
read -r -p "Press Enter when ready. " _
snapshot before
adb shell dumpsys gfxinfo "$pkg" reset > /dev/null
echo "START"
sleep "$seconds"
echo "STOP"
adb shell dumpsys gfxinfo "$pkg" > "$out/frames.txt"
snapshot after
grep -E 'Total frames rendered|Janky frames:|percentile:|gpu percentile:' "$out/frames.txt" || true
tar -czf "$out.tar.gz" "$out"
echo "Review $out and send $out.tar.gz. No raw logcat or screenshots collected."
