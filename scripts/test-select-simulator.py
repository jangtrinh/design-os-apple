#!/usr/bin/env python3
"""Offline checks for simulator selection. Needs no Xcode."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = "com.apple.CoreSimulator.SimRuntime."
TYPE = "com.apple.CoreSimulator.SimDeviceType."
PIN = "DESIGN_OS_APPLE_SIMULATOR"
NATIVE_GATES = ("verify-gallery.sh", "verify-caloriecam.sh", "verify-layered-kit-preview.sh")


def environment(pin=None, **extra):
    """Return the current environment without settings that steer the native gates."""
    prefixes = ("DESIGN_OS_APPLE_", "CALORIECAM_", "LAYERED_KIT_")
    clean = {key: value for key, value in os.environ.items() if not key.startswith(prefixes)}
    return clean | ({} if pin is None else {PIN: pin}) | extra


def device(name, kind, udid, available=True):
    return {
        "name": name,
        "deviceTypeIdentifier": TYPE + kind,
        "udid": udid,
        "isAvailable": available,
    }


class SelectorTestCase(unittest.TestCase):
    def run_selector(self, devices, *arguments, pin=None):
        with tempfile.TemporaryDirectory() as directory:
            listing = Path(directory) / "devices.json"
            listing.write_text(json.dumps({"devices": devices}))
            return subprocess.run(
                [sys.executable, ROOT / "scripts/select-simulator.py", *arguments]
                + ["--devices", listing],
                capture_output=True,
                text=True,
                env=environment(pin),
            )

    def assert_selected(self, expected, devices, *arguments, pin=None):
        result = self.run_selector(devices, *arguments, pin=pin)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, expected), result.stderr)


class SelectSimulatorTests(SelectorTestCase):
    def test_renamed_devices_are_found_by_type(self):
        devices = {
            RUNTIME + "iOS-26-2": [
                device("Work phone", "iPhone-16-Pro", "phone"),
                device("Work tablet", "iPad-Pro-13-inch-M5-16GB", "tablet"),
            ]
        }
        self.assert_selected("phone", devices, "iPhone")
        self.assert_selected("tablet", devices, "iPad")

    def test_a_misleading_name_does_not_win(self):
        devices = {
            RUNTIME + "iOS-26-2": [
                device("iPhone companion", "iPad-mini-A17-Pro", "tablet"),
                device("Second screen", "iPhone-17", "phone"),
            ]
        }
        self.assert_selected("phone", devices, "iPhone")

    def test_runtime_order_is_numeric_and_explicit(self):
        devices = {
            RUNTIME + "iOS-9-3": [device("iPhone 6s", "iPhone-6s", "oldest")],
            RUNTIME + "iOS-26-5": [device("iPhone 17", "iPhone-17", "newest")],
            RUNTIME + "iOS-18-6": [device("iPhone 16", "iPhone-16", "middle")],
        }
        self.assert_selected("newest", devices, "iPhone")
        self.assert_selected("oldest", devices, "iPhone", "--runtime", "oldest")

    def test_unavailable_devices_and_other_platforms_are_skipped(self):
        devices = {
            RUNTIME + "watchOS-26-2": [device("iPhone", "iPhone-17", "wrong-platform")],
            RUNTIME + "iOS-26-5": [device("iPhone 17", "iPhone-17", "broken", available=False)],
            RUNTIME + "iOS-26-2": [device("iPhone 16", "iPhone-16", "usable")],
        }
        devices[RUNTIME + "iOS-26-2"].insert(
            0, {"name": "Typeless", "udid": "typeless", "isAvailable": True, "deviceTypeIdentifier": None})
        self.assert_selected("usable", devices, "iPhone")

    def test_a_missing_family_fails_and_names_what_exists(self):
        devices = {RUNTIME + "iOS-26-2": [device("Work phone", "iPhone-16", "phone")]}
        result = self.run_selector(devices, "iPad")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("no available iPad simulator", result.stderr)
        self.assertIn("Work phone", result.stderr)

    def test_native_gates_use_the_shared_selector(self):
        for name in NATIVE_GATES:
            source = (ROOT / "scripts" / name).read_text()
            self.assertIn("scripts/select-simulator.py", source, name)
            self.assertNotIn("startswith(family)", source, name)


# The first iPhone and iPad are the ones automatic selection picks.
OWNED = {
    RUNTIME + "iOS-26-2": [
        device("Someone's phone", "iPhone-17", "AAAA-1"),
        device("Someone's tablet", "iPad-mini-A17-Pro", "AAAA-2"),
        device("audit", "iPhone-16-Pro", "BBBB-1"),
        device("audit", "iPad-Pro-13-inch-M5-12GB", "BBBB-2"),
        device("twin", "iPhone-16", "CCCC-1"),
        device("twin", "iPhone-16", "CCCC-2"),
    ],
    RUNTIME + "iOS-18-6": [device("Old phone", "iPhone-15", "DDDD-1")],
}


class RequestedSimulatorTests(SelectorTestCase):
    def assert_rejected(self, pin, family, *expected):
        result = self.run_selector(OWNED, family, pin=pin)
        self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)
        for text in (PIN, *expected):
            self.assertIn(text, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_udid_wins_over_automatic_selection(self):
        self.assert_selected("BBBB-1", OWNED, "iPhone", pin="BBBB-1")
        self.assert_selected("BBBB-1", OWNED, "iPhone", pin="bbbb-1")
        self.assert_selected("BBBB-2", OWNED, "iPad", pin="BBBB-1, BBBB-2")

    def test_one_name_can_cover_an_iphone_and_an_ipad(self):
        self.assert_selected("BBBB-1", OWNED, "iPhone", pin="audit")
        self.assert_selected("BBBB-2", OWNED, "iPad", pin="audit")

    def test_a_request_wins_over_the_runtime_preference(self):
        self.assert_selected("BBBB-1", OWNED, "iPhone", "--runtime", "oldest", pin="audit")
        self.assert_selected("DDDD-1", OWNED, "iPhone", "--runtime", "newest", pin="Old phone")

    def test_an_unknown_simulator_is_rejected(self):
        self.assert_rejected("audti", "iPhone", "audti", "BBBB-1")
        self.assert_rejected("audit,EEEE-9", "iPhone", "EEEE-9")

    def test_a_family_without_a_requested_simulator_is_rejected(self):
        self.assert_rejected("BBBB-1", "iPad", "iPad")

    def test_an_ambiguous_request_is_rejected(self):
        self.assert_rejected("twin", "iPhone", "CCCC-1", "CCCC-2")
        self.assert_rejected("AAAA-1,BBBB-1", "iPhone", "AAAA-1", "BBBB-1")

    def test_an_empty_request_is_rejected(self):
        for pin in ("", "  ", ","):
            self.assert_rejected(pin, "iPhone", "empty")


STUB = """#!/bin/sh
echo "${0##*/} $*" >> "$STUB_LOG"
case "${0##*/} $*" in
  "xcrun simctl list devices available --json") cat "$STUB_DEVICES" ;;
  "xcrun simctl bootstatus "*) exit "${STUB_BOOT_STATUS:-0}" ;;
