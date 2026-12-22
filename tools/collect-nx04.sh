#!/usr/bin/env bash
# Non-invasive snapshots. Unplug USB between before and after.
set -euo pipefail
phase=${1:-}
dir=${2:-}
case "$phase" in before|after) ;; *) echo "Usage: $0 before|after REPORT_DIR" >&2; exit 2;; esac
[ -n "$dir" ] || exit 2
[ "$(timeout 8s adb get-state)" = device ] || { echo "Boot Android first (not TWRP)."; exit 1; }
[ "$(timeout 8s adb shell getprop sys.boot_completed | tr -d '\r')" = 1 ] || { echo "Wait until boot completed."; exit 1; }
mkdir -p -- "$dir"
out="$dir/$phase.txt"
[ ! -e "$out" ] || { echo "Snapshot already exists: $out"; exit 2; }
{
  date -Is
  echo '=== kernel / SELinux ==='
  timeout 8s adb shell cat /proc/sys/kernel/random/boot_id
  timeout 8s adb shell uname -r
  timeout 8s adb shell getenforce
  echo '=== uptime (elapsed, aggregate CPU idle) ==='
  timeout 8s adb shell cat /proc/uptime
  echo '=== charge ==='
  timeout 8s adb shell dumpsys battery | grep -Ei '(^[[:space:]]*(level|temperature|charge counter|voltage|status|health|AC powered|USB powered|Wireless powered):)' || true
  echo '=== battery aggregate ==='
  timeout 15s adb shell dumpsys batterystats | grep -Ei '^ *Time on battery:|^ *Time on battery screen off:|^ *Screen on:|^ *Screen off discharge:|^ *Deep Doze|^ *Total discharge:|^ *Screen off:|^ *Estimated power use' || true
  echo '=== suspend snapshot and selected counters (root) ==='
  timeout 15s adb shell 'su -c sh' <<'DEVICE' || echo 'Root snapshot unavailable or timed out'
echo '--- nexus_sleep_stats'
if [ -r /sys/power/nexus_sleep_stats ]; then
  cat /sys/power/nexus_sleep_stats
else
  echo 'unavailable'
fi
echo '--- last wake reason (read only)'
if [ -r /sys/kernel/wakeup_reasons/last_resume_reason ]; then cat /sys/kernel/wakeup_reasons/last_resume_reason; fi
echo '--- wifi logtrace policy'
for f in /sys/wifi/logtrace /data/vendor/conn/.logtrace.info; do
  if [ -r "$f" ]; then printf '%s=' "$f"; cat "$f"; fi
done
echo '--- CPU policy'
for p in /sys/devices/system/cpu/cpufreq/policy*; do
  [ -d "$p" ] || continue
  echo "$p"
  for f in scaling_governor scaling_cur_freq scaling_min_freq scaling_max_freq stats/time_in_state energy_aware/nexus_mode energy_aware/oc_status energy_aware/nexus_budget; do
    if [ -r "$p/$f" ]; then echo "$f"; cat "$p/$f"; fi
  done
done
echo '--- selected IRQ counters'
grep -Ei 'wlan|wifi|pcie|rtc|alarm|modem|cp2ap' /proc/interrupts || :
DEVICE
} > "$out"
echo "Saved: $out"
if [ "$phase" = before ]; then
  echo 'Unplug USB immediately; screen off for >=60 minutes, same network/settings, no charging.'
else
  [ -f "$dir/before.txt" ] || { echo 'Missing before.txt'; exit 1; }
  echo 'Review before.txt and after.txt, then send both (same boot_id required). No logcat, screenshots, reset or flash.'
fi
