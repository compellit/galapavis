"""Interactive rhyme search by word and by rhyme sequence."""

from collections.abc import Callable
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from corpus_io import (
    REDACTED_GALICIAN_DATA_BASENAME,
    galician_corpus_path,
)
from cancionero_option import drop_cancionero, exclude_cancionero
from date_options import drop_estimated, exclude_estimated
from i18n import ptr, N_, ntr, tr, tr_value, translated_column_config
from language_options import (
    drop_foreign,
    exclude_foreign,
    gray_foreign_text,
    is_foreign,
    spanish_chip_css,
)
from rhyme_data import load_prepared_rhyme_rows
from rhyme_query_display import (
    describe_query,
    merges_applied,
    parse_sequence,
    rhyme_line_search,
)
from spanish_availability import keep_off_without_spanish, spanish_widget_args
from stanza_display import normalize_rhyme_case
from table_pages import table_page
from tilg_access import reveal
from url_state import link_tabs
from rhyme_search import (
    find_pairs,
    find_pairs_by_rhyme,
    pair_for_poem_line,
    partner_counts,
    selected_word_key,
    variant_label,
    word_pairs,
    poem_from_context,
    rhyme_selection_key,
    selected_row_position,
)


APP_ROOT = Path(__file__).resolve().parent.parent
SPANISH_DATA_PATH = (
    APP_ROOT
    / "data"
    / "spanish_rhymes_19c.tsv.gz"
)
GALICIAN_DATA_PATH = APP_ROOT / "data" / (
    "galician_rhyme_search_19c_redacted.tsv.gz"
    if galician_corpus_path(APP_ROOT).name == REDACTED_GALICIAN_DATA_BASENAME
    else "galician_rhyme_search_19c.tsv.gz"
)
RHYME_TYPES = {"Consonante": "consonant", "Asonante": "assonant"}
# Column names shown translated (translated_column_config), marked for
# extraction.
SHOWN_COLUMNS = [
    N_("Estrofa"), N_("Verso"), N_("Texto"), N_("Rima"),
    N_("Palabra rima"), N_("Proporción"), N_("Casos"),
    N_("Consonante"), N_("Asonante"),
    N_("Pal. 1"), N_("Pal. 2"), N_("Verso 1"), N_("Verso 2"),
    N_("Título"), N_("Autoría"),
]
LANGUAGE_CODES = {"Galego": "gl", "Castelán": "es"}
# Prefixes of the session-state and widget keys of each tab. Both tabs are
# drawn on every run, so their widgets must not share keys.
WORD_TAB = "rimas"
RHYME_TAB = "rimas_rhyme"


