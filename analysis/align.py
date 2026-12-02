"""Align a new session to the session the defect coordinates were pinned in.

The camera is fixed but the sample is remounted between campaigns, so coordinates
from data/S3_hole_test_back only apply to a new recording if the scene lands in the
same pixels. This phase-correlates a structural map of the new session (the
cooling-contrast map, which shows the ring edge, the lamp stripes and the surface
defect) against the reference, and reports the shift to apply.

    python -m analysis.align data/ppc_long_01 --ref data/S3_hole_test_back \
        --roi 165,275,140,290
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.fft import next_fast_len, rfft2, irfft2

from analysis import maps as M
from analysis.session import open_session
from analysis.score_defect_map import parse_roi

REF_SPEC = "contrast:t0=100,t1=400"


def structural_map(session_dir: str, roi, frames, spec: str = REF_SPEC, key: str = "calibrated") -> np.ndarray:
    session, stack = open_session(session_dir, key=key, roi=roi, frames=frames)
    return M.build(spec, stack, dt=session.dt)


def phase_shift(reference: np.ndarray, sample: np.ndarray) -> tuple[float, float, float]:
    """(dy, dx, peak) sub-pixel shift that brings `sample` onto `reference`."""
    a = reference - reference.mean()
    b = sample - sample.mean()
    shape = tuple(next_fast_len(s) for s in a.shape)
    fa, fb = rfft2(a, s=shape), rfft2(b, s=shape)
    cross = fa * np.conj(fb)
    cross /= np.abs(cross) + 1e-12
    correlation = np.real(irfft2(cross, s=shape))
    peak = np.unravel_index(int(np.argmax(correlation)), correlation.shape)
    dy = peak[0] if peak[0] < shape[0] // 2 else peak[0] - shape[0]
    dx = peak[1] if peak[1] < shape[1] // 2 else peak[1] - shape[1]
    confidence = float(correlation[peak] / (correlation.std() + 1e-12))
    return float(dy), float(dx), confidence

def align_to_reference(
    session: str,
    ref: str = "data/S3_hole_test_back",
    roi=(165, 275, 140, 290),
    frames=(250, 1500),
    ref_frames=(250, 1500),
    spec: str = REF_SPEC,
    rot: int = 0,
) -> tuple[int, int, float]:
    """(dy, dx, confidence): the pixel shift that brings `session` onto `ref`, in the
    frame rotated by `rot` x 90 degrees - the frame analysis.score scores in."""
    reference = ndimage.gaussian_filter(structural_map(ref, roi, ref_frames, spec), 2.0)
    sample = ndimage.gaussian_filter(structural_map(session, roi, frames, spec), 2.0)
    if rot:
        reference, sample = np.rot90(reference, rot), np.rot90(sample, rot)
    dy, dx, confidence = phase_shift(reference, sample)
    return int(round(dy)), int(round(dx)), confidence


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session")
    p.add_argument("--ref", default="data/S3_hole_test_back")
    p.add_argument("--roi", default="165,275,140,290")
    p.add_argument("--frames", default="250,1500")
    p.add_argument("--ref-frames", default="250,1500")
    p.add_argument("--spec", default=REF_SPEC)
    p.add_argument("--json", default="", help="write {dy,dx,confidence} here")
    args = p.parse_args()

    roi = parse_roi(args.roi)
    dy, dx, confidence = align_to_reference(
        args.session,
        args.ref,
        roi=roi,
        frames=tuple(int(x) for x in args.frames.split(",")),
        ref_frames=tuple(int(x) for x in args.ref_frames.split(",")),
        spec=args.spec,
    )
    print(f"{Path(args.session).name} vs {Path(args.ref).name}: shift dy={dy:+.0f} dx={dx:+.0f} px, correlation peak={confidence:.1f} sigma")
    print(f"  apply --shift {dy:.0f},{dx:.0f} to score the pinned coordinates in this session")
    if args.json:
        Path(args.json).write_text(json.dumps({"session": str(args.session), "ref": str(args.ref), "dy": dy, "dx": dx, "confidence": confidence}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
