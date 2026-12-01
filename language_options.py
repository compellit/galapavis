"""Verses in other languages and the option to leave them out of the measures.

Some Galician poems have verses in Spanish or Latin, marked with xml:lang in
the TEI (e.g. the bilingual dialogues of pingai). The dataframe gives each
verse's language in ``verse_lang`` (``gl`` for Galician); poems with no
Galician verse are left out when the dataframe is built.

With "Excluír outras linguas" on (the default, in the sidebar's
"Opcións"), the other-language verses are still shown, in gray, but:

- their metre and accent pattern are blanked, so they count in no metrical
  measure;
- the enjambment between a verse and the next one counts only when both are
  Galician;
- their rhyme words are left out of the rhyme pages, and so are the rhyme
  pairs that join a Galician verse with one in another language (the
  Galician verse keeps its rhyme type);
- stanza types still count for every stanza with a Galician verse.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, MutableMapping

import pandas as pd
from pandas.io.formats.style import Styler

# Session key of the toggle in the sidebar's "Opcións" (on: leave them out).
EXCLUDE_FOREIGN_KEY = "exclude_foreign_verses"
GALICIAN = "gl"
LANGUAGE_COLUMN = "verse_lang"
# Text color of other-language verses in the verse tables.
FOREIGN_TEXT_STYLE = "color: #8a8a8a"

METRICAL_COLUMNS = [
    "gumper_syllables",
    "gumper_pattern1",
    "gumper_pattern2",
    "gumper_meter",
    "gumper_match_ratio",
]
ENJAMBMENT_COLUMNS = ["enj", "enjSco"]
STANZA_COLUMNS = ["stzType", "stzSco"]


def exclude_foreign(state: Mapping) -> bool:
    """The toggle's value; on (leave other-language verses out) until changed."""
    return bool(state.get(EXCLUDE_FOREIGN_KEY, True))


def is_foreign(rows: pd.DataFrame) -> pd.Series:
    """True for the verses in a language other than Galician."""
    if LANGUAGE_COLUMN not in rows.columns:
        return pd.Series(False, index=rows.index)
    lang = rows[LANGUAGE_COLUMN].astype("string").fillna(GALICIAN)
    return lang.ne(GALICIAN) & lang.ne("")


def mask_foreign_verses(df: pd.DataFrame, exclude: bool = True) -> pd.DataFrame:
    """Blank the measures of other-language verses (see the module docstring).

    Rows stay, so that poems and stanzas are shown whole. Rows must be in
    reading order within each poem.
    """
    foreign = is_foreign(df)
    if not exclude or not foreign.any():
        return df
    df = df.copy()
    present = lambda columns: [c for c in columns if c in df.columns]  # noqa: E731
    df.loc[foreign, present(METRICAL_COLUMNS)] = pd.NA
    # Enjambment links a verse with the next one in the same poem.
    next_foreign = foreign.groupby(df["poem_id"], sort=False).shift(-1)
    next_foreign = next_foreign.astype("boolean").fillna(False).astype(bool)
    df.loc[foreign | next_foreign, present(ENJAMBMENT_COLUMNS)] = pd.NA
    # A stanza with no Galician verse is not a Galician stanza.
    stanza = [df["poem_id"], df["stanza_n"]]
    all_foreign = foreign.groupby(stanza, sort=False).transform("all")
    df.loc[all_foreign, present(STANZA_COLUMNS)] = pd.NA
    return df


def drop_foreign(rows: pd.DataFrame, exclude: bool = True) -> pd.DataFrame:
    """Leave out other-language verses when ``exclude`` (rhyme data).

    A Galician verse whose rhyme partner (``echo_row_id``, rhyme_search.py)
    is in another language keeps its rhyme type, but the pair is unlinked,
    so it isn't listed among the rhyme pairs.
    """
    foreign = is_foreign(rows)
    if not exclude or not foreign.any():
        return rows
    kept = rows.loc[~foreign]
    if "echo_row_id" in rows.columns and "row_id" in rows.columns:
        foreign_ids = rows.loc[foreign, "row_id"]
        partner_foreign = kept["echo_row_id"].isin(foreign_ids)
        if partner_foreign.any():
            kept = kept.copy()
            kept.loc[partner_foreign, "echo_row_id"] = pd.NA
    return kept


def gray_foreign_text(
    styler: Styler, foreign: pd.Series, columns: tuple[str, ...] = ("Texto",)
) -> Styler:
    """Show the text of other-language verses in gray in a styled table.

    ``foreign`` is indexed like the styled frame (e.g. ``is_foreign(rows)``).
    """
    if not foreign.any():
        return styler
    present = [column for column in columns if column in styler.data.columns]
    if not present:
        return styler
    flags = foreign.reindex(styler.data.index).fillna(False).astype(bool)
    return styler.apply(
        lambda column: [FOREIGN_TEXT_STYLE if flag else "" for flag in flags],
        subset=present,
    )


def side_languages(languages: list[str]) -> dict[str, str]:
    """The language of each pane of a two-pane comparison by author (e.g.
    "Comparar por grupo"): Galician left and Spanish right with both
    languages ("Galego", "Castelán"), the one language on both sides
    otherwise."""
    if len(languages) == 2:
        return {"left": "Galego", "right": "Castelán"}
    return {"left": languages[0], "right": languages[0]}


def carry_authors(
    state: MutableMapping, languages: list[str], mode: str, prefix: str
) -> None:
    """Keep the authors of a pane when the languages checked change.

    Each language mode (the checked languages joined by "_") has its own
    author selectors, keys "{prefix}_authors_{side}_{mode}", so that their
    options are those of its language(s). When the mode changes, a pane
    whose language stays the same (e.g. the Galician pane, left, when
    Castelán is unchecked) takes the authors it had in the previous mode.
    The last mode is kept under "{prefix}_mode".
    """
    mode_key = f"{prefix}_mode"
    previous = state.get(mode_key)
    state[mode_key] = mode
    if previous is None or previous == mode:
        return
    old_languages = side_languages(previous.split("_"))
    new_languages = side_languages(languages)
    for side in ["left", "right"]:
        old_key = f"{prefix}_authors_{side}_{previous}"
        if old_languages[side] == new_languages[side] and old_key in state:
            state[f"{prefix}_authors_{side}_{mode}"] = list(state[old_key])


# The Spanish corpus's color, as in the charts (author chips: spanish_chip_css).
SPANISH_COLOR = "#C43A6B"


def spanish_chip_css(
    widget_key: str, spanish: list[bool], color: str = SPANISH_COLOR
) -> str:
    """CSS that colors the Spanish authors' chips of an author multiselect.

    spanish: for each selected value, in the widget's order, whether the
    author is from the Spanish corpus. The chips follow the order of the
    selected values and a name can be in both corpora, so the chips are
    found by position. Empty when no Spanish author is selected.
    """
    # Streamlit's class for the key: other characters (e.g. the "á" of
    # "Castelán") become "-".
    key_class = re.sub(r"[^a-zA-Z0-9_-]", "-", widget_key)
    selectors = [
        f'.st-key-{key_class} [data-testid="stMultiSelectTagsContainer"] '
        f'[data-tag-index="{position}"]'
        for position, is_spanish in enumerate(spanish)
        if is_spanish
    ]
    if not selectors:
        return ""
    return f"<style>{', '.join(selectors)} {{ background-color: {color}; }}</style>"
