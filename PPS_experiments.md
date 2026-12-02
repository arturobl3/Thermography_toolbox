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

1. |plane-SNR| ≥ 3: a sigma-clipped plane is fitted to an annulus (8…16 px) around the
   nominal point, SNR = median residual inside a 6 px disc / robust sigma (1.4826·MAD)
   of the annulus residuals. The magnitude is tested, the sign is kept: on a
   cooling-rate map a void is *cold*, on a DFT-amplitude map the same void is positive.
2. a same-sign residual blob of ≥ 8 px reaches within 8 px of the nominal point
   (a hole is a ~12 px disc, not a hot pixel),
3. **compact**: the same statistic on the map band-passed at the hole scale (DoG
   σ 2/10 px, noise from the same annulus) is ≥ 2.5. Rules 1–2 alone are fooled by a
   broad plateau: in `c03_cont240` h4 passes them (SNR +3.07, blob 356 px, peak 5.1 px
   off) at a place where the maps of that cycle show no feature at all (band +2.35),
   while the known-visible large hole reaches band +6.2 (contrast, E0) and +3.9
   (`ppt:part=amp,freq=0.01`, E3). The band test is scale-selective, not noise-immune:
   in `c04_square`'s 0.005 Hz phase tail a speckle blob 16 px off nominal reaches
   band −3.6, so rule 2 (centring) is what has to carry the position.
4. all 5 pass from a **single acquisition** (one session folder).