def open_poem(
    rows: pd.DataFrame,
    poem_file: str,
    highlight: set[int],
    prefix: str,
    line_search: Callable[[int], tuple | None],
    no_search_message: str,
) -> None:
    """Show a poem; selecting a line stores line_search's result as pending."""
    # The whole poem, other-language verses included (POEM_ROWS).
    poem = POEM_ROWS.loc[POEM_ROWS["poem_file"].eq(poem_file)].copy()
    poem = poem.sort_values("verse_number", kind="stable")
    title = poem.iloc[0]["title_display"]
    if bool(poem.iloc[0]["is_incipit"]):
        st.markdown(f"#### *{title}*")
    else:
        st.markdown(f"#### {title}")
    poem_year = poem.iloc[0]["year"]
    year_display = int(poem_year) if pd.notna(poem_year) else tr("s. XIX")
    st.caption(f"{poem.iloc[0]['author_display']} · {year_display}")

    contextual_poem, omitted_lines = poem_from_context(poem, highlight)
    show_from_start = False
    if omitted_lines:
        with st.container(
            horizontal=True,
            vertical_alignment="center",
            gap="small",
        ):
            st.caption(
                tr(
                    "A vista comeza dous versos antes do par seleccionado. "
                    "Activa para ver desde o inicio:"
                ),
                width="content",
            )
            show_from_start = st.toggle(
                tr("Amosar {n} versos anteriores.").format(n=omitted_lines),
                value=False,
                key=f"{prefix}_full_poem_{poem_file}",
            )
    st.html(
        '<p style="color:#1c83e1;font-size:0.875rem;'
        'margin:0.15rem 0 0.75rem;">'
        + tr(
            "Ao seleccionar unha fila, iniciarase unha nova busca de rimas "
            "a partir dese verso."
        )
        + "</p>"
    )
    visible_poem = poem if show_from_start else contextual_poem
    display = visible_poem[
        ["stanza_number", "verse_number", "verse_orig", "rhyme_scheme"]
    ].rename(
        columns={
            "stanza_number": "Estrofa",
            "verse_number": "Verso",
            "verse_orig": "Texto",
            "rhyme_scheme": "Rima",
        }
    )
    display["Rima"] = normalize_rhyme_case(
        visible_poem["rhyme_scheme"], visible_poem["jumper_syllables"]
    )
    display.index = visible_poem["row_id"]
    styled = reveal(display, ["Texto"]).style.apply(
        lambda row: (
            ["background-color: rgba(34, 211, 238, 0.25)"] * len(row)
            if row.name in highlight else [""] * len(row)
        ),
        axis=1,
    )
    styled = gray_foreign_text(
        styled, pd.Series(is_foreign(visible_poem).to_numpy(), index=display.index)
    )
    event = st.dataframe(
        styled,
        width="stretch",
        hide_index=True,
        height=min(620, 38 + 35 * len(display)),
        on_select="rerun",
        selection_mode="single-row",
        key=(
            f"{prefix}_poem_{poem_file}_{int(show_from_start)}_"
            f"{st.session_state.get(f'{prefix}_generation', 0)}"
        ),
        column_config=translated_column_config(
            display.columns,
            {
                "Estrofa": st.column_config.NumberColumn(width="small"),
                "Verso": st.column_config.NumberColumn(width="small"),
                "Texto": st.column_config.TextColumn(width="large"),
                "Rima": st.column_config.TextColumn(width="small"),
            },
        ),
    )
    selected_position = selected_row_position(event.selection.rows, len(display))
    if selected_position is not None:
        selected_id = int(display.index[selected_position])
        pending = line_search(selected_id)
        if pending is None:
            st.info(no_search_message)
        else:
            st.session_state[f"{prefix}_pending"] = pending
            st.session_state[f"{prefix}_generation"] = (
                st.session_state.get(f"{prefix}_generation", 0) + 1
            )
            st.rerun()


def type_toggles(
    prefix: str, consonant_default: bool, toggle_suffix: str
) -> list[str]:
    """Show the pair-type filter and return the active rhyme types."""
    with st.container(
        horizontal=True,
        horizontal_alignment="left",
        vertical_alignment="center",
        gap="small",
    ):
        st.html(
            '<div style="font-size:0.875rem;">' + tr("Filtrar pares") + "</div>",
            width="content",
        )
        # The suffix gives each query mode its own toggle state, so that
        # the default applies again when the mode changes.
        consonant = st.toggle(
            # With the Galician term, which the column headers have no
            # room for.
            ptr("rhyme toggle", "Consonante"),
            value=consonant_default,
            key=f"{prefix}_consonant{toggle_suffix}",
        )
        assonant = st.toggle(
            tr("Asonante"), value=True, key=f"{prefix}_assonant{toggle_suffix}"
        )
    return [
        value
        for label, value in RHYME_TYPES.items()
        if (label == "Consonante" and consonant)
        or (label == "Asonante" and assonant)
    ]


