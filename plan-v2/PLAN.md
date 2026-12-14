# LEGO train plan, version 2: green = go, red = stop

Reviewed at commit `9b09ed8`, tested on the real Raspberry Pi and camera on
2026-11-15 (evening, dim room). The LEGO hub was switched off, so a fake hub
stood in for it. This replaces `lego-train-plan.zip`.

## 1. What changed since the first plan

The first plan said: the detector is good enough, fix the control script and
the camera path. The live test shows that was only half right.

- Still true: the control script cannot run, and the camera path is wrong.
  All of it is now reproduced on the Pi (section 2).
- **Wrong: the detector is not good enough.** With the colours fixed, the
  striped-housing detector saw 1 green frame and 0 red frames in 602 live
  frames, although the light was lit and close. The benchmark looked fine
  because every labelled frame was taken in daylight.
- New approach, tested live: set the camera to a short fixed exposure and
  look for the glowing lamp instead of the striped housing. In a 100 s live
  run on the Pi the train logic followed the light without one wrong frame.

## 2. What was measured

| # | Finding | Evidence |
|---|---------|----------|
| 1 | With the system `python3` on the Pi the script exits at once: `bleak` is only installed in `~/lego-train/.venv`. | Ran it |
| 2 | With the venv Python it reads no camera frame: `cv2.VideoCapture(0)` opens, waits 10 s, returns nothing. | Ran it |
| 3 | `--bluetooth` crashes before scanning: `Event.wait() got an unexpected keyword argument 'timeout'`. | Ran it |
| 4 | Picamera2 `"RGB888"` frames are already B,G,R. The live code converts them again, which turns the red stripes blue. | Compared with a JPEG written by the camera itself: error 3.0 as delivered, 41.9 after the conversion |
| 5 | Old detector, correct colours, auto exposure, dim room: the lit lamp becomes a large glowing blob that hides the stripes. Result jumps between `no_detection`, `off` and `yellow`. | 602 frames: 298 no_detection, 275 off, 28 yellow, 1 green |
| 6 | Same with the dataset's "locked" camera settings. Those settings also halve the frame rate (16.7 instead of 30 per second). | 334 frames: 230 no_detection, 94 off |
| 7 | Short fixed exposure (8 ms, gain 2): the room is nearly black, the lit lamp is a clean coloured spot at 25 cm and at about 1 m. | 3,301 frames at four exposures |
| 8 | New program, live on the Pi: 29.8 frames per second, every lamp phase seen as one unbroken block, 0 flicker in 2,998 frames. | Section 3 |
| 9 | Stop command reaches the (fake) hub 0.18 s after red or yellow first appears; go command 0.54 s after green appears (0.5 s of that is the chosen confirm time). | Frame log + hub log |
| 10 | The motor gets a stop command on Ctrl+C, on `kill`, and when the terminal closes. Not on `kill -9`. | Fake hub log |
| 11 | Glow detector: 10.6 ms per frame on the Pi. Old detector: 60 ms. | Timed |
| 12 | Scanning for the hub works on the Pi. With the hub off the program says so after 8 s and does not start. | Ran it |

Not tested, because it needs the hub or daylight: connecting to the real hub,
real motor powers and stopping distance, a bright sunny room, distances
beyond about 1 m, and what the hub does after `kill -9`. Tasks 3 to 5 cover them.

## 3. The new design

1. `src/camera.py` sets the Pi camera to 8 ms exposure, gain 2, fixed colour
   gains, auto exposure off. A lamp makes its own light, so it stays bright;
   the room only reflects light, so it goes dark. This is the same in a dim
   and in a bright room, which is what the old detector could not handle.
2. `src/detectors/glow.py` finds the biggest bright, strongly coloured spot.
   Green hue means `green`. Red, orange or yellow hue means `red` or `yellow`.
   Red plus yellow together is reported as `red`.
3. `src/train_state.py`: green is a GO vote; red and yellow are STOP votes;
   a dark light is no vote and changes nothing. Go needs 0.5 s of green, stop
   needs 0.15 s of red or yellow. The train starts in STOPPED.
4. `src/ble_link.py` talks to the hub from one background thread, sends a
   command only when the power changes (plus once a second), and stops the
   motor before it disconnects.
