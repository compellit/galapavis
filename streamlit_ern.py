import base64
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from capacity import calculation_slot
from corpus_io import (
    REDACTED_GALICIAN_DATA_BASENAME,
    add_poem_display_columns,
    correct_galician_corpus,
    galician_corpus_path,
    read_corpus,
)
from app_options import GROUP_ANONYMOUS_KEY, authors_only, options_label
from cancionero_option import EXCLUDE_CANCIONERO_KEY, drop_cancionero, exclude_cancionero
from date_options import EXCLUDE_ESTIMATED_KEY, apply_poem_dates, exclude_estimated
from language_options import EXCLUDE_FOREIGN_KEY, exclude_foreign, mask_foreign_verses
from tilg_access import WORKS_PATH, show_debug_status, tilg_verses
from i18n import LANGUAGES, LOADING, current_language, language_query, set_language, sync_language_from_url, tr, with_language


FAVICON_PATH = Path(__file__).parent / "assets" / "favicon.png"
EU_FUNDING_LOGO_PATH = Path(__file__).parent / "assets" / "eu-white-text.png"


def render_footer() -> None:
    """Render the funding and copyright notice shared by every page."""
    funding_logo = base64.b64encode(EU_FUNDING_LOGO_PATH.read_bytes()).decode(
        "ascii"
    )
    st.html(
        f"""
        <style>
          /* The footer's height, with its top border. */
          :root {{
            --galapavis-footer-height: 49px;
          }}
          /* The app (sidebar and page) ends where the footer begins, so that
             nothing lies under the footer: when it covered the bottom of the
             sidebar and the page, they showed through it for a moment
             whenever the page updated. The page's scrolling area keeps
             Streamlit's height in dynamic viewport units, which follow the
             address bar of mobile browsers. */
          [data-testid="stAppViewContainer"] {{
            bottom: var(--galapavis-footer-height);
          }}
          [data-testid="stMain"] {{
            height: calc(100dvh - var(--galapavis-footer-height));
          }}
          [data-testid="stMainBlockContainer"] {{
            padding-bottom: 2rem;
          }}
          /* The footer is the page's first element; keep its container out
             of the flow so it adds no gap above the page content. */
          [data-testid="stElementContainer"]:has(.galapavis-footer) {{
            position: absolute;
          }}
          .galapavis-footer {{
            position: fixed;
            left: 0;
            right: 0;
            bottom: 0;
            z-index: 999999;
            color: white;
            background: #212529;
            border-top: 1px solid rgba(255, 255, 255, 0.16);
            font-size: 0.78rem;
          }}
          .galapavis-footer-content {{
            max-width: 900px;
            min-height: calc(var(--galapavis-footer-height) - 1px);
            margin: 0 auto;
            padding: 0.35rem 1rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1.5rem;
          }}
          .galapavis-footer-funding {{
            display: flex;
            align-items: center;
            justify-content: flex-end;
            gap: 0.65rem;
          }}
          .galapavis-footer a {{
            color: white;
            text-decoration: none;
          }}
          /* Discreet but legible: about 7.5:1 against the background. */
          .galapavis-footer a.galapavis-footer-privacy {{
            color: #adb5bd;
          }}
          .galapavis-footer a:hover,
          .galapavis-footer a.galapavis-footer-privacy:hover {{
            color: #75c878;
          }}
          .galapavis-footer img {{
            display: block;
            width: auto;
            height: 30px;
          }}
          @media (max-width: 640px) {{
            :root {{
              --galapavis-footer-height: 59px;
            }}
            .galapavis-footer {{
              font-size: 0.7rem;
            }}
            .galapavis-footer-content {{
              padding: 0.25rem 0.6rem;
              justify-content: center;
              flex-wrap: wrap;
              column-gap: 1rem;
              row-gap: 0.15rem;
            }}
            .galapavis-footer img {{
              height: 25px;
            }}
          }}
        </style>
        <footer class="galapavis-footer">
          <div class="galapavis-footer-content">
            <span>
              © <a href="https://compellit.github.io/"
                   target="_blank" rel="noopener noreferrer">
                {date.today().year} COMPEL
              </a>
              <!-- A relative link resolves under any base path; a new tab
                   keeps the visitor's page as it was. -->
              · <a href="{with_language('privacidade')}" target="_blank"
                   class="galapavis-footer-privacy">{tr("Privacidade")}</a>
            </span>
            <div class="galapavis-footer-funding">
              <a href="https://cordis.europa.eu/project/id/101149659"
                 target="_blank" rel="noopener noreferrer">
                Grant ID: 101149659 MSCA-PF
              </a>
              <a href="https://cordis.europa.eu/project/id/101149659"
                 target="_blank" rel="noopener noreferrer">
                <img src="data:image/png;base64,{funding_logo}"
                     alt="{tr('Financiado pola Unión Europea')}">
              </a>
            </div>
          </div>
        </footer>
        """
    )


