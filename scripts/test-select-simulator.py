#!/usr/bin/env python3
"""Offline checks for simulator selection. Needs no Xcode."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = "com.apple.CoreSimulator.SimRuntime."
TYPE = "com.apple.CoreSimulator.SimDeviceType."


def device(name, kind, udid, available=True):
    return {
        "name": name,
        "deviceTypeIdentifier": TYPE + kind,
        "udid": udid,
        "isAvailable": available,
    }


class SelectSimulatorTests(unittest.TestCase):
    def run_selector(self, devices, *arguments):
        with tempfile.TemporaryDirectory() as directory:
            listing = Path(directory) / "devices.json"
            listing.write_text(json.dumps({"devices": devices}))
            return subprocess.run(
                [sys.executable, ROOT / "scripts/select-simulator.py", *arguments]
                + ["--devices", listing],
                capture_output=True,
                text=True,
            )

    def assert_selected(self, expected, devices, *arguments):
        result = self.run_selector(devices, *arguments)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, expected), result.stderr)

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
        for name in ("verify-gallery.sh", "verify-caloriecam.sh", "verify-layered-kit-preview.sh"):
            source = (ROOT / "scripts" / name).read_text()
            self.assertIn("scripts/select-simulator.py", source, name)
            self.assertNotIn("startswith(family)", source, name)


if __name__ == "__main__":
    unittest.main()