5. `src/traffic_light_train.py` joins them and logs every frame to
   `logs/run_<date>/frames.csv`.

The live run, with the light at about 1 m and then at about 50 cm:

```
  2.56 -  5.53 s  green   spot 16-20 px     3.10 s  STOPPED -> MOVING
  5.56 -  6.53 s  yellow  spot 52-55 px     5.73 s  MOVING -> STOPPED
  6.56 - 16.59 s  red     spot 68-91 px
 18.76 - 22.76 s  red     spot 68-137 px
 22.79 - 32.78 s  green   spot 14-17 px    23.32 s  STOPPED -> MOVING
 39.61 - 42.58 s  green   spot 75-99 px
 42.61 - 43.58 s  yellow  spot 212-229 px  42.78 s  MOVING -> STOPPED
 43.61 - 53.64 s  red     spot 233-286 px
 56.17 - 60.18 s  red     spot 271-289 px
 60.21 - 70.20 s  green   spot 74-87 px    60.74 s  STOPPED -> MOVING
```

Because of how the Brio light works, one kind of press makes the train start
and stop again 2.6 s later (green, then yellow and red). That is correct.

A trained (YOLO) detector and more labelling are not needed for this goal.

## 4. Working with Cline and Qwen

- Replace `.clinerules` first (Task 0). The current file states an 8,192-token
  context, RFCOMM, and searching by device name. All three are wrong and will
  mislead the model.
- One task per chat. Paste the prompt as it is. Start a new chat for the next task.
- Every task has a "Done when" command. Run it and compare the output.
- Run tests as `pytest tests`, not plain `pytest`, while `plan-v2/` exists.

## 5. Tasks

`plan-v2/reference/` holds finished code. All of it ran on this PC (30 tests
pass) and on the Pi.

**Tasks 0 and 1 are already done** (applied on 2026-11-15). They are kept
here as a record. The `plan-v2/reference/` folder and `plan-v2/new.clinerules`
they mention are not in git, because their content now lives in the project
itself. Start at Task 2.
The Pi still has the old code until Task 2 copies the new files over.

### Task 0: new rules file (done)

Prompt:

> Replace the content of `.clinerules` with the content of
> `plan-v2/new.clinerules`. Change nothing else.

Done when: `.clinerules` mentions `131,072` and no longer says
`Connect to RFCOMM port 1`.

### Task 1: put the new code in place (done)

Prompt:

> Copy every file under `plan-v2/reference/` into the project, keeping the
> same relative path. For example `plan-v2/reference/src/camera.py` becomes
> `src/camera.py`, and the folder `plan-v2/reference/tests/clips/evening_run`
> becomes `tests/clips/evening_run`. This overwrites
> `src/traffic_light_train.py` and `tests/conftest.py`; that is intended.
> Do not change the content of any file. Then delete
> `tools/test_traffic_light_train.py`, which tests the old class.
> Then run `.venv\Scripts\python -m pytest tests -q` and show the output.

Done when:

- `.venv\Scripts\python -m pytest tests -q` shows `30 passed, 5 skipped`.
- `.venv\Scripts\python src/traffic_light_train.py --replay tests/clips/evening_run`
  prints MOVING at 3.10 s, STOPPED at 5.80 s, MOVING at 23.29 s.

### Task 2: on the Pi, without the hub (people)

From the project folder on the PC:

```
scp -r src tests scripts lev@levpi:~/lego-train/
```

Then log in with `ssh lev@levpi` and:

```
cd ~/lego-train
.venv/bin/python src/traffic_light_train.py --replay tests/clips/evening_run
.venv/bin/python src/traffic_light_train.py --seconds 40
```

During the second command put the light about 50 cm in front of the camera and
press its button twice, waiting for it to go dark in between.

Done when: the first command prints the same three lines as on the PC. The
second prints `[camera] exposure 7993 us, gain 2.00`, then `STOPPED -> MOVING`
and `MOVING -> STOPPED` matching the light, and about 30 frames/s at the end.

Result (2026-12-08, done): both commands passed, live runs at 29.7 to 29.9
frames/s. With the camera standing still in a dim room, the detector sees the
light up to about 1.5 m. Near that distance it can misread for a moment (a
yellow then green less than a second apart). Check the distance again in
daylight during Task 3.

