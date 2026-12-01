"""Compare rhyme searches and rhyme-word profiles by authorship."""

from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from app_options import group_anonymous
from corpus_io import not_an_author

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
from rhyme_data import increase_session_value, load_prepared_rhyme_rows
from rhyme_phonetics import RhymeQuery
from rhyme_query_display import (
    describe_query,
    merges_applied,
    parse_sequence,
    rhyme_line_search,
)
from spanish_availability import keep_off_without_spanish, spanish_widget_args
from rhyme_search import (
    find_pairs,
    find_pairs_by_rhyme,
    pair_for_poem_line,
    partner_counts,
    selected_word_key,
    word_pairs,
    poem_from_context,
    year_matches,
    rhyme_selection_key,
    selected_row_position,
    variant_label,
)
from stanza_display import normalize_rhyme_case
from table_pages import table_page
from tilg_access import reveal
from url_state import link_tabs


APP_ROOT = Path(__file__).resolve().parent.parent
SPANISH_DATA_PATH = APP_ROOT / "data" / "spanish_rhymes_19c.tsv.gz"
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
    N_("Título"), N_("Autoría"), N_("Poemas"),
]
PANE_COLORS = {"left": "#22d3ee", "right": "#4787e1"}
# The Spanish corpus's color, as in the charts elsewhere in the app.
SPANISH_COLOR = "#C43A6B"
SYNTHESIS_BATCH_SIZE = 50
# Columns of the comparison panes' word tables.
PANE_COLUMNS = ["Palabra rima", "Proporción", "Casos", "Poemas"]
LANGUAGE_CODES = {"Galego": "gl", "Castelán": "es"}
# The comparative search's two inputs: a rhyme word, or a rhyme sequence
# (an ending or vowels, as in the rhyme search page). One is used at a time.
WORD_KEY = "rimas_author_word"
SEQUENCE_KEY = "rimas_author_sequence"


def selected_types(consonant: bool, assonant: bool) -> list[str]:
    return [
        value
        for label, value in RHYME_TYPES.items()
        if (label == "Consonante" and consonant)
        or (label == "Asonante" and assonant)
    ]


def author_defaults(
    rows: pd.DataFrame,
    language: str,
) -> tuple[list[str], list[str], list[str]]:
    counts = rows.loc[rows["echo_row_id"].notna(), "author_display"].value_counts()
    authors = counts.index.astype(str).tolist()
    requested = {
        "Galego": ("Rosalía de Castro", "Manuel Curros Enríquez"),
        "Castelán": ("Adela Zamudio", "Gertrudis Gómez Avellaneda"),
    }[language]
    left = [requested[0]] if requested[0] in authors else authors[:1]
    right = [requested[1]] if requested[1] in authors else authors[1:2]
    return authors, left, right


def author_selector(
    column: st.delta_generator.DeltaGenerator,
    authors: list[str],
    defaults: list[str],
    key: str,
    spanish_authors: frozenset[str] = frozenset(),
) -> list[str]:
    """An author multiselect; the chips of spanish_authors in the Spanish
    corpus's color (for selectors that mix both corpora)."""
    with column:
        selected = st.multiselect(
            tr("Autoría"),
            authors,
            default=[author for author in defaults if author in authors],
            max_selections=6,
            placeholder=tr("Escolle autoría"),
            key=key,
        )
        if chip_css := spanish_chip_css(
            key, [author in spanish_authors for author in selected], SPANISH_COLOR
        ):
            st.html(chip_css)
    return selected


