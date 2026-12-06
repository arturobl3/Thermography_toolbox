# PPS ring, exploratory run (2026-12-02)

## Summary

**Question:** can this setup (Workswell WIC 640×512 camera at 30 fps, four halogen lamps on
the imaged side, PPS ring ~5.5 mm thick) show a hidden defect in this material at all?
**Answer: yes, one.** Of the 3 mm row holes drilled from the far face, the deepest one
(hole 1, ligament 0.5–1.5 mm by the calibrated model) is detected. The other four are
not, and the injection tests show that this is the physical limit of the setup, not a
shortcoming of the analysis.

- **What revealed it:** a per-pixel *texture-free regression*. Each pixel's rise is fitted by
  the sound material's own response, a lamp-reflection term and a constant, and the residual
  is kept. Then an edge-aware background in band coordinates, a disc filter of the hole
  radius, and a temporal matched filter whose template is a large reference hole's curve.
  The raw contrast is < 1 % of ΔT and invisible in the thermograms. Lock-in phase hardly
  shows it, and the first pass's annulus scoring missed it.
- **What heat:** a 60 s step is enough to find it blind (SNR 5.6). A 240 s step is best
  (+11.7). Longer heats do worse (290 s +6.9, 3 × 290 s +5.4), because the contrast is a
  fixed fraction of ΔT while the clutter grows.
- **Limit:** a 3 mm hole is found blind if its ligament is ≲ 1.4 mm, and at a known
  position up to ~2–3 mm. Beyond that its contrast (≤ 0.3–0.8 % of ΔT) has the time shape
  and size of the surface clutter, and neither more lamp time, stacking (≤ 2×), lock-in nor
  model-based filters separate them.

**Lessons for the depth-vs-contrast campaign** (holes of several diameters at measured
depths, in a separate region of the ring):

1. **Measure positions as well as depths** (photo of the drilled face with a scale; the
   scale at the current distance is 3.13 px/mm). Scoring at a known position is worth
   ~0.5–1 mm of ligament over a blind search; the first pass's wrong pins (with its annulus
   on the ring edge) cost it hole 1.
2. **Spacing:** hole 1's halo is still 0.15–0.34 of its peak 15 px (4.8 mm) away and ~0.1 at
   24 px (7.7 mm). For 3 mm holes, keep centres ≥ ~8 mm apart, more for wider holes. Keep
   ≥ ~8 mm from the ring edge and the copper tape, which the background has to model.
3. **Depth range:** without a coating, contrast falls ~2× per 0.5 mm of ligament (model:
   5.3 % at 0.5 mm, 2.5 % at 1.0, 1.3 % at 1.5, 0.8 % at 2.0, 0.3 % at 3.0 mm; α ≈ 0.25 mm²/s).
   Ligaments of ~0.3–2.5 mm cover the curve and cross the detection limit; deeper holes
   will only give upper bounds unless the surface is coated.
4. **Coating and lighting** are the two changes that move the limit: a uniform matte,
   high-emissivity coating on the imaged face (the clutter is fixed-pattern texture and
   lamp reflections), and more even illumination (the right half of the row got clearly
   less ΔT). Put the new region where the lighting is most even, or fix the lamps first.
5. **Excitation:** 60–240 s steps, recorded at 30 fps through the heat and decimated after.
   Peak contrast comes at ~18 s (0.5 mm ligament) to ~90 s (3 mm), so record cooling for
   ≥ 5× the latest peak. Repeat each heat 2–3 times for error bars, not for stacking gain.
6. **Keep a reference** in the field of view: a near-through hole (like the large control
   here) calibrates the absorbed flux and the model's η per session.
7. **Protocol that worked:** `--probe` plus `analysis.equilibrium` within ±150 DN, ≥ 5 min
   between heats, manual NUC, lamps ≤ 5 min per on-stretch (firmware and host enforce it).

Code for this run: `analysis/pps_ring/` (ring-specific) on top of `analysis/` (`band`,
`regress`, `physics`, `inject`, `equilibrium`). Outputs: `data/figures/pps_ring/`. Raw
recordings: `data/<session>/calibrated`. The `temperature/` and `raw/` copies were deleted on
2026-12-06: the analysis and the equilibrium check read `calibrated/` only.

---

## Record

