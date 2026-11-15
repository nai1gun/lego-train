#!/usr/bin/env python3
"""Drive the LEGO train from the traffic light: green = go, red = stop.

    python src/traffic_light_train.py --replay tests/clips/evening_run   # any computer, no train
    python src/traffic_light_train.py                                   # Pi camera, motor NOT driven
    python src/traffic_light_train.py --bluetooth                       # Pi camera + real motor

On the Pi always start it with the project's own Python:  .venv/bin/python
"""

import argparse
import csv
import signal
import sys
import time
from pathlib import Path

import cv2

from camera import open_camera
from detectors.glow import GlowTrafficLightDetector
from train_state import TrainStateMachine, power_for

START_POWER = 35        # gentle power for the first second (measure yours!)
CRUISE_POWER = 45       # steady power afterwards
SAVE_EVERY_N_FRAMES = 10


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Green = go, red = stop.")
    parser.add_argument("--replay", help="folder with saved frames to use instead of the camera")
    parser.add_argument("--bluetooth", action="store_true", help="really drive the motor")
    parser.add_argument("--start-power", type=int, default=START_POWER)
    parser.add_argument("--cruise-power", type=int, default=CRUISE_POWER)
    parser.add_argument("--save-all", action="store_true", help="save every frame, not every 10th")
    parser.add_argument("--seconds", type=float, default=None, help="stop by itself after this long")
    return parser.parse_args(argv)


def stop_on_signal(_signal_number, _stack) -> None:
    """Turn 'terminal closed' and 'kill' into Ctrl+C, so the motor is stopped."""
    raise KeyboardInterrupt


def drive(camera, link, run_dir, start_power, cruise_power, save_all=False, seconds=None):
    """The main loop. Returns the list of state changes as (time_s, new_state)."""
    detector = GlowTrafficLightDetector()
    machine = TrainStateMachine()
    run_dir.mkdir(parents=True, exist_ok=True)
    log_file = open(run_dir / "frames.csv", "w", newline="")
    log = csv.writer(log_file)
    log.writerow(["frame", "time_s", "phase", "green_pixels", "warm_pixels", "state", "power"])

    changes = []
    frame_index = 0
    first_time = None
    started = time.monotonic()
    try:
        while True:
            ok, frame, now = camera.read()
            if not ok:
                break
            if first_time is None:
                first_time = now
            if seconds is not None and now - first_time > seconds:
                break

            result = detector.detect(frame)
            old_state = machine.state
            state = machine.update(result.phase, now)
            power = power_for(state, now - machine.state_since, start_power, cruise_power)
            if link is not None:
                link.set_power(power)

            changed = state != old_state
            if changed:
                changes.append((now - first_time, state.value))
                print(f"[{now - first_time:7.2f}s] {old_state.value} -> {state.value} (saw {result.phase})")
            log.writerow([frame_index, f"{now:.3f}", result.phase, result._raw["green_pixels"],
                          result._raw["warm_pixels"], state.value, power])
            if save_all or changed or frame_index % SAVE_EVERY_N_FRAMES == 0:
                cv2.imwrite(str(run_dir / f"{frame_index:06d}_{result.phase}.jpg"), frame)
            frame_index += 1
    except KeyboardInterrupt:
        print("\nStopping ...")
    finally:
        if link is not None:
            link.close()            # stops the motor, then disconnects
        camera.release()
        log_file.close()
        elapsed = max(time.monotonic() - started, 0.001)
        print(f"{frame_index} frames, {frame_index / elapsed:.1f} frames/s, "
              f"final state {machine.state.value}")
    return changes


def main(argv=None) -> None:
    args = parse_args(argv)
    signal.signal(signal.SIGTERM, stop_on_signal)
    if hasattr(signal, "SIGHUP"):                 # does not exist on Windows
        signal.signal(signal.SIGHUP, stop_on_signal)

    camera = open_camera(args.replay)
    link = None
    if args.bluetooth:
        from ble_link import BLELink   # imported here so replay works without Bluetooth
        link = BLELink()
        if not link.connect():
            link.close()
            camera.release()
            sys.exit("Bluetooth requested but the hub is not ready. Not starting.")

    run_dir = Path("logs") / time.strftime("run_%Y%m%d_%H%M%S")
    print(f"Logging to {run_dir}. Press Ctrl+C to stop.")
    drive(camera, link, run_dir, args.start_power, args.cruise_power, args.save_all, args.seconds)


if __name__ == "__main__":
    main()
