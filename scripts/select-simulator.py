#!/usr/bin/env python3
"""Print the identifier of an available iPhone or iPad simulator.

Matches the device type, because a simulator's name is whatever its owner typed.
"""

import argparse
import json
import re
import subprocess
import sys


def select(devices: dict, family: str, runtime: str) -> str:
    """Return the first `family` device on the newest or oldest iOS runtime that has one."""
    ios = [identifier for identifier in devices if ".SimRuntime.iOS-" in identifier]
    ios.sort(
        key=lambda identifier: tuple(map(int, re.findall(r"\d+", identifier))),
        reverse=runtime == "newest",
    )
    available = [
        device for identifier in ios for device in devices[identifier] if device.get("isAvailable")
    ]
    for device in available:
        if f".SimDeviceType.{family}-" in (device.get("deviceTypeIdentifier") or ""):
            return device["udid"]
    found = ", ".join(device["name"] for device in available) or "none"
    raise LookupError(f"no available {family} simulator; iOS simulators found: {found}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=("iPhone", "iPad"))
    parser.add_argument("--runtime", choices=("newest", "oldest"), default="newest")
    parser.add_argument("--devices", help="saved output of: simctl list devices available --json")
    arguments = parser.parse_args()
    if arguments.devices:
        with open(arguments.devices, encoding="utf-8") as handle:
            listing = json.load(handle)
    else:
        command = ["xcrun", "simctl", "list", "devices", "available", "--json"]
        listing = json.loads(subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout)
    try:
        print(select(listing["devices"], arguments.family, arguments.runtime))
    except LookupError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
