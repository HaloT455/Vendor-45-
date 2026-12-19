#!/usr/bin/env python3
"""R39: correlate the Android camera watch output with Samsung Camera timeouts.

Read-only. This checks an observed AF/AE event sequence; it cannot identify
the faulty library, prove a workaround, or validate a flashable vendor image.
"""
import argparse
import json
import re
import unittest
from pathlib import Path

EVENT = re.compile(r"\bf(?P<frame>\d+):(?P<ns>\d+)ns:\s*(?P<kind>REQ|RES):(?P<body>.*)")
WAIT = "WAIT_AE_AF_TRIGGER_STATE_CHANGED"


def analyze(metadata, log):
    events = []
    for line in metadata.splitlines():
        match = EVENT.search(line)
        if match:
            events.append({
                "frame": int(match["frame"]),
                "ns": int(match["ns"]),
                "kind": match["kind"],
                "body": match["body"].strip(),
            })
    events.sort(key=lambda item: item["ns"])

    def first(predicate, after=None):
        return next((event for event in events
                     if (after is None or event["ns"] > after["ns"])
                     and predicate(event)), None)

    trigger = first(lambda e: e["kind"] == "REQ"
                    and "android.control.afTrigger: [START]" in e["body"])
    focused = first(lambda e: e["kind"] == "RES"
                    and "android.control.afState: [FOCUSED_LOCKED]" in e["body"],
                    trigger)
    capture = first(lambda e: e["kind"] == "REQ"
                    and "output stream ids:" in e["body"]
                    and any(value.strip() != "0" for value in
                            e["body"].split("output stream ids:", 1)[1].split(",")),
                    trigger)

    def elapsed(end):
        return round((end["ns"] - trigger["ns"]) / 1000000, 3) \
            if trigger and end else None

    timeouts = sum(WAIT in line and "Blocking request timeout!" in line
                   for line in log.splitlines())
    if not timeouts:
        # Vendor/app logs sometimes split request name and timeout on two lines.
        timeouts = min(log.count("Blocking request timeout!"), log.count(WAIT))

    return {
        "device": "Samsung Galaxy S8+ dream2lte / Exynos8895",
        "af_trigger_frame": trigger["frame"] if trigger else None,
        "focused_locked_frame": focused["frame"] if focused else None,
        "first_nonpreview_capture_frame": capture["frame"] if capture else None,
        "af_lock_after_trigger_ms": elapsed(focused),
        "capture_request_after_trigger_ms": elapsed(capture),
        "wait_ae_af_trigger_timeout_observations": timeouts,
        "af_lock_seen_before_capture": bool(focused and capture and
                                             focused["ns"] < capture["ns"]),
        "assessment": (
            "AF_LOCK_OBSERVED_BUT_APP_WAIT_TIMEOUT_REQUIRES_CALLBACK_TRACE"
            if focused and timeouts else "INSUFFICIENT_CORRELATION"
        ),
        "root_cause_confirmed": False,
        "vendor_patch_verified": False,
        "safe_to_flash": False,
        "note": "A metadata watch can omit unchanged values and does not identify "
                "which partial/total capture callback Samsung Camera consumed.",
    }


class TestContract(unittest.TestCase):
    metadata = """client f66:1000000000ns: REQ:android.control.afTrigger: [START]
client f65:1083300000ns: RES:android.control.afState: [FOCUSED_LOCKED]
client f192:6071300000ns: REQ: output stream ids: 2
"""
    log = "E RequestQueue: Blocking request timeout! : WAIT_AE_AF_TRIGGER_STATE_CHANGED"

    def test_real_af_does_not_imply_workaround(self):
        result = analyze(self.metadata, self.log)
        self.assertEqual(result["af_lock_after_trigger_ms"], 83.3)
        self.assertEqual(result["capture_request_after_trigger_ms"], 5071.3)
        self.assertEqual(result["wait_ae_af_trigger_timeout_observations"], 1)
        self.assertFalse(result["root_cause_confirmed"])
        self.assertFalse(result["safe_to_flash"])

    def test_missing_evidence_is_not_diagnosed(self):
        result = analyze("", self.log)
        self.assertEqual(result["assessment"], "INSUFFICIENT_CORRELATION")
        self.assertIsNone(result["af_lock_after_trigger_ms"])

    def test_no_timeout_cannot_claim_callback_fault(self):
        result = analyze(self.metadata, "")
        self.assertEqual(result["assessment"], "INSUFFICIENT_CORRELATION")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestContract)
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
        return
    if not args.metadata or not args.log:
        parser.error("Both --metadata and --log are required")
    report = analyze(
        args.metadata.read_text(errors="replace"),
        args.log.read_text(errors="replace"),
    )
    output = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
