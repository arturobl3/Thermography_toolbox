# PPS ring inspection — experiments

Sample: ring cut from a PPS pipe, wall ~5.5 mm. The camera images the flat face;
the defects are circular holes drilled in the **opposite** face at increasing depth,
so the material left above each hole varies. A set of 4 halogen lamps heats the
**imaged** face (same-side excitation, transmission thermography).

Layout (full-frame 640x512 pixels, from the operator, 2026-12-02):

- row of 5 holes at increasing depth: around **row 200, columns 180…250** (~17 px spacing)
- large hole, nearly through, same diameter as the row holes: **(235, 185)**
- two smaller shallower holes below the row, plus a surface defect at ~(261, 222)
  (a surface feature, **not** a hole)
- two copper-tape strips delimit the drilled area; they show up in the thermograms

## Success criterion (fixed)

A defect is **visible** in a map when, at its pinned coordinate,

1. plane-SNR ≥ 3: a sigma-clipped plane is fitted to an annulus (8…16 px) around the
   nominal point, SNR = median residual inside a 6 px disc / robust sigma (1.4826·MAD)
   of the annulus residuals, and
2. a same-sign residual blob of ≥ 8 px reaches within 8 px of the nominal point
   (a hole is a ~12 px disc, not a hot pixel), and
3. all 5 pass from a **single acquisition** (one session folder).

Scored with `analysis/score_defect_map.py`; coordinates in `analysis/hole_coords.json`
(`h1…h5`, row 200, cols 180/198/215/233/250). 1–4 passing is a partial result, worth
reporting, not a stop.

Why a plane and not a global threshold: the scene carries lamp stripes, the ring edge
and the copper tape, all of which dominate any global scale. Verified: this criterion
passes the large hole (SNR +5.2 on the contrast map, +4.2 on PCT-1, +3.8 on PPT phase
at 0.02 Hz, blob 119–145 px) and fails every member of the 5-hole row in the same
session, i.e. it separates the known-visible from the known-invisible.

## Physics budget

Thermal diffusion depth δ ≈ sqrt(4·α·t/π) with α(PPS) ≈ 0.1 mm²/s:

| excitation | diffusion depth |
|---|---|
| 5 s | 0.8 mm |
| 20 s (all sessions recorded so far) | 1.6 mm |
| 60 s | 2.8 mm |
| 240 s (5 min lamp limit) | 5.5 mm = full wall |

Detection time for a defect at depth z: t ≈ z²/α → a void at 5 mm needs ~250 s to
show, so a 20 s pulse recorded for 60 s **cannot** see the deep holes; both the
excitation and the observation window must be long. This drives the acquisition
changes (long pulse, frame decimation to afford ~10 min cooling records).

## Recording conditions that matter

- Manual NUC + one shutter flat-field at start; the shutter stays open (no mid-run
  NUC steps).
- Low range (−25…120 °C), lens `019mm`, 30 fps, license `332C2309` (calibration live:
  `raw/` ≠ `calibrated/`).
- Camera °C readings are ~10 °C low → work in DN and ΔT.
- Lamps: never > 5 min continuous; ≥ 5 min between heats, judged by stability of the
  **raw DN** baseline (`analysis/equilibrium.py`), not camera temperature.

## Tooling

| Tool | Purpose |
|---|---|
| `analysis/score_defect_map.py` | score maps, per-hole SNR, exit 0 iff all 5 pass |
| `analysis/overview.py` | gridded map montage for reading defect positions |
| `analysis/find_holes.py`, `analysis/detect.py` | blob and "row of 5" matched-filter search |
| `analysis/align.py` | phase correlation of a new session onto the session where the coordinates were pinned |
| `analysis/maps.py` | map specs: `mean`, `peak`, `contrast`, `rate`, `logslope`, `tsr`, `tsr_r2`, `ppt`, `lockin`, `pct`, `hos`, `dmd` |
| `analysis/equilibrium.py` | raw-DN baseline check before the next heat |

Typical scoring call:

```bash
.venv/bin/python -m analysis.score_defect_map data/<session> --sweep \
    --roi 165,240,150,290 --frames 250,1500
```

## Experiments

| # | session | excitation | record | best map | h1 | h2 | h3 | h4 | h5 | large | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E0 | `S3_hole_test_back` (2026-12-02) + `S3_hole_test` (2026-12-01) | 20 s continuous, lamps on frames 181–780, 60 s total at 30 fps | 1800 frames | contrast 100–400 / PCT-1 / PPT 0.02 Hz phase | −0.94 | −1.71 | −1.50 | −1.04 | −1.01 | **+5.22 PASS** | baseline, no acquisition: the 5-hole row is invisible in both existing sessions (best \|SNR\| 2.6, `tsr:order=2,coef=2`, blob not centred → fails). Large hole (235,185) visible as designed. Front and back sessions are pixel-aligned (phase correlation 0,0 at 59σ), so pinned coordinates transfer. 20 s excitation reaches ~1.6 mm: the deep holes are probed below their depth. |
| E1 | `smoke_illum` (2026-12-02 15:05) | `train:1:1:2`: two 1 s flashes, lamps on frames 61–150, 0.55 m | 240 frames, 8 s at 30 fps | `ppt:part=amp,freq=0.01` | +1.98 | +2.38 | +2.11 | +1.26 | +0.73 | +0.98 (`tsr:order=2,coef=2`) | plumbing test, not a candidate: 2 s total on-time. Every hole fails, blobs 3–232 px with peaks 11–18 px off nominal; the **large hole, visible in E0, drops to \|SNR\| ≤ 1** — 2 s of lamps is below the detection floor. Heating control verified on hardware: `heating: ok`, 60 labelled `lamp_on` rows, Pico ran the pattern unblocked. |
| E2 | `c01_cont20` (2026-12-02 15:10) | `cont:20`, lamps on frames 1–600, 0.55 m | 9000 grabs / 1710 saved: 30 s at 30 fps then 270 s at 3 fps, 300 s total | fast window `ppt:part=amp,freq=0.01` | +1.80 | −2.21 | +2.61 | −1.26 | +0.88 | **+3.41 PASS** | 1/6. The known-visible large hole **passes** (blob 121 px, peak 1 px off nominal, matched 2.54) on the low-frequency amplitude map over 10 s of cooling; the 5 row holes stay invisible (best \|SNR\| 2.61, h3 on `tsr:order=2,coef=2`, blob 324 px at 6.1 px — only the SNR ≥ 3 rule fails). 20 s reaches ~1.6 mm, so the row holes are probed far above their depth. Alignment 47σ, shift (−1,0): the sample has not moved since the coordinates were pinned. |

