"""Tabs that are links between pages: one sidebar entry for several pages.

"Sílabas métricas" in the sidebar opens views/metros.py; that page and the
two views of meters it groups show the same row of tabs on top, each a link
to one of the pages (drawn like url_state.tab_links, style in
streamlit_ern.py). The pages keep their own addresses and their own tabs
(?tab=...), so the two rows of tabs don't interact.
"""
import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

from i18n import N_, language_query, tr

# The pages of "Sílabas métricas" (sidebar), in tab order: path, tab label.
METER_PAGES = {
    "views/metros.py": N_("Distribución"),
    "views/metros_evolucion.py": N_("Evolución temporal"),
    "views/metros_autoria.py": N_("Por autoría"),
}


def page_tabs(pages: dict[str, str], current: str) -> None:
    """The row of tabs of pages (path: label, in Galician, shown translated),
    current (a path) open."""
    with st.container(horizontal=True, gap="medium", key="page_tabs"):
        for number, (page, label) in enumerate(pages.items()):
            # The key marks the open tab for the style.
            state = "open" if page == current else "closed"
            with st.container(width="content", key=f"tab_link_{state}_page_{number}"):
                try:
                    st.page_link(page, label=tr(label), query_params=language_query() or None)
                except StreamlitPageNotFoundError:
                    # The page run on its own, without the app's navigation
                    # (AppTest): the label only.
                    st.markdown(tr(label))
