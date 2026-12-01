"""Stanza annotations shared by the stanza pages."""
from pathlib import Path

import pandas as pd
import streamlit as st

from i18n import LOADING

from author_names import spanish_author_names
from corpus_io import read_corpus


SPANISH_DATA = (
    Path(__file__).resolve().parent
    / "data"
    / "spanish_stanzas_19c.tsv.gz"
)
# Types left out of the charts: those that do not name a stanza form, and
# haiku, which has no Galician cases since Galapre 533f7eb (5-7-5 and no
# rhyme required) and only two doubtful Spanish ones (a 5-7-5 epigram by
# Dario and the closing tercet of a seguidilla compuesta by Pombo), too few
# to show as a bar; and estrofa_alcaica, whose only case (Galician, przca1-01963)
# is a 10-10-9-10 folk song, none in Spanish.
EXCLUDED_TYPES = [
    "stanza",
    "stanza-visual",
    "estrofa_francisco_de_la_torre",
    "unknown",
    "haiku",
    "estrofa_alcaica",
]
# Types with fewer units than this in a language are left out of its charts:
# their bars would be too small to see or click (e.g. one Spanish
# caderna_via, one Galician seguidilla_chamberga).
MIN_TYPE_STANZAS = 5
UNIT_KEYS = ["_language", "wikidata_key", "book_title", "poem_id", "_chart_unit"]


@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_spanish_data(path: str, modified_ns: int) -> pd.DataFrame:
    """Load mapped nineteenth-century Spanish stanza annotations."""
    del modified_ns
    rows = read_corpus(path, sep="\t", low_memory=False)
    author_ids = rows["wikidata_id"].astype("string").fillna(
        rows["author"].astype("string")
    )
    titles = rows["poem_title"].astype("string").str.replace(
        "_", " ", regex=False
    )
    return rows.rename(
        columns={
            "author": "author_fullname",
            "poem_file": "poem_id",
            "verse_number": "verse_n",
            "stanza_number": "stanza_n",
            "verse_orig": "verse_text",
            "jumper_syllables": "gumper_syllables",
            "jumper_pattern1": "gumper_pattern1",
            "rhyme_scheme": "rhymeScheme",
            "stanza_type": "stzType",
            "poem_structure": "poemStructure",
        }
    ).assign(
        author_fullname=lambda frame: spanish_author_names(frame["author_fullname"]),
        wikidata_key="spanish:" + author_ids,
        book_title=titles,
        poem_title=titles,
        stzSco=pd.NA,
        _language="Castelán",
    )


# Poem-level structures, counted once per poem instead of as their stanzas.
# Spanish: the corpus annotation; Galician: the extractor's rule on stanza
# types (extract_tei_to_df_ea6.py, poemStructure).
POEM_LEVEL_STRUCTURES = ("soneto", "soneto_con_estrambote", "sonetillo")


def chart_types(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Return the type each verse counts as, and whether it counts per poem."""
    types = df["stzType"].copy()
    structures = df.get("poemStructure", pd.Series(pd.NA, index=df.index))
    # In Spanish, sonnet is a poem-level structure. Ignore any stanza-level
    # ``soneto`` value and use only the explicit poem_structure annotation.
    types.loc[df["_language"].eq("Castelán") & types.eq("soneto")] = "unknown"
    per_poem = structures.isin(POEM_LEVEL_STRUCTURES).fillna(False).astype(bool)
    types.loc[per_poem] = structures[per_poem]
    return types, per_poem


def add_chart_units(df: pd.DataFrame) -> pd.DataFrame:
    """Add the type each verse counts as (_chart_type) and its unit (_chart_unit).

    A unit is a stanza, except for sonnets (POEM_LEVEL_STRUCTURES), which
    count once per poem, in both languages.
    """
    df["_chart_type"], per_poem = chart_types(df)
    df["_chart_unit"] = df["stanza_n"].astype("string")
    df.loc[per_poem, "_chart_unit"] = "poem"
    return df


def whole_passing_units(df: pd.DataFrame, passes: pd.Series) -> pd.DataFrame:
    """All verses of the units (see add_chart_units) with a verse that passes.

    The confidence is per stanza, so a sonnet can have stanzas above and
    below the threshold (in a CDE CDE sonnet each tercet scores low on its
    own). It counts if any stanza passes, and is then listed whole.
    """
    unit_passes = passes.groupby(
        [df[key] for key in UNIT_KEYS], dropna=False
    ).transform("any")
    return df.loc[unit_passes.astype(bool)]


def stanza_units(df: pd.DataFrame, min_count: int | None = None) -> pd.DataFrame:
    """One row per counted unit (see add_chart_units), without excluded types
    and without the types with fewer than min_count units (default
    MIN_TYPE_STANZAS) in their language.

    The pages pass the whole corpus of each language (filtered by confidence
    or years, never by author), so a rare type is rare in the corpus.
    """
    units = (
        df.dropna(subset=["_chart_type"])
        .groupby(UNIT_KEYS, as_index=False, dropna=False)
        .first()
    )
    units = units[~units["_chart_type"].isin(EXCLUDED_TYPES)]
    if min_count is None:
        min_count = MIN_TYPE_STANZAS
    counts = units.groupby(["_language", "_chart_type"], dropna=False)[
        "_chart_type"
    ].transform("size")
    return units[counts.ge(min_count)]
