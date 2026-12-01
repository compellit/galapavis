"""Split long result tables into pages, as on the home page.

Sending one page at a time keeps each table within the TILG text quota and
keeps large results from reaching the browser at once.
"""

import numpy as np
import pandas as pd
import streamlit as st

from i18n import ntr, tr


PAGE_SIZE = 100
# Stanza rows vary from one verse to hundreds, so their pages hold a number
# of verses rather than of rows.
VERSES_PER_PAGE = 200


def verse_pages(verse_counts: pd.Series, max_verses: int) -> np.ndarray:
    """Number consecutive rows into pages of at most max_verses verses.

    A row longer than max_verses gets a page of its own.
    """
    pages = np.empty(len(verse_counts), dtype=int)
    page, filled = 0, 0
    for position, count in enumerate(verse_counts.to_numpy()):
        if filled and filled + count > max_verses:
            page, filled = page + 1, 0
        pages[position] = page
        filled += count
    return pages


def text_matches(values: pd.Series, term: str) -> pd.Series:
    """Rows whose value contains term, ignoring case (as the main page's
    row filter)."""
    return values.astype("string").str.contains(
        term, case=False, regex=False, na=False
    ).astype(bool)


def table_page(
    frame: pd.DataFrame,
    key: str,
    page_size: int = PAGE_SIZE,
    verse_counts: pd.Series | None = None,
    search_column: str | None = None,
) -> tuple[pd.DataFrame, int]:
    """Show a page selector when needed and return the chosen page's rows.

    With verse_counts (one count per row of frame), pages hold up to
    VERSES_PER_PAGE verses instead of page_size rows.

    With search_column, a search box takes the left of the page selector's
    row (as on the main page), and only the rows whose search_column
    contains its term are paged and returned. The row is then always shown,
    with the count below it.
    """
    search = None
    if search_column is not None:
        search, _, label, control = st.columns(
            [9, 0.8, 0.65, 1.5], gap="small", vertical_alignment="center"
        )
        term = search.text_input(
            tr("Filtrar versos"),
            placeholder=tr("Para filtrar versos, introduce un termo"),
            label_visibility="collapsed",
            key=f"{key}_search",
        )
        if term:
            keep = text_matches(frame[search_column], term)
            frame = frame.loc[keep.to_numpy()]
            if verse_counts is not None:
                verse_counts = verse_counts.loc[keep.to_numpy()]
    page_key = f"{key}_page"
    signature_key = f"{key}_page_signature"
    # Return to the first page whenever the rows behind the table change.
    signature = (len(frame), int(pd.util.hash_pandas_object(frame.index).sum()))
    if st.session_state.get(signature_key) != signature:
        st.session_state[signature_key] = signature
        st.session_state[page_key] = 1
    if verse_counts is None:
        row_pages = np.arange(len(frame)) // page_size
        limit = tr("Máx {n} filas por páxina").format(n=page_size)
    else:
        row_pages = verse_pages(verse_counts, VERSES_PER_PAGE)
        limit = tr("Máx {n} versos por páxina").format(n=VERSES_PER_PAGE)
    page_count = int(row_pages[-1]) + 1 if len(frame) else 1
    if page_count == 1 and search is None:
        return frame, 1
    st.session_state[page_key] = min(st.session_state.get(page_key, 1), page_count)
    if search is None:
        caption, _, label, control = st.columns(
            [9, 0.8, 0.65, 1.5], gap="small", vertical_alignment="center"
        )
    else:
        caption = st
    label.html(
        '<span style="font-weight:400;font-size:0.875rem;">'
        f"{tr('Páxina')}</span>"
    )
    page = control.number_input(
        tr("Páxina"), min_value=1, max_value=page_count, step=1,
        key=page_key, label_visibility="collapsed",
    )
    rows = ntr("{n} fila", "{n} filas", len(frame)).format(n=f"{len(frame):,}")
    pages = tr("Páxina {page} de {count}").format(page=page, count=page_count)
    caption.caption(f"{rows} · {pages} · {limit}")
    return frame.iloc[row_pages == page - 1], page