Scored by `analysis/score.py:score_map`, driven by `analysis/report.py`; coordinates in
`analysis/hole_coords.json` (`h1…h5`, row 200, cols 180/198/215/233/250). Results carry
`pass` (rules 1–2) and `pass_compact` (1–3); `analysis/summarize.py` prints both. 1–4
passing is a partial result, worth reporting, not a stop.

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
| E1 | `smoke_illum` (2026-12-02 14:46) | `train:1:1:2`: two 1 s flashes, lamps on frames 61–150, 0.55 m | 240 frames, 8 s at 30 fps | `ppt:part=amp,freq=0.01` | +1.98 | +2.38 | +2.11 | +1.26 | +0.73 | +0.98 (`tsr:order=2,coef=2`) | plumbing test, not a candidate: 2 s total on-time. Every hole fails, blobs 3–232 px with peaks 11–18 px off nominal; the **large hole, visible in E0, drops to \|SNR\| ≤ 1** — 2 s of lamps is below the detection floor. Heating control verified on hardware: `heating: ok`, 60 labelled `lamp_on` rows, Pico ran the pattern unblocked. |
| E2 | `c01_cont20` (2026-12-02 14:50) | `cont:20`, lamps on frames 1–600, 0.55 m | 9000 grabs / 1710 saved: 30 s at 30 fps then 270 s at 3 fps, 300 s total | fast window `ppt:part=amp,freq=0.01` | +1.80 | −2.21 | +2.61 | −1.26 | +0.88 | **+3.41 PASS** | 1/6. The known-visible large hole **passes** (blob 121 px, peak 1 px off nominal, matched 2.54) on the low-frequency amplitude map over 10 s of cooling; the 5 row holes stay invisible (best \|SNR\| 2.61, h3 on `tsr:order=2,coef=2`, blob 324 px at 6.1 px — only the SNR ≥ 3 rule fails). 20 s reaches ~1.6 mm, so the row holes are probed far above their depth. Surface ΔT 3.44 °C at the end of heating. Alignment 47σ, shift (−1,0): the sample has not moved since the coordinates were pinned. |
| E3 | `c02_cont60` (2026-12-02 14:58) | `cont:60`, lamps on frames 1–1799, 0.55 m, ROI 160–290/130–300 | 18000 grabs / 3690 saved: 70 s at 30 fps then 530 s at 3 fps, 600 s total | fast window `tsr:order=2,coef=2` (holes) / `ppt:part=amp,freq=0.01` (control) | +2.16 | +3.04 | **+3.38** | +2.61 | +0.97 | **+4.40 PASS** (`contrast`) | 0/5 holes, control passes 3 maps: the large hole passes on `ppt:part=amp,freq=0.01` (+4.10, blob 138 px, 3.2 px off) and on `contrast:t0=100,t1=400` (−4.40: the void cools faster, so late−early is negative while its DFT amplitude is positive). Row holes now reach SNR 3.0–3.4 but their 333–367 px blobs peak 15.8–17.7 px off nominal → the centring rule rejects them: that is background gradient, not a 12 px hole. Surface ΔT 7.74 °C at the end of heating (c01: 3.44 °C), scaling ≈ √t. Alignment (0,0) at 42σ. |
| E4 | `c03_cont240` (2026-12-02 15:09) | `cont:240`, lamps on frames 1–7195, 0.55 m, ROI 160–290/130–300 | 36000 grabs / 10350 saved: 250 s at 30 fps then 950 s at 3 fps, 1200 s total | fast `ppt:part=amp,freq=0.01` / tail `pct:comp=1` | −3.08 | **+4.55** | +3.36 | **+3.07** | +2.09 | **−3.40** (`contrast`) | 0/5 compact. h2 (tail `pct:comp=1`, blob 341 px, 3.2 px off, band +1.95) and h4 (fast `ppt:part=amp,freq=0.01`, blob 356 px, 5.1 px off, band +2.35) pass rules 1–2 and fail rule 3; the overview maps of this cycle (first 10 s and 150–700 s of cooling, `data/figures/c03_fast_holes.png`) show **no feature at all in the row band** – plateaus, exactly what rule 3 exists to reject. The only compact features of a 240 s cycle are the large hole (241,185) and the surface defect (261,225). Control −3.40 / band −2.49, just under 2.5. 240 s of lamps = δ 5.5 mm, the full 5 mm wall: the deep holes are now probed *at* their depth and still give nothing defect-scale. Sample ΔT at end of heating 7.5 °C; p99 20 °C with saturated reflector pixels. |
| E5 | `c04_square` (2026-12-02 15:32) | `square:8:50:480` (4 s on / 4 s off, 60 cycles), lamps on frames 1–14291, 0.55 m, ROI 160–290/130–300 | 27000 grabs / 4590 saved: 70 s at 30 fps then 830 s at 3 fps, 900 s total; on-time 240 s in a 480 s span | mod window (30 fps rows 0–2100) `lockin:freq=0.125,part=amp` | +1.96 | +3.34 (`tsr`) | −3.47 (`lockin re`) | +3.32 (`tsr`) | +1.34 | **+3.88** (`lockin` amp, 0.125 Hz) | 0/5. Lock-in at the modulation frequency is the cleanest map of the campaign: the lamp stripes are DC, so the large hole stands out as a round compact blob at (238,186) and the surface defect at (262,224), while the row band (200, 180–250) shows **nothing** – figure `data/figures/c04_mod_lockin.png`. Row holes reach 1.96–3.47 with peaks 10.0–16.5 px off and band 1.0–2.0 → plateaus again, so E4's energy delivered through a modulated 240 s also probes 5.5 mm and returns no hole signal. Control band +1.82: on amplitude-type maps the band statistic runs lower than on contrast maps (the threshold is calibrated on the latter). Cooling tail (`data/figures/c04_tail.png`) has no defect-scale feature in the row band. Alignment 23σ, shift (0,2) – weakest so far. |
| E6 | `c05_train` (2026-12-02 15:48) | `train:60:60:4` (four 60 s flashes), lamps on frames 1–12591, 0.55 m, ROI 160–290/130–300 | 27000 grabs / 4590 saved: 70 s at 30 fps then 830 s at 3 fps, 900 s total; on-time 240 s in a 480 s span | tail `pct:comp=1` / mod `ppt:part=amp,freq=0.01` | +2.44 | **+4.72** | +3.88 | +3.44 | +1.45 | **−4.00 PASS-compact** (`pct:comp=1`) | 0/5, **best control of the campaign**: the large hole passes all rules (band −3.96, peak 2.2 px off, blob 121 px) on `pct:comp=1` over the first flash. h2 reaches +4.72 with the blob 4.0 px off nominal and band +2.20 → 0.3 short of rule 3; h4 +3.44 (7.1 px off, band +1.72) likewise; h3 +3.88/band +3.24 is compact but its peak lands on h2's nominal (17.5 px off). Every peak of the row sits on **row 195–196** at cols 164 / 198 / 238 – spacing 36–40 px, not the 17 px pitch of the drilled row, so these are three features, not five holes. Four 60 s flashes (240 s on-time, ΔT lower-peaked than E4) give the same verdict: nothing defect-scale at the drilled row. |
| E7 | `c06_lowsquare` (2026-12-02 16:07) | `square:20:25:480` (5 s on / 15 s off, 24 pulses at 0.05 Hz), lamps on frames 1–13950, 0.55 m, ROI 160–290/130–300 | 27000 grabs / 4590 saved: 70 s at 30 fps then 830 s at 3 fps, 900 s total; on-time 120 s in a 480 s span | mod window (30 fps rows 0–2100) `lockin:freq=0.05,part=amp` | +2.96 | +4.47 (tail `pct`) | +3.68 | +3.22 | +1.85 | **+5.78 PASS-compact** | **Best control of the campaign**: +5.78, band +3.13, peak (238,188) 4.2 px off, blob 158 px, matched 4.51. The lowest modulation frequency gives the cleanest map (σ 1.75e3, `data/figures/c06_mod_lockin.png`): a round compact blob at the large hole, one at the surface defect, and **nothing compact in the row band**. On that same map h2 (+3.20, peak 4.0 px off) and h4 (+3.09, 5.4 px off) pass rules 1–2 – the best-centred hole passes of the campaign – with band +1.38 / +1.23 and 308–320 px blobs, i.e. plateaus ~20 px wide, not 12 px holes; their peaks are again (196,198) and (195,235), row 195–196, 37 px apart. 120 s on-time spread over 24 × 5 s flashes keeps the surface cool (gate probe afterwards +74.6 DN, the lowest of the campaign) and δ(120 s) = 3.9 mm, so the deepest hole is probed above its depth. |
| E8 | `c07_cont10` (2026-12-02 16:23) | `cont:10`, lamps on frames 1–301, 0.55 m, ROI 160–290/130–300 | 9000 grabs / 1710 saved: 30 s at 30 fps then 270 s at 3 fps, 300 s total | 20 windows/maps, best `tail/ppt:part=amp,freq=0.005` | −2.68 | −3.13 | **+3.30** | +2.80 | −2.15 | −2.99 (`rate:t0=300,t1=900`) | 0/5 compact. h3 passes rules 1–2 on `pct:comp=1` (peak (196,214), 4.1 px off, blob 325 px, band +1.84 → rule 3 fails). The control misses rule 1 by 0.01 (−2.99, band −2.05, 4.2 px off, matched 2.46): with 10 s of lamps, δ = 1.13 mm, even the large hole is under-probed – the expected floor, and a useful negative: the criterion does not manufacture a detection where the diffusion depth cannot reach. Row peaks again on row 196–197. |
| E9 | `c09_train150` (2026-12-02 16:39) | `train:150:150:2` (two 150 s flashes), lamps on frames 1–13488, 0.55 m, ROI 160–290/130–300 | 36000 grabs / 5490 saved: 70 s at 30 fps then 1130 s at 3 fps, 1200 s total; on-time 300 s in a 600 s span | tail `pct:comp=1` | +2.19 | **+4.44** | +4.24 | +3.72 | +1.52 | −3.01 / band **−5.83** (`pct:comp=1`) | 0/5. h2 +4.44 (peak (196,201), 5.0 px off, band +2.16) is the campaign's second-closest call, 0.34 short of rule 3; h4 +3.72 has a compact band (+2.57) and fails only centring (10.0 px off). The **control gets weaker at the deepest excitation**: best +2.98 (`ppt:amp` 0.01, 3.2 px off, band +2.74), missing rule 1 by 0.02, while `pct:comp=1` gives −3.01 with band −5.83 at a peak 17 px off. Median sample temperature during heating 32 °C (p99 45 °C, saturated pixels above 150 °C). Maps `c09_flash1.png`, `c09_tail.png`: compact blobs at (238,185) and (262,225) on `pct`, `tsr` and the tail's 1/300 s lock-in, nothing in the row band. Caveat on the flash window: `lockin:freq=0.003333` over 70 s is a quarter of a period, so its numbers (h2 +3.09, control +1.18) are an artifact, recorded here so they are not read as evidence. |

