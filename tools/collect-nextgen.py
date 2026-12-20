#!/usr/bin/env python3
"""Read-only A/B profiler for ALICE NextGen. No resets, root, setprop or flash.

Keep identical screen resolution/brightness, gestures, temperature and app load.
Use PSI cumulative stall time, reclaim/swap deltas and SF counters instead of
interpreting an empty gfxinfo histogram as a 4950 ms frame.
"""
import argparse
import json
import re
import subprocess
import time
import unittest
from pathlib import Path

SCRIPT = r"""
echo @@uptime; cat /proc/uptime
echo @@boot; getprop sys.boot_completed
echo @@kernel; uname -r
echo @@selinux; getenforce
echo @@memory; cat /proc/meminfo 2>/dev/null
echo @@vmstat; cat /proc/vmstat 2>/dev/null
echo @@psi_memory; cat /proc/pressure/memory 2>/dev/null
echo @@psi_cpu; cat /proc/pressure/cpu 2>/dev/null
echo @@psi_io; cat /proc/pressure/io 2>/dev/null
echo @@zram; cat /sys/block/zram0/mm_stat 2>/dev/null
echo @@lmk; getprop ro.lmk.use_psi; getprop ro.config.low_ram
echo @@pacing; getprop debug.sf.disable_backpressure; getprop debug.sf.enable_gl_backpressure
echo @@battery; dumpsys battery
echo @@sf_pid; pidof surfaceflinger
echo @@sf; dumpsys SurfaceFlinger
echo @@gfx; dumpsys gfxinfo com.sec.android.app.launcher
echo @@end
"""

def adb(*args):
    p = subprocess.run(["adb", *args], capture_output=True, text=True, timeout=45)
    if p.returncode:
        raise RuntimeError("ADB failed: " + p.stderr.strip())
    return p.stdout

def sections(raw):
    result = {}
    for part in re.split(r"^@@(?=[a-z_]+\s*$)", raw.replace("\r\n", "\n"), flags=re.M)[1:]:
        key, _, value = part.partition("\n")
        result[key.strip()] = value
    return result

def numbers(raw, key_pattern, sep):
    result = {}
    pattern = re.compile(r"^(" + key_pattern + r")" + sep + r"(\d+)", re.M)
    for key, value in pattern.findall(raw):
        result[key] = int(value)
    return result

def psi(raw):
    values = {}
    for line in raw.splitlines():
        m = re.fullmatch(r"(some|full)\s+.*\btotal=(\d+)\s*", line)
        if m:
            values[m[1]] = int(m[2])
    return values

def parse(raw):
    parts = sections(raw)
    if parts.get("boot", "").strip() != "1":
        raise RuntimeError("Device is not in fully booted Android (not TWRP).")
    uptime = float(parts["uptime"].split()[0])
    mem = numbers(parts.get("memory",""), r"MemTotal|MemAvailable|SwapTotal|SwapFree|AnonPages|Cached|SReclaimable", r":\s+")
    vm = numbers(parts.get("vmstat",""), r"(?:pswpin|pswpout|pgmajfault|pgscan_[a-z0-9_]+|pgsteal_[a-z0-9_]+|allocstall[a-z0-9_]*|workingset_refault[a-z0-9_]*)", r"\s+")
    sf = {k.strip(): int(v) for k,v in re.findall(
        r"^\s*(Total missed frame count|HWC missed frame count|GPU missed frame count|Total frame count):\s*(\d+)",
        parts.get("sf",""), re.M)}
    gfx = parts.get("gfx","")
    pid = re.search(r"Graphics info for pid (\d+) \[com.sec.android.app.launcher\]",gfx)
    frames = re.search(r"Total frames rendered:\s*(\d+)",gfx)
    jank = re.search(r"Janky frames:\s*(\d+)",gfx)
    start = re.search(r"Stats since:\s*(\d+)ns",gfx)
    zram = parts.get("zram","").split()
    z = dict(zip(("orig_data_bytes","compr_data_bytes","mem_used_bytes"),
                 map(int,zram[:3]))) if len(zram)>=3 and all(x.isdecimal() for x in zram[:3]) else {}
    bat = numbers(parts.get("battery",""), r"\s*(?:level|temperature|status)", r":\s+")
    bat = {k.strip():v for k,v in bat.items()}
    return {"uptime_s":uptime,"kernel":parts.get("kernel","").strip(),
            "selinux":parts.get("selinux","").strip(),"mem_kib":mem,"vmstat":vm,
            "psi_us":{k:psi(parts.get("psi_"+k,"")) for k in ("memory","cpu","io")},
            "zram":z,"lmk_props":parts.get("lmk","").splitlines(),
            "pacing_props":parts.get("pacing","").splitlines(),"battery":bat,
            "sf_pid":parts.get("sf_pid","").strip(),"sf":sf,
            "launcher":{"pid":int(pid[1]) if pid else None,
                        "stats_since_ns":int(start[1]) if start else None,
                        "frames":int(frames[1]) if frames else None,
                        "jank":int(jank[1]) if jank else None}}