def show_pairs(
    rows: pd.DataFrame,
    pairs: pd.DataFrame,
    prefix: str,
    count_column: str,
    heading: Callable[[pd.DataFrame], str],
    line_search: Callable[[int], tuple | None],
    no_search_message: str,
    consonant_default: bool = True,
    toggle_suffix: str = "",
    split_counts: bool = False,
) -> None:
    """Show word counts, the pairs of the selected word, and their poem.

    With split_counts, the word table counts consonant and assonant pairs
    separately, and the type filter applies only to the pairs of the
    selected word. This suits rhyme search, where the pair type cannot
    change which words have the searched rhyme.
    """
    generation = st.session_state.get(f"{prefix}_generation", 0)
    st.subheader(tr("Pares rimáticos"))
    summary_column, pair_filter_column = st.columns(
        [3, 4], vertical_alignment="center", gap="small"
    )
    if not split_counts:
        with pair_filter_column:
            active_types = type_toggles(prefix, consonant_default, toggle_suffix)
        pairs = pairs.loc[pairs["rhyme_type"].isin(active_types)]
    with summary_column:
        st.caption(
            ntr(
                "{n} par · selecciona unha fila para ver os versos.",
                "{n} pares · selecciona unha fila para ver os versos.",
                len(pairs),
            ).format(n=len(pairs))
        )
    if not split_counts:
        if not active_types:
            st.info(tr("Activa polo menos un modo de rima."))
            return
        if pairs.empty:
            st.warning(tr("Non se atoparon pares do tipo seleccionado."))
            return

    counts = partner_counts(pairs, count_column, by_type=split_counts)
    count_columns = (
        ["Palabra rima", "Proporción", "Consonante", "Asonante"]
        if split_counts
        else ["Palabra rima", "Proporción", "Casos"]
    )
    count_event = st.dataframe(
        counts[count_columns],
        width="stretch",
        hide_index=True,
        height=min(430, 38 + 35 * len(counts)),
        on_select="rerun",
        selection_mode="single-row",
        key=rhyme_selection_key(f"{prefix}_counts_{generation}", pairs),
        column_config=translated_column_config(
            count_columns,
            {
                "Palabra rima": st.column_config.TextColumn(width="medium"),
                "Casos": st.column_config.NumberColumn(
                    width="small", format="%d"
                ),
                "Consonante": st.column_config.NumberColumn(
                    width="small", format="%d"
                ),
                "Asonante": st.column_config.NumberColumn(
                    width="small", format="%d"
                ),
                "Proporción": st.column_config.ProgressColumn(
                    # Narrower with two count columns, to avoid horizontal
                    # scrolling.
                    width="medium" if split_counts else "large",
                    min_value=0.0,
                    max_value=1.0,
                    format="percent",
                    color="#22d3ee",
                ),
            },
        ),
    )
    # The selection is stored as the row's word key; a poem line stores a
    # word instead, which selected_word_key() maps to its row.
    selected_key = f"{prefix}_selected_word"
    selected_position = selected_row_position(
        count_event.selection.rows, len(counts)
    )
    if selected_position is not None:
        st.session_state[selected_key] = str(
            counts.iloc[selected_position]["_word_key"]
        )

    selected_word = selected_word_key(
        pairs, count_column, st.session_state.get(selected_key)
    )
    if selected_word is None:
        st.session_state.pop(selected_key, None)
        return
    st.session_state[selected_key] = selected_word

    occurrences = word_pairs(pairs, count_column, selected_word)
    if split_counts:
        # The filter sits on the heading's line, as it applies to this table.
        # The page CSS removes the heading's spacing in this container, so
        # that centring aligns its text with the toggles.
        with st.container(key=f"{prefix}_pairs_heading"):
            heading_column, filter_column = st.columns(
                [3, 4], vertical_alignment="center", gap="small"
            )
            with heading_column:
                st.markdown(heading(occurrences), unsafe_allow_html=True)
            with filter_column:
                active_types = type_toggles(
                    prefix, consonant_default, toggle_suffix
                )
        occurrences = occurrences.loc[
            occurrences["rhyme_type"].isin(active_types)
        ]
        if not active_types:
            st.info(tr("Activa polo menos un modo de rima."))
            return
        if occurrences.empty:
            st.warning(tr("Non hai pares deste tipo para esta palabra."))
            return
    occurrences["Pal. 1"] = occurrences["rhyme_word"]
    occurrences["Pal. 2"] = occurrences["echo_rhyme_word"]
    occurrences["Verso 1"] = occurrences["verse_orig"]
    occurrences["Verso 2"] = occurrences["echo_verse_orig"]
    occurrences["Título"] = occurrences["title_display"]
    occurrences["Autoría"] = occurrences["author_display"]
    middle_columns = [
        "Pal. 1", "Pal. 2", "Verso 1", "Verso 2", "Título", "Autoría"
    ]

    if not split_counts:
        st.markdown(heading(occurrences), unsafe_allow_html=True)
    st.caption(
        tr("Selecciona unha fila coa caixa inicial para abrir o poema completo.")
    )
    page_occurrences, page = table_page(occurrences, f"{prefix}_pairs")
    middle_style = reveal(
        page_occurrences[middle_columns], ["Verso 1", "Verso 2"]
    ).style.apply(
        lambda row: [
            "font-style: italic" if column == "Título" and bool(
                occurrences.loc[row.name, "is_incipit"]
            ) else ""
            for column in row.index
        ],
        axis=1,
    )
    middle_style = gray_foreign_text(
        middle_style, page_occurrences["row_id"].isin(FOREIGN_ROW_IDS), ("Verso 1",)
    )
    middle_style = gray_foreign_text(
        middle_style, page_occurrences["echo_row_id"].isin(FOREIGN_ROW_IDS), ("Verso 2",)
    )
    middle_event = st.dataframe(
        middle_style,
        width="stretch",
        hide_index=True,
        height=min(520, 38 + 88 * len(page_occurrences)),
        row_height=88,
        on_select="rerun",
        selection_mode="single-row",
        key=rhyme_selection_key(
            f"{prefix}_listing_{selected_word}_{generation}_{page}",
            page_occurrences,
        ),
        column_config=translated_column_config(
            middle_columns,
            {
                "Pal. 1": st.column_config.TextColumn(width=85),
                "Pal. 2": st.column_config.TextColumn(width=85),
                "Verso 1": st.column_config.TextColumn(width=280),
                "Verso 2": st.column_config.TextColumn(width=280),
                "Título": st.column_config.TextColumn(width=190),
                "Autoría": st.column_config.TextColumn(width=170),
            },
        ),
    )

    selected_position = selected_row_position(
        middle_event.selection.rows, len(page_occurrences)
    )
    if selected_position is not None:
        selected = page_occurrences.iloc[selected_position]
        highlight = {int(selected["row_id"]), int(selected["echo_row_id"])}
        open_poem(
            rows,
            str(selected["poem_file"]),
            highlight,
            prefix,
            line_search,
            no_search_message,
        )


