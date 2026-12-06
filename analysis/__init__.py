"""Analysis of recorded thermography sessions.

Sample-independent core: session loading (session), equilibrium check between heats
(equilibrium), pulse_method defect maps from spec strings (maps), band coordinates along
an edge (band), texture-free regression and matched filter (regress), finite-volume hole
model and injection (physics, inject). Campaign-specific code lives in subpackages
(pps_ring). pulse_method is imported, never edited.
"""