Two passes over the same sample and mounting, both on 2026-12-02. The **second pass**
(this part) re-measured the geometry, re-analysed every acquisition of the first pass with
edge-aware scoring, added E10–E12, calibrated a heat model on the control and measured
the detection limit by injecting model holes into the real recordings. In the evening the
user gave the layout of holes 2–5 (same row, to the right of hole 1, cols ~200–250); they
were then scored at those positions (*Holes 2–5 at the user's positions*). The **first pass**
(E0–E9, an earlier agent) was removed from this file in the clean-up of 2026-12-06; it is in
git history (`PPS_experiments.md` at commit `320585f`). Where it was wrong, the correction is
listed in *Corrections to the first pass*.

## Verdict

**1 of the 5 row holes is visible; the other 4 are not, and the data and the physics
agree that they cannot be with this setup.**

- **Best figure:** `data/figures/pps_ring/mf_frame.png` (left: `c10_cont290` at the end of the
  290 s heat; right: the matched-filter SNR combined over the six long heats, mapped back
  to frame pixels). Same map in band coordinates: `data/figures/pps_ring/mf_combined.png`;
  per session: `data/figures/pps_ring/mf_sessions.png`.
- **Hole 1** (leftmost, frame (206, 189), 12 px = 3.8 mm below the inner edge) is a
  compact blob in every long heat and 13.4σ in the stack of seven heats.
- **Holes 2–5** (user layout: frame row 206, cols ~204/219/235/250): nothing along the row
  above the null level, in any session, any method, or the stack. Scored at their positions
  (`data/figures/pps_ring/pinscan.png`), h3–h5 sit at the level of seven null pins: they beat the
  null maximum in 3, 0 and 2 of 11 heats (chance: 1 in 8 per heat), never reach 4, and stay
  at the null in the stack of all heats; h2 is high, but by the amount of hole 1's flank 15 px away, not more. The injected-hole test says a hole is found in the best single heat only
  if its ligament (material left between the hole tip and the imaged face) is under
  about **1.4 mm** (blind search, SNR 5), or about 1.7 mm if its column were known
  (SNR 4). Hole 1's own ligament comes out at 0.5–1.5 mm, so a second hole drilled
  0.5–1 mm shallower is already below the limit: the null is what the physics predicts.
  At the four known positions the limit is a ligament of ~2–3 mm for h3–h5, and for h2
  ~1–1.5 mm more than hole 1's (`data/figures/pps_ring/limit_pins_masked.jsonl`).
- **Next step is physical**, not more lamp time: see *Proposed physical changes*.

| feature | frame (row, col) | band (d, col) | result | evidence |
|---|---|---|---|---|
| hole 1 | (206, 189) | (12, 189) | **detected** | matched-filter SNR +11.7 (`c03_cont240`), +8.7 (`c09`), +6.9 (`c10`), +6.8 (`c05`), +5.6 (`c02`), +5.0 (`c04`), +4.6 (`c06`); stack of 7: **+13.4**. Delayed onset: relative contrast ~0 at first, +0.7–0.9 % at 10–50 s against the band median (relative-rise maps, `analysis.pps_ring.limit --method rel` baseline). |
| hole 2 | (206, ~204), user layout | (~11, 204) | **not separable from hole 1's flank** | pinned SNR +3.4 to +16.7 in every heat, but a constant 0.15–0.34 of hole 1's (also in the 10 s and 20 s heats, which cannot reach a hole under more material); the row profile falls smoothly from hole 1 with no second peak; a model hole of the same geometry has a 0.15–0.26 flank at 15 px. E12 (870 s) gives 0.46 in the matched filter, but 0.12–0.18 in the individual time bins where hole 1 is positive (below). Limit: ligament ≳ ℓ1 + 1–1.5 mm. |
| holes 3, 4, 5 | (206, ~219 / ~235 / ~250), user layout | (11–14, …) | **not detected** | pinned SNR, mean over 11 heats: 2.01 / 1.31 / 2.00, against null-pin means 1.32–1.95; above the session's null maximum in 3 / 0 / 2 heats, by ≤ 0.9, never ≥ 4; stack of 11: +1.7 / −0.1 / +1.8 vs nulls +0.5…+2.1 (`pinscan.jsonl`). Blind row search: ≤ +4.9 single session at changing columns; stack +4.6 at (223, d 17) against a stack null of 5.9–7.0; comb search over pitches 10–36 px: best 2.56 vs null 2.50. Limit at the pins: ligament ~2.3 / ~2.0 / ~2.5–3 mm (`limit_pins_masked.jsonl`); blind ~1.4–1.7 mm (`limit.png`, `row_limit.png`). |
| control (large hole) | (236–237, 186) | (43–44, 186) | detected, every session | +8.8 (`c07`, 10 s heat) to +28.9 (`c10`); the test the maps must pass. |
| F | (259–262, 224), elongated | (66, 224) | feature, not a row hole | contrast +20 % relative from the first frames of heating, decaying: behaves like a surface (absorptivity/emissivity) feature. Not confirmed. |

Relative depths from time of peak contrast need two detected holes, so none can be given.
The only comparison is hole 1 against the control: hole 1's best template stretch is s = 1 in
four of the seven long heats (`c02`, `c05`, `c06`, `c10`), 1.5–2.25 in two (`c09`, `c04`) and
11.4 in `c03`. At the time resolution of the 48 log bins its response is not measurably later
than the control's, so the depth difference rests on the amplitude calibration below, not on timing.

## Sample and geometry (measured)

PPS ring, ~5.5 mm thick; the camera and the four halogen lamps face the same flat face;
all holes are 3 mm diameter, drilled from the far face. Copper tape bounds the drilled
area on both sides.

- Scale **3.13 px/mm** (radial band 81 px = 25.87 mm); a hole is ~9.4 px across.
- **Inner (top) edge** of the ring, fitted per session as the maximum row gradient of the
  early heating image (`analysis.band.fit_edge`): it is **curved**, row ≈ 194 at col 189,
  194.6 at col 215, 191.3 at col 255, 183 at col 295 (`c10_cont290` fit,
  `analysis/pps_ring/hole_coords.json`). The row of holes lies 4 mm = 12.5 px below that edge, so
  it runs from frame row ~206 at col 189 up to ~195.5 at col 295.
- Tape edges are slanted lines found from the interior outwards (`fit_tapes`): left
  ~cols 172–175, right ~cols 298–300 on the hole row.
- All analysis is in **band coordinates** A[d, c] = image(edge(c) + d, c), d = distance below
  the edge, sub-pixel (`analysis.band.unwrap`).

## Corrections to the first pass

1. **Row position was never measured.** `hole_coords.json` pinned the row at
   frame row 200, cols 180/198/215/233/250 (17 px pitch), described as "from the
   operator". The user gave only "around row 205, ~4 mm below the top edge". Row 200 is
   6 px above the measured row at col 189, and at cols 233–250 it sits 3–6 px below the
   curved edge, i.e. on the edge itself, and col 180 is 9 px left of hole 1. Every
   first-pass score of h1–h5 was taken at the wrong place. Replaced:
   `analysis/pps_ring/hole_coords.json`. *Correction to this correction:* an earlier version of
   this item said the 17 px pitch "had no source". The user's layout given later (holes
   2–5 right of hole 1 over cols ~200–250, i.e. ~15 px apart) shows the pitch was close;
   its source is still not recorded.
