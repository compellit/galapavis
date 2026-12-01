"""Single-verse stress patterns for the Acentos tab (views/acentos.py).

Both corpora are brought to one table of verses (``verse_lines``), one row per
verse in reading order, with these columns:

- ``poem_key``: identifies the verse's poem;
- ``author_display``, ``title_display``, ``date_display``, ``year``;
- ``stanza_n``, ``verse_n``, ``verse_text``;
- ``meter`` (metrical syllables, "contaxe grave") and ``pattern`` (the
  stressed positions, e.g. "2 5 8 11"); both are missing where the verse has
  no analysis, as in other-language verses (language_options);
- ``foreign``: a verse in a language other than the poem's.
"""

from __future__ import annotations

import pandas as pd

from corpus_io import POEM_KEY_COLUMNS
from language_options import is_foreign
from rhyme_search import display_author, display_title, year_matches

YEAR_RANGE = (1800, 1899)
LINE_COLUMNS = [
    "poem_key", "author_display", "title_display", "date_display", "year",
    "stanza_n", "verse_n", "verse_text", "meter", "pattern", "foreign",
]


def _years(dates: pd.Series) -> pd.Series:
    return pd.to_numeric(
        dates.astype("string").str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    ).astype("Int64")


def _poem_key(rows: pd.DataFrame, columns: list[str] | tuple[str, ...]) -> pd.Series:
    """One string per poem; a missing value is a value of its own."""
    parts = [rows[column].astype("string").fillna("<NA>") for column in columns]
    key = parts[0]
    for part in parts[1:]:
        key = key + "\x1f" + part
    return key


def _is(values: pd.Series, value: object) -> pd.Series:
    """values == value, False where values is missing."""
    return values.eq(value).fillna(False).astype(bool)


def _clean(lines: pd.DataFrame) -> pd.DataFrame:
    lines["meter"] = pd.to_numeric(lines["meter"], errors="coerce").round().astype("Int64")
    pattern = lines["pattern"].astype("string").str.strip()
    lines["pattern"] = pattern.where(pattern.ne(""))
    for column in ["stanza_n", "verse_n"]:
        lines[column] = pd.to_numeric(lines[column], errors="coerce").astype("Int64")
    # Nineteenth-century verses, the undated ones included (as on the rhyme
    # page): see year_matches().
    lines = lines.loc[year_matches(lines["year"], YEAR_RANGE)]
    return lines[LINE_COLUMNS].reset_index(drop=True)


def galician_lines(df: pd.DataFrame) -> pd.DataFrame:
    """Verses of the Galician dataframe (st.session_state["df"]).

    Its ``date`` is already the poem's date (date_options.apply_poem_dates),
    and other-language verses have no pattern (mask_foreign_verses). Its
    rows are already in reading order.
    """
    title = df["Título"] if "Título" in df.columns else df["poem_title"]
    lines = pd.DataFrame({
        "poem_key": _poem_key(df, POEM_KEY_COLUMNS),
        "author_display": df["author_fullname"].astype("string"),
        "title_display": title.astype("string"),
        "date_display": df["date"].astype("string"),
        "year": _years(df["date"]),
        "stanza_n": df["stanza_n"],
        "verse_n": df["verse_n"],
        "verse_text": df["verse_text"],
        "meter": df["gumper_syllables"],
        "pattern": df["gumper_pattern1"],
        "foreign": is_foreign(df),
    })
    return _clean(lines)


def spanish_lines(verses: pd.DataFrame) -> pd.DataFrame:
    """Verses of the Spanish corpus (accent_series.spanish_verses).

    The Spanish corpus has no stanza numbers.
    """
    verse_number = pd.to_numeric(verses["verse_number"], errors="coerce")
    verses = verses.assign(_verse_order=verse_number).sort_values(
        ["poem_file", "poem_title", "_verse_order"], kind="stable"
    )
    lines = pd.DataFrame({
        "poem_key": _poem_key(verses, ["poem_file", "poem_title"]),
        "author_display": verses["author"].map(display_author).astype("string"),
        "title_display": verses["poem_title"].map(display_title).astype("string"),
        "date_display": _years(verses["date"]).astype("string"),
        "year": _years(verses["date"]),
        "stanza_n": pd.NA,
        "verse_n": verses["verse_number"],
        "verse_text": verses["verse_orig"],
        "meter": verses["jumper_syllables"],
        "pattern": verses["jumper_pattern1"],
        "foreign": False,
    })
    return _clean(lines)