def word_search(rows: pd.DataFrame, year_range: tuple[int, int]) -> None:
    pending = st.session_state.pop(f"{WORD_TAB}_pending", None)
    if pending is not None:
        st.session_state["rimas_word"] = pending[0]
        if pending[1] is None:
            st.session_state.pop(f"{WORD_TAB}_selected_word", None)
        else:
            st.session_state[f"{WORD_TAB}_selected_word"] = pending[1]

    input_column, _ = st.columns([2, 5], gap="large")
    with input_column:
        st.caption(tr("Introduce unha palabra para consultar as súas rimas."))
        word = st.text_input(
            tr("Palabra rima"),
            placeholder=tr("p. ex. mar"),
            key="rimas_word",
        )
        first_verse_only = st.checkbox(
            tr("Busca só no primeiro verso do par"),
            value=True,
            key="rimas_first_verse_only",
        )
    if not word.strip():
        return

    pairs = find_pairs(
        rows,
        word,
        list(RHYME_TYPES.values()),
        year_range,
        first_verse_only=first_verse_only,
    )
    if pairs.empty:
        st.warning(tr("Non se atoparon pares de rima para esta busca e intervalo."))
        return

    def heading(occurrences: pd.DataFrame) -> str:
        first_rhyme_word = str(occurrences.iloc[0]["rhyme_word"])
        second_rhyme_word = str(occurrences.iloc[0]["echo_rhyme_word"])
        bidirectional_label = (
            ' <span style="color:#1c83e1;">' + tr("bidireccionais") + "</span>"
            if not first_verse_only
            else ""
        )
        return tr("### Pares <i>{first}</i> - <i>{second}</i>{direction}").format(
            first=escape(first_rhyme_word),
            second=escape(second_rhyme_word),
            direction=bidirectional_label,
        )

    show_pairs(
        rows,
        pairs,
        WORD_TAB,
        "partner_rhyme_word",
        heading,
        lambda row_id: pair_for_poem_line(rows, row_id),
        tr("Non hai unha palabra de rima dispoñible para este verso."),
    )


