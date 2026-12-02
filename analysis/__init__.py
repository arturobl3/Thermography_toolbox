"""Defect-map generation and scoring for the PPS ring inspection.

Wraps pulse_method (imported, never edited) with session loading, a set of
defect-map builders identified by spec strings, and per-defect SNR scoring
used to decide objectively whether a hole is visible.
"""
