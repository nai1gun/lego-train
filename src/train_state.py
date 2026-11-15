"""Decides MOVING / STOPPED from a stream of detected traffic-light phases.

Pure logic: no camera, no Bluetooth, no OpenCV. Easy to test on any computer.

Rules
-----
- "green"                        -> a GO vote
- "red", "red_yellow", "yellow"  -> a STOP vote
- anything else                  -> no vote ("off", "no_detection", None)
- The train only changes state after the same vote has been seen
  continuously for long enough (go_confirm_s / stop_confirm_s).
- No vote NEVER changes the state. The Brio light switches itself off about
  10 seconds after a press, and the train may drive past it. In both cases
  the train simply keeps doing what it was doing.
"""

from enum import Enum

GO_PHASES = {"green"}
STOP_PHASES = {"red", "red_yellow", "yellow"}


class TrainState(str, Enum):
    STOPPED = "STOPPED"
    MOVING = "MOVING"


class TrainStateMachine:
    def __init__(
        self,
        go_confirm_s: float = 0.5,    # green must be seen this long before starting
        stop_confirm_s: float = 0.15,  # red must be seen this long before stopping
        max_gap_s: float = 0.3,        # a streak survives missed frames up to this long
        min_votes: int = 3,            # and needs at least this many agreeing frames
    ) -> None:
        self.go_confirm_s = go_confirm_s
        self.stop_confirm_s = stop_confirm_s
        self.max_gap_s = max_gap_s
        self.min_votes = min_votes

        self.state = TrainState.STOPPED   # safe default: do not move until green
        self.state_since = 0.0            # time of the last state change

        self._streak_vote = None          # "go", "stop" or None
        self._streak_start = 0.0          # time of the first vote in the streak
        self._streak_last = 0.0           # time of the latest vote in the streak
        self._streak_count = 0            # number of votes in the streak

    @staticmethod
    def vote_for(phase):
        if phase in GO_PHASES:
            return "go"
        if phase in STOP_PHASES:
            return "stop"
        return None

    def update(self, phase, now: float) -> TrainState:
        """Feed one detected phase with its timestamp (seconds). Returns the state."""
        vote = self.vote_for(phase)

        if vote is None:
            # Nothing useful seen. Forget the streak only if the gap got too long.
            if self._streak_vote and now - self._streak_last > self.max_gap_s:
                self._streak_vote = None
            return self.state

        streak_is_stale = now - self._streak_last > self.max_gap_s
        if vote != self._streak_vote or streak_is_stale:
            self._streak_vote = vote      # start a new streak
            self._streak_start = now
            self._streak_count = 0
        self._streak_last = now
        self._streak_count += 1

        needed_s = self.go_confirm_s if vote == "go" else self.stop_confirm_s
        target = TrainState.MOVING if vote == "go" else TrainState.STOPPED
        confirmed = (
            now - self._streak_start >= needed_s
            and self._streak_count >= self.min_votes
        )
        if confirmed and target != self.state:
            self.state = target
            self.state_since = now
        return self.state


def power_for(state: TrainState, seconds_in_state: float,
              start_power: int, cruise_power: int, ramp_s: float = 1.0) -> int:
    """Motor power (0-100). Gentle start_power first, cruise_power after ramp_s."""
    if state != TrainState.MOVING:
        return 0
    return start_power if seconds_in_state < ramp_s else cruise_power