def word_distribution(
    rows: pd.DataFrame,
    authors: list[str],
    rhyme_types: list[str],
    year_range: tuple[int, int],
    first_verse_only: bool,
) -> tuple[pd.DataFrame, int, int]:
    pairs = rows.loc[
        rows["author_display"].isin(authors)
        & rows["rhyme_type"].isin(rhyme_types)
        & year_matches(rows["year"], year_range)
        & rows["echo_row_id"].notna()
    ]
    words = pairs[["row_id", "rhyme_word"]].rename(
        columns={"rhyme_word": "Palabra"}
    )
    if not first_verse_only:
        words = pd.concat(
            [
                words,
                pairs[["row_id", "echo_rhyme_word"]].rename(
                    columns={"echo_rhyme_word": "Palabra"}
                ),
            ],
            ignore_index=True,
        )
    words = words.dropna(subset=["Palabra"]).drop_duplicates(
        subset=["row_id", "Palabra"]
    )
    counts = (
        words["Palabra"]
        .astype(str)
        .value_counts()
        .rename_axis("Palabra")
        .reset_index(name="Pares")
    )
    if counts.empty:
        counts["Proporción"] = pd.Series(dtype=float)
    else:
        counts["Proporción"] = counts["Pares"] / len(pairs)
    poem_keys = ["_language", "poem_file"]
    total_poems = len(pairs[poem_keys].drop_duplicates())
    return counts, len(pairs), total_poems


def word_chart(
    counts: pd.DataFrame,
    selection_name: str,
    color: str,
) -> alt.LayerChart:
    selection = alt.selection_point(
        name=selection_name,
        fields=["Palabra"],
        toggle=False,
        clear=False,
    )
    maximum = float(counts["Proporción"].max()) if not counts.empty else 0.0
    base = alt.Chart(counts).encode(
        y=alt.Y(
            "Palabra:N",
            sort="-x",
            title=None,
            axis=alt.Axis(labelLimit=180, labelOverlap=False),
        ),
        x=alt.X(
            "Proporción:Q",
            title=tr("Pares"),
            axis=alt.Axis(format=".1%", tickCount=6),
            scale=alt.Scale(domain=[0, maximum * 1.18]),
        ),
    )
    bars = base.mark_bar(color=color).encode(
            opacity=alt.condition(selection, alt.value(1), alt.value(0.72)),
            tooltip=[
                alt.Tooltip("Palabra:N", title=tr("Palabra")),
                alt.Tooltip("Pares:Q", title=tr("Pares")),
                alt.Tooltip(
                    "Proporción:Q", title=tr("Proporción"), format=".1%"
                ),
            ],
    )
    labels = base.mark_text(
        align="left",
        baseline="middle",
        dx=4,
        color="#626873",
        fontSize=10,
    ).encode(text=alt.Text("Pares:Q"))
    return (bars + labels).add_params(selection).properties(
        height=max(300, 26 * len(counts))
    )


