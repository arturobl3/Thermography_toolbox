# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

The goal is a single repo for the lab's pulse-thermography work. It is a fork (`origin` = `arturobl3/Thermography_toolbox`) of Konrad Jaworski's analysis toolbox (`konrad-jaworski/Thermography_toolbox`). It has three parts:

- **`pulse_method/`**: Konrad's analysis code. A single `thermograms` class in `toolbox_pulse.py` loads a sequence of shape `(N_frames, H, W)` and runs PPT, PCT, TSR, HOS and DMD. Each has a NumPy version and a `*_torch` version; the torch versions accept NumPy input and return tensors. It also has filtering helpers (`SavGol`, `MeanFil`, `svd_denoise`, `binarize_mask`). The repo is a uv project (`pyproject.toml`, Python 3.13): `uv sync` installs `pulse_method` editable into `.venv` with the CPU build of torch; on a machine with an NVIDIA GPU use `uv sync --no-default-groups --group gpu` for the CUDA build. `setup.py` is Konrad's and is kept only so upstream merges stay clean; uv ignores it. **Leave this folder as Konrad wrote it**, so his updates merge cleanly once his repo is added as `upstream` (not done yet).
- **`acquisition/`**: our hardware code, which records the sequences `pulse_method` analyses. See `acquisition/README.md` for the full setup and recording guide.
  - `camera/thermography.cpp`: records N frames from the Workswell WIC camera and switches on the halogen lamps at a given frame through the Pico.
  - `camera/preview.cpp`: live view for framing and focusing, with focus peaking and a sharpness score (needs OpenCV). Uses the same license, range and NUC setup as `thermography`.
  - `camera/wicsetup.h`: code shared by both programs (`kLens`, `runFlatField`).
  - `camera/picoserial.h`: the USB serial link to the Pico (`send()` + `poll()`, which never block).
  - `pico_firmware/main.py`: MicroPython relay firmware. Protocol: `ping <frame> <dur> <dur>` → relay on for `dur` s → `pong`; bad commands get `error`. **Lamps are never on for more than 5 min at a stretch** (user rule): `MAX_ON_STRETCH_SEC = 300` caps every continuous on-stretch (off phases under `MIN_BREAK_MS` = 5 s don't count as breaks), and a relay watchdog cuts any stretch that reaches it (`lamp_limit`); `MAX_HEATING_SEC = 900` caps the total on-time of one command. `pattern <on_ms> <off_ms> <cycles>` runs a modulation in the background (non-blocking, answers `pattern_done` + `pong`, span capped at `MAX_PATTERN_SPAN_SEC = 1800`); `pulse <on_ms>` is one non-blocking pulse; `lamp on` / `lamp off` → `lamp_on` / `lamp_off`, and `lamp on` is a keepalive: without a repeat within 3 s the Pico switches the relay off itself. `thermography --lamp-cont` keeps the lamps on and `--lamp-flash` flashes them at 1 Hz, both until Ctrl+C or 5 min (no camera). `thermography.cpp` mirrors all these caps (`kMaxOnStretchSec`, ...) and rejects a schedule before opening the camera.
- **`vendor/wic_sdk/`**: Workswell WIC SDK 3.1 (installer zip with `.deb`s, Doxygen API docs at `documentation/index.html`, examples, manuals) and the camera license file. Committed on purpose. Don't edit.
- **`analysis/`**: our analysis of recorded sessions (leave `pulse_method/` alone; this is where our analysis code goes). Sample-independent core: `session.py` loads a session (ROI, the 30 fps head and the decimated tail), `equilibrium.py` compares the sample's raw DN level between heats, `maps.py` builds pulse_method defect maps from spec strings (`ppt:part=amp,freq=0.01`, `pct:comp=1`, `tsr:order=2,coef=2`, `lockin:freq=0.05,part=amp`, `contrast:t0=100,t1=400`, `rate`, `logslope`, `hos:stat=skew`, `dmd:mode=1`, `peak`, `mean`), `band.py` (band coordinates along an edge, edge/tape fits, edge-aware background, disc filter, row noise), `regress.py` (texture-free regression of each pixel on the sound-material response, temporal matched filter), `physics.py` + `inject.py` (finite-volume hole model, flux fit, model-hole injection; scale 3.13 px/mm and 3 mm holes are module defaults). Campaign code goes in a subpackage: `analysis/pps_ring/` holds the exploratory PPS ring run (ring ROI and coordinates, `regr.py` session front end, `mfscan`, `pinscan`, `limit`, `lockin`, figures), written up in `docs/experiments/2026-12-02_pps_ring_exploratory.md`, outputs in `data/figures/pps_ring/`. Run from the repo root, e.g. `.venv/bin/python -m analysis.pps_ring.pinscan c03_cont240` or `.venv/bin/python -m analysis.equilibrium --ref data/<previous_session> /tmp/probe.bin`.

**Where the parts meet:** a session folder `data/<session>/calibrated/<n>.bin` (plus `raw/` and `temperature/` only with `--save`; the sessions recorded before 2026-12-06 keep only `calibrated/`, with an `OUTPUTS_REMOVED.txt` note), `frames.csv` and `session.txt`. `data/` is in the repo root and is gitignored. The default is compiled in from `CMakeLists.txt` (`DATA_DIR`), and `--data-dir` overrides it. The `.bin` files are read by `thermograms.loadfrombinfiles(dir, dtype)`: use `uint16` for raw and calibrated, `float32` for temperature. Pass an absolute path, because the loader doesn't expand `~`. `analysis/session.py` does the same for our scoring, and pairs `frames.csv` (one row per *grab*) with the saved subset.

## Build and run (acquisition)

```bash
# once per machine: SDK + eBUS runtime from vendor/wic_sdk (see acquisition/README.md)
source /opt/pleora/ebus_sdk/Ubuntu-22.04-x86_64/bin/set_puregev_env.sh   # every shell; else "GENICAM_ROOT_V3_3 is not set"

cd acquisition/camera && cmake -S . -B build && cmake --build build
./build/thermography <frames> <session> <heating_start_frame> <heating_sec> [--illum cont:SEC|square:PERIOD:DUTY:TOTAL|train:ON:OFF:COUNT] [--fast N] [--every n] [--save calibrated,raw,temperature] [--range low|high] [--nuc manual|auto] [--license f] [--data-dir d]
./build/thermography --probe 60 --dump /tmp/probe.bin          # camera setup + startup FFC + calibrated DN stats, no recording
./build/thermography --help

cd acquisition/pico_firmware && uv sync
uv run mpremote connect "$PICO_PORT" fs cp main.py :main.py && uv run mpremote connect "$PICO_PORT" reset
```

- `PICO_PORT` / `PICO_SERIAL_PORT` default to `/dev/serial/by-id/usb-MicroPython_Board_in_FS_mode_e6614104034a962a-if00`. Use the by-id path: when an ODrive is connected it takes `ttyACM0`.
- OpenCV is optional. Without it CMake skips `preview` and still builds `thermography`.
- The default license path and data folder are compiled in from `CMakeLists.txt` (`WIC_LICENSE_PATH`, `DATA_DIR`), so rebuild after moving the repo.
- There are no automated tests apart from `python3 acquisition/pico_firmware/test_limits.py`, which checks the firmware's lamp limits against a simulated clock. To check the serial logic end to end without hardware, run a fake Pico on a pseudo-terminal: execute `handle()` from `main.py` with a stub `machine` module, and point `PICO_SERIAL_PORT` at the pty.

## Camera facts that matter

The detailed reference is `Docs/camera_control.md` in `arturobl3/thermal_bandpass`, measured on this same camera (serial `332C2309`, 640×512, 30 fps, lens `019mm`).

- **Without the license, `calibrateRawInplace` does nothing.** Sessions recorded with the old `thermography` (no `frames.csv`) have `calibrated/` byte-identical to `raw/`, and their `temperature/` values come from uncalibrated counts. Those sessions also **lack the heating phase**, because capture blocked until the Pico replied.
- The order of calls matters: `findAndConnect(LicenseFile)` → `doDefaultWICSettings` → `setRangeAndLens(Low, "019mm")` → `getCurrentTemperatureResolution()`. The last call must come after the range is set.
- **Never switch range mid-session.** Low (−25…120 °C) is correct; samples stay below about 60 °C.
- **NUC:** use Manual mode plus one flat-field correction at startup: set the shutter reference temperature to the mean of sensor and housing temperature, close the shutter and verify, `doNUCUpdate(Long)`, reopen and verify, with a 2 s settle after each move. In Auto mode the shutter closes on its own mid-recording, and every NUC shifts the absolute level by about 1–2 °C.
- **Equilibrium check between heats** (`--probe` + `analysis.equilibrium`, ±150 DN): the probe runs the same startup flat-field as a recording, because every flat-field shifts the calibrated level (161 DN once, scene unchanged). Warm the camera up first (~10 min connected, e.g. `preview`): just after a long idle the level wandered by ~200 DN over 5 min; warm, probes agree within ±10–20 DN and a probe matched the recording before it within +34 DN (2026-12-06).
- Even with the license, absolute temperatures are biased by up to about −8 °C at the low end of the range. Changes over time are reliable.
- Don't call `doCameraReset()`; it's equivalent to cutting power and leaves the camera in an unpredictable state. The `WIC` object must only be used from one thread.

## Status and open work (as of 2026-12-02)

1. **The new `thermography.cpp` has not been run on the camera yet.** It compiles cleanly, and the heating logic passed against a simulated Pico. Checklist on the acquisition PC:
   - ~~Upload the relay-only `main.py` to the Pico.~~ Done 2026-11-19; it answers `error` to `ping 0 0 0` and switches the lamps for `ping 0 1 1`. The version with `lamp on/off` was uploaded and tested 2026-11-20, and `thermography --lamp-cont` / `--lamp-flash` were checked on the lamps on 2026-12-02.
   - ~~Build.~~ Done 2026-11-19.
   - Run `./build/thermography 60 test_noheat 0 0 --save calibrated,raw`. In `session.txt`, `measured_fps` should be about 30, and `cmp raw/30.bin calibrated/30.bin` must report a difference.
   - Run `./build/thermography 300 test_heat 60 3`. In `frames.csv`, `time_s` should have no gap and `lamp_on` should be 1 for about 90 rows.
   - Since 2026-12-06 only `calibrated/` is written by default (~20 MB/s at 30 fps; `--save calibrated,raw,temperature` brings back all three, ~80 MB/s). If `measured_fps` drops below 30, the disk can't keep up.
2. Add Konrad's repo as `upstream` and fetch from it. Not done yet.
3. Merge the U-Net repo (`arturobl3/thermography`: synthetic-data U-Net denoiser/segmenter for defect maps, `helper_functions.py`, real defect maps in `data/real/`) into this one. This repo is already a uv project, so add the U-Net repo's dependencies with `uv add`. The `.gitignore` rules `/data/` and `*.npy` would hide the U-Net repo's tracked `data/real/*.npy`, so add an exception or give them another location. Note that this repo has its own CLAUDE.md, and that it currently installs `pulse_method` from Konrad's GitHub, pinned to commit `f2c8900`, not from this fork.
4. The new `preview` (license, manual NUC + startup FFC, focus peaking) runs on the camera (2026-11-19). Still to judge: whether the default peaking threshold (15 %) suits real samples.
5. **PPS ring exploratory run (E0…E12, 2026-12-02): done.** Write-up with a summary and lessons for the next campaign: `docs/experiments/2026-12-02_pps_ring_exploratory.md`. Hole 1 of the 5-hole row (the deepest, frame (206, 189)) is detected (60 s step enough, 240 s best); holes 2–5 are below the limit (ligament ≳ 1.4 mm blind, ~2–3 mm at known positions) without a coating or more even lighting. Cleaned up 2026-12-06: first-pass tools and figures deleted (the code is in git history); the sessions' `temperature/` and `raw/` copies deleted, only `calibrated/` is kept.
6. **Next: depth-vs-contrast curves.** The user drills holes of several diameters at measured depths in a separate region of the ring, then a new measurement round generates contrast-vs-depth curves per diameter. Reuse the core (`regress`, `band`, `physics`, `inject`); the hole size (`A_HOLE`, `HOLE_RADIUS`) and the ring-specific constants will need to become parameters. Drilling layout (2026-12-06): `analysis/depth_contrast/drill_layout.py` writes the engraver drawings and `hole_layout.json` to `docs/experiments/2026-12-06_depth_contrast_drilling/`. The layout has 4 sets × 8 holes: ligaments 0.25…3 mm plus a through hole, placed on the evenly lit arc −35°…+25°. Scale 3.533 px/mm comes from the straight-on frame `data/geometry/2026-12-06_straight_on.bin`. Holes are drilled and engraved from the back face, so use the mirrored `layout_back.*`. Only the through holes will show in the thermograms; locate the other holes from them. As drilled (2026-12-08): the user's sheet `docs/PPS_holes.xlsx` (rows = physical positions, 5 thickness + 5 depth readings each, one pass per hole) is joined to the layout by `analysis/depth_contrast/as_drilled.py` into `holes_as_drilled.json/.csv` in the same folder. Use the measured `ligament_mm`, not the target: 3 mm slots 2 and 6 were swapped (0.46 and 1.04 mm). Mounted 2026-12-08 and registered (`registration_2026-12-08.json`: 5 anchor holes, 0.9 px rms, 3.547 px/mm; valid while the sample stays put). First heat `d10_cont240` (240 s step); per-hole contrast curves: `.venv/bin/python -m analysis.depth_contrast.contrast <session>` then `analysis.depth_contrast.figure <session>`, outputs in `data/figures/depth_contrast/`.

The full filter-wheel and hyperspectral code (dual stepper motors, encoders, `hyperspectral.cpp`, debug scripts) was removed because the hardware no longer exists. It's in commit `2df92c9` if it's ever needed.

## Working with the user

Commits and pushes: run them yourself — subject saying what changed, body saying why — and don't ask each time (2026-12-02). Branches, merges and remotes: still give the commands with a one-line explanation each and let the user run them. Ask before deleting files that git can't restore.
