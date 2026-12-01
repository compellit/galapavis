"""Shared cached loading for the rhyme-analysis pages."""

import os

import pandas as pd
import streamlit as st

from i18n import LOADING

from author_names import spanish_author_names
from corpus_io import read_corpus
from rhyme_search import prepare_rhyme_rows


RHYME_CACHE_SCHEMA = 9
RHYME_NOTATION = os.environ.get("GALAPAVIS_RHYME_NOTATION", "local4").strip().lower()


def increase_session_value(key: str, amount: int) -> None:
    """Widget callback. Defined outside the pages: Streamlit keeps callbacks in
    session widget state, and a page-defined function would keep that page's
    global frames alive for as long as the session exists."""
    st.session_state[key] += amount


@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_prepared_rhyme_rows(
    spanish_path: str,
    spanish_modified_ns: int,
    galician_path: str,
    galician_modified_ns: int,
    cache_schema: int = RHYME_CACHE_SCHEMA,
    rhyme_notation: str = RHYME_NOTATION,
) -> pd.DataFrame:
    """Load and prepare both language corpora once per server process.

    Without the Spanish file (spanish_modified_ns 0), the Galician corpus only.
    """
    del galician_modified_ns, cache_schema
    galician = read_corpus(galician_path, sep="\t", low_memory=False).assign(
        _language="Galego"
    )
    if not spanish_modified_ns:
        return prepare_rhyme_rows(galician, rhyme_notation=rhyme_notation)
    spanish = read_corpus(spanish_path, sep="\t", low_memory=False)
    spanish = spanish.assign(
        author=spanish_author_names(spanish["author"]), _language="Castelán"
    )
    return prepare_rhyme_rows(
        pd.concat([galician, spanish], ignore_index=True, sort=False),
        rhyme_notation=rhyme_notation,
    )
