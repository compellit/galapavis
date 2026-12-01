"""The global option to leave out Pérez Ballesteros' Cancionero.

Xosé Pérez Ballesteros' *Cancionero popular gallego* (1885-1886, three
volumes: przca1-3) collects popular songs, and in the corpus each song
(usually a single stanza) is a poem of its own. It is over half of the
corpus's poems and a large share of the verses and stanzas of the 1880s,
so visitors can leave it out with "Sen *Cancionero* P. Ballesteros" in the
sidebar's "Opcións" (off by default; app_options.py). When on, its verses
are left out of every page, Galician rows only.
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

EXCLUDE_CANCIONERO_KEY = "exclude_cancionero"

CANCIONERO_AUTHOR_KEY = "wikidata:Q12402872"
CANCIONERO_TITLE = "Cancionero popular gallego"


def exclude_cancionero(state: Mapping) -> bool:
    """The toggle's value; off (the Cancionero is counted) until changed."""
    return bool(state.get(EXCLUDE_CANCIONERO_KEY, False))


def is_cancionero(rows: pd.DataFrame) -> pd.Series:
    """True for the rows of the Cancionero (by author key and book title).

    Rows with a ``_language`` column (the rhyme data, which mixes both
    corpora) are matched in the Galician rows only.
    """
    if "wikidata_key" not in rows.columns or "book_title" not in rows.columns:
        return pd.Series(False, index=rows.index)
    match = (
        rows["wikidata_key"].astype("string").eq(CANCIONERO_AUTHOR_KEY)
        & rows["book_title"].astype("string").eq(CANCIONERO_TITLE)
    ).fillna(False)
    if "_language" in rows.columns:
        match &= rows["_language"].eq("Galego")
    return match.astype(bool)


def drop_cancionero(rows: pd.DataFrame, exclude: bool = False) -> pd.DataFrame:
    """Leave out the Cancionero's rows when ``exclude``."""
    if not exclude:
        return rows
    return rows.loc[~is_cancionero(rows)]