E0 conclusions: (i) the criterion is calibrated against a known-visible and a
known-invisible defect in the same data; (ii) long excitation (≈240 s) plus a long
cooling record is required, so `thermography` gains `--illum` patterns, `--fast`/`--every`
decimation and a `--probe` mode, and the Pico firmware gains non-blocking pattern execution.

**Map-parameter sweep on the 20 s data (E0, ROI 160–290/130–300, frames 250–1500,
`score_defect_map --sweep`)**: every family stays under |SNR| 2.0 and 0/5 pass —
`rate` −1.98 (h3, blob 199 px, 13.9 px off), `logslope` −1.86 (h3, 174 px, 5.4 px off),
`pct:comp=1/2` −1.7, `tsr` variants ≤ 1.5, `hos:skew`/`hos:m5` −1.56,
`ppt:phase` at 0.02/0.05/0.1 Hz −1.3/−0.2/−0.2, `ppt:amp` ≤ 1.2, `dmd:mode=1` −0.84,
`contrast` −1.71. h3 (third of the row) is the consistent strongest candidate, reaching
a 174–199 px blob **5.4 px** off nominal on `logslope` while failing only the SNR ≥ 3
rule. Conclusion: no choice of map compensates for 20 s of excitation; the excitation
duration and the cooling window are the binding constraints, so the cycles below vary
those and keep the scoring fixed.