### Task 3: daylight check (people)

Tonight's test was in a dim room. Repeat Task 2's last command on a bright
day, near a window, then:

```
python3 scripts/run_report.py logs/run_<the newest folder>
```

Done when: each lamp phase is one long block, "Flicker blocks: 0", and the
dark light shows as `off`. If not, open the saved frames of that run, find
what glows, and use the table in section 6. Change one number, run again.

Result (2026-12-14, done after one fix): the first daylight run showed no
green and `yellow` while the light was dark. A sunlit orange wooden leg at the
right edge of the picture made a 7-24 px warm spot in every frame, and the
"red or yellow beats green" rule let it hide the green lamp. Raising
`MIN_BRIGHTNESS` would have removed it but shrank green at 1 m to 5-8 px, so
`glow.py` now ignores a spot whose brightest pixel is below
`MIN_PEAK_BRIGHTNESS = 175` (sunlit wood peaked at 146, lit lamps at 201-255).
Second run (`logs/run_20261214_152550` on the Pi): every phase one block, dark
light `off`, 0 flicker, MOVING 0.53 s after green, STOPPED 0.17 s after yellow.

### Task 4: motor numbers (a job for Lev)

Prompt:

> In `src/bluetooth_controller.py`, in the command loop in `main`, add a
> command `power <number>` that sends that motor power (-100 to 100) using
> `build_motor_power_command`. Keep `forward`, `backward`, `stop`, `quit`.
> Print plain ASCII only.

Then on the Pi, hub on, train on the track:
`.venv/bin/python src/bluetooth_controller.py`

1. Lowest power at which the train starts from standstill. `START_POWER` is
   that number plus 5.
2. A cruise power that looks slow and steady. That is `CRUISE_POWER`.
3. Which sign of power drives the train forward, camera first. If it is
   negative, use negative numbers for both constants.
4. At cruise power, type `stop` as the nose passes a mark. Measure how far it
   rolls. Do it five times and write down the longest.

Put the two powers into the constants at the top of `src/traffic_light_train.py`.

Result (2026-12-14, done): the lowest power that starts the train is 35, but
only on the straight parts; on the curve 35 does not start it and 40 does.
`START_POWER = 40`, `CRUISE_POWER = 60`, positive power drives forward. So on
the curve the real minimum is between 36 and 40, leaving at most 4 of margin:
if the train ever stays stuck on the curve after a red light, set
`START_POWER = 45`. Longest roll after `stop` at cruise power: 15 cm (five
tries). That is far shorter than the ~150 cm detection range from Task 2.

### Task 5: test ladder with the real train (people)

Go up one step only when the step before works 5 times in a row. Add
`--bluetooth` to the Task 2 command.

1. Train lifted so the wheels spin freely. Press the light. Wheels must
   follow it. Press Ctrl+C while they turn: they must stop.
2. Same, but close the SSH window while the wheels turn: they must stop.
3. Same, but from a second SSH login run `pkill -9 -f traffic_light_train`.
   Write down whether the wheels stop. If they keep turning, that is the one
   case where only switching the hub off helps.
4. Train on the track, standing in front of the dark light. Press for green.
5. Train driving towards the light; press so that it turns red.

For step 5 measure the range first: train standing, light lit, move it away
in 20 cm steps. In the report, the "spot" size shrinks. The farthest distance
where green is still an unbroken block is the range. Tonight green had 14-17
pixels at about 1 m and the detector needs 5, so expect roughly 1.5 m; red
reaches further. The range must be clearly longer than the rolling distance
from Task 4, and the light must still be in the picture after the train has
stopped, or it will never see the next green.

Found on 2026-12-14 (`logs/run_20261214_161852` on the Pi): the train started
on green correctly, drove around the curve away from the light, and stopped
on a phantom `yellow`. It was a wall lit by a warm room lamp at the top of the
picture: as bright as a real lamp (peak 196-202) but 1,584-3,255 px and flat,
while real lamps were at most 699 px. `glow.py` now ignores spots bigger than
`MAX_BLOB_PIXELS = 1500`. Repeat that step.

