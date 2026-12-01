"""The Spanish corpus for the meter pages (Sílabas métricas), with the
column names of the Galician corpus, and the columns those pages use."""
from pathlib import Path

import pandas as pd
import streamlit as st

from i18n import LOADING

from author_names import spanish_author_names
from corpus_io import read_corpus

SPANISH_DATA = Path(__file__).resolve().parent / "data" / "all-poesias-enj-04.with_basewwm_preds.tsv.gz"
# The Galician columns the meter pages use (charts, verse table, poem): a
# copy of only these is lighter than the whole corpus.
PAGE_COLUMNS = [
    "date", "author_fullname", "book_title", "poem_title", "poem_id",
    "parent_poem_id", "section_title", "ID", "Título", "wikidata_key",
    "stanza_n", "verse_n", "verse_text", "verse_lang", "gumper_syllables",
    "gumper_pattern1", "enj",
]


# Callers treat this shared corpus as read-only.
@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_spanish_data(path: str) -> pd.DataFrame:
    rows = read_corpus(
        path,
        sep="\t",
        usecols=[
            "date", "author", "poem_file", "poem_title", "verse_number",
            "verse_orig", "jumper_syllables", "jumper_pattern1",
            "pred_majority_vote",
        ],
        low_memory=False,
    )
    years = pd.to_numeric(
        rows["date"].astype(str).str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    )
    rows = rows.loc[years.between(1800, 1899)].copy()
    rows["date"] = years.loc[rows.index].astype("Int64")
    rows["author"] = spanish_author_names(rows["author"])
    return rows.rename(columns={
        "author": "author_fullname", "poem_file": "poem_id",
        "poem_title": "book_title", "verse_number": "verse_n",
        "verse_orig": "verse_text", "jumper_syllables": "gumper_syllables",
        "jumper_pattern1": "gumper_pattern1", "pred_majority_vote": "enj",
    }).assign(
        poem_title=lambda frame: frame["book_title"],
        stanza_n=pd.NA,
        wikidata_key=lambda frame: "spanish:" + frame["author_fullname"].astype(str),
        _language="Castelán",
    )