E0 conclusions: (i) the criterion is calibrated against a known-visible and a
known-invisible defect in the same data; (ii) long excitation (≈240 s) plus a long
cooling record is required, so `thermography` gains `--illum` patterns, `--fast`/`--every`
decimation and a `--probe` mode, and the Pico firmware gains non-blocking pattern execution.

## Acquisition implemented (2026-12-02)

`acquisition/camera/thermography.cpp` (built):

```bash
./build/thermography <frames> <session> <start_frame> <dur_sec> \
    [--illum cont:SEC | square:PERIOD_S:DUTY_%:TOTAL_S | train:ON_S:OFF_S:COUNT] \
    [--fast N] [--every n] [--probe [frames] [--roi r0,r1,c0,c1] [--dump f.bin]]
```

- `--illum` replaces the continuous pulse with a scheduled pattern (total lamp-on time
  capped at 300 s by host **and** firmware). The Pico runs the pattern itself and answers
  `pong` when it ends, so capture is never blocked. `lamp_on` in `frames.csv` is then the
  **requested** relay state of the schedule at that frame, not a Pico confirmation.
- `--fast`/`--every` decimate writing, never grabbing: full 30 fps for the first N saved
  frames, then one of every n-th. `session.txt` gains `illum`, `lamp_on_time_sec`,
  `fast_frames`, `every_n`, `frames_grabbed`, `frames_saved`.
- `--probe [frames]`: camera setup as for a recording (license, range, lens, manual NUC)
  without the shutter cycle, printing per-frame raw-DN statistics and optionally the last
  raw frame (`--dump`). This is the level check between heats.

`acquisition/pico_firmware/main.py`, uploaded to the board 2026-12-02: `pattern
<on_ms> <off_ms> <cycles>` and `pulse <on_ms>` run in the background, the loop keeps
reading commands (`pattern stop` / `lamp off` cancel a running pattern), and the board
replies `pattern_done` + `pong` when a pattern ends. `ping` (continuous pulse) and the
`lamp on` keepalive are unchanged. Checked with a stub-`machine` harness driving
`handle`/`step_pattern`: 3-cycle timing, both cancel paths, on-time and span rejection,
keepalive expiry — 10/10 pass.

## Cycle protocol

```bash
source /opt/pleora/ebus_sdk/Ubuntu-22.04-x86_64/bin/set_puregev_env.sh
cd acquisition/camera && cmake --build build            # once

# 1. is the sample back at its old temperature? (target: delta_dn within ~150 DN)
./build/thermography --probe 60 --roi 200,312,400,560 --dump /tmp/probe.bin
../../.venv/bin/python -m analysis.equilibrium --ref data/S3_hole_test_back /tmp/probe.bin

# 2. record one cycle: 30 s at 30 fps, then 3 fps for ~270 s of cooling
./build/thermography 9000 <name> 0 0 --illum cont:20 --fast 900 --every 10

# 3. score every hole, both sampling windows
cd ../.. && .venv/bin/python -m analysis.report <name> --align-to S3_hole_test_back \
    --out data/figures/scores.jsonl
```

Full-frame raw-DN baselines: `S3_hole_test_back` 7243.5 and `S3_hole_test` 7267.9 (both
13:19, sunlit), `S4b` 7207.5, `S5` 7201.0 (2026-11-20), `smoke_illum` 7070.1 (15:05).
The level follows the daylight in the room, so the equilibrium check is only meaningful
against the **most recent** session or probe of the same day: probe at 15:00 gave 7303.8
in ROI 200–312/400–560 (a 112×160 patch, not comparable to the full-frame mean) with
−0.7 DN/s drift. Between cycles, compare with the previous cycle's session.

## Tooling additions

| Tool | Purpose |
|---|---|
| `analysis/report.py` | one JSON line per session and per (window, map, hole): SNR, peak, blob, pass. Scores a `fast` (30 fps) and a `tail` (decimated) window, drops frequencies above 0.42/dt, aligns with `--align-to`, `--rot`, `--shift` |
| `analysis/equilibrium.py` | raw-DN level of probe frames and sessions, `delta_dn` against a reference, `EQUILIBRIUM`/`NOT_SETTLED` |
| `analysis/session.py` | `den_baseline_of()` for the level check; stacks are cached in `data/.cache/` |