def filter_lines(
    lines: pd.DataFrame,
    year_range: tuple[int, int],
    authors: list[str] | None = None,
) -> pd.DataFrame:
    """Verses in year_range (undated ones only for the whole century) by
    the given authors (all when none are given)."""
    keep = year_matches(lines["year"], year_range)
    if authors:
        keep &= lines["author_display"].isin(authors)
    return lines.loc[keep]


def meter_counts(lines: pd.DataFrame) -> pd.Series:
    """Verses with a pattern per meter, most frequent first."""
    analysed = lines.loc[lines["meter"].notna() & lines["pattern"].notna()]
    return analysed["meter"].astype(int).value_counts()


def pattern_counts(lines: pd.DataFrame, meter: int, top: int | None = None) -> pd.DataFrame:
    """Patterns of the verses with ``meter`` syllables, most frequent first.

    Columns: Padrón, Versos, Proporción (of all the verses of that meter
    with a pattern, not only of the patterns returned). Ties keep the order
    of the stressed positions, so that the result is stable.
    """
    patterns = lines.loc[_is(lines["meter"], meter), "pattern"].dropna()
    counts = patterns.value_counts().rename_axis("Padrón").reset_index(name="Versos")
    counts["_order"] = counts["Padrón"].map(
        lambda pattern: tuple(int(p) for p in str(pattern).split() if p.isdigit())
    )
    counts = counts.sort_values(
        ["Versos", "_order"], ascending=[False, True], kind="stable"
    ).drop(columns="_order").reset_index(drop=True)
    total = int(counts["Versos"].sum())
    counts["Proporción"] = counts["Versos"] / total if total else 0.0
    return counts if top is None else counts.head(top)


def pattern_lines(lines: pd.DataFrame, meter: int, pattern: str) -> pd.DataFrame:
    """The verses with ``meter`` syllables and ``pattern``."""
    return lines.loc[_is(lines["meter"], meter) & _is(lines["pattern"], pattern)]


def poem_lines(lines: pd.DataFrame, poem_key: str) -> pd.DataFrame:
    """The whole poem, in reading order (the order of ``lines``)."""
    return lines.loc[lines["poem_key"].eq(poem_key)]


def author_pattern_table(
    lines: pd.DataFrame, meter: int, patterns: list[str]
) -> tuple[pd.DataFrame, float]:
    """How much each author uses some patterns of a meter (Comparativa 2).

    Returns one row per author with verses of that meter (with a pattern),
    and the rate of the patterns among all those verses (the corpus rate).
    Columns:

    - Autoría;
    - Versos: the author's verses of that meter;
    - Casos: those with one of the patterns;
    - Poemas: the poems those verses are in;
    - Uso: Casos / Versos, how much the author uses the patterns;
    - Achega: the author's share of all the verses with the patterns;
    - Esperado: the author's share of all the verses of that meter, which
      Achega would be if the author used the patterns at the corpus rate.
    """
    of_meter = lines.loc[_is(lines["meter"], meter) & lines["pattern"].notna()]
    with_patterns = of_meter["pattern"].isin(patterns)
    rows = pd.DataFrame({
        "Autoría": of_meter["author_display"].astype("string"),
        "Casos": with_patterns.astype(int),
        # The poem of each verse with the patterns, missing otherwise.
        "Poema": of_meter["poem_key"].where(with_patterns),
    }).dropna(subset=["Autoría"])
    table = (
        rows.groupby("Autoría", sort=False)
        .agg(Versos=("Casos", "size"), Casos=("Casos", "sum"), Poemas=("Poema", "nunique"))
        .reset_index()
    )
    total_verses = int(table["Versos"].sum())
    total_cases = int(table["Casos"].sum())
    table["Uso"] = table["Casos"] / table["Versos"]
    table["Achega"] = table["Casos"] / total_cases if total_cases else 0.0
    table["Esperado"] = table["Versos"] / total_verses if total_verses else 0.0
    corpus_rate = total_cases / total_verses if total_verses else 0.0
    return table, corpus_rate


def patterns_lines(lines: pd.DataFrame, meter: int, patterns: list[str]) -> pd.DataFrame:
    """The verses with ``meter`` syllables and one of ``patterns``."""
    in_patterns = lines["pattern"].isin(patterns).fillna(False).astype(bool)
    return lines.loc[_is(lines["meter"], meter) & in_patterns]