def rhyme_search(
    rows: pd.DataFrame, year_range: tuple[int, int], language: str
) -> None:
    pending = st.session_state.pop(f"{RHYME_TAB}_pending", None)
    if pending is not None:
        st.session_state["rimas_rhyme_query"] = pending[0]
        st.session_state[f"{RHYME_TAB}_selected_word"] = pending[1]

    input_column, help_column = st.columns([2, 5], gap="large")
    with input_column:
        st.caption(tr("Introduce unha rima para consultar os versos que a teñen."))
        text = st.text_input(
            tr("Secuencia de rima"),
            placeholder=tr("p. ex. uro, ente, u o"),
            key="rimas_rhyme_query",
        )
        first_verse_only = st.checkbox(
            tr("Busca só no primeiro verso do par"),
            value=True,
            key="rimas_rhyme_first_verse_only",
        )
    with help_column:
        st.caption(
            tr(
                "Para a rima consonante, escribe a terminación desde a vogal "
                "tónica: *uro*, *ente*, *ón*. Para a rima asonante, escribe as "
                "vogais separadas por espazos: *u o*, *a*."
            )
        )
    if not text.strip():
        return
    query = parse_sequence(text, language)
    if query is None:
        return
    pairs = find_pairs_by_rhyme(
        rows,
        query.column,
        query.key,
        list(RHYME_TYPES.values()),
        year_range,
        first_verse_only=first_verse_only,
    )
    nasal_merged, final_vowels_merged = merges_applied(query, pairs)
    with help_column:
        describe_query(query, language, nasal_merged, final_vowels_merged)
    if pairs.empty:
        st.warning(tr("Non se atoparon pares de rima para esta busca e intervalo."))
        return

    def heading(occurrences: pd.DataFrame) -> str:
        word = variant_label(occurrences["matched_rhyme_word"])
        return tr("### Pares con <i>{word}</i>").format(word=escape(word))

    show_pairs(
        rows,
        pairs,
        RHYME_TAB,
        "matched_rhyme_word",
        heading,
        lambda row_id: rhyme_line_search(rows, row_id, query.mode, language),
        tr("Non hai unha rima dispoñible para este verso."),
        consonant_default=query.mode == "consonant",
        toggle_suffix=f"_{query.mode}",
        split_counts=True,
    )


# Without the Spanish file, Galician only (spanish_availability).
SPANISH_AVAILABLE = SPANISH_DATA_PATH.is_file()
if not GALICIAN_DATA_PATH.is_file():
    st.error(tr("Non se atoparon os ficheiros de datos de rimas."))
    st.stop()

rows = load_prepared_rhyme_rows(
    str(SPANISH_DATA_PATH),
    SPANISH_DATA_PATH.stat().st_mtime_ns if SPANISH_AVAILABLE else 0,
    str(GALICIAN_DATA_PATH),
    GALICIAN_DATA_PATH.stat().st_mtime_ns,
)
# Without estimated dates unless "Excluír datas estimadas" is off (Opcións).
rows = drop_estimated(rows, exclude_estimated(st.session_state))
# Without Pérez Ballesteros' Cancionero when "Sen Cancionero P. Ballesteros"
# is on (Opcións).
rows = drop_cancionero(rows, exclude_cancionero(st.session_state))
# Poems are shown whole; the searches and counts leave out other-language
# verses unless "Excluír outras linguas" is off (Opcións).
POEM_ROWS = rows
FOREIGN_ROW_IDS = set(rows.loc[is_foreign(rows), "row_id"])
rows = drop_foreign(rows, exclude_foreign(st.session_state))
if "author_display" not in rows.columns:
    rows = rows.copy()
    rows["author_display"] = rows["author"].astype("string").str.replace(
        r",(?=\S)", ", ", n=1, regex=True
    )