2. **"Operator" credits.** The large hole and the scorer's thresholds were attributed to an
   operator. The user pointed out one clearly visible defect (the large hole); every other
   "operator" statement (row span, surface defect at (261, 222), stripe exclusions) was the
   earlier agent's own reading.
3. **Front/back alignment.** E0 states that `S3_hole_test` and `S3_hole_test_back` are
   pixel-aligned (phase correlation 0,0 at 59σ). They are different mountings; their
   alignment proves nothing about hole positions, and `S3_hole_test` is not used here.
4. **Annulus background on the ring edge.** The first-pass score fits a plane to an
   8–16 px annulus around each pin. On the row, 4 mm from the edge, that annulus straddles
   the edge (the image steps by the full sample/background contrast there), so every row
   score measured edge contamination, not a hole. All the "peaks on row 195–197, cols
   164/198/235–238" are at d ≈ 2–4, i.e. on the edge. The second pass models the edge and
   the tape explicitly (two-pass separable background in band coordinates).
5. **Cooling-only scoring.** Most first-pass maps were built from the cooling tail; a
   void's contrast against texture is separated by its *time shape during heating* (delayed
   onset). The second pass uses the whole record.
6. **The "surface defect" labels.** (261, 222) was labelled "surface defect, not a hole"
   with no evidence; the second pass finds its contrast present from the first frames,
   which supports a surface feature, but it remains unconfirmed (F above).
   `coords_fiducial.json` put a "surface defect" at (250, 190), read from the TSR spot in
   `sequence_analysis.ipynb`, whose saved outputs come from an older mounting; no feature of
   this mounting is there. The file was marked superseded, then removed in the 2026-12-06
   clean-up.
7. **0/5 verdicts.** "0/5 in every cycle" was right in outcome for holes 2–5 but wrong for
   hole 1, which is visible in the same data (`c03_cont240` +11.7) once scored at the right
   place with an edge-aware background.
8. **Physics budget.** The first pass used α = 0.1 mm²/s and concluded that more energy
   would reach deeper. Fitting the sound-area response gives α ≈ 0.25 (0.15–0.35) mm²/s
   for this PPS, and the binding quantity is the *relative* contrast over a hole, which
   more energy does not raise (below).

## Method (second pass)

Sample-independent code in `analysis/` (`band`, `regress`, `physics`, `inject`), ring-specific
code in `analysis/pps_ring/` (runnable as `.venv/bin/python -m analysis.pps_ring.<module>`):

| module | role |
|---|---|
| `band.py` | edge and tape fits, band unwrap, validity mask (early ΔT > 0.6 × band median, eroded; d < 3 excluded), two-pass separable background (running median along the band, then along d, sheared to follow the tape edges), disc matched filter (r = 4.7 px = hole radius), robust row noise (MAD over the same band rows, candidate columns excluded) |
| `pps_ring/bandscan.py`, `bandfig.py` | first band SNR maps per time window (ΔT, ΔT/median) |
| `regress.py`, `pps_ring/regr.py` | **texture-free regression**: per pixel, ΔT over 48 log-time bins ≈ c + b·lamp(t) + a·f(t), f = band-median response. Surface absorptivity/emissivity only scale f, so they go into a; a void changes the time shape and survives in the residual. Then the band background, the disc filter, and a **temporal matched filter** whose template is the control's own residual curve stretched in log-time by s = 1…17 (a deeper void = the same response, later). SNR against the band-row noise of the projection. |
| `pps_ring/mfscan.py`, `mffig.py` | matched-filter maps per session (`data/figures/pps_ring/regr/<session>_mf.npz`, records `data/figures/pps_ring/mfscan_v1.jsonl`), combined map and figures |
| `physics.py`, `inject.py` | heat model: axisymmetric finite-volume hole (3 mm, 118° drill point) in a 5.5 mm slab; absorbed flux q(t) fitted to the sound-area response (rise while the lamps warm, afterglow after switch-off) and convolved with the model's step response |
| `pps_ring/limit.py`, `limitfig.py` | **detection limit**: one model hole at a time added to the real binned recording on the row, full pipeline re-run, SNR read at the injected hole (`data/figures/pps_ring/limit.jsonl`, `limit.png`) |
| `pps_ring/lockin.py` | phase/amplitude per pixel over whole cycles of a periodic heat, same band SNR |
| `pps_ring/pinscan.py` | holes at their known positions against seven null pins treated identically, hole 1 kept out of the background (`pinscan.jsonl`, `pinscan.png`) |
| `pps_ring/flank.py` | is h2 more than hole 1's flank: profile anisotropy against an injected model hole, and h2's time shape against the flank's |
| `pps_ring/rowfig.py` | per-column data along the hole row and the per-column ligament limit from dense injections (`row_limit.png`, `row_limit.json`, `limit_dense.jsonl`) |