**What the maps of the 60 s cycle look like** (`data/figures/c02_fast_holes.png`, ROI
160–270/150–280, rows 1800–2100 = the first 10 s of cooling at 30 fps, raw display):
`ppt:part=amp,freq=0.01` shows one compact round hot blob, centred **(241,185)** — the
large hole, 15 px across, the only compact feature in the map — plus a smaller one at
**(265,223)**, the surface defect the operator flagged. `contrast`/`logslope` show the
same two features with the opposite sign (the voids cool faster). The band around
**row 200, cols 180–250**, where the 5-hole row sits, carries no compact feature at all,
only the broad illumination gradient (the blue edge at col < 165 is the copper tape). So
the pinned row coordinates have never been confirmed by a visible thermal feature; the
240 s cycle (δ = 5.5 mm = the whole wall) is the decisive test, and if blobs appear in
that band their positions will be read off and the coordinates refined.

## Campaign verdict (2026-12-02)

Ten acquisitions scored under the four rules — E0 (existing 20 s), E1 (2 s), E2 (20 s),
E3 (60 s), E4 (240 s continuous), E5 (8 s square at 50 %, 240 s on-time), E6 (four 60 s
flashes), E7 (0.05 Hz square, 120 s on-time), E8 (10 s), E9 (two 150 s flashes, 300 s
on-time). Per cycle: the 30 fps window, the
decimated 3 fps tail, and PPT phase/amplitude, PCT components, TSR, HOS, DMD, contrast,
rate, logslope, peak, lock-in at the modulation frequency (≈14–20 maps each, all in
`data/figures/scores_*.jsonl`). **No cycle gives a single compact pass on the drilled
row: 0/5 every time**, and no parameter choice changes that.

The parameter sweep on the best cycle (`c06_lowsquare`, 30 fps modulated window, 28 maps:
`pct` comps 1–5, `hos` skew/kurtosis/m5, `dmd` modes 0–3 at `truncation` 10 and 20, `tsr`
order 2–4 × coef, `tsr_r2`, `peak`, `logslope`, `rate`, `contrast`, `lockin` at
0.025/0.05/0.1/0.2 Hz — `data/figures/sweep_e7holes.jsonl`, 140 (map, hole) pairs) ends at
**max |band SNR| = 2.45**, below rule 3's 2.5, and that maximum is on a row whose SNR is
0.99. Its best rule-1/2 passes are `contrast:t0=0,t1=1500` at h2 (−3.48, peak 4.5 px off,
band −1.48) and `lockin:freq=0.05,part=amp` at h4 (+3.09, 5.4 px off, band +1.23); on the
same window and with the same noise estimate the control reaches band +3.13. Peaks again
on row 195–196, cols 189–238.