st.html(
    """
    <style>
      [data-testid="stMainBlockContainer"] h3,
      [data-testid="stMainBlockContainer"] h4 {
        font-size: 1.25rem;
        line-height: 1.3;
      }
      .st-key-rimas_word label p,
      .st-key-rimas_rhyme_query label p {
        color: #178c19;
        font-weight: 700;
      }
      .st-key-rimas_rhyme_pairs_heading h3 {
        padding: 0;
        margin: 0;
      }
      /* Streamlit's negative bottom margin would make the heading count as
         shorter than it is, so centring would leave it below the toggles. */
      .st-key-rimas_rhyme_pairs_heading [data-testid="stMarkdownContainer"] {
        margin-bottom: 0;
      }
      .st-key-rimas_first_verse_only label p,
      .st-key-rimas_rhyme_first_verse_only label p {
        color: #1c83e1;
      }
    </style>
    """
)
title_column, language_column = st.columns(
    [5, 2], vertical_alignment="bottom"
)
with title_column:
    st.header(tr("Busca de rimas"))
keep_off_without_spanish(st.session_state, "rimas_language", SPANISH_AVAILABLE, "Galego")
with language_column:
    language = st.radio(
        tr("Lingua"),
        ["Galego", "Castelán"],
        format_func=tr_value,
        horizontal=True,
        label_visibility="collapsed",
        key="rimas_language",
        **spanish_widget_args(SPANISH_AVAILABLE),
    )
rows = rows.loc[rows["_language"].eq(language)]

date_column, author_column = st.columns([1, 1], gap="large")
with date_column:
    date_label, date_slider = st.columns(
        [1, 4], vertical_alignment="center", gap="small"
    )
    with date_label:
        st.html('<div style="font-size:0.875rem;">' + tr("Data") + "</div>")
    with date_slider:
        year_range = st.slider(
            tr("Data"),
            min_value=1800,
            max_value=1899,
            value=(1800, 1899),
            label_visibility="collapsed",
            key="rimas_years",
        )
with author_column:
    author_options = sorted(
        rows["author_display"].dropna().astype(str).unique(),
        key=str.casefold,
    )
    author_label, author_selector = st.columns(
        [1, 4], vertical_alignment="top", gap="small"
    )
    with author_label:
        st.html(
            '<div style="font-size:0.875rem;height:2rem;display:flex;'
            'align-items:center;">' + tr("Autoría") + "</div>"
        )
    with author_selector:
        selected_authors = st.multiselect(
            tr("Autoría"),
            author_options,
            max_selections=6,
            placeholder=tr("Escolle autoría"),
            label_visibility="collapsed",
            key=f"rimas_authors_{language}",
        )
        # Spanish authors' chips in the Spanish corpus's color.
        if chip_css := spanish_chip_css(
            f"rimas_authors_{language}",
            [language == "Castelán"] * len(selected_authors),
        ):
            st.html(chip_css)
        st.caption(tr("Por defecto busca no corpus completo."))

if selected_authors:
    rows = rows.loc[rows["author_display"].isin(selected_authors)]

# URL values of the tabs (?tab=...); the first tab is the default and stays out of the URL.
TAB_SLUGS = {
    "busca-por-palabras": N_("Busca por palabras"),
    "busca-por-rimas": N_("Busca por rimas"),
}
word_tab, rhyme_tab = link_tabs(
    "views/rimas.py", {slug: tr(label) for slug, label in TAB_SLUGS.items()}
)
with word_tab:
    word_search(rows, year_range)
with rhyme_tab:
    rhyme_search(rows, year_range, LANGUAGE_CODES[language])
