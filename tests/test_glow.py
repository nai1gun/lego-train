"""Tests the glow detector on small drawn pictures: a coloured dot on a dark frame."""
import pathlib

import cv2
import numpy as np

from detectors.glow import GlowTrafficLightDetector

# colours are (blue, green, red) because OpenCV pictures are BGR
GREEN_LAMP = (60, 255, 0)
RED_LAMP = (0, 0, 255)
YELLOW_LAMP = (0, 200, 255)
CYAN_HUB_LED = (255, 220, 0)
DARK_ROOM = (25, 30, 35)


def picture(*dots):
    """A dark 640x480 frame with (colour, x, y, radius) dots drawn on it."""
    frame = np.full((480, 640, 3), DARK_ROOM, dtype=np.uint8)
    for colour, x, y, radius in dots:
        cv2.circle(frame, (x, y), radius, colour, -1)
    return frame


def phase_of(frame):
    return GlowTrafficLightDetector().detect(frame).phase


def test_dark_room_is_off():
    assert phase_of(picture()) == "off"


def test_green_dot_is_green():
    assert phase_of(picture((GREEN_LAMP, 400, 300, 4))) == "green"


def test_red_dot_is_red():
    assert phase_of(picture((RED_LAMP, 400, 300, 4))) == "red"


def test_yellow_dot_is_yellow():
    assert phase_of(picture((YELLOW_LAMP, 400, 300, 4))) == "yellow"


def test_red_wins_over_green():
    assert phase_of(picture((GREEN_LAMP, 100, 100, 6), (RED_LAMP, 400, 300, 4))) == "red"


def test_single_bright_pixel_is_ignored():
    frame = picture()
    frame[200, 200] = GREEN_LAMP
    assert phase_of(frame) == "off"


def test_cyan_hub_led_is_not_green():
    assert phase_of(picture((CYAN_HUB_LED, 400, 300, 6))) == "off"


def test_white_lamp_is_not_a_signal():
    assert phase_of(picture(((255, 255, 255), 300, 100, 30))) == "off"


def test_box_is_where_the_dot_is():
    result = GlowTrafficLightDetector().detect(picture((GREEN_LAMP, 400, 300, 5)))
    x, y, w, h = result.bbox
    assert x <= 400 <= x + w and y <= 300 <= y + h


def test_big_lit_wall_is_ignored():
    # a flat warm patch at the top, like a wall lit by a room lamp
    frame = picture()
    cv2.rectangle(frame, (60, 0), (220, 36), YELLOW_LAMP, -1)
    assert phase_of(frame) == "off"


def test_lamp_still_seen_next_to_big_lit_wall():
    frame = picture((GREEN_LAMP, 400, 300, 5))
    cv2.rectangle(frame, (60, 0), (220, 36), YELLOW_LAMP, -1)
    assert phase_of(frame) == "green"


STILL_FRAMES = pathlib.Path(__file__).resolve().parent / "clips" / "still_frames"


def test_real_frame_wall_lit_by_room_lamp_is_off():
    # 2026-12-14: the train turned away from the light; this wall made it stop
    assert phase_of(cv2.imread(str(STILL_FRAMES / "wall_lit_by_room_lamp.jpg"))) == "off"


def test_real_frame_close_red_lamp_is_red():
    # the biggest real lamp spot seen so far (699 px)
    assert phase_of(cv2.imread(str(STILL_FRAMES / "red_lamp_close.jpg"))) == "red"


# hue 18, brightness 200: a wall lit by a warm room lamp, as measured
LIT_WALL = (62, 145, 200)


def test_part_of_lit_wall_is_ignored():
    # only part of the wall in view: small enough to pass the size limit,
    # but never as bright as a real lamp
    frame = picture()
    cv2.rectangle(frame, (580, 30), (639, 49), LIT_WALL, -1)
    assert phase_of(frame) == "off"


def test_yellow_rim_of_green_lamp_is_green():
    assert phase_of(picture((GREEN_LAMP, 400, 300, 8), (YELLOW_LAMP, 409, 300, 2))) == "green"


def test_red_lamp_away_from_green_still_wins():
    assert phase_of(picture((GREEN_LAMP, 400, 300, 8), (RED_LAMP, 400, 250, 4))) == "red"


def test_real_frame_green_lamp_with_yellow_rim_is_green():
    # 2026-12-14: 12 yellowish pixels at the edge of the lit green lamp
    assert phase_of(cv2.imread(str(STILL_FRAMES / "green_lamp_with_yellow_rim.jpg"))) == "green"
