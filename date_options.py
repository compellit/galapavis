"""Poem dates and the global option to leave out estimated dates.

The Galician dataframe has the book's date (``date``) and the poem's own
(``poem_date``, with ``date_basis``: source-listBibl, dateline, note,
tilg-note, title, volume or estimated; rules in analysis/metadata_dev/README.md, "Dates"). The
app shows and charts the poem's date. Estimated dates are left out unless the
visitor turns off "Excluír datas estimadas" in the sidebar's "Opcións".
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from i18n import is_english, tr

# Session key of the toggle in the sidebar's "Opcións" (on: leave them out).
EXCLUDE_ESTIMATED_KEY = "exclude_estimated_dates"
# Part of the data (dates are built in cached functions): pages show it
# translated with shown_date / shown_dates.
ESTIMATED_SUFFIX = " (estimada)"


def exclude_estimated(state: Mapping) -> bool:
    """The toggle's value; on (leave estimated dates out) until changed."""
    return bool(state.get(EXCLUDE_ESTIMATED_KEY, True))


def is_estimated(rows: pd.DataFrame) -> pd.Series:
    if "date_basis" not in rows.columns:
        return pd.Series(False, index=rows.index)
    return rows["date_basis"].astype("string").eq("estimated").fillna(False)


def apply_poem_dates(df: pd.DataFrame, exclude: bool = True) -> pd.DataFrame:
    """Give ``date`` the poem's date, keeping the book's as ``volume_date``.

    With ``exclude``, rows with an estimated date are left out; otherwise
    their date reads "1875 (estimada)". Data without ``poem_date`` (built
    before November 2026) is returned as it is.
    """
    if "poem_date" not in df.columns:
        return df
    estimated = is_estimated(df)
    rows = df.loc[~estimated] if exclude else df
    rows = rows.assign(volume_date=rows["date"])
    poem_date = rows["poem_date"].astype("string")
    dated = poem_date.notna() & poem_date.ne("")
    new_date = rows["date"].astype("string").where(~dated, poem_date)
    if not exclude:
        new_date = new_date.where(~is_estimated(rows), new_date + ESTIMATED_SUFFIX)
    return rows.assign(date=new_date)


def drop_estimated(rows: pd.DataFrame, exclude: bool = True) -> pd.DataFrame:
    """Leave out rows with an estimated date when ``exclude`` (rhyme data)."""
    return rows.loc[~is_estimated(rows)] if exclude else rows


def shown_date(value: object) -> object:
    """A date as shown: "1875 (estimada)" in the session's language; other
    values (plain dates, missing values) unchanged."""
    if isinstance(value, str) and value.endswith(ESTIMATED_SUFFIX):
        date = value[: -len(ESTIMATED_SUFFIX)]
        return tr("{date} (estimada)").format(date=date)
    return value


def shown_dates(values: pd.Series) -> pd.Series:
    """shown_date for a column of a display copy (e.g. "Data")."""
    if not is_english():
        return values
    return values.map(shown_date)