st.set_page_config(
    layout="wide",
    initial_sidebar_state=250,
    page_icon=str(FAVICON_PATH),
)
st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    padding-top: 1rem;
  }
  /* Input boxes 32px tall instead of Streamlit's 40px (the font size is
     unchanged). Streamlit has no size option for these widgets; the
     selectors follow its markup as of 1.64 (React Aria). */
  [data-testid="stSelectbox"] .react-aria-ComboBox > div,
  [data-testid="stTextInputRootElement"],
  [data-testid="stNumberInputContainer"] {
    height: 2rem;
    min-height: 2rem;
  }
  [data-testid="stSelectbox"] .react-aria-ComboBox > div > *,
  [data-testid="stTextInputRootElement"] > input,
  [data-testid="stNumberInputContainer"] > input,
  [data-testid="stNumberInputContainer"] > div,
  [data-testid="stNumberInputContainer"] > div > button {
    height: 100%;
    padding-top: 0;
    padding-bottom: 0;
  }
  /* Multiselects: 32px with one row of chips, which are 24px tall
     (Streamlit: 28px), with 3px above and below each row. */
  [data-testid="stMultiSelect"] .react-aria-ComboBox > div {
    min-height: 2rem;
  }
  [data-testid="stMultiSelectTagsContainer"] {
    padding-top: 3px;
  }
  [data-testid="stMultiSelectTagsContainer"] > span > span,
  [data-testid="stMultiSelectTagsContainer"] > input {
    height: 1.5rem;
    margin-bottom: 3px;
  }
  /* Toggles in the page 85% of Streamlit's size (switch 27x14px, text
     unchanged), lighter beside the 32px inputs; the sidebar options have
     their own, smaller, scale (below). */
  [data-testid="stMain"] [data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type {
    transform: scale(0.85);
    transform-origin: left center;
    margin-right: -0.3rem;
  }
  /* The sidebar header only holds the collapse button, which moves to the
     middle of the sidebar's right margin, so the header needs no height. */
  [data-testid="stSidebarHeader"] {
    height: 0;
    min-height: 0;
    margin-bottom: 0;
  }
  [data-testid="stSidebarUserContent"] {
    padding-top: 0;
  }
  [data-testid="stSidebarUserContent"] h1 {
    padding-top: 0.75rem;
  }
  /* Anchor the button to the sidebar itself, so that it stays in place
     when the sidebar content scrolls. */
  [data-testid="stSidebarContent"] {
    position: static;
  }
  [data-testid="stSidebarCollapseButton"],
  [data-testid="stExpandSidebarButton"] {
    position: absolute;
    /* Centred in the sidebar, which ends above the footer. */
    top: 50%;
    right: 0;
    transform: translateY(-50%);
    visibility: visible;
    display: flex;
    align-items: center;
    justify-content: center;
    /* Narrow enough for the sidebar's right margin, clear of the links. */
    width: 1.2rem;
    height: 2.5rem;
    background: rgba(255, 255, 255, 0.85);
    border: 1px solid rgba(49, 51, 63, 0.15);
    border-radius: 0.5rem;
    z-index: 999992;
    pointer-events: auto;
  }
  /* Streamlit gives these buttons a minimum width of 28px, which made the
     expand button (the button element itself) wider than the collapse one. */
  [data-testid="stSidebarCollapseButton"] button,
  [data-testid="stExpandSidebarButton"] {
    min-width: 0;
  }
  [data-testid="stSidebarCollapseButton"] button {
    width: 100%;
    height: 100%;
  }
  [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"],
  [data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {
    font-size: 1.1rem;
  }
  /* With the sidebar collapsed, the button sits on the page's left edge,
     centred in the screen above the footer. */
  [data-testid="stExpandSidebarButton"] {
    position: fixed;
    top: calc(50% - var(--galapavis-footer-height, 0px) / 2);
    right: auto;
    left: 0.15rem;
  }
  /* Keep the page clear of that button, also where pages narrow their own
     left padding: padding around the centred content block adds to the
     padding each page sets. */
  [data-testid="stAppViewContainer"]:has([data-testid="stExpandSidebarButton"])
    [data-testid="stMain"] {
    padding-left: 1.75rem;
  }
  /* The header bar otherwise turns white over the page title when the
     sidebar is collapsed, although it no longer holds the expand button. */
  [data-testid="stHeader"] {
    background: transparent;
    pointer-events: none;
  }
  /* With the sidebar collapsed, the header holds a toolbar across the
     whole width whose only content is the expand button (moved to the
     left edge above); the empty toolbar caught the clicks meant for the
     page below it, such as tabs at the top of a page. */
  [data-testid="stToolbar"] {
    pointer-events: none;
  }
  /* Tighter than Streamlit's default spacing, so that every page link fits
     the screen height, with a little more space before each section title. */
  [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {
    gap: 0.7rem;
  }
  [data-testid="stSidebarUserContent"] [data-testid="stElementContainer"]:has(
    [data-testid="stMarkdown"]
  ) {
    margin-top: 0.4rem;
  }
  /* Tabs that are links (url_state.tab_links), drawn like st.tabs: the
     values are those of st.tabs in Streamlit 1.64. */
  [data-testid="stHorizontalBlock"]:is(.st-key-tab_links, .st-key-page_tabs) {
    /* At least one row of tabs; more when they don't fit the width (a
       phone): with a fixed height, the wrapped tabs fell under the heading
       that follows and could not be clicked. */
    min-height: 40px;
    height: auto;
    align-items: stretch;
    gap: 0;
    flex: none;
    /* rgba(136, 207, 161, 0.45) on the white page, opaque so that the
       lines of the last row and of the whole row don't add up. */
    box-shadow: inset 0 -2px 0 #c9e9d5;
  }
  /* The space between tabs is part of each tab, and each tab draws the
     line below it, so that every row of tabs has its line. */
  [data-testid="stHorizontalBlock"]:is(.st-key-tab_links, .st-key-page_tabs) > * {
    padding-right: 16px;
    box-shadow: inset 0 -2px 0 #c9e9d5;
  }
  :is(.st-key-tab_links, .st-key-page_tabs) [data-testid="stPageLink-NavLink"] {
    height: 40px;
    margin: 0;
    padding: 0;
    border-radius: 0;
    background: transparent;
    display: flex;
    align-items: center;
  }
  :is(.st-key-tab_links, .st-key-page_tabs) [data-testid="stPageLink-NavLink"] * {
    font-size: 14px;
    font-weight: 400;
    line-height: 22.4px;
    color: #2c2c2c;
    white-space: nowrap;
  }
  :is(.st-key-tab_links, .st-key-page_tabs) [data-testid="stPageLink-NavLink"]:hover * {
    color: #178c19;
  }
  :is(.st-key-tab_links, .st-key-page_tabs) [data-testid="stElementContainer"] {
    margin: 0;
  }
  :is(.st-key-tab_links, .st-key-page_tabs) [class*="st-key-tab_link_open_"] [data-testid="stPageLink-NavLink"] {
    box-shadow: inset 0 -2px 0 #178c19;
  }
  :is(.st-key-tab_links, .st-key-page_tabs) [class*="st-key-tab_link_open_"] [data-testid="stPageLink-NavLink"] * {
    color: #178c19;
  }
  /* The closed tabs of url_state.link_tabs, drawn so that their widgets
     keep their values. */
  [data-testid="stLayoutWrapper"]:has(> [class*="st-key-link_tab_hidden_"]),
  [class*="st-key-link_tab_hidden_"] {
    display: none;
  }
  /* The help tooltips (the "?" of help=...) no wider than the screen, nor
     than a comfortable line: the box Streamlit places them in is as wide as
     the text on one line, so the text ran past the screen's right edge. */
  div:has(> [data-testid="stTooltipContent"]) {
    max-width: min(calc(100vw - 16px), 32rem);
  }
  [data-testid="stTooltipContent"] {
    max-width: min(calc(100vw - 48px), 30rem);
  }
  /* The help of a checkbox or toggle, written apart right after it (an
     empty st.markdown with help=) because the widget's own help icon is
     inside its label, where a click toggles the widget: as close to the
     label as the widget's own icon. */
  [data-testid="stElementContainer"]:has([data-testid="stCheckbox"], [data-testid="stToggle"])
    + [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] [data-testid="stTooltipHoverTarget"]) {
    margin-left: -16px;
  }
  /* A heading right below the tabs: as close as with st.tabs. */
  [data-testid="stLayoutWrapper"]:has(> :is(.st-key-tab_links, .st-key-page_tabs)):has(+ * [data-testid="stHeading"]) {
    margin-bottom: -0.75rem;
  }
  [data-testid="stLayoutWrapper"]:has(> :is(.st-key-tab_links, .st-key-page_tabs)) + * [data-testid="stHeading"] h2 {
    padding-top: 0.25rem;
  }
  /* "Sílabas métricas" on the pages of its tabs (section_tabs): drawn as
     Streamlit draws the current page's link. */
  .st-key-meter_link_current [data-testid="stPageLink-NavLink"] {
    background-color: rgba(133, 214, 173, 0.15);
  }
  .st-key-meter_link_current [data-testid="stPageLink-NavLink"] * {
    font-weight: 600;
  }
  /* The help link looks like the plain Markdown link it was before it became
     a page link: Markdown's spacing, font size and line height, rather than
     those of the page links. */
  .st-key-help_link {
    margin-top: 0.4rem;
  }
  .st-key-help_link [data-testid="stPageLink-NavLink"] {
    margin: 0;
    padding: 0;
    line-height: 1.6;
    background: transparent;
  }
  .st-key-help_link [data-testid="stPageLink-NavLink"] * {
    color: #666;
    font-size: 1rem;
    font-weight: 600;
    line-height: 1.6;
  }
  /* "Opcións" looks like the sidebar's other first-level items (bold, the
     Markdown size and spacing), not like a framed expander; its
     "(1 cambiada)" is small, regular and gray, as the sidebar's subtitle. */
  .st-key-options_menu {
    margin-top: 0.4rem;
  }
  .st-key-options_menu [data-testid="stExpander"] details {
    border: none;
    background: transparent;
  }
  .st-key-options_menu [data-testid="stExpander"] summary {
    padding: 0;
    min-height: 0;
    background: transparent;
  }
  .st-key-options_menu summary [data-testid="stMarkdownContainer"] p {
    font-size: 1rem;
    font-weight: 600;
    line-height: 1.6;
  }
  .st-key-options_menu summary [data-testid="stMarkdownContainer"] span {
    font-size: 0.8rem;
    font-weight: 400;
    color: #666 !important;
    /* Room for the info icon (.st-key-options_info) before it. */
    margin-left: 1.65rem;
  }
  .st-key-options_menu [data-testid="stExpanderDetails"] {
    padding: 0.4rem 0 0 0;
    border: none;
  }
  /* The arrow flush with the left edge of the other items' text: the icon's
     own side bearing is taken back, and no line under the open summary. */
  .st-key-options_menu summary [data-testid="stIconMaterial"] {
    margin-left: -0.6rem;
  }
  /* Arrow and "Opcións" close together, like a bullet and its text. */
  .st-key-options_menu summary > span {
    gap: 0.15rem;
  }
  .st-key-options_menu summary > span > span:first-child {
    margin-right: -0.5rem;
  }
  .st-key-options_menu summary,
  .st-key-options_menu details[open] summary {
    border: none;
    box-shadow: none;
  }
  /* The info icon after "Opcións", a link to the options page, in the gray
     of "(1 cambiada)". It is laid over the
     expander's heading (a link inside the heading can't be clicked). */
  .st-key-options_menu {
    position: relative;
  }
  /* Out of the flow (also its wrapper, which would add a gap above). */
  .st-key-options_menu > [data-testid="stLayoutWrapper"]:has(> .st-key-options_info) {
    position: absolute;
    top: 0.3rem;
    left: 4.75rem;
    z-index: 1;
    width: auto;
  }
  .st-key-options_info a {
    color: #666;
    text-decoration: none;
    font-family: "Material Symbols Rounded";
    font-size: 1rem;
    line-height: 1;
  }
  .st-key-options_info a:hover {
    color: #31333f;
  }
  /* Sidebar-sized toggles: the switch at 70%, the label a little smaller
     than the menu items. */
  /* first-of-type: since Streamlit 1.64 a hidden span with the input comes
     first. */
  .st-key-options_menu [data-testid="stCheckbox"] label > div:first-of-type {
    transform: scale(0.7);
    transform-origin: left center;
    margin-right: -0.55rem;
  }
  .st-key-options_menu [data-testid="stCheckbox"] [data-testid="stMarkdownContainer"] p {
    font-size: 0.875rem;
    white-space: nowrap;
  }
  /* The language switcher (i18n): an icon in the sidebar's top right
     corner, beside the heading's first line, out of the flow so that it
     adds no gap. */
  [data-testid="stSidebarUserContent"] {
    position: relative;
  }
  [data-testid="stLayoutWrapper"]:has(> .st-key-language_menu) {
    position: absolute;
    top: 1.1rem;
    right: -0.35rem;
    width: auto;
    z-index: 2;
  }
  .st-key-language_menu [data-testid="stPopoverButton"] {
    min-height: 0;
    padding: 0.15rem;
    color: #666;
  }
  .st-key-language_menu [data-testid="stPopoverButton"]:hover {
    color: #178c19;
  }
  .st-key-language_menu [data-testid="stPopoverButton"] span[role="img"] {
    font-size: 1.2rem;
  }
  /* No arrow after the icon. */
  .st-key-language_menu [data-testid="stPopoverButton"] [aria-hidden="true"] {
    display: none;
  }
  /* Its menu, just as wide as the language codes: Streamlit's popovers are
     at least 320px wide with 23px of padding. The menu is drawn outside the
     sidebar, so it is found by its label. */
  [data-testid="stPopoverBody"][aria-label=":material/translate:"] {
    min-width: 0;
    width: auto;
    padding: 0.25rem;
  }
  [data-testid="stPopoverBody"][aria-label=":material/translate:"] [data-testid="stVerticalBlock"] {
    gap: 0;
  }
  /* While the menu is open, the icon's tooltip ("Lingua da interface")
     would cover it. */
  body:has([data-testid="stPopoverBody"][aria-label=":material/translate:"])
    div:has(> [data-testid="stTooltipContent"]) {
    display: none;
  }
  [data-testid="stPopoverBody"][aria-label=":material/translate:"] button {
    min-height: 0;
    padding: 0.2rem 0.75rem;
  }
  [data-testid="stMainBlockContainer"] h2 {
    font-size: 1.5rem;
    line-height: 1.25;
  }
  /* Neither result lists nor complete poems offer a CSV download. */
  :is([class*="st-key-listing_"], [class*="st-key-poem_"])
    [data-testid="stElementToolbarButton"]:has(
    button[aria-label="Download as CSV"]
  ) {
    display: none;
  }
</style>
""")

# The language first: the footer and every text below depend on it.
sync_language_from_url()

# Before any calculation, so the footer shows at once on every page, also
# while the visitor waits for a slot and on pages that call st.stop().
render_footer()

DATA_PATH = galician_corpus_path(Path(__file__).parent)


# Shared corpus is read-only; pages copy before modifying it.
@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_data(path: str, modified_ns: int) -> pd.DataFrame:
    """Carga os datos unha única vez e reutilízaos entre páxinas."""
    # modified_ns participates in the cache key, invalidating cached rows when
    # the corpus file changes even though the loading code itself is unchanged.
    del modified_ns
    df = read_corpus(path, sep="\t", low_memory=False)
    return add_poem_display_columns(correct_galician_corpus(df))


# One shared copy per combination of "Excluír datas estimadas", "Excluír
# outras linguas" and "Sen Cancionero P. Ballesteros" (sidebar, Opcións).
# At most 4 of the 8 (about 100 MB each; the service is capped at 2 GB):
# the least recently used one is dropped and rebuilt when needed again.
@st.cache_resource(max_entries=4, show_spinner=LOADING)
def load_dated_data(
    path: str,
    modified_ns: int,
    exclude: bool,
    exclude_foreign_verses: bool = True,
    exclude_cancionero_rows: bool = False,
) -> pd.DataFrame:
    """The corpus with the poems' own dates (date_options.apply_poem_dates),
    by default without the measures of other-language verses
    (language_options.mask_foreign_verses), and without Pérez Ballesteros'
    Cancionero when exclude_cancionero_rows (cancionero_option)."""
    rows = drop_cancionero(load_data(path, modified_ns), exclude=exclude_cancionero_rows)
    rows = apply_poem_dates(rows, exclude=exclude)
    return mask_foreign_verses(rows, exclude=exclude_foreign_verses)


# Bound the complete calculation, including initial corpus loading.
with calculation_slot():
    # As páxinas recuperan este mesmo DataFrame como `df` desde st.session_state.
    st.session_state["df"] = load_dated_data(
        str(DATA_PATH),
        DATA_PATH.stat().st_mtime_ns,
        exclude_estimated(st.session_state),
        exclude_foreign(st.session_state),
        exclude_cancionero(st.session_state),
    )

    df = st.session_state["df"]
    if DATA_PATH.name != REDACTED_GALICIAN_DATA_BASENAME:
        # Without the list of TILG works, their text would be shown unmetered.
        if not WORKS_PATH.is_file():
            raise RuntimeError(f"Missing list of TILG works: {WORKS_PATH}")
        # From the whole corpus, not the session's copy: the cached set must
        # not depend on the options of the first visitor after a restart, or
        # the verses those options left out would escape the quota.
        st.session_state["tilg_verses"] = tilg_verses(
            load_data(str(DATA_PATH), DATA_PATH.stat().st_mtime_ns),
            f"{DATA_PATH}:{DATA_PATH.stat().st_mtime_ns}",
            str(WORKS_PATH),
            WORKS_PATH.stat().st_mtime_ns,
        )

    # The author selectors offer people only, unless "Agrupar anónimos" is on
    # (app_options.authors_only).
    len_authors = {
        author: len(group)
        for author, group in authors_only(df, st.session_state).groupby("author_fullname")
    }
    order = list(dict(sorted(len_authors.items(), key=lambda x: x[1], reverse=True)).keys())

    option_map = {
        i: author
        for i, author in enumerate(order)
    }

    st.session_state["option_map"] = option_map

    rhyme_page = st.Page(
        "views/rimas.py",
        title=tr("Pares de rima"),
        url_path="rimas",
    )
    rhyme_author_page = st.Page(
        "views/rimas_autoria.py",
        title=tr("Por autoría"),
        url_path="rimas_autoria",
    )

    # "Sílabas métricas" opens the distribution; its other views are tabs
    # of that entry (section_tabs), not in the sidebar.
    meter_page = st.Page("views/metros.py", title=tr("Sílabas métricas"))
    meter_view_pages = [
        st.Page("views/metros_evolucion.py", title=tr("Evolución temporal")),
        st.Page("views/metros_autoria.py", title=tr("Por autoría")),
    ]
    pages = {
        tr("Ritmo"): [
            meter_page,
            st.Page("views/acentos.py", title=tr("Acentos")),
        ],
        tr("Verso e sintaxe"): [
            st.Page("views/encabalgamento_evolucion.py", title=tr("Evolución temporal")),
            st.Page("views/encabalgamento_autoria.py", title=tr("Por autoría")),
        ],
        tr("Rima"): [rhyme_page, rhyme_author_page],
        tr("Formas"): [
            st.Page("views/estrofas.py", title=tr("Variedade estrófica")),
            st.Page("views/estrofas_evolucion.py", title=tr("Evolución temporal")),
            st.Page("views/estrofas_autoria.py", title=tr("Por autoría")),
        ],
    }

    help_page = st.Page("views/axuda_creditos.py", title=tr("Axuda e créditos"))
    # Linked from the rhyme page and the footer only; the sidebar lists
    # `pages` and help.
    transcription_page = st.Page(
        "views/transcricion.py",
        title=tr("Transcrición fonética"),
        url_path="transcricion",
    )
    # Linked from the info icon next to "Opcións" in the sidebar.
    options_page = st.Page(
        "views/opcions.py",
        title=tr("Opcións"),
        url_path="opcions",
    )
    privacy_page = st.Page(
        "views/privacidade.py",
        title=tr("Privacidade"),
        url_path="privacidade",
    )
    navigation_pages = {
        **pages,
        # Keys of their own, not shown: section names must differ, and the
        # translated "Sílabas métricas" could equal a section's.
        "meter_views": meter_view_pages,
        "information": [help_page, transcription_page, options_page, privacy_page],
    }
    navigation = st.navigation(navigation_pages, position="hidden")
    # st.sidebar.title("GALAPAGOS")
    # st.sidebar.subheader(":gray[Galician Automatic Poetry Analysis System]")

    home_label = tr("Volver ao inicio")
    st.sidebar.markdown(
        f"""
        <div style="margin-bottom: 1rem;">
            <a href="{with_language('./')}" target="_self" title="{home_label}"
               aria-label="{home_label}"
               style="display:block;color:inherit;text-decoration:none;">
                <h1 style="margin-bottom: 0;">GALAPAGOS<em>vis</em></h1>
                <p style="color:#666;margin-top:0.2rem;">Galician Automatic Poetry Analysis System · <em>visual</em></p>
            </a>
        </div>
        """,
        unsafe_allow_html=True,
    )
    # The language switcher: an icon after the heading, which opens the list
    # of languages (i18n). Placed over the heading's row with CSS
    # (.st-key-language_menu).
    with st.sidebar.container(key="language_menu"):
        with st.popover(
            ":material/translate:",
            help=tr("Lingua da interface"),
            type="tertiary",
        ):
            for code, name in LANGUAGES.items():
                st.button(
                    name,
                    key=f"language_{code}",
                    on_click=set_language,
                    args=(code,),
                    disabled=code == current_language(),
                    type="tertiary",
                    width="stretch",
                )

    for section, section_pages in pages.items():
        st.sidebar.markdown(f"**{section}**")
        for page in section_pages:
            # On the tabs of "Sílabas métricas", its entry looks current too.
            current_view = page is meter_page and navigation.url_path in {
                view.url_path for view in meter_view_pages
            }
            with st.sidebar.container(key="meter_link_current" if current_view else None):
                st.page_link(
                page, label=page.title, width="stretch",
                query_params=language_query() or None,
            )

    st.sidebar.markdown(
        # The annotation site has a page per language.
        f'<a href="https://prf2.org/{"en" if current_language() == "en" else "gl"}/galapagos/" '
        'style="color: inherit; text-decoration: none; font-weight: 600;">'
        f"{tr('Anotación automática')}</a>",
        unsafe_allow_html=True,
    )
    # Global options, collapsed (app_options). The label says when options
    # differ from their default, so that they aren't hidden.
    with st.sidebar.container(key="options_menu"):
        # The key keeps the section open when its label changes ("(1 cambiada)"):
        # without it Streamlit would make a new, closed expander.
        with st.container(key="options_info"):
            st.html(
                f'<a href="{with_language("opcions")}" target="_blank" rel="noopener" '
                f'aria-label="{tr("Opcións")}">info</a>'
            )
        with st.expander(options_label(st.session_state), expanded=False, key="options_expander"):
            st.toggle(
                tr("Excluír datas estimadas"),
                value=True,
                key=EXCLUDE_ESTIMATED_KEY,
            )
            st.toggle(
                tr("Excluír outras linguas"),
                value=True,
                key=EXCLUDE_FOREIGN_KEY,
            )
            st.toggle(
                tr("Sen *Cancionero* P. Ballesteros"),
                value=False,
                key=EXCLUDE_CANCIONERO_KEY,
            )
            st.toggle(
                tr("Agrupar anónimos"),
                value=False,
                key=GROUP_ANONYMOUS_KEY,
            )
    # A page link rather than a plain one, which would reload the whole app.
    with st.sidebar.container(key="help_link"):
        st.page_link(help_page, label=help_page.title, query_params=language_query() or None)
    navigation.run()
# After the page run, so the status includes the verses it just sent.
show_debug_status()