Thresholds come from the data, not from a fixed rule: random maxima of a single-session
row search reach 3–5; in the seven-heat stack, rows without known features reach 5.9–7.0
(the clutter is partly fixed-pattern: between-session correlation of the row maps
ρ = 0.14–0.36, so stacking N heats gains at most ~1/√ρ ≈ 2×).

## Sessions (second-pass scores)

Matched-filter SNR, best template stretch; "row max" = strongest row maximum away from
hole 1 (> 10 px) and the tape corner (cols < 180). Lamp distance 0.55 m throughout.

| # | session | excitation | control | hole 1 | row max elsewhere |
|---|---|---|---|---|---|
| E0 | `S3_hole_test_back` | 20 s continuous | +9.6 | +1.6 | +4.9 at (278, d 20) |
| E1 | `smoke_illum` | two 1 s flashes | — | — | plumbing test, not scored |
| E2 | `c01_cont20` | 20 s | +16.0 | +3.2 | +4.1 at (258, d 11) |
| E3 | `c02_cont60` | 60 s | +18.3 | +5.6 | +3.4 at (295, d 8) |
| E4 | `c03_cont240` | 240 s | +17.3 | **+11.7** | +4.0 at (295, d 20) |
| E5 | `c04_square` | 4 s on / 4 s off × 60 | +22.5 | +5.0 | +3.7 at (260, d 7) |
| E6 | `c05_train` | 60 s on / 60 s off × 4 | +23.0 | +6.8 | +3.6 at (226, d 20) |
| E7 | `c06_lowsquare` | 5 s on / 15 s off × 24 | +26.8 | +4.6 | +3.8 at (260, d 9) |
| E8 | `c07_cont10` | 10 s | +8.8 | +2.4 | +3.8 at (215, d 7) |
| — | `c08_train2` | none (pattern refused by the old firmware cap) | — | — | — |
| E9 | `c09_train150` | 150 s on / 150 s off × 2 | +23.9 | +8.7 | +4.5 at (223, d 18) |
| E10 | `c10_cont290` | 290 s continuous (the longest stretch allowed) | **+28.9** | +6.9 | +3.4 at (295, d 18) |
| E11 | `c11_lockin120` | 60 s on / 60 s off × 7 (120 s period, 420 s on) | +22.4 (lock-in phase +21.1) | +5.3 (phase +2.1) | +4.1 at (295, d 20), right tape edge |
| E12 | `c12_train290x3` | 290 s on / 60 s off × 3 (870 s on, the most the caps allow) | +20.7 | +5.4 | +2.8 at (295, d 19), right tape edge |
| stack | E3–E7, E9, E10 | — | +42.2 | **+13.4** | +4.6 at (223, d 17); null rows 5.9–7.0 |

**E10** `c10_cont290` (17:57): `thermography 27300 c10_cont290 300 0 --illum cont:290
--fast 9300 --every 10`; 300 pre-heat frames, lamps on 10.0–300.0 s, 11 100 frames saved,
29.77 fps (31 gaps > 0.1 s, longest 0.14 s). Probe before: +45.7 DN against `c09`
(equilibrium). Purpose: the longest continuous heat the 5-min rule allows, to see whether
more energy brings out deeper holes. It does not: the control rises to +28.9, hole 1 stays
at +6.9 (vs +11.7 at 240 s), and the row shows nothing new.

**E11** `c11_lockin120` (18:37): `thermography 45000 c11_lockin120 300 0 --illum train:60:60:7
--fast 9300 --every 5`, the first recording under the raised caps (420 s on, longest stretch
60 s, span 840 s); 45 000 grabs at 29.97 fps with no gap > 0.07 s, 16 440 saved, heating ok
(lamp frames 301–23680). Probe before: +100.1 DN vs `c10` (equilibrium). Purpose: the
excitation suited to the deep holes, a 120 s period (diffusion length √(α/πf) ≈ 3 mm at
α = 0.25 mm²/s), with six cycles for the lock-in instead of `c05`'s three. Result: the
control +22.4 (matched filter) and +21.1 (lock-in phase), hole 1 +5.3 / +2.1, nothing on the
row (`data/figures/pps_ring/lockin.jsonl`, `data/figures/pps_ring/lockin/c11_lockin120_lockin.npz`).
More on-time and the right frequency do not lift holes 2–5.

