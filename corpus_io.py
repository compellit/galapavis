"""Read corpus tables without allocating a whole-file CSV parser buffer."""

import os
from pathlib import Path

import pandas as pd


GALICIAN_DATA_BASENAME = "normalized_output_plus_missing_gumper_lw6_ea6.tsv"
REDACTED_GALICIAN_DATA_BASENAME = (
    "normalized_output_plus_missing_gumper_lw6_ea6_redacted.tsv"
)
REDACTED_DATA_MARKER = ".galapavis-use-redacted-data"


def galician_corpus_path(app_root: str | Path) -> Path:
    """Select full local data or the redacted production corpus.

    Production is selected either by its repository marker or explicitly via
    ``GALAPAVIS_DATA_MODE=redacted``. The marker keeps manual production runs
    safe even when they do not inherit the service's environment.
    """
    root = Path(app_root)
    mode = os.environ.get("GALAPAVIS_DATA_MODE", "full").strip().lower()
    if mode not in {"full", "redacted"}:
        raise RuntimeError(
            "GALAPAVIS_DATA_MODE must be either 'full' or 'redacted'"
        )
    use_redacted = mode == "redacted" or (root / REDACTED_DATA_MARKER).is_file()
    basename = (
        REDACTED_GALICIAN_DATA_BASENAME
        if use_redacted
        else GALICIAN_DATA_BASENAME
    )
    return root / "data" / basename


def read_corpus(path: str | Path, **kwargs) -> pd.DataFrame:
    """Read a corpus in chunks while preserving stable column types."""
    # Spanish metadata contains mixed dates. Preserve the string inference of
    # a whole-file read even when a chunk contains only numeric-looking dates.
    if Path(path).name == "all-poesias-enj-04.with_basewwm_preds.tsv.gz":
        kwargs.setdefault(
            "dtype",
            {
                "date": "str",
                "author": "str",
                "poem_file": "str",
                "poem_title": "str",
                "verse_orig": "str",
                "jumper_pattern1": "str",
                "gender": "str",
                "citizenship": "str",
            },
        )
    else:
        # Some Galician chunks have an entirely empty part_title column.
        kwargs.setdefault(
            "dtype",
            {
                "part_title": "str",
                "poem_id": "str",
                "parent_poem_id": "str",
                "parent_poem_title": "str",
            },
        )
    with pd.read_csv(path, chunksize=25_000, **kwargs) as chunks:
        return pd.concat(chunks, ignore_index=True)


# Names that are not authors. Their poems stay in the corpus views (meters,
# stanzas, rhyme, time), but are left out where poems are grouped or chosen
# by author: the author selectors (option_map) and the "Por autoría" pages.
# Until November 2026 the app left out of every view "Varios autores" (the
# header author of collective volumes, now split per author: see
# analysis/metadata_dev/multi_author) and Antonio María de la Iglesia (the
# anthologist of some of them, with igspgc wrongly dated 2005); since the
# split and the date fixes both are in.
NON_AUTHOR_NAMES = ["Anónimo"]


def not_an_author(df: pd.DataFrame, name_column: str = "author_fullname") -> pd.Series:
    """Mask of the rows whose author is not a person (see above)."""
    return df[name_column].isin(NON_AUTHOR_NAMES)


def correct_galician_corpus(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the metadata corrections the app shows (none at present).

    The dates (Cartas ós gallegos: 1998 for 1875) and Francisco María de la
    Iglesia's name used to be corrected here, and some authors left out;
    since November 2026 the extractor takes dates and names from the TEI and
    no author is left out of the whole corpus (see not_an_author).
    """
    return df


POEM_KEY_COLUMNS = ("wikidata_key", "book_title", "poem_id")


def same_poem_rows(rows: pd.DataFrame, verse: pd.Series) -> pd.Series:
    """Rows of the selected verse's poem (same author key, book and poem ID).

    A missing value matches a missing value: authors without a Wikidata item
    have no wikidata_key, and NaN == NaN is False in pandas, which left their
    poems empty.
    """
    mask = pd.Series(True, index=rows.index)
    for column in POEM_KEY_COLUMNS:
        value = verse[column]
        if pd.isna(value):
            mask &= rows[column].isna()
        else:
            mask &= rows[column].eq(value)
    return mask


def add_poem_display_columns(rows: pd.DataFrame) -> pd.DataFrame:
    """Add the poem ID and user-facing title used by result tables."""
    rows = rows.copy()
    rows["ID"] = rows["poem_id"].astype("string")
    if "Título" not in rows.columns:
        needs_title = pd.Series(True, index=rows.index)
        rows["Título"] = rows["poem_title"].astype("string")
    else:
        needs_title = rows["Título"].isna()
        rows["Título"] = rows["Título"].fillna(
            rows["poem_title"].astype("string")
        )

    required = {"parent_poem_id", "section_title"}
    if required.issubset(rows.columns):
        section = rows["section_title"].astype("string").str.strip()
        # Use one stable heading for the whole selectable subpoem, even when
        # it contains further ordinary poem-section divisions.
        section = section.replace("", pd.NA).groupby(rows["poem_id"]).transform(
            "first"
        )
        is_subpoem = (
            rows["poem_id"].astype("string")
            != rows["parent_poem_id"].astype("string")
        )
        append_section = needs_title & is_subpoem & section.notna()
        base_title = rows["poem_title"].astype("string")
        rows.loc[append_section, "Título"] = (
            base_title[append_section]
            + " — "
            + section[append_section]
        )

    return rows
