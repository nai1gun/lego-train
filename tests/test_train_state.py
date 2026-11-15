from train_state import TrainState, TrainStateMachine, power_for

FRAME = 1 / 30  # the Pi delivers 30 frames per second


def feed(sm, phases, t0=0.0):
    t = t0
    for phase in phases:
        sm.update(phase, t)
        t += FRAME
    return t


def test_starts_stopped():
    assert TrainStateMachine().state == TrainState.STOPPED


def test_green_starts_only_after_confirm_time():
    sm = TrainStateMachine()
    feed(sm, ["green"] * 6)             # 0.2 s of green: too short
    assert sm.state == TrainState.STOPPED
    feed(sm, ["green"] * 20, t0=6 * FRAME)
    assert sm.state == TrainState.MOVING


def test_light_switching_itself_off_keeps_moving():
    sm = TrainStateMachine()
    t = feed(sm, ["green"] * 30)
    feed(sm, ["off"] * 300, t0=t)       # the Brio light goes dark after 10 s
    assert sm.state == TrainState.MOVING


def test_red_stops_quickly():
    sm = TrainStateMachine()
    t = feed(sm, ["green"] * 30)
    feed(sm, ["red"] * 6, t0=t)         # 0.2 s of red
    assert sm.state == TrainState.STOPPED


def test_yellow_also_stops():
    sm = TrainStateMachine()
    t = feed(sm, ["green"] * 30)
    feed(sm, ["yellow"] * 6, t0=t)
    assert sm.state == TrainState.STOPPED


def test_single_wrong_frame_is_ignored():
    sm = TrainStateMachine()
    t = feed(sm, ["red"] * 20)
    t = feed(sm, ["green"], t0=t)       # one false green
    feed(sm, ["red"] * 20, t0=t)
    assert sm.state == TrainState.STOPPED


def test_missed_frames_do_not_block_green():
    sm = TrainStateMachine()
    feed(sm, ["green", "off", "green", "green", "off", "green"] * 5)
    assert sm.state == TrainState.MOVING


def test_off_changes_nothing():
    sm = TrainStateMachine()
    feed(sm, ["off"] * 100 + ["no_detection"] * 100)
    assert sm.state == TrainState.STOPPED


def test_old_green_does_not_count_after_long_gap():
    sm = TrainStateMachine()
    sm.update("green", 0.0)
    sm.update("green", 0.05)
    sm.update("green", 5.0)             # 5 s later: this is a new streak
    assert sm.state == TrainState.STOPPED


def test_brio_press_green_yellow_red():
    """One button press: green 2 s, yellow 0.5 s, red 10 s, then dark."""
    sm = TrainStateMachine()
    t = feed(sm, ["green"] * 60)
    assert sm.state == TrainState.MOVING
    t = feed(sm, ["yellow"] * 15 + ["red"] * 300, t0=t)
    assert sm.state == TrainState.STOPPED
    feed(sm, ["off"] * 300, t0=t)
    assert sm.state == TrainState.STOPPED


def test_power_ramp():
    assert power_for(TrainState.STOPPED, 9.0, 35, 50) == 0
    assert power_for(TrainState.MOVING, 0.2, 35, 50) == 35
    assert power_for(TrainState.MOVING, 2.0, 35, 50) == 50
