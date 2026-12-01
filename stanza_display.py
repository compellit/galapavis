"""Presentation helpers for stanza and poem tables."""

from __future__ import annotations

import pandas as pd


def normalize_rhyme_case(
    rhymes: pd.Series, meters: pd.Series
) -> pd.Series:
    """Use uppercase rhyme letters for meters of nine syllables or more."""
    normalized = rhymes.astype("string").str.lower()
    long_verse = pd.to_numeric(meters, errors="coerce").ge(9)
    normalized.loc[long_verse] = normalized.loc[long_verse].str.upper()
    return normalized
