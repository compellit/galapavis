"""Open pages on a tab or setting named in their URL, and keep the URL in step.

A shared link such as metros_evolucion?tab=contraste&decadas=1 opens the page
on that tab with that setting; when visitors change them, the address bar
follows, so copying it gives a link to what they see.
"""
from urllib.parse import urlencode

import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError


def restore_from_url(param: str, key: str, values: dict[str, object]) -> None:
    """Preset widget key from URL parameter param when the page is freshly opened.

    values maps the parameter's accepted values to widget values. The widget
    state does not exist yet on a first visit, a reload or when arriving from
    another page; once it exists, the visitor's own choices take precedence.
    Unknown values are ignored, so a mistyped link still opens the page.
    """
    if key in st.session_state:
        return
    value = values.get(st.query_params.get(param, ""))
    if value is not None:
        st.session_state[key] = value


def show_in_url(param: str, value: str | None) -> None:
    """Write value to URL parameter param, or remove it for the default (None)."""
    if value is None:
        if param in st.query_params:
            del st.query_params[param]
    elif st.query_params.get(param) != value:
        st.query_params[param] = value


def open_tab(param: str, slugs: dict[str, str]) -> str:
    """The slug of the open tab: the one in URL parameter param, otherwise
    the first (the default tab, which stays out of the URL)."""
    value = st.query_params.get(param, "")
    return value if value in slugs else next(iter(slugs))


def tab_links(page: str, slugs: dict[str, str], param: str = "tab") -> str:
    """A row of links that look like tabs, one per slug: label in slugs;
    returns the slug of the open tab.

    Unlike st.tabs, whose tabs are buttons, each tab is a link to page with
    its own ?tab=..., so it can be opened in a new browser tab or copied.
    The URL decides which tab is open (open_tab), so a click on a link or a
    shared link opens the tab it names.
    The style is in streamlit_ern.py (.st-key-tab_links).
    """
    current = open_tab(param, slugs)
    first = next(iter(slugs))
    # A click on a link to the same page reruns it with the link's
    # parameters but leaves the address bar as it was (Streamlit 1.64), so
    # the tab is written to the address when it changes; the default tab's
    # address has no parameter. Only then: on back and forward, Streamlit
    # reruns the page with the parameters of the previous run rather than
    # those of the address, and writing them would undo the step back.
    last_key = f"tab_links_{page}"
    if st.session_state.get(last_key) != current:
        st.session_state[last_key] = current
        if current == first:
            # Sent even when the parameter is already gone from the run's
            # parameters, to remove it from the address bar (from_dict
            # sends nothing for an empty dict, clear always does).
            others = {k: v for k, v in st.query_params.to_dict().items() if k != param}
            if others:
                st.query_params.from_dict(others)
            else:
                st.query_params.clear()
        else:
            st.query_params[param] = current
    # The links keep the page's other parameters (e.g. decadas=1).
    others = {k: v for k, v in st.query_params.to_dict().items() if k != param}
    with st.container(horizontal=True, gap="medium", key="tab_links"):
        for slug, label in slugs.items():
            # The key marks the open tab for the style.
            state = "open" if slug == current else "closed"
            query = others if slug == first else {**others, param: slug}
            with st.container(width="content", key=f"tab_link_{state}_{slug}"):
                try:
                    st.page_link(page, label=label, query_params=query or None)
                except StreamlitPageNotFoundError:
                    # The page run on its own, without the app's navigation
                    # (AppTest): a plain link.
                    st.markdown(f"[{label}](?{urlencode(query)})")
    return current


class LinkTab:
    """A tab of link_tabs: .open as in st.tabs, and a container to write
    in with "with tab:"."""

    def __init__(self, is_open: bool, container: st.delta_generator.DeltaGenerator):
        self.open = is_open
        self._container = container

    def __enter__(self) -> st.delta_generator.DeltaGenerator:
        return self._container.__enter__()

    def __exit__(self, *exc: object) -> bool | None:
        return self._container.__exit__(*exc)


def link_tabs(page: str, slugs: dict[str, str], param: str = "tab") -> list[LinkTab]:
    """tab_links in place of st.tabs: one LinkTab per slug, in order.

    As with st.tabs, what is written in a closed tab is drawn but not shown
    (hidden with CSS, in streamlit_ern.py), so that its widgets keep their
    values; pages that only compute the open tab check tab.open.
    """
    current = tab_links(page, slugs, param)
    return [
        LinkTab(
            slug == current,
            st.container(key=f"link_tab_{'open' if slug == current else 'hidden'}_{slug}"),
        )
        for slug in slugs
    ]
