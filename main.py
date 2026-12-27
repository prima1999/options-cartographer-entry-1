#!/usr/bin/env python3
"""Sandbox entrypoint: hand the bind receipt to the grader, byte for byte.

The live trading lives in bot.py and runs on the entrant's own machine.
Inside the network-isolated sandbox this program only copies the
committed PREDICTED.json to /output/PREDICTED.json, deterministically,
so two runs produce identical bytes.
"""

import os
import sys


def source_path():
    for candidate in ("/bot/PREDICTED.json",
                      os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "PREDICTED.json"),
                      "PREDICTED.json"):
        if os.path.exists(candidate):
            return candidate
    raise SystemExit("PREDICTED.json not found")


def output_path():
    if os.path.isdir("/output") or os.access("/", os.W_OK):
        return "/output/PREDICTED.json"
    return os.path.join("output", "PREDICTED.json")


def main():
    src = source_path()
    dst = output_path()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(src, "rb") as fh:
        payload = fh.read()
    with open(dst, "wb") as fh:
        fh.write(payload)
    print("copied %d bytes from %s to %s" % (len(payload), src, dst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
