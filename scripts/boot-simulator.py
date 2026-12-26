#!/usr/bin/env python3
"""Finish booting one simulator before Xcode launches an app or reads the screen on it.

Usage: boot-simulator.py <UDID>

Also prints the machine load, the boot time and the booted simulators, so a slow
or failed boot can be explained from the log alone.
"""

import subprocess
import sys
import time

# On GitHub's macOS runners 22 measured boots took 75 to 184 seconds.
BOOT_LIMIT_SECONDS = 420


def observe(*command):
    subprocess.run(command, check=False, stdin=subprocess.DEVNULL)


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    identifier = sys.argv[1]
    observe("date", "-u", "+%Y-%m-%dT%H:%M:%SZ")
    observe("uptime")
    observe("vm_stat")
    observe("xcrun", "simctl", "list", "devices", "booted", "--json")
    started = time.monotonic()
    failure = None
    try:
        subprocess.run(
            ["xcrun", "simctl", "bootstatus", identifier, "-b"],
            check=True,
            # The gates call this inside a loop that reads its simulator list from stdin.
            stdin=subprocess.DEVNULL,
            timeout=BOOT_LIMIT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        failure = f"still booting after {BOOT_LIMIT_SECONDS} seconds"
    except subprocess.CalledProcessError as error:
        failure = f"simctl bootstatus exited with {error.returncode}"
    print(f"simulator_boot_observation_elapsed={time.monotonic() - started:.3f}", flush=True)
    observe("xcrun", "simctl", "list", "devices", "booted", "--json")
    if failure:
        sys.exit(
            f"E_SIMULATOR_BOOT: {identifier}: {failure}. "
            f"Run 'xcrun simctl shutdown {identifier}', then run this check again."
        )


if __name__ == "__main__":
    main()