**E12** `c12_train290x3` (19:24–19:56): `thermography 58500 c12_train290x3 300 0 --illum
train:290:60:3 --fast 9300 --every 10`; lamps on 10.1–300.1, 360.1–650.1, 710.1–1000.1 s
(870 s on, each stretch 290 s, lamp frames 301–29973), 58 500 grabs at 29.97 fps, 14 220
saved, no gaps. Probe before: +86.0 DN vs `c11` (equilibrium). Purpose: the one setting
the raised caps allow that had not been run, the maximum total on-time, which this document had
first argued against (see *Negative result* below). The sample peaked at 49.4 °C camera (~59 °C
real, with the ~−8 °C bias), just under the 60 °C kept so far. Result: the control +20.7
(+24.2 in the pinned scan), hole 1 +5.4 (+30.1 pinned), and nothing new on the row. In the
matched-filter map hole 1's blob is ~2.5 px further right of the control than in the other
long heats, and h2/h1 = 0.46 instead of 0.15–0.34. Checked as a possible hole-2
contribution: in the individual time bins where hole 1's residual is clearly positive
(53, 90, 437, 1256 s) the ratio at col 204 is 0.12–0.18 and hole 1's centroid is at cols
186–189, as in `c03`/`c10`. The extra width comes from the projection, which mixes
bins of both signs, and from a strong structure in the matched-filter map next to the left tape (cols 177–183,
−1.5× to +1.6× hole 1's value depending on the background mask) that appears only in this
heat. So E12 does not show hole 2.

Lock-in phase maps (`analysis.pps_ring.lockin`, cycles after the first): the control stands out in
phase in every periodic heat (`c06` +10.5, `c04` −12.2, `c05` +28.1) but hole 1 does not
(|SNR| ≤ 3.3), so phase is weaker than the time-domain matched filter here. The strongest
phase feature of every periodic session is at cols 221–226, d 74–79 (|SNR| 15–21; frame row
~268–273): the lower end of the elongated F, outside the hole row (`data/figures/pps_ring/lockin/`).

The candidate at (223, d 17–18) is positive in all seven long heats (+0.6 to +4.5) and
+4.6 in the stack, with a later best stretch than hole 1 (s 1.5–5); fixed-pattern clutter
also repeats from heat to heat, and the stack null reaches 5.9–7.0, so it is not a
detection. If a hole 2 sits 34 px (10.9 mm) right of hole 1, this is where it would be.

## Heat model and detection limit

**Model.** Sound-area ΔT rises as t^0.69–0.76, not t^0.5: the lamp envelopes keep
warming, so the absorbed flux grows. A constant-flux 1D fit therefore gives inconsistent α
(0.29–0.88 mm²/s); with q(t) fitted (rise + afterglow) and convolved with the model's step
response, α ≈ 0.25 mm²/s fits, 0.15–0.35 bracketing it (PPS literature: 0.12–0.3).

**Calibration on the control** (`c03_cont240`; fit of measured = η·model + κ·reference +
ρ·lamp on the disc-averaged curve): the control, "nearly through", fits with a ligament of
0.15–0.75 mm and η = 0.23–0.51 at α = 0.25 (best residual at the smallest ligament; η = 0.15–0.31
at α = 0.15, 0.33–0.77 at α = 0.35). η < 1 absorbs what the model leaves out (the camera's
blur, the real drill tip, partial contact). Hole 1 with the same η gives ligament
**1.1–1.5 mm** (α 0.25–0.35; 1.5–2 mm at α 0.15); matching hole 1's *SNR* to injected holes
in the same pipeline gives **≤ 0.5–0.85 mm**. Taken together: hole 1's ligament is 0.5–1.5 mm.

**Peak relative contrast over a hole** (model, η = 0.227, α = 0.25, `c10` flux; right panel of
`limit.png`): ligament 0.5 mm 5.3 % at 18 s; 1.0 mm 2.5 % at 34 s; 1.5 mm 1.3 % at 48 s;
2.0 mm 0.8 % at 62 s; 3.0 mm 0.3 % at 88 s; 4.0 mm 0.13 % at 315 s. The contrast is a
*fraction of ΔT*: more energy raises ΔT and the hole signal together, and the clutter it is
compared with (illumination non-uniformity, texture, edge heat flow) scales with ΔT too.
That is why E10 (290 s) and E11 (420 s on) do not reveal more than E4 (240 s).

**Detection limit by injection** (`analysis.pps_ring.limit`, figure `data/figures/pps_ring/limit.png`,
records `data/figures/pps_ring/limit.jsonl`): one model hole per run at cols 200–290 on the row,
the whole pipeline re-run, SNR at the injected position (median over 7 columns):

| ligament | `c10` matched filter | `c10` relative rise | `c03` matched filter | `c03` relative rise | `c02` matched filter |
|---|---|---|---|---|---|
| 0.75 mm | 9.8 | 10.9 | 8.9 | 5.3 | 4.5 |
| 1.0 mm | 7.3 | 7.1 | 6.9 | 3.7 | 3.8 |
| 1.25 mm | 5.7 | — | 5.7 | — | 2.9 |
| 1.5 mm | 4.5 | 4.5 | 4.7 | 2.5 | 2.9 |
| 2.0 mm | 3.2 | 3.4 | 3.0 | 1.8 | 2.6 |
| 3.0 mm | 2.4 | 2.7 | 1.9 | 1.6 | 2.1 |
| (no hole) | 2.1 | 2.3 | 1.4 | 1.5 | 2.1 |
| hole 1 measured | 9.3 | 10.5 | 15.8 | 6.0 | 7.0 |

Two independent pipelines agree: in the best heats a hole is found blind (SNR ≥ 5) if its
ligament is ≤ ~1.4 mm, and would be scored at a known column (SNR ≥ 4) up to ~1.7 mm.
Beyond ~2.5 mm an injected hole is indistinguishable from no hole. The reason is
the same in both: a deep hole's contrast is late and laterally blurred (its width grows
with the ligament), so it has the time shape and spatial scale of the clutter. The
regression removes slow contrast as "texture", and the band background removes broad
contrast as "illumination". The ~2× that stacking can gain (correlated clutter) moves the
limit by ~0.5 mm, not to the 3–4 mm ligaments of the shallow holes.