A second sweep on the train cycle's 830 s tail (10 maps: `pct` comps 1–6, `hos:skew`,
`dmd:mode=2`, `tsr:order=3,coef=3`, `lockin` at the 120 s train period —
`data/figures/sweep_e6tail.jsonl`) confirms `pct:comp=1` as the best of that family (every
later component lowers h2's SNR) and leaves **h2 at +4.72 / band +2.20 / 4.0 px off** as
the campaign's closest call, 0.3 short of rule 3. h3 (+3.88, band +3.24) passes the band
test outright but peaks on h2's nominal, 17.5 px away.

The controls behave as designed, which is what makes the negative believable:

| cycle | control (large hole) | rule |
|---|---|---|
| E0 `S3_hole_test_back` | +5.22 / band +6.18 (`contrast`) | all 4 |
| E3 `c01_cont20` | +3.41 / +3.85 (`ppt:amp` 0.01) | all 4 |
| E6 `c05_train` | −4.00 / −3.96 (`pct:comp=1`) | all 4 |
| E7 `c06_lowsquare` | +5.78 / +3.13 (`lockin` 0.05 Hz, matched 4.51) | all 4 |
| E2 `c02_cont60` | −4.40 / −2.57 (`contrast`) | 1–2 |
| E4 `c03_cont240` | −3.40 / −2.49 (`contrast`) | 1–2 |
| E5 `c04_square` | +3.88 / +1.82 (`lockin` 0.125 Hz) | 1–2 |
| E8 `c07_cont10` | −2.99 / −2.05 (`rate`) | fails rule 1 by 0.01, δ = 1.13 mm: under-probed |
| E9 `c09_train150` | +2.98 / +2.74 (`ppt:amp` 0.01, 3.2 px off) | fails rule 1 by 0.02; `pct:comp=1` gives −3.01 with band −5.83, peak 17 px off |

Every row-hole peak in every cycle lands on **row 195–197**, at columns **164, 198,
235–238** — spacing 36–40 px, not the 17 px pitch of the drilled row. Three features,
not five, sitting on a ~60 px plateau: its band SNR reaches at most +2.66 (h3, E9 tail
`pct:comp=1`), and every one of those peaks is 10–18 px off nominal, so no map produces a
hole-scale blob *at* any of the five pinned positions. The maps of the long cycles
(E4 `c03_fast_holes.png`, E5 `c04_mod_lockin.png`, E7 `c06_mod_lockin.png`, E9
`c09_flash1.png` and `c09_tail.png`) show compact round blobs only at the large hole
(238,186) and at the surface defect the operator flagged, (262,225) — that defect is the
sample's strongest repeatable sub-surface response, and it passes in E4/E5/E6/E7/E9.

Conclusion on this sample, this lamp geometry at 0.55 m, under this criterion: the drilled
row produces no detectable thermal contrast at any excitation from 2 s to 300 s of
on-time — continuous, modulated or flashed. At the top of the range a new effect shows
up: after 300 s of lamps the whole 5 mm wall is hot, the plane's annulus sits on the same
warm bulk as the void, and even the control's plane-normalised SNR shrinks (+2.98, band
+2.74) while the compactness statistic stays high. More energy lowers the contrast of
everything; it does not raise the holes.

Next steps, by expected payoff:

1. **Settle the row geometry.** The peaks on row 195–197 with a 37 px pitch say the
   pinned row/pitch are wrong. The drilling drawing, or a photograph of the drilled face
   with a scale, fixes it in one step; then the pins move and the plateau's edges become
   interpretable.
2. **Contact temperature during a long heat.** A thermocouple on the row gives the real
   surface ΔT: the camera's high percentiles saturate on reflector pixels, so ΔT is only
   trustworthy at the median.
3. **More energy — capped by the Pico.** E4/E7 reach δ 3.9–5.5 mm and the deepest holes
   are 4.2 mm, but `MAX_HEATING_SEC = 300` caps the relay-on time of **one command** —
   a continuous pulse and a whole pattern alike — and `MAX_PATTERN_SPAN_SEC = 900` caps
   the span, so 480 s of on-time is unavailable: `train:240:240:2` was rejected by the
   firmware (that attempt is `data/c08_train2`, 1127 frames recorded with no heating).
   The deepest cycle the firmware allows is 300 s of on-time in ≤ 900 s, which is E9
   `train:150:150:2` (δ 6.2 mm). Going past that means raising the two firmware
   constants and re-uploading `main.py` — a lamp-duty decision, not an analysis one.
   `thermography` now mirrors both caps, so an over-long pattern fails before the camera
   is opened instead of wasting a recording.
4. **Emissivity.** The copper-tape edges and lamp reflections dominate every map
   background; a matte coating would remove the structure the plane fit has to survive.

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
./build/thermography --probe 60 --roi 160,290,130,300 --dump /tmp/probe.bin
../../.venv/bin/python -m analysis.equilibrium --ref data/<previous_session> /tmp/probe.bin

# 2. record one cycle (example: the 60 s heat) - 30 fps while it matters, 3 fps after
./build/thermography 18000 <name> 0 0 --illum cont:60 --fast 2100 --every 10

# 3. score every hole, both sampling windows, in the hole ROI (keeps the arrays in RAM)
cd ../.. && .venv/bin/python -m analysis.report <name> --roi 160,290,130,300 \
    --max-frames 1600 --align-to S3_hole_test_back --out data/figures/scores_roi.jsonl