def delta(a,b):
    return {k:b[k]-a[k] for k in a.keys() & b.keys()
            if a[k] is not None and b[k] is not None and b[k]>=a[k]}

def compare(before,after):
    seconds=after["uptime_s"]-before["uptime_s"]
    if seconds<=0 or before["kernel"]!=after["kernel"]:
        raise ValueError("Reboot or kernel changed during measurement")
    result={"device_elapsed_s":round(seconds,3),
            "psi_stall_percent":{},"vmstat_delta":delta(before["vmstat"],after["vmstat"])}
    for k in ("memory","cpu","io"):
        d=delta(before["psi_us"][k],after["psi_us"][k])
        # Discard reset/physically impossible counters rather than claiming 0.
        result["psi_stall_percent"][k]={name:round(value/(seconds*10000),3)
                 for name,value in d.items() if value<=seconds*1000000*1.02}
    sf=delta(before["sf"],after["sf"]) if before["sf_pid"] and before["sf_pid"]==after["sf_pid"] else {}
    result["surfaceflinger_delta"]=sf
    total=sf.get("Total frame count",0)
    missed=sf.get("Total missed frame count")
    result["surfaceflinger_miss_percent"]=round(100*missed/total,3) if total and missed is not None and missed<=total else None
    x,y=before["launcher"],after["launcher"]
    d=delta({k:x[k] for k in ("frames","jank")},{k:y[k] for k in ("frames","jank")}) if x["pid"] is not None and x["pid"]==y["pid"] and x["stats_since_ns"] is not None and x["stats_since_ns"]==y["stats_since_ns"] else {}
    result["launcher_delta"]=d
    result["launcher_jank_percent"]=round(100*d["jank"]/d["frames"],3) if d.get("frames",0)>0 and "jank" in d and d["jank"]<=d["frames"] else None
    return result

class Test(unittest.TestCase):
    def test_missing_and_zero(self):
        raw="@@uptime\n100.0 30\n@@boot\n1\n@@kernel\n4.4.302\n@@sf_pid\n12\n@@gfx\nGraphics info for pid 42 [com.sec.android.app.launcher]\nStats since: 1ns\nTotal frames rendered: 0\nJanky frames: 0\n99th percentile: 4950ms\n@@end\n"
        a=parse(raw); b=parse(raw.replace("100.0","120.0"))
        self.assertEqual(compare(a,b)["launcher_jank_percent"],None)
        self.assertEqual(compare(a,b)["psi_stall_percent"]["memory"],{})
        with self.assertRaises(RuntimeError): parse(raw.replace("@@boot\n1","@@boot\n"))

    def test_psi_deltas(self):
        raw="@@uptime\n100.0 50\n@@boot\n1\n@@kernel\n4.4.302\n@@psi_memory\nsome avg10=0.10 avg60=0.02 avg300=0.00 total=100000\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n@@vmstat\npswpin 5\npswpout 8\n@@sf_pid\n88\n@@sf\nTotal frame count: 100\nTotal missed frame count: 4\n@@end\n"
        a=parse(raw); b=parse(raw.replace("100.0","110.0").replace("total=100000","total=1100000").replace("pswpout 8","pswpout 28").replace("frame count: 100","frame count: 700").replace("frame count: 4","frame count: 34"))
        result=compare(a,b)
        self.assertEqual(result["psi_stall_percent"]["memory"]["some"],10.0)
        self.assertEqual(result["vmstat_delta"]["pswpout"],20)
        self.assertEqual(result["surfaceflinger_miss_percent"],5.0)
        b["sf_pid"]="89"
        self.assertIsNone(compare(a,b)["surfaceflinger_miss_percent"])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--label",default="R42A")
    p.add_argument("--seconds",type=int,default=30)
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    if args.selftest:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Test)).wasSuccessful() else 1
    if not 15<=args.seconds<=300 or not args.out:
        p.error("Require --out and --seconds from 15 to 300")
    if adb("get-state").strip()!="device":
        raise SystemExit("Boot Android normally before collecting.")
    print("Keep phone cool, close diagnostic apps, open Home. Same gestures each run.")
    input("Enter when ready: ")
    before=parse(adb("shell",SCRIPT))
    print("START",flush=True)
    time.sleep(args.seconds)
    print("STOP",flush=True)
    after=parse(adb("shell",SCRIPT))
    report={"label":args.label,"before":before,"after":after,"delta":compare(before,after)}
    with args.out.open("x") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    print(json.dumps(report["delta"],indent=2))
    print("Review the JSON before sharing. No raw logcat or personal screenshots.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