**Negative result, per missing hole.** (a) Excitation covered 1 s–290 s single heats,
4–150 s trains and square waves up to 420 s total on-time (E1–E11), at the measured row,
and the maximum the caps allow, 3 × 290 s with 60 s breaks (870 s on, E12), with the control
passing in every one of them (+8.8 to +28.9). An earlier version of this paragraph explained
why the 870 s train would not be run (hole 1 weakens past 240 s; an estimated ~65–70 °C). After
the user asked to keep testing, it was run: the sample peaked at ~59 °C real, not 65–70 °C, and
the row shows nothing new, as predicted (E12). At the user's positions the holes were also scored
directly (h3–h5 at the null in all 11 heats, h2 at hole 1's flank level). (b) The calibrated model
gives each hole a contrast that falls ~2× per 0.5 mm of extra ligament, and the injections
put the visibility limit at a ligament of ~1.4–1.7 mm, while hole 1 itself sits at 0.5–1.5 mm.
With five holes of increasing depth in a 5.5 mm wall, holes 2–5 have more material over
them than hole 1; a step of ≥ 0.5–1 mm per hole already puts hole 2 at or past the limit
and holes 3–5 well beyond it (ligament ≳ 2–4 mm, contrast ≤ 0.3–0.8 %). The null is
consistent with the physics; it does not need any hole to be missing from the sample.

## Holes 2–5 at the user's positions (evening, 2026-12-02)

The user then gave the layout: hole 1 (the one found) is the most deeply drilled; the
other four lie to its right on the same row, spanning about cols 200–250. They are pinned
at frame row 206, cols 204/219/235/250 (`analysis/pps_ring/hole_coords.json`, h2–h5, marked
"user layout, approximate"). This amends correction 1 above: the first pass's 17 px pitch
was close to the real layout; what it got wrong was the row (200) and the first column (180).

**Pinned scan** (`analysis.pps_ring.pinscan`, records `data/figures/pps_ring/pinscan.jsonl`, figure
`data/figures/pps_ring/pinscan.png`). Hole 1 is kept out of the background estimate (it is
15 px from h2 and its own disc biased the old background), all other pins and seven null
pins (same row at cols 265/280, and a parallel row 22 px lower at cols 219–280) are
treated identically. Matched-filter SNR, best template stretch:

| session | control | h1 | h2 | h3 | h4 | h5 | null pins (min…max) |
|---|---|---|---|---|---|---|---|
| `c01_cont20` | +21.6 | +12.8 | +3.4 | +2.6 | +1.9 | +2.8 | 1.2…3.1 |
| `c02_cont60` | +29.1 | +30.4 | +4.6 | +1.4 | +2.0 | +1.6 | 1.0…3.3 |
| `c03_cont240` | +20.2 | +55.2 | +15.3 | +2.9 | +0.7 | +1.5 | 0.1…2.3 |
| `c04_square` | +25.2 | +24.4 | +7.5 | +1.3 | +1.4 | +2.9 | 1.2…2.8 |
| `c05_train` | +27.0 | +31.8 | +9.4 | +2.8 | +1.6 | +2.7 | 0.9…2.5 |
| `c06_lowsquare` | +36.4 | +25.1 | +4.7 | +1.9 | +1.2 | +0.9 | 0.6…2.2 |
| `c07_cont10` | +13.5 | +12.2 | +4.1 | +1.2 | +2.5 | +1.8 | 1.5…3.1 |
| `c09_train150` | +27.6 | +48.3 | +10.8 | +3.1 | +1.1 | +2.1 | 1.0…2.2 |
| `c10_cont290` | +35.8 | +59.3 | +16.7 | +1.7 | +1.1 | +2.1 | 0.8…2.8 |
| `c11_lockin120` | +26.5 | +22.5 | +6.8 | +1.7 | +0.4 | +2.0 | 0.2…2.6 |
| `c12_train290x3` | +24.2 | +30.1 | +13.9 | +1.5 | +0.5 | +1.5 | 0.1…1.9 |
| mean over sessions | | 32.0 | 8.9 | 2.01 | 1.31 | 2.00 | null-pin means 1.32…1.95 |

- **h3, h4, h5: at null level.** Their session means (2.01, 1.31, 2.00) sit at the top edge
  of the seven null-pin means (1.32–1.95) or below them: h3 and h5 rank first of eight, which
  random clutter does one time in eight, and only by 0.05; h4 ranks last. Per session, a pin
  beats the maximum of its seven nulls by chance one time in eight: h3 does so in 3 of 11
  heats (`c03` 2.9 vs 2.3, `c05` 2.8 vs 2.5, `c09` 3.1 vs 2.2; binomial chance ≥ 3 of 11:
  0.15, higher still since the clutter repeats between heats), h5 in 2 (chance 0.41), h4 in
  none. No value at h3–h5 reaches the known-position threshold of 4 in any heat.
- **Stacked:** the hole-1-masked matched-filter maps of all 11 heats are summed per
  template stretch and renormalised by their own row noise, the same procedure as the
  blind stack. At the pins this gives h1 +50.2, h2 +14.6, h3 +1.7, h4 −0.1 and h5 +1.8,
  against seven null pins at +0.5 to +2.1. The 9 long heats alone give h3 +2.0, h4 0.0
  and h5 +1.4, against nulls at +0.4 to +2.4. Stacking does not lift any of them out of
  the null, and h2 stays at 0.29–0.33 of hole 1.
- **h2 is high in every session (+3.4 to +16.7), but it is hole 1's flank**, not a second
  hole: its value is a near-constant 0.15–0.34 of hole 1's in every session up to E11 (E12:
  0.46, explained under E12 above), including the
  10 s and 20 s heats, which cannot reach a hole drilled less deep than hole 1. The row
  profile falls smoothly from hole 1 (c03: 54 at col 189, 24.5 at 198, 12.2 at 204, 4.8 at
  213) with no separate peak (`analysis.pps_ring.flank`). A model hole injected with the same
  geometry (the same distance from the right tape, col 285–288) has a flank of 0.15–0.26 of
  its peak at 15 px, against hole 1's 0.22–0.24: `c03` is fully explained, `c10` leaves at
  most ~0.1 of hole 1's peak. The time-shape test (h2's curve against hole 1's own flank
  curve, scaled) shows no later component, which a hole under more material would add.