.venv/bin/python -m analysis.report <name> --roi 160,290,130,300 --max-frames 1600 \
    --coords analysis/coords_reference.json --align-to S3_hole_test_back \
    --out data/figures/scores_roi.jsonl
.venv/bin/python -m analysis.summarize data/figures/scores_roi.jsonl
```

Raw-DN baselines (`analysis/equilibrium.py`: mean of the first 150 frames of `raw/`, the
quantity the equilibrium check compares): `S3_hole_test_back` 7243.5, `S3_hole_test`
7267.9, `S4b` 7207.5, `S5` 7201.0 (2026-11-20), and today `smoke_illum` 7176.6,
`c01_cont20` 7273.9, `c02_cont60` 7286.0 — every new cycle within ±70 DN of the pinned
session, so each heat started at the same sample temperature. The probe before the 240 s
heat read 7333.1 in ROI 160–290/130–300 with 0.16 DN/s drift (a probe ROI mean is only
comparable with other probes of that ROI). `analysis/report.py` prints `dn_baseline` as
the mean of the first 150 **calibrated** frames (7179.3 for c01, 7199.7 for c02), a
different quantity: do not mix the two.

## Tooling additions

| Tool | Purpose |
|---|---|
| `analysis/report.py` | one JSON line per session and per (window, map, hole): SNR, peak, blob, pass. Scores a `fast` (30 fps) and a `tail` (decimated) window, drops frequencies above 0.42/dt, aligns with `--align-to`, `--rot`, `--shift` |
| `analysis/equilibrium.py` | raw-DN level of probe frames and sessions, `delta_dn` against a reference, `EQUILIBRIUM`/`NOT_SETTLED` |
| `analysis/session.py` | `den_baseline_of()` for the level check; stacks are cached in `data/.cache/` |

## Planned cycles

One heat per cycle, scored with the same fixed criterion, ROI 160–290/130–300, both
coordinate sets, aligned to `S3_hole_test_back`. Lamp-on time never exceeds 300 s
(firmware cap); between cycles the probe must show the sample back at the previous
cycle's DN level.

| id | session | excitation | on-time | span | record | probes |
|---|---|---|---|---|---|---|
| E3 | `c02_cont60` | `cont:60` | 60 s | 60 s | 600 s, 30 fps to frame 2100 then 3 fps | 2.8 mm diffusion |
| E4 | `c03_cont240` | `cont:240` | 240 s | 240 s | 1200 s, 30 fps to frame 7500 then 3 fps | 5.5 mm = full wall |
| E5 | `c04_square` | `square:8:50:480` | 240 s | 480 s | 900 s, 30 fps to frame 2100 then 3 fps | same energy as E4, modulated at 0.125 Hz → lock-in. **Recorded 15:32, scored (E5 row above): 0/5** |
| E6 | `c05_train` | `train:60:60:4` | 240 s | 480 s | 900 s, 30 fps to frame 2100 then 3 fps | four 60 s flashes, lower peak temperature than E4. **Recorded 15:48, scored (E6 row): 0/5, control −4.00 compact** |
| E7 | `c06_lowsquare` | `square:20:25:480` | 120 s | 480 s | 900 s, 30 fps to frame 2100 then 3 fps | long, low-power: 5 s flashes at 0.05 Hz. **Recorded 16:07, scored (E7 row): 0/5, control +5.78 compact** |
| E8 | `c07_cont10` | `cont:10` | 10 s | 10 s | 300 s, 30 fps to frame 900 then 3 fps | short intense: shallow band only. **Recorded 16:23, scored (E8 row): 0/5, control −2.99** |
| E9 | `c09_train150` | `train:150:150:2` | 300 s | 600 s | 1200 s, 30 fps to frame 2100 then 3 fps | the deepest the Pico allows: 300 s of relay-on time in one command (`MAX_HEATING_SEC`), span under `MAX_PATTERN_SPAN_SEC = 900` → δ 6.2 mm. **Recorded 16:39–17:00, scored (E9 row): 0/5, control +2.98 / band +2.74** |

Diffusion depth for a continuous pulse of `t` s is δ ≈ sqrt(4·0.1·t/π) mm. The lock-in
map for E5 is `lockin:freq=0.125,part=phase` over the 30 fps window (8.75 periods in
70 s), for E7 `lockin:freq=0.05`.

