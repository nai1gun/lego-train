"""Gives the main loop its pictures. read() always returns (ok, bgr_frame, time_s).

Two sources:
- PiCamera           the real camera on the train (Raspberry Pi only)
- SavedFramesCamera  a folder of frames saved by an earlier run (works on any computer)
"""

import csv
import time
from pathlib import Path

import cv2

FRAME_SIZE = (640, 480)

# Fixed camera settings. They are short on purpose: the room looks almost
# black and only lamps stay bright. Measured on 2026-11-15 in a dim room:
# the lit lamp is found from 20 cm to about 1 m, and nothing else glows.
EXPOSURE_US = 8000            # shutter time in microseconds (8 ms)
ANALOGUE_GAIN = 2.0           # sensor amplification
COLOUR_GAINS = (1.9, 2.0)     # fixed red and blue gains, so lamp colours never drift
FRAME_TIME_US = 33333         # 30 frames per second


class PiCamera:
    """The Raspberry Pi camera (IMX708) through Picamera2."""

    def __init__(self, size=FRAME_SIZE) -> None:
        from picamera2 import Picamera2   # only exists on the Pi

        self._camera = Picamera2()
        config = self._camera.create_video_configuration(
            main={"size": size, "format": "RGB888"},
            controls={"FrameDurationLimits": (FRAME_TIME_US, FRAME_TIME_US)},
        )
        self._camera.configure(config)
        self._camera.start()
        # All settings in ONE call, otherwise auto exposure overrides them.
        self._camera.set_controls({
            "AeEnable": False,
            "AwbEnable": False,
            "ExposureTime": EXPOSURE_US,
            "AnalogueGain": ANALOGUE_GAIN,
            "ColourGains": COLOUR_GAINS,
        })
        for _ in range(15):               # the settings need a few frames to arrive
            metadata = self._camera.capture_metadata()
        print(f"[camera] exposure {metadata.get('ExposureTime')} us, "
              f"gain {metadata.get('AnalogueGain'):.2f} (wanted {EXPOSURE_US} us, {ANALOGUE_GAIN})")

    def read(self):
        # Picamera2's "RGB888" format stores the bytes as B, G, R. That is
        # already what OpenCV wants, so there must be NO colour conversion here.
        frame = self._camera.capture_array("main")
        return True, frame, time.monotonic()

    def release(self) -> None:
        self._camera.stop()
        self._camera.close()


class SavedFramesCamera:
    """Replays a run folder: JPEG files named 000123.jpg or 000123_red.jpg, plus frames.csv.

    The time of each frame comes from frames.csv, so a replay gives exactly
    the same result every time, however fast the computer is.
    """

    def __init__(self, folder) -> None:
        folder = Path(folder)
        self._files = sorted(folder.glob("*.jpg"))
        if not self._files:
            raise RuntimeError(f"No .jpg frames found in {folder}")
        self._times = {}
        log_path = folder / "frames.csv"
        if log_path.exists():
            with open(log_path, newline="") as log_file:
                for row in csv.DictReader(log_file):
                    self._times[int(row["frame"])] = float(row["time_s"])
        self._position = 0

    def read(self):
        if self._position >= len(self._files):
            return False, None, 0.0
        path = self._files[self._position]
        self._position += 1
        frame_number = int(path.stem.split("_")[0])   # "000123_red.jpg" -> 123
        timestamp = self._times.get(frame_number, frame_number / 30.0)
        return True, cv2.imread(str(path)), timestamp

    def release(self) -> None:
        pass


def open_camera(replay_folder=None):
    """Saved frames if a folder is given, otherwise the Pi camera."""
    if replay_folder:
        return SavedFramesCamera(replay_folder)
    try:
        import picamera2  # noqa: F401  (only exists on the Pi)
    except ImportError:
        raise SystemExit("No Pi camera on this computer. Use: --replay <folder with saved frames>")
    return PiCamera()