- *Withdrawn:* a first version of the pinned scan masked all five discs out of the
  background. At a 15 px pitch the radius-8 discs merge into one masked span (cols
  181–258), the separable median then has no data across it, and the illumination gradient
  reads as signal (h1 43, h2 16, h3 15, with h3 still at +12–14 in the 10–20 s heats). Those
  numbers are not used.

**Detection limit at each pin** (`analysis.pps_ring.limit --row 206 --cols 204,219,235,250
--mask-pins`, records `data/figures/pps_ring/limit_pins_masked.jsonl`): one model hole injected
at the pin, hole 1 masked as above, SNR at the pin; a hole is "seen" when it beats the
session's null-pin maximum (`c10` 2.8, `c03` 2.3, `c02` 3.3):

| pin | `c10_cont290` (ligament 1.0 / 1.5 / 2.0 / 2.5 mm) | `c03_cont240` | `c02_cont60` | limit (best session) |
|---|---|---|---|---|
| h2 (204) | 25.7 / 22.7 / 21.5 / 20.7 on a flank of 16.7 | 22.2 / 20.0 / 18.7 / 18.0 on 15.3 | 6.9 / 5.8 / 5.2 / 4.9 on 4.6 | set by hole 1's flank: an h2 contributing < ~0.1 of hole 1 hides in it, i.e. ligament ≳ ℓ1 + 1–1.5 mm |
| h3 (219) | 6.8 / 4.1 / 3.1 / 2.6 | 8.0 / 5.6 / 4.9 / 4.6 (data alone 2.9) | 4.1 / 2.5 / 1.8 / 1.6 | ~2.3 mm |
| h4 (235) | 10.2 / 5.2 / 2.9 / 2.0 | 5.1 / 2.2 / 1.4 / 1.1 | 4.1 / 2.7 / 2.0 / 1.8 | ~2.0 mm |
| h5 (250) | 10.3 / 6.6 / 4.8 / 3.9 | 4.7 / 3.2 / 2.1 / 1.4 | 4.7 / 3.3 / 2.6 / 2.3 | ~2.5–3 mm |

At known positions the limit is 2–3 mm of ligament, about 0.5–1 mm more than the blind
limit, and the data at h3–h5 sit at the null. With hole 1 at 0.5–1.5 mm and the four
others drilled less deep, the per-hole statement is: h3, h4, h5 each have a ligament
above ~2–3 mm (contrast below ~0.3–0.8 % of ΔT in the model), or they would have been
seen at their positions; h2's ligament exceeds hole 1's by more than ~1–1.5 mm, or it
would stand out of hole 1's flank. Holes drilled to decreasing depth, hole 2 at least
~1–1.5 mm shallower than hole 1 and each further hole ~0.5 mm shallower again, satisfy all
four statements at once, so the null needs nothing unusual
from the sample. A depth gauge on the drilled face would test it directly.

**Other columns and other filters, same answer.**

- *Pitch.* The user's columns are approximate. At a 5.5 mm pitch (17.2 px: cols
  206/223/241/258, which would put h3 on the (223, d 17) candidate) the pinned scan gives
  session means h3 1.84, h4 1.65, h5 1.60 against null-pin means 1.32–1.95, and h2/h1 0.25
  (`analysis.pps_ring.pinscan --cols 206,223,241,258`, `data/figures/pps_ring/pinscan_pitch17.jsonl`).