esac
"""


@unittest.skipUnless(sys.platform == "darwin", "the native gates run on macOS only")
class NativeGateSelectionTests(unittest.TestCase):
    """Runs the real gate scripts with recording stand-ins for Apple's tools."""

    def run_gate(self, name, pin, boot_status=0):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "bin"
            tools.mkdir()
            for tool in ("xcodebuild", "xcrun", "xcodegen", "swift"):
                (tools / tool).write_text(STUB)
                (tools / tool).chmod(0o755)
            (root / "devices.json").write_text(json.dumps({"devices": OWNED}))
            log = root / "calls.txt"
            log.touch()
            result = subprocess.run(
                [ROOT / "scripts" / name],
                capture_output=True,
                text=True,
                timeout=60,
                env=environment(
                    pin,
                    PATH=f"{tools}:{os.environ['PATH']}",
                    STUB_LOG=str(log),
                    STUB_DEVICES=str(root / "devices.json"),
                    STUB_BOOT_STATUS=str(boot_status),
                    TMPDIR=directory,
                    ZDOTDIR=directory,
                ),
            )
            return result, log.read_text().splitlines()

    def simulators_used(self, calls):
        words = " ".join(calls).split()
        return {word[3:] for word in words if word.startswith("id=")} | {
            words[index + 1] for index, word in enumerate(words) if word == "bootstatus"
        }

    def test_each_gate_uses_only_the_requested_simulators(self):
        for name in NATIVE_GATES:
            for pin in ("audit", "BBBB-1,BBBB-2"):
                with self.subTest(name, pin=pin):
                    result, calls = self.run_gate(name, pin)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(self.simulators_used(calls), {"BBBB-1", "BBBB-2"})

    def test_each_gate_keeps_its_own_choice_without_a_request(self):
        for name in NATIVE_GATES:
            with self.subTest(name):
                result, calls = self.run_gate(name, None)
                self.assertEqual(result.returncode, 0, result.stderr)
                phone = "DDDD-1" if name == "verify-gallery.sh" else "AAAA-1"
                self.assertEqual(self.simulators_used(calls), {phone, "AAAA-2"})

    def test_each_gate_finishes_the_boot_before_testing_on_a_simulator(self):
        for name in NATIVE_GATES:
            with self.subTest(name):
                result, calls = self.run_gate(name, "BBBB-1,BBBB-2")
                self.assertEqual(result.returncode, 0, result.stderr)
                for simulator in ("BBBB-1", "BBBB-2"):
                    boots = [i for i, call in enumerate(calls) if f"bootstatus {simulator}" in call]
                    tests = [
                        i for i, call in enumerate(calls)
                        if call.startswith("xcodebuild test") and f"id={simulator}" in call
                    ]
                    self.assertTrue(tests, f"no test run on {simulator}")
                    self.assertTrue(boots, f"{simulator} was never booted first")
                    self.assertLess(boots[0], tests[0])

    def test_each_gate_stops_when_the_simulator_does_not_boot(self):
        for name in NATIVE_GATES:
            with self.subTest(name):
                result, calls = self.run_gate(name, "BBBB-1,BBBB-2", boot_status=1)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual([call for call in calls if "id=BBBB" in call], [])
                self.assertIn("E_SIMULATOR_BOOT", result.stdout + result.stderr)

    def test_each_gate_rejects_a_bad_request_before_building(self):
        for name in NATIVE_GATES:
            for pin in ("audti", "BBBB-1", "twin", ""):
                with self.subTest(name, pin=pin):
                    result, calls = self.run_gate(name, pin)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(PIN, result.stderr)
                    self.assertNotRegex(result.stderr, "no available (iPhone|iPad)")
                    started = [
                        call for call in calls
                        if call.startswith(
                            ("xcodebuild build", "xcodebuild test", "swift test", "xcodegen generate")
                        )
                    ]
                    self.assertEqual((started, self.simulators_used(calls)), ([], set()))


if __name__ == "__main__":
    unittest.main()