Repeated (`logs/run_20261214_162817`): two laps, every start on green and
every stop on red, no wrong stop. But the report showed 12 short yellow blips
(1-3 frames; a stop needs about 5). Two causes: the same wall sliding in at
the picture's edge, under 1,500 px for 1-2 frames; and the green lamp's own
rim turning yellowish (hue 35) next to the green spot. Real red and yellow
lamps always peak at 255 (197 frames, four runs), the wall at most 202. So
`glow.py` now needs `MIN_PEAK_BRIGHTNESS_WARM = 240` for red and yellow, and
ignores a warm spot within `GREEN_RIM_PIXELS = 3` of the green spot. Only
every 10th frame was saved, so run the next drive with `--save-all` and check
the report shows no yellow blips.

Checked with `--save-all` (`logs/run_20261214_163730`, every frame saved):
start on green, stop on red, start on green again; no yellow at all and
"Flicker blocks: 0", also past the lit wall. Short green spots while driving
were the real light seen from across the track or held by hand, plus an
aquarium at the top right of the picture (hue 46-47, saturation ~134, peak
191-201; the green lamp is hue 60, saturation ~250, peak 255). Green only
matters while the train is stopped, and it stops only in front of the light,
so the aquarium does no harm here.

### Task 6: tidy up (optional)

Prompt:

> 1. In `src/detect_traffic_light.py` in `_Picamera2Camera.read` (line 773)
>    and in `src/view_traffic_light.py` (line 228), delete the line
>    `frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)` and correct the comment
>    above it: Picamera2 format RGB888 already returns BGR. Do NOT touch the
>    similar lines in `scripts/camera_smoke_test.py`: that script asks the
>    camera for a different format, which was not measured.
> 2. Create `requirements.txt` with `opencv-python`, `numpy`, `bleak`, `pytest`.
> 3. In `README.md` add a short section "Run the train" with the three
>    commands from the top of `src/traffic_light_train.py`.

Done when: `pytest tests -q` still shows `30 passed, 5 skipped`.

## 6. When a run goes wrong

Do not guess. Run `scripts/run_report.py` on that run and look at its frames.

| What the report shows | Likely cause | What to change |
|---|---|---|
| Lamp is lit but the report says `off`, or the spot is under 8 px | Too far, or exposure too short | `ANALOGUE_GAIN = 4.0` in `src/camera.py`, or bring the light closer. At 2 ms and gain 1 the green lamp was lost at 1 m. |
| Phases appear while the light is dark | Something else glows: sunlit red or green bricks, a screen, another LED | Look at the saved frame and measure the brightest pixel of that spot. If it is clearly below the lamps, raise `MIN_PEAK_BRIGHTNESS` in `src/detectors/glow.py` (keep it under 201, the green lamp at 1 m). If it is as bright but much bigger than a lamp (a lit wall), lower `MAX_BLOB_PIXELS` (keep it above 699, the closest red lamp). Otherwise halve `EXPOSURE_US`, or set `REGION` to the part of the picture where the light can be. |
| `green` while a blue or cyan hub LED is in view | Hue too close | `GREEN_HUE_MAX` is 75; this lamp measured 45 to 61, a cyan LED 92. Lower it to 70. |
| Many short blocks ("flicker") | Spot size close to the 5 px limit | Same as the first row. |
| `[BLE] NOT CONNECTED` | Hub off, battery, or out of range | Hub first, code second. |
| `[BLE] WRITE FAILED` | Connection problem | Read the error text; it is printed in full. |

## 7. Smaller things found on the way

- `collect_data.py` `_lock_camera_controls`: the exposure always ends at
  20 ms, and `FrameDurationLimits` ends as `(60000, 33333)`, which gave 16.7
  frames per second on the Pi. Only matters if you record new datasets.
- The dataset label for `20260928_161251/frame_000015.jpg` says no lamp is
  lit, but the red lamp is on.
- In `20260928_161251/frame_000011.jpg` a cyan hub LED on the floor is in
  view. That is the kind of thing `REGION` is for.
- The camera focus stays at 1 m (`LensPosition` 1.0), so a light closer than
  about 30 cm is blurred. The glow detector does not mind.
