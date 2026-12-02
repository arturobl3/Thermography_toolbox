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
- **`analysis/`**: our scoring layer over recorded sessions, built for the illumination campaign documented in `PPS_experiments.md` (leave `pulse_method/` alone; this is where our analysis code goes). `session.py` loads a session (ROI, the 30 fps head and the decimated tail), `maps.py` builds defect maps from spec strings (`ppt:part=amp,freq=0.01`, `pct:comp=1`, `tsr:order=2,coef=2`, `lockin:freq=0.05,part=amp`, `contrast:t0=100,t1=400`, `rate`, `logslope`, `hos:stat=skew`, `dmd:mode=1`, `peak`, `mean`), `score.py` scores a defect at a pinned coordinate (plane SNR over an 8–16 px annulus, same-sign blob, band-passed compactness), `report.py` runs sessions × windows × maps into JSON lines, `summarize.py` prints the verdict, `overview.py` renders figure grids, `equilibrium.py` compares the sample's raw DN level between heats, `align.py` phase-correlates a session onto the reference. Second-pass tools for the PPS ring: `band.py` (edge/tape fits, band coordinates, edge-aware background, disc filter, row noise), `regress.py` + `mfscan.py` (texture-free regression and temporal matched filter), `lockin.py` (periodic heats), `physics.py` + `inject.py` (finite-volume hole model, flux fit, injection), `limit.py` + `limitfig.py` (detection limit by injection), `mffig.py` (figures). Run from the repo root: `.venv/bin/python -m analysis.report c06_lowsquare --roi 160,290,130,300 --coords analysis/hole_coords.json --align-to S3_hole_test_back --out data/figures/scores.jsonl`

**Where the parts meet:** a session folder `data/<session>/{raw,calibrated,temperature}/<n>.bin`, plus `frames.csv` and `session.txt`. `data/` is in the repo root and is gitignored. The default is compiled in from `CMakeLists.txt` (`DATA_DIR`), and `--data-dir` overrides it. The `.bin` files are read by `thermograms.loadfrombinfiles(dir, dtype)`: use `uint16` for raw and calibrated, `float32` for temperature. Pass an absolute path, because the loader doesn't expand `~`. `analysis/session.py` does the same for our scoring, and pairs `frames.csv` (one row per *grab*) with the saved subset.

## Build and run (acquisition)

```bash
# once per machine: SDK + eBUS runtime from vendor/wic_sdk (see acquisition/README.md)
source /opt/pleora/ebus_sdk/Ubuntu-22.04-x86_64/bin/set_puregev_env.sh   # every shell; else "GENICAM_ROOT_V3_3 is not set"

cd acquisition/camera && cmake -S . -B build && cmake --build build
./build/thermography <frames> <session> <heating_start_frame> <heating_sec> [--illum cont:SEC|square:PERIOD:DUTY:TOTAL|train:ON:OFF:COUNT] [--fast N] [--every n] [--range low|high] [--nuc manual|auto] [--license f] [--data-dir d]
./build/thermography --probe 60 --dump /tmp/probe.bin          # camera setup + raw DN stats, no recording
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
- Even with the license, absolute temperatures are biased by up to about −8 °C at the low end of the range. Changes over time are reliable.
- Don't call `doCameraReset()`; it's equivalent to cutting power and leaves the camera in an unpredictable state. The `WIC` object must only be used from one thread.

## Status and open work (as of 2026-12-02)

1. **The new `thermography.cpp` has not been run on the camera yet.** It compiles cleanly, and the heating logic passed against a simulated Pico. Checklist on the acquisition PC:
   - ~~Upload the relay-only `main.py` to the Pico.~~ Done 2026-11-19; it answers `error` to `ping 0 0 0` and switches the lamps for `ping 0 1 1`. The version with `lamp on/off` was uploaded and tested 2026-11-20, and `thermography --lamp-cont` / `--lamp-flash` were checked on the lamps on 2026-12-02.
   - ~~Build.~~ Done 2026-11-19.
   - Run `./build/thermography 60 test_noheat 0 0`. In `session.txt`, `measured_fps` should be about 30, and `cmp raw/30.bin calibrated/30.bin` must report a difference.
   - Run `./build/thermography 300 test_heat 60 3`. In `frames.csv`, `time_s` should have no gap and `lamp_on` should be 1 for about 90 rows.
   - Writing three files per frame is about 80 MB/s at 30 fps. If `measured_fps` drops below 30, the disk can't keep up.
2. Add Konrad's repo as `upstream` and fetch from it. Not done yet.
3. Merge the U-Net repo (`arturobl3/thermography`: synthetic-data U-Net denoiser/segmenter for defect maps, `helper_functions.py`, real defect maps in `data/real/`) into this one. This repo is already a uv project, so add the U-Net repo's dependencies with `uv add`. The `.gitignore` rules `/data/` and `*.npy` would hide the U-Net repo's tracked `data/real/*.npy`, so add an exception or give them another location. Note that this repo has its own CLAUDE.md, and that it currently installs `pulse_method` from Konrad's GitHub, pinned to commit `f2c8900`, not from this fork.
4. The new `preview` (license, manual NUC + startup FFC, focus peaking) runs on the camera (2026-11-19). Still to judge: whether the default peaking threshold (15 %) suits real samples.
5. **PPS ring campaign (E0…E12), second pass 2026-12-02** — see `PPS_experiments.md` (verdict, per-hole table, detection limit, corrections to the first pass). Short version: **hole 1 of the 5-hole row is visible** at frame (206, 189) (matched-filter SNR up to +11.7 single heat, +13.4 stacked); it is the deepest-drilled hole. Holes 2–5 lie right of it on the same row (user layout, approx. cols 204/219/235/250, in `analysis/hole_coords.json`) and are not seen: scored at those positions (`analysis.pinscan`) h3–h5 sit at the null-pin level in all 11 heats including the 870 s maximum (E12), and h2 is no more than hole 1's flank. Injecting the calibrated hole model puts the limit at a ligament of ~1.4–1.7 mm blind and ~2–3 mm at the known pins, so they need a physical change (matte coating, uniform illumination), not more lamp time. The first pass's row pins (row 200, col 180 first) and "operator" credits were wrong (its ~17 px pitch was close). Scoring of this sample uses `analysis/band.py` + `regress.py` (band coordinates, texture-free regression, matched filter), not `score.py`'s annulus, which straddles the ring edge on the hole row.

The full filter-wheel and hyperspectral code (dual stepper motors, encoders, `hyperspectral.cpp`, debug scripts) was removed because the hardware no longer exists. It's in commit `2df92c9` if it's ever needed.

## Working with the user

Commits and pushes: run them yourself — subject saying what changed, body saying why — and don't ask each time (2026-12-02). Branches, merges and remotes: still give the commands with a one-line explanation each and let the user run them. Ask before deleting files that git can't restore.
