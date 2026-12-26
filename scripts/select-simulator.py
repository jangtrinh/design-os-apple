#!/usr/bin/env python3
"""Print the identifier of an available iPhone or iPad simulator.

Matches the device type, because a simulator's name is whatever its owner typed.

Set DESIGN_OS_APPLE_SIMULATOR to choose the simulators yourself: a name or UDID, or
several separated by commas. Every family a script needs must then be covered, and
no other simulator is ever used.
"""

import argparse
import json
import os
import re
import subprocess
import sys

REQUEST = "DESIGN_OS_APPLE_SIMULATOR"


def is_family(device: dict, family: str) -> bool:
    return f".SimDeviceType.{family}-" in (device.get("deviceTypeIdentifier") or "")


def requested(available: list, family: str, request: str) -> str:
    """Return the one `family` device that `request` names. Never falls back to another."""
    entries = [entry.strip() for entry in request.split(",") if entry.strip()]
    if not entries:
        raise LookupError(f"{REQUEST} is empty; unset it, or give a simulator name or UDID")
    chosen = []
    for entry in entries:
        matches = [
            device
            for device in available
            if entry == device["name"] or entry.upper() == device["udid"].upper()
        ]
        if not matches:
            raise LookupError(
                f"{REQUEST}: no available iOS simulator matches '{entry}';"
                f" found: {describe(available)}"
            )
        chosen += [device for device in matches if is_family(device, family) and device not in chosen]
    if not chosen:
        raise LookupError(
            f"{REQUEST}='{request}' names no {family}, and this check needs one;"
            f" found: {describe(available)}"
        )
    if len(chosen) > 1:
        raise LookupError(
            f"{REQUEST}='{request}' matches more than one {family}, use one UDID: {describe(chosen)}"
        )
    return chosen[0]["udid"]


def describe(devices: list) -> str:
    return ", ".join(f"{device['name']} ({device['udid']})" for device in devices) or "none"


def select(devices: dict, family: str, runtime: str, request: str = None) -> str:
    """Return the requested device, or the first one on the newest or oldest iOS runtime."""
    ios = [identifier for identifier in devices if ".SimRuntime.iOS-" in identifier]
    ios.sort(
        key=lambda identifier: tuple(map(int, re.findall(r"\d+", identifier))),
        reverse=runtime == "newest",
    )
    available = [
        device for identifier in ios for device in devices[identifier] if device.get("isAvailable")
    ]
    if request is not None:
        return requested(available, family, request)
    for device in available:
        if is_family(device, family):
            return device["udid"]
    raise LookupError(
        f"no available {family} simulator; iOS simulators found: {describe(available)}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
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
        request = os.environ.get(REQUEST)
        print(select(listing["devices"], arguments.family, arguments.runtime, request))
    except LookupError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
