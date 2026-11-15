"""Pushes a real recording through the whole program: frames -> detector -> state machine.

The clip in tests/clips/evening_run was recorded on the Pi on 2026-11-15 in a
dim room with the light about 1 m away. The button was pressed twice:
  press 1: green 3 s -> yellow 1 s -> red 10 s -> dark
  press 2: red 3 s -> red+yellow 1 s -> green 10 s -> dark
"""
from pathlib import Path

from camera import SavedFramesCamera
from traffic_light_train import drive

CLIP = Path(__file__).resolve().parent / "clips" / "evening_run"


def test_train_follows_the_recorded_light(tmp_path):
    changes = drive(SavedFramesCamera(CLIP), None, tmp_path / "log",
                    start_power=35, cruise_power=45)

    assert [state for _time, state in changes] == ["MOVING", "STOPPED", "MOVING"]
    start_1, stop_1, start_2 = (time for time, _state in changes)
    assert 2.5 < start_1 < 4.0      # green appears at 2.6 s
    assert 5.5 < stop_1 < 6.5       # yellow appears at 5.6 s
    assert 22.5 < start_2 < 24.0    # green appears at 22.8 s
    assert (tmp_path / "log" / "frames.csv").exists()