- *Model filters* (`analysis.pps_ring.modelmf`, `data/figures/pps_ring/modelmf_whiten.jsonl`,
  `modelmf_window.jsonl`). Two filters built for a deep hole, not for the control:
  - (i) the pipeline's own response to a model hole of ligament ℓ over a ±9 px window and
    all time bins, used as a spatio-temporal template;
  - (ii) the model hole's curve at its centre, projected after whitening by the clutter's
    covariance between time bins, estimated on hole-free band pixels and shrunk 30 % to its
    diagonal. The clutter is not white in time, so this is the optimal linear detector if
    the hole has a time shape the clutter lacks.

  Injected at the pins at ℓ = 2 mm, (ii) gives h3/h4/h5 = 4.7/2.2/3.8 in `c10` and
  4.2/0.6/1.8 in `c03`. The control-template filter above gives 3.1/2.9/4.8 and 4.9/1.4/2.1
  on the same injections. Filter (i) does worse (1.1/1.2/2.6 in `c10`). At ℓ = 1 mm, (ii)
  reaches 6.4–10.8. The data at the pins stay at the null-pin level under both: h3
  2.2–2.9 against nulls up to 2.4, h4 and h5 ≤ 1.8. The deep hole's response has the time
  shape of the clutter, so no linear filter of these recordings separates the two. This is
  the software limit.

The per-position figure for the blind search (`data/figures/pps_ring/row_limit.png`,
`analysis.pps_ring.rowfig`) shows the same along the whole row: the data (top) and the largest
ligament still seen at each column (bottom, from injections every 7 px into `c03` and `c10`,
hole 1 not masked, so the limit drops to ~0.5–0.7 mm next to it at col 203). The stack of
the nine long heats (E3–E7, E9–E12, renormalised by its own row noise) peaks at +3.7 at
col 227 away from hole 1, below the blind threshold of 5.

## Proposed physical changes (not performed)

By expected payoff, with the evidence for each:

1. **Uniform matte coating on the imaged face** (thin graphite or high-emissivity black
   paint, removable). The clutter that hides deep holes is partly fixed-pattern
   (between-heat correlation 0.14–0.36) and texture-like: emissivity/absorptivity variation
   and specular lamp reflections (saturated reflector pixels in every heat). With a uniform
   surface the regression step that throws away slow contrast is no longer needed, and the
   raw relative contrast can be used directly: the model puts a 2 mm ligament at 0.8 % and
   3 mm at 0.3 % of ΔT, against a temporal noise of 0.02–0.03 % of ΔT in the disc-filtered
   maps at 30–100 s (`c10`). This is the change that can move the limit past 2 mm.
2. **More uniform illumination**: the right half of the row gets clearly less ΔT
   (`mf_frame.png`, left panel), and the band background has to remove that gradient,
   taking a deep hole's broad contrast with it. A diffuser or a symmetric lamp
   arrangement around the row lets the background window grow past a deep hole's width.
3. **Ground truth for the row**: the user's layout gives the columns approximately
   (scored above). A photograph of the drilled face with a scale, or one recording viewing
   the drilled face, would fix them to a pixel; the (223, d 17) candidate, 4 px right of and
   5 px below the h3 pin, could then be confirmed or dropped. A depth measurement of the holes
   (depth gauge) would turn the model's ligament scale into a check rather than an estimate.
4. **Overnight repeats** of the 240–290 s heat for stacking are possible with the current
   setup, but are capped at ~2× in SNR by the correlated clutter: worth it only after (1).

## Hardware changes in this pass

- Lamp rule enforced per **on-stretch**: `MAX_ON_STRETCH_SEC = 300` in the Pico firmware and
  `kMaxOnStretchSec` in `thermography`, off phases under 5 s merging stretches, plus a relay
  watchdog in firmware; totals raised to `MAX_HEATING_SEC = 900`, `MAX_PATTERN_SPAN_SEC = 1800`.
  Uploaded 2026-12-02 ~18:33; on the board, `pattern 200000 1000 2` and `pattern 290000 60000 4`
  are refused. Simulated-clock test: `acquisition/pico_firmware/test_limits.py` (all pass).
- `--lamp-cont` / `--lamp-flash` stop by themselves after 5 min.

## Cycle protocol (second pass)

```bash
source /opt/pleora/ebus_sdk/Ubuntu-22.04-x86_64/bin/set_puregev_env.sh
# 1. back at equilibrium? (within ±150 DN of the previous session's baseline, ≥ 5 min after the last heat)
./acquisition/camera/build/thermography --probe 60 --dump /tmp/probe.bin
.venv/bin/python -m analysis.equilibrium --ref data/<previous_session> /tmp/probe.bin
# 2. record (example E10): 300 pre-heat frames, 30 fps through the heat, 3 fps after
./acquisition/camera/build/thermography 27300 c10_cont290 300 0 --illum cont:290 --fast 9300 --every 10
# on any abnormal exit: send "pattern stop" / "lamp off" to the Pico at once
# 3. maps and scores
.venv/bin/python -m analysis.pps_ring.mfscan c10_cont290 --out data/figures/pps_ring/mfscan_v1.jsonl   # matched-filter maps
.venv/bin/python -m analysis.pps_ring.mffig                         # figures
.venv/bin/python -m analysis.pps_ring.lockin c11_lockin120          # periodic heats
.venv/bin/python -m analysis.pps_ring.limit c10_cont290 --eta 0.227 --cols 200,215,230,245,260,275,290 \
    --out data/figures/pps_ring/limit.jsonl                    # detection limit (add --method rel)
```

Raw-DN equilibrium before each new heat of this pass: E10 +45.7 DN vs `c09`; E11 +100.1 DN
vs `c10` (+52.5 vs `c09`), 34 min after E10's lamps went off; E12 +86.0 DN vs `c11`.
