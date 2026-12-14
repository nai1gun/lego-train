"""Glow detector: finds the LIT LAMP by its colour. It does not look for the housing.

Idea
----
A lamp makes its own light, so it is equally bright in a dark room and in a
sunny room. Everything else in the picture only reflects light. The camera
is set to a short, fixed exposure (see src/camera.py), which makes the room
look almost black while the lamp stays bright. Then the lit lamp is simply
"the bright, strongly coloured spot".

This only works on frames taken with that fixed exposure. On normal
auto-exposure pictures it will see glowing things everywhere.
"""

import cv2
import numpy as np

from .base import BaseTrafficLightDetector, DetectionResult

MIN_SATURATION = 120    # 0-255: how strongly coloured a pixel must be
MIN_BRIGHTNESS = 120    # 0-255: how bright a pixel must be
MIN_BLOB_PIXELS = 5     # a spot smaller than this is ignored (too far away, or noise)
# A lamp is a small light; a lit wall is a big area. A spot bigger than this
# is ignored. Measured 2026-12-14: lit lamps up to 699 px (red, closest seen),
# a wall lit by a warm room lamp 1584..3255 px at the same brightness.
MAX_BLOB_PIXELS = 1500
# A lit lamp has a very bright centre; a sunlit surface does not. A spot whose
# brightest pixel is below this is ignored. Measured 2026-12-14: lit lamps
# 201..255 (green at ~1 m is the lowest), sunlit orange wood 129..146.
MIN_PEAK_BRIGHTNESS = 175
# Red and yellow lamps always reach 255 (197 frames, four runs, 2026-12-14).
# A wall lit by a warm room lamp peaks at 191..202, so it needs more for warm
# spots. Green keeps the lower value: the green lamp at ~1 m peaks at 201.
MIN_PEAK_BRIGHTNESS_WARM = 240
# The rim of the green lamp can turn yellowish (hue 35). A warm spot this
# close to the green spot (in pixels) is that rim, not a red or yellow lamp.
# The light never shows red or yellow together with green.
GREEN_RIM_PIXELS = 3

# OpenCV hue goes from 0 to 179. Red sits at both ends of the scale.
GREEN_HUE_MIN, GREEN_HUE_MAX = 40, 75   # measured: this lamp is 45..61; a cyan LED is 92+
WARM_HUE_LOW_MAX = 35       # red, orange and yellow: hue 0..35
WARM_HUE_HIGH_MIN = 165     # ...and red again: hue 165..179
RED_HUE_LOW_MAX = 10        # inside "warm", hue 0..10 or 165..179 is real red
YELLOW_MAX_RED_SHARE = 0.10  # a yellow lamp has almost no real-red pixels

# Only look at this part of the picture: (left, top, right, bottom) as
# fractions of the frame. (0, 0, 1, 1) means the whole picture.
REGION = (0.0, 0.0, 1.0, 1.0)


def largest_blob(mask: np.ndarray, brightness: np.ndarray = None,
                 min_peak: int = MIN_PEAK_BRIGHTNESS):
    """Return (pixel_count, (x, y, w, h)) of the biggest connected spot in a mask.

    Spots bigger than MAX_BLOB_PIXELS are skipped. If brightness is given,
    spots whose brightest pixel is below min_peak are skipped too.
    """
    mask = mask.astype(bool)
    count, labels, stats, _centres = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8), connectivity=8
    )
    if count <= 1:                      # label 0 is the background
        return 0, None
    areas = stats[:, cv2.CC_STAT_AREA].copy()
    areas[0] = 0
    areas[areas > MAX_BLOB_PIXELS] = 0
    if brightness is not None:
        peaks = np.zeros(count, dtype=np.uint8)
        np.maximum.at(peaks, labels[mask], brightness[mask])
        areas[peaks < min_peak] = 0
    if areas.max() == 0:
        return 0, None
    biggest = int(np.argmax(areas))
    x, y, w, h, area = (int(value) for value in stats[biggest])
    return area, (x, y, w, h)


def boxes_touch(a, b, gap: int) -> bool:
    """True if boxes (x, y, w, h) overlap or are at most gap pixels apart."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (bx <= ax + aw + gap and ax <= bx + bw + gap
            and by <= ay + ah + gap and ay <= by + bh + gap)


class GlowTrafficLightDetector(BaseTrafficLightDetector):
    detector_type = "glow"

    def detect(self, frame: np.ndarray) -> DetectionResult:
        """frame: BGR picture taken with the fixed short exposure."""
        height, width = frame.shape[:2]
        left, top = int(REGION[0] * width), int(REGION[1] * height)
        right, bottom = int(REGION[2] * width), int(REGION[3] * height)
        hsv = cv2.cvtColor(frame[top:bottom, left:right], cv2.COLOR_BGR2HSV)
        hue, saturation, brightness = cv2.split(hsv)

        glowing = (saturation >= MIN_SATURATION) & (brightness >= MIN_BRIGHTNESS)
        green_mask = glowing & (hue >= GREEN_HUE_MIN) & (hue <= GREEN_HUE_MAX)
        warm_mask = glowing & ((hue <= WARM_HUE_LOW_MAX) | (hue >= WARM_HUE_HIGH_MIN))

        green_pixels, green_box = largest_blob(green_mask, brightness)
        warm_pixels, warm_box = largest_blob(warm_mask, brightness, MIN_PEAK_BRIGHTNESS_WARM)
        green_lit = green_pixels >= MIN_BLOB_PIXELS
        warm_lit = warm_pixels >= MIN_BLOB_PIXELS
        if green_lit and warm_lit and boxes_touch(green_box, warm_box, GREEN_RIM_PIXELS):
            warm_lit = False            # the green lamp's own yellowish rim

        red_lit = yellow_lit = False
        if warm_lit:
            x, y, w, h = warm_box
            spot_hue = hue[y:y + h, x:x + w][warm_mask[y:y + h, x:x + w]]
            red_share = float(np.mean((spot_hue <= RED_HUE_LOW_MAX) | (spot_hue >= WARM_HUE_HIGH_MIN)))
            red_lit = red_share > YELLOW_MAX_RED_SHARE
            yellow_lit = not red_lit

        # Safety rule: if anything red or yellow glows, that wins over green.
        if red_lit:
            phase, box = "red", warm_box       # red+yellow is also reported as "red"
        elif yellow_lit:
            phase, box = "yellow", warm_box
        elif green_lit:
            phase, box = "green", green_box
        else:
            phase, box = "off", None

        if box is not None:
            box = (float(box[0] + left), float(box[1] + top), float(box[2]), float(box[3]))
        return DetectionResult(
            phase=phase,
            bbox=box,
            lamp_states={"red": red_lit, "yellow": yellow_lit, "green": green_lit and not warm_lit},
            metadata={"detector_type": self.detector_type},
            _raw={"green_pixels": green_pixels, "warm_pixels": warm_pixels},
        )
