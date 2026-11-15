#!/usr/bin/env python3
"""Reads the frames.csv of one run and tells the story of that run.

    python scripts/run_report.py logs/run_20261115_223514

What a healthy run looks like for one Brio button press:
    green 3 s -> yellow 1 s -> red 10 s -> off        (or)
    red 4 s -> green 10 s -> off                      (red+yellow is shown as red)
Every phase is ONE long block. Many short blocks mean flicker.
"""

import csv
import sys
from itertools import groupby
from pathlib import Path

FLICKER_FRAMES = 3      # a block shorter than this is suspicious


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/run_report.py <run folder>")
    with open(Path(sys.argv[1]) / "frames.csv", newline="") as log_file:
        rows = list(csv.DictReader(log_file))
    if len(rows) < 2:
        sys.exit("That run has no frames.")

    first_time = float(rows[0]["time_s"])
    duration = float(rows[-1]["time_s"]) - first_time
    print(f"{len(rows)} frames in {duration:.1f} s = {len(rows) / duration:.1f} frames/s\n")

    print("What the detector saw:")
    flicker_blocks = 0
    for phase, block in groupby(rows, key=lambda row: row["phase"]):
        block = list(block)
        start = float(block[0]["time_s"]) - first_time
        end = float(block[-1]["time_s"]) - first_time
        line = f"  {start:7.2f} - {end:7.2f} s  {phase:8s} {len(block):5d} frames"
        if phase != "off":
            sizes = [max(int(row["green_pixels"]), int(row["warm_pixels"])) for row in block]
            line += f"   spot {min(sizes)}-{max(sizes)} px"
            if len(block) < FLICKER_FRAMES:
                line += "   <-- flicker?"
                flicker_blocks += 1
        print(line)

    print("\nWhat the train did:")
    previous = rows[0]["state"]
    changes = 0
    for row in rows:
        if row["state"] != previous:
            print(f"  {float(row['time_s']) - first_time:7.2f} s  {previous} -> {row['state']}"
                  f"  (saw {row['phase']}, power {row['power']})")
            previous = row["state"]
            changes += 1
    if changes == 0:
        print("  nothing: the state never changed")

    print(f"\nFlicker blocks: {flicker_blocks}")


if __name__ == "__main__":
    main()