def open_poem(
    rows: pd.DataFrame,
    poem_file: str,
    highlight: set[int],
    key_prefix: str,
    query: RhymeQuery | None = None,
) -> None:
    """Show a poem; selecting a line starts a new comparative search.

    The new search is for the line's rhyme word, or, with a rhyme-sequence
    query, for the line's rhyme in the query's mode.
    """
    # The whole poem, other-language verses included (POEM_ROWS).
    poem = POEM_ROWS.loc[POEM_ROWS["poem_file"].eq(poem_file)].copy()
    poem = poem.sort_values("verse_number", kind="stable")
    title = poem.iloc[0]["title_display"]
    heading = f"*{title}*" if bool(poem.iloc[0]["is_incipit"]) else title
    st.markdown(f"#### {heading}")
    poem_year = poem.iloc[0]["year"]
    year_display = int(poem_year) if pd.notna(poem_year) else tr("s. XIX")
    st.caption(f"{poem.iloc[0]['author_display']} · {year_display}")

    contextual_poem, omitted_lines = poem_from_context(poem, highlight)
    show_from_start = False
    if omitted_lines:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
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
                key=f"{key_prefix}_full_poem_{poem_file}",
            )
    st.html(
        '<p style="color:#1c83e1;font-size:0.875rem;margin:0.15rem 0 0.75rem;">'
        + tr(
            "Ao seleccionar unha fila, iniciarase unha nova busca de rimas "
            "a partir da palabra final dese verso."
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
            if row.name in highlight
            else [""] * len(row)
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
        key=(f"poem_{key_prefix}_{poem_file}_{int(show_from_start)}_"
             f"{st.session_state.get('rimas_author_generation', 0)}"),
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
        poem_language = str(poem.iloc[0]["_language"])
        if query is None:
            new_search = pair_for_poem_line(rows, selected_id)
            mode = "word"
            message = tr("Non hai unha palabra de rima dispoñible para este verso.")
        else:
            new_search = rhyme_line_search(
                rows, selected_id, query.mode, LANGUAGE_CODES[poem_language]
            )
            mode = "sequence"
            message = tr("Non hai unha rima dispoñible para este verso.")
        if new_search is None:
            st.info(message)
        else:
            st.session_state["rimas_author_pending"] = (mode, *new_search)
            st.session_state["rimas_author_pending_language"] = poem_language
            st.session_state["rimas_author_generation"] = (
                st.session_state.get("rimas_author_generation", 0) + 1
            )
            st.rerun()


def render_occurrences(
    rows: pd.DataFrame,
    pairs: pd.DataFrame,
    partner: str,
    first_verse_only: bool,
    key_prefix: str,
    query: RhymeQuery | None = None,
) -> None:
    """List the pairs of the selected word; a selected pair opens its poem.

    The word is the partner of the searched word, or, with a rhyme-sequence
    query, a word with the searched rhyme.
    """
    count_column = "partner_rhyme_word" if query is None else "matched_rhyme_word"
    occurrences = word_pairs(pairs, count_column, partner)
    if occurrences.empty:
        return
    occurrences["Pal. 1"] = occurrences["rhyme_word"]
    occurrences["Pal. 2"] = occurrences["echo_rhyme_word"]
    occurrences["Verso 1"] = occurrences["verse_orig"]
    occurrences["Verso 2"] = occurrences["echo_verse_orig"]
    occurrences["Título"] = occurrences["title_display"]
    occurrences["Autoría"] = occurrences["author_display"]
    columns = ["Pal. 1", "Pal. 2", "Verso 1", "Verso 2", "Título", "Autoría"]
    direction = (
        ' <span style="color:#1c83e1;">' + tr("bidireccionais") + "</span>"
        if not first_verse_only
        else ""
    )
    if query is None:
        first_word = str(occurrences.iloc[0]["rhyme_word"])
        second_word = str(occurrences.iloc[0]["echo_rhyme_word"])
        heading = tr("### Pares <i>{first}</i> - <i>{second}</i>{direction}").format(
            first=escape(first_word),
            second=escape(second_word),
            direction=direction,
        )
    else:
        heading = tr("### Pares con <i>{word}</i>").format(
            word=escape(variant_label(occurrences["matched_rhyme_word"]))
        )
    st.markdown(heading, unsafe_allow_html=True)
    st.caption(tr("Selecciona unha fila coa caixa inicial para abrir o poema completo."))
    page_occurrences, page = table_page(occurrences, f"{key_prefix}_pairs")
    styled = reveal(
        page_occurrences[columns], ["Verso 1", "Verso 2"]
    ).style.apply(
        lambda row: [
            "font-style: italic"
            if column == "Título" and bool(occurrences.loc[row.name, "is_incipit"])
            else ""
            for column in row.index
        ],
        axis=1,
    )
    styled = gray_foreign_text(
        styled, page_occurrences["row_id"].isin(FOREIGN_ROW_IDS), ("Verso 1",)
    )
    styled = gray_foreign_text(
        styled, page_occurrences["echo_row_id"].isin(FOREIGN_ROW_IDS), ("Verso 2",)
    )
    event = st.dataframe(
        styled,
        width="stretch",
        hide_index=True,
        height=min(520, 38 + 88 * len(page_occurrences)),
        row_height=88,
        on_select="rerun",
        selection_mode="single-row",
        key=rhyme_selection_key(
            f"listing_{key_prefix}_pairs_{partner}_{page}", page_occurrences
        ),
        column_config=translated_column_config(
            columns,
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
    selected_position = selected_row_position(event.selection.rows, len(page_occurrences))
    if selected_position is not None:
        selected = page_occurrences.iloc[selected_position]
        open_poem(
            rows.loc[rows["_language"].eq(selected["_language"])],
            str(selected["poem_file"]),
            {int(selected["row_id"]), int(selected["echo_row_id"])},
            key_prefix,
            query,
        )


def render_partner_table(
    pairs: pd.DataFrame,
    key_prefix: str,
    color: str,
) -> str | None:
    if pairs.empty:
        st.info(tr("Non se atoparon pares para esta selección."))
        return
    counts = partner_counts(pairs)
    st.caption(
        ntr(
            "{n} par · selecciona unha palabra para ver os versos.",
            "{n} pares · selecciona unha palabra para ver os versos.",
            len(pairs),
        ).format(n=len(pairs))
    )
    event = st.dataframe(
        counts[["Palabra rima", "Proporción", "Casos"]],
        width="stretch",
        hide_index=True,
        height=min(430, 38 + 35 * len(counts)),
        on_select="rerun",
        selection_mode="single-row",
        key=rhyme_selection_key(f"{key_prefix}_partners", pairs),
        column_config=translated_column_config(
            ["Palabra rima", "Proporción", "Casos"],
            {
                "Palabra rima": st.column_config.TextColumn(width="medium"),
                "Casos": st.column_config.NumberColumn(width="small", format="%d"),
                "Proporción": st.column_config.ProgressColumn(
                    width="medium",
                    min_value=0.0,
                    max_value=1.0,
                    format="percent",
                    color=color,
                ),
            },
        ),
    )
    # Returns the row's word key (see partner_counts); a pending partner
    # comes from a poem line as a word.
    pending = st.session_state.pop("rimas_author_pending_partner", None)
    selected_position = selected_row_position(event.selection.rows, len(counts))
    if selected_position is not None:
        return str(counts.iloc[selected_position]["_word_key"])
    return selected_word_key(pairs, "partner_rhyme_word", pending)


# Without the Spanish file, Galician only (spanish_availability).
SPANISH_AVAILABLE = SPANISH_DATA_PATH.is_file()
if not GALICIAN_DATA_PATH.is_file():
    st.error(tr("Non se atoparon os ficheiros de datos de rimas."))
    st.stop()

all_rows = load_prepared_rhyme_rows(
    str(SPANISH_DATA_PATH),
    SPANISH_DATA_PATH.stat().st_mtime_ns if SPANISH_AVAILABLE else 0,
    str(GALICIAN_DATA_PATH),
    GALICIAN_DATA_PATH.stat().st_mtime_ns,
)
# Without estimated dates unless "Excluír datas estimadas" is off (Opcións).
all_rows = drop_estimated(all_rows, exclude_estimated(st.session_state))
# Without Pérez Ballesteros' Cancionero when "Sen Cancionero P. Ballesteros"
# is on (Opcións).
all_rows = drop_cancionero(all_rows, exclude_cancionero(st.session_state))
# By author: people only in the Galician rows, unless "Agrupar anónimos" is on.
if not group_anonymous(st.session_state):
    all_rows = all_rows.loc[~(all_rows["_language"].eq("Galego") & not_an_author(all_rows, name_column="author"))]
# Poems are shown whole; the searches and counts leave out other-language
# verses unless "Excluír outras linguas" is off (Opcións).
POEM_ROWS = all_rows
FOREIGN_ROW_IDS = set(all_rows.loc[is_foreign(all_rows), "row_id"])
all_rows = drop_foreign(all_rows, exclude_foreign(st.session_state))
pending_language = st.session_state.pop("rimas_author_pending_language", None)
if pending_language is not None:
    st.session_state["rimas_author_language"] = pending_language
pending_search = st.session_state.pop("rimas_author_pending", None)
if pending_search is not None:
    # (mode, text, partner): a search started from a poem line.
    pending_mode, pending_text, pending_partner_word = pending_search
    st.session_state[WORD_KEY] = pending_text if pending_mode == "word" else ""
    st.session_state[SEQUENCE_KEY] = (
        pending_text if pending_mode == "sequence" else ""
    )
    st.session_state["rimas_author_pending_partner"] = pending_partner_word

st.html(
    """
    <style>
      [data-testid="stMainBlockContainer"] { max-width:none; padding-left:1.25rem; padding-right:1.25rem; }
      [data-testid="stMainBlockContainer"] h3,
      [data-testid="stMainBlockContainer"] h4 { font-size:1.25rem; line-height:1.3; }
      .st-key-rimas_author_word label p,
      .st-key-rimas_author_sequence label p { color:#178c19; font-weight:700; }
      [class*="st-key-rimas_author_first_only"] label p { color:#1c83e1; }
      .st-key-rimas_synthesis_left_more button,
      .st-key-rimas_synthesis_right_more button {
        min-height:1.6rem; height:1.6rem; padding:0 0.6rem;
      }
      .st-key-rimas_synthesis_left_more button p,
      .st-key-rimas_synthesis_right_more button p {
        font-size:0.8rem; line-height:1.2; margin:0;
        display:inline-block;
        transform:translateY(-2px);
      }
    </style>
    """
)

title_column, language_column = st.columns([5, 2], vertical_alignment="bottom")
with title_column:
    st.header(tr("Rimas por autoría"))

filter_left, filter_right = st.columns([3, 4], gap="large", vertical_alignment="center")
with filter_left:
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.html(
            '<div style="font-size:0.875rem;">' + tr("Tipos de rima") + "</div>",
            width="content",
        )
        consonant = st.toggle(ptr("rhyme toggle", "Consonante"), value=True, key="rimas_author_consonant")
        assonant = st.toggle(tr("Asonante"), value=True, key="rimas_author_assonant")
with filter_right:
    date_range = st.slider(
        tr("Data"), 1800, 1899, (1800, 1899), key="rimas_author_years"
    )
rhyme_types = selected_types(consonant, assonant)

# URL values of the tabs (?tab=...); the first tab is the default and stays out of the URL.
TAB_SLUGS = {
    "busca-comparativa": N_("Busca comparativa"),
    "sintese": N_("Síntese por autoría"),
}
# Preserve each tab's language choices while its controls are not rendered.
st.session_state.setdefault("rimas_synthesis_galician", True)
st.session_state.setdefault("rimas_synthesis_spanish", True)
keep_off_without_spanish(st.session_state, "rimas_synthesis_spanish", SPANISH_AVAILABLE)
keep_off_without_spanish(st.session_state, "rimas_author_language", SPANISH_AVAILABLE, "Galego")
for language_key in ("rimas_author_language", "rimas_synthesis_galician", "rimas_synthesis_spanish"):
    if language_key in st.session_state:
        st.session_state[language_key] = st.session_state[language_key]
comparative_tab, synthesis_tab = link_tabs(
    "views/rimas_autoria.py",
    {slug: tr(label) for slug, label in TAB_SLUGS.items()},
)
with language_column:
    if synthesis_tab.open:
        with st.container(horizontal=True, vertical_alignment="top", gap="small"):
            st.checkbox(tr("Galego"), key="rimas_synthesis_galician")
            st.checkbox(
                tr("Castelán"), key="rimas_synthesis_spanish",
                **spanish_widget_args(SPANISH_AVAILABLE),
            )
            # What the two checkboxes do. Not the checkbox's help: its icon
            # is inside the label, so a click on it toggled the checkbox.
            st.markdown(
                "",
                help=tr(
                    "Marcar unha lingua permite escoller autorías desa lingua. Coas "
                    "dúas marcadas, pódense mesturar autorías galegas e castelás no "
                    "mesmo grupo."
                ),
                width="content",
            )
    else:
        st.radio(
            tr("Lingua"), ["Galego", "Castelán"], format_func=tr_value,
            horizontal=True, label_visibility="collapsed",
            key="rimas_author_language", **spanish_widget_args(SPANISH_AVAILABLE),
        )
language = st.session_state.get("rimas_author_language", "Galego")
synthesis_galician = st.session_state.get("rimas_synthesis_galician", True)
synthesis_spanish = st.session_state.get("rimas_synthesis_spanish", True)

with comparative_tab:
    rows = all_rows.loc[all_rows["_language"].eq(language)]
    authors, left_default, right_default = author_defaults(rows, language)
    # The instructions on one full-width line, above the two inputs.
    st.caption(
        tr(
            "Introduce unha palabra rima ou unha rima para comparar por "
            "autoría. Rima consonante: terminación desde a vogal tónica (*uro*, "
            "*ente*, *ón*). Asonante: vogais separadas por espazos (*u o*, *a*)."
        )
    )
    # The third column shows the rhyme searched (describe_query).
    word_column, sequence_column, help_column = st.columns(
        3, gap="medium", vertical_alignment="top"
    )
    with word_column:
        query_word = st.text_input(
            tr("Palabra rima"),
            placeholder=(
                tr("p. ex. terra") if language == "Galego" else tr("p. ex. tierra")
            ),
            key=WORD_KEY,
            # Typing in one box empties the other: one search at a time.
            on_change=st.session_state.update,
            kwargs={SEQUENCE_KEY: ""},
        )
    with sequence_column:
        sequence = st.text_input(
            tr("Secuencia de rima"),
            placeholder=tr("p. ex. uro, ente, u o"),
            key=SEQUENCE_KEY,
            on_change=st.session_state.update,
            kwargs={WORD_KEY: ""},
        )
    comparative_first_only = st.checkbox(
        tr("Busca só no primeiro verso do par"),
        value=True,
        key="rimas_author_first_only_comparative",
    )
    left_column, right_column = st.columns(2, gap="small")
    comparative_spanish_authors = (
        frozenset(authors) if language == "Castelán" else frozenset()
    )
    left_authors = author_selector(
        left_column,
        authors,
        left_default,
        f"rimas_author_left_{language}",
        comparative_spanish_authors,
    )
    right_authors = author_selector(
        right_column,
        authors,
        right_default,
        f"rimas_author_right_{language}",
        comparative_spanish_authors,
    )
    selected_searches: list[tuple[str, pd.DataFrame, str, list[str]]] = []
    pending_partner = st.session_state.pop("rimas_author_pending_partner", None)
    # A rhyme sequence when one is given, else the word (the boxes are
    # emptied in turn, so normally only one has text).
    query: RhymeQuery | None = None
    if sequence.strip():
        with help_column:
            query = parse_sequence(sequence, LANGUAGE_CODES[language])
        searching = query is not None
    else:
        searching = bool(query_word.strip())
    count_column = "partner_rhyme_word" if query is None else "matched_rhyme_word"
    if searching and rhyme_types:
        searched_pairs = []
        for side, column, selected_authors in [
            ("left", left_column, left_authors),
            ("right", right_column, right_authors),
        ]:
            with column:
                pane_rows = rows.loc[rows["author_display"].isin(selected_authors)]
                if query is None:
                    pane_pairs = find_pairs(
                        pane_rows,
                        query_word,
                        rhyme_types,
                        date_range,
                        first_verse_only=comparative_first_only,
                    )
                else:
                    pane_pairs = find_pairs_by_rhyme(
                        pane_rows,
                        query.column,
                        query.key,
                        rhyme_types,
                        date_range,
                        first_verse_only=comparative_first_only,
                    )
                searched_pairs.append(pane_pairs)
                if not selected_authors:
                    st.info(tr("Selecciona polo menos unha autoría."))
                elif pane_pairs.empty:
                    st.info(tr("Non se atoparon pares para esta selección."))
                else:
                    pane_counts = partner_counts(
                        pane_pairs, count_column, poems=True
                    )
                    pane_poems = len(
                        pane_pairs[["_language", "poem_file"]].drop_duplicates()
                    )
                    st.caption(
                        tr("{pairs} en {poems}").format(
                            pairs=ntr("{n} par", "{n} pares", len(pane_pairs)).format(
                                n=len(pane_pairs)
                            ),
                            poems=ntr("{n} poema", "{n} poemas", pane_poems).format(
                                n=pane_poems
                            ),
                        )
                    )
                    event = st.dataframe(
                        pane_counts[PANE_COLUMNS],
                        width="stretch",
                        hide_index=True,
                        height=min(430, 38 + 35 * len(pane_counts)),
                        on_select="rerun",
                        selection_mode="single-row",
                        key=rhyme_selection_key(f"rimas_author_{side}_comparison", pane_pairs),
                        column_config=translated_column_config(
                            PANE_COLUMNS,
                            {
                                "Palabra rima": st.column_config.TextColumn(width="medium"),
                                "Casos": st.column_config.NumberColumn(width="small", format="%d"),
                                "Poemas": st.column_config.NumberColumn(width="small", format="%d"),
                                "Proporción": st.column_config.ProgressColumn(
                                    width="medium", min_value=0.0, max_value=1.0,
                                    format="percent", color=PANE_COLORS[side],
                                ),
                            },
                        ),
                    )
                    selected_position = selected_row_position(event.selection.rows, len(pane_counts))
                    pending_key = selected_word_key(
                        pane_pairs, count_column, pending_partner
                    )
                    if selected_position is not None:
                        partner = str(
                            pane_counts.iloc[selected_position]["_word_key"]
                        )
                        selected_searches.append(
                            (side, pane_pairs, partner, selected_authors)
                        )
                    elif pending_key is not None:
                        selected_searches.append(
                            (side, pane_pairs, pending_key, selected_authors)
                        )
        if query is not None:
            with help_column:
                describe_query(
                    query,
                    LANGUAGE_CODES[language],
                    *merges_applied(query, pd.concat(searched_pairs)),
                    notation_key="rimas_author_notation",
                )
        for side, pane_pairs, partner, selected_authors in selected_searches:
            st.caption(tr("Autoría: {authors}").format(authors=", ".join(selected_authors)))
            render_occurrences(
                rows,
                pane_pairs,
                partner,
                comparative_first_only,
                f"rimas_author_comparison_{side}",
                query,
            )

with synthesis_tab:
    synthesis_languages = tuple(
        name for name, enabled in [("Galego", synthesis_galician), ("Castelán", synthesis_spanish)]
        if enabled
    )
    synthesis_corpus = all_rows.loc[all_rows["_language"].isin(synthesis_languages)]
    synthesis_authors = (
        synthesis_corpus.loc[synthesis_corpus["echo_row_id"].notna(), "author_display"]
        .value_counts().index.astype(str).tolist()
    )
    if not synthesis_languages:
        st.info(tr("Selecciona polo menos unha lingua."))
    # Both corpora can be mixed here: the Spanish authors' chips in the
    # Spanish corpus's color. A name in both corpora stays uncolored.
    author_languages = synthesis_corpus.groupby("author_display")["_language"].unique()
    synthesis_spanish_authors = frozenset(
        str(author)
        for author, languages in author_languages.items()
        if list(languages) == ["Castelán"]
    )
    synthesis_left_default = ["Rosalía de Castro"] if synthesis_galician else ["Carolina Coronado"]
    if synthesis_galician and synthesis_spanish:
        synthesis_right_default = ["Gertrudis Gómez Avellaneda"]
    elif synthesis_spanish:
        synthesis_right_default = ["Gertrudis Gómez Avellaneda"]
    else:
        synthesis_right_default = ["Manuel Curros Enríquez"]
    language_key = "_".join(synthesis_languages)
    synthesis_first_only = st.checkbox(
        tr("Conta só as palabras do primeiro verso do par"),
        value=False,
        key="rimas_author_first_only_synthesis",
    )
    left_column, right_column = st.columns(2, gap="small")
    left_authors = author_selector(
        left_column,
        synthesis_authors,
        synthesis_left_default,
        f"rimas_synthesis_left_{language_key}_v3",
        synthesis_spanish_authors,
    )
    right_authors = author_selector(
        right_column,
        synthesis_authors,
        synthesis_right_default,
        f"rimas_synthesis_right_{language_key}_v3",
        synthesis_spanish_authors,
    )
    selected_words: list[tuple[str, list[str], str]] = []
    for side, column, selected_authors in [
        ("left", left_column, left_authors),
        ("right", right_column, right_authors),
    ]:
        with column:
            distribution, total_pairs, total_poems = word_distribution(
                synthesis_corpus,
                selected_authors,
                rhyme_types,
                date_range,
                synthesis_first_only,
            )
            total_caption = tr("Total: {pairs} en {poems}").format(
                pairs=ntr("{n} par", "{n} pares", total_pairs).format(n=total_pairs),
                poems=ntr("{n} poema", "{n} poemas", total_poems).format(
                    n=total_poems
                ),
            )
            if not selected_authors:
                st.info(tr("Selecciona polo menos unha autoría."))
            elif distribution.empty:
                st.caption(total_caption)
                st.info(tr("Non hai datos para esta selección."))
            else:
                st.caption(total_caption)
                limit_key = f"rimas_synthesis_{side}_limit"
                filter_key = f"rimas_synthesis_{side}_filters"
                filter_signature = (
                    synthesis_languages,
                    tuple(sorted(selected_authors)),
                    tuple(rhyme_types),
                    tuple(date_range),
                    synthesis_first_only,
                )
                if st.session_state.get(filter_key) != filter_signature:
                    st.session_state[filter_key] = filter_signature
                    st.session_state[limit_key] = SYNTHESIS_BATCH_SIZE
                visible_words = distribution.head(st.session_state[limit_key])
                selection_name = f"{side}_rhyme_word_selection"
                with st.container(height=600, border=False):
                    event = st.altair_chart(
                        word_chart(
                            visible_words,
                            selection_name,
                            #"#22d3ee" if side == "left" else "#0068C9",
                            #22d3ee" if side == "left" else "#4a8fdb",
                            #"#22d3ee" if side == "left" else "#3B82F6",
                            PANE_COLORS[side],
                            #"#22d3ee" if side == "left" else "#4086e7",
                        ),
                        width="stretch",
                        key=f"rimas_synthesis_{side}_chart",
                        on_select="rerun",
                        selection_mode=selection_name,
                    )
                st.caption(
                    ntr(
                        "{shown} de {n} palabra de rima",
                        "{shown} de {n} palabras de rima",
                        len(distribution),
                    ).format(shown=len(visible_words), n=len(distribution))
                )
                remaining = len(distribution) - len(visible_words)
                if remaining > 0:
                    with st.container(horizontal=True, horizontal_alignment="center"):
                        st.button(
                            tr("Amosar {n} máis").format(
                                n=min(SYNTHESIS_BATCH_SIZE, remaining)
                            ),
                            key=f"rimas_synthesis_{side}_more",
                            on_click=increase_session_value,
                            args=(limit_key, SYNTHESIS_BATCH_SIZE),
                        )
                selection = event.selection.get(selection_name, [])
                if selection:
                    selected_words.append(
                        (side, selected_authors, str(selection[-1]["Palabra"]))
                    )
    partner_columns = dict(zip(["left", "right"], st.columns(2, gap="small")))
    selected_partners = []
    for side, selected_authors, selected_word in selected_words:
        with partner_columns[side]:
            st.subheader(tr("Pares para «{word}»").format(word=selected_word))
            st.caption(tr("Autoría: {authors}").format(authors=", ".join(selected_authors)))
            synthesis_rows = synthesis_corpus.loc[
                synthesis_corpus["author_display"].isin(selected_authors)
            ]
            synthesis_pairs = find_pairs(
                synthesis_rows,
                selected_word,
                rhyme_types,
                date_range,
                first_verse_only=synthesis_first_only,
            )
            partner = render_partner_table(
                synthesis_pairs,
                f"rimas_synthesis_{side}_{selected_word}",
                PANE_COLORS[side],
            )
            if partner is not None:
                selected_partners.append(
                    (side, selected_authors, selected_word, synthesis_pairs, partner)
                )
    for side, selected_authors, selected_word, synthesis_pairs, partner in selected_partners:
        st.caption(tr("Autoría: {authors}").format(authors=", ".join(selected_authors)))
        render_occurrences(
            synthesis_corpus, synthesis_pairs, partner,
            synthesis_first_only, f"rimas_synthesis_{side}_{selected_word}",
        )
