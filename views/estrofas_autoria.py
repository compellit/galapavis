import hashlib
import altair as alt
import pandas as pd
import streamlit as st

from app_options import authors_only

from corpus_io import add_poem_display_columns, same_poem_rows
from rhyme_search import poem_from_context, year_matches
from stanza_data import (
    SPANISH_DATA, add_chart_units, load_spanish_data, stanza_units, whole_passing_units,
)
from table_pages import table_page
from tilg_access import reveal
from language_options import (
    carry_authors,
    gray_foreign_text,
    is_foreign,
    side_languages,
    spanish_chip_css,
)
from date_options import shown_dates
from i18n import N_, ntr, tr
from spanish_availability import keep_off_without_spanish, spanish_widget_args


RESTRICTED = "[restrinxido]"
# Prefix of the page's session keys.
PREFIX = "estrofas_autoria"
# The authors each language's panes start with (left, right).
DEFAULT_AUTHORS = {
    "Galego": ("Filomena Dato Muruais", "Eduardo Pondal"),
    "Castelán": ("Carolina Coronado", "Gertrudis Gómez Avellaneda"),
}
# The text in each author box (and after its chosen authors), by the number
# of languages checked, the pane's language and side.
PLACEHOLDERS = {
    (2, "Galego", "left"): N_("Escolle autorías en GL"),
    (2, "Castelán", "right"): N_("Escolle autorías en ES"),
    (1, "Galego", "left"): N_("Autorías en galego 1"),
    (1, "Galego", "right"): N_("Autorías en galego 2"),
    (1, "Castelán", "left"): N_("Autorías en castelán 1"),
    (1, "Castelán", "right"): N_("Autorías en castelán 2"),
}
# Values of the order radio, shown translated.
SORT_OPTIONS = [N_("Alfabético"), N_("Por porcentaxe")]


def mark_languages_changed() -> None:
    """Callback of the language checkboxes: no default authors in the next run."""
    st.session_state[f"{PREFIX}_languages_changed"] = True



def show_complete_poem(rows: pd.DataFrame, selected_index: object) -> None:
    selected_verse = rows.loc[selected_index]
    if selected_verse["verse_text"] == RESTRICTED:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))

    same_poem = same_poem_rows(rows, selected_verse)
    poem_df = rows.loc[same_poem].copy()
    poem_df["_verse_order"] = pd.to_numeric(poem_df["verse_n"], errors="coerce")
    poem_df = poem_df.sort_values("_verse_order", kind="stable")
    # The selected unit: its stanza, or the whole poem for a sonnet.
    highlighted_indices = set(
        poem_df.index[poem_df["_chart_unit"].eq(selected_verse["_chart_unit"])]
    )
    poem_df = poem_df.rename(
        columns={
            "stanza_n": "Est",
            "verse_n": "Ver",
            "verse_text": "Texto",
            "gumper_syllables": "Metro",
            "gumper_pattern1": "Padrón",
            "stzType": "Tipo de estrofa",
        }
    )
    poem_df["Metro"] = pd.to_numeric(poem_df["Metro"], errors="coerce").astype(
        "Int64"
    )
    poem_columns = [
        "Est",
        "Ver",
        "Texto",
        "Metro",
        "Padrón",
        "Tipo de estrofa",
    ]
    st.caption(
        tr("Poema {x}").format(x=selected_verse["poem_id"])
        + f" · {selected_verse['book_title']}"
    )
    # As in acentos: the view starts two verses before the selected stanza.
    contextual_poem, omitted_lines = poem_from_context(
        poem_df.assign(row_id=poem_df.index), highlighted_indices
    )
    if omitted_lines:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.caption(
                tr(
                    "A vista comeza dous versos antes da estrofa seleccionada. "
                    "Activa para ver desde o inicio:"
                ),
                width="content",
            )
            if not st.toggle(
                tr("Amosar {n} versos anteriores.").format(n=omitted_lines),
                value=False,
                key=f"stanza_author_full_poem_{selected_index}",
            ):
                poem_df = contextual_poem.drop(columns="row_id")
    poem_style = reveal(poem_df[poem_columns], ["Texto"]).style.apply(
        lambda row: (
            ["background-color: rgba(34, 211, 238, 0.30)"] * len(row)
            if row.name in highlighted_indices
            else [""] * len(row)
        ),
        axis=1,
    )
    poem_style = gray_foreign_text(poem_style, is_foreign(poem_df))
    with st.container(key=f"poem_stanza_author_{selected_index}"):
        st.dataframe(
            poem_style,
            width="stretch",
            hide_index=True,
            height=min(600, 38 + 35 * len(poem_df)),
            column_config={
                "Est": st.column_config.NumberColumn(tr("Est"), width="small"),
                "Ver": st.column_config.NumberColumn(tr("Ver"), width="small"),
                "Texto": st.column_config.TextColumn(tr("Texto"), width="large"),
                "Metro": st.column_config.NumberColumn(
                    tr("Metro"), width="small", format="%d"
                ),
                "Padrón": st.column_config.TextColumn(tr("Padrón"), width="small"),
                "Tipo de estrofa": st.column_config.TextColumn(
                    tr("Tipo de estrofa"), width="small"
                ),
            },
        )


def make_chart(
    rows: pd.DataFrame,
    type_order: list[str],
    color_order: list[str],
    maximum: float,
    selection_name: str,
) -> alt.LayerChart:
    all_types = pd.DataFrame({"Tipo de estrofa": color_order})
    plot_rows = all_types.merge(rows, on="Tipo de estrofa", how="left")
    plot_rows["Estrofas"] = plot_rows["Estrofas"].fillna(0).astype(int)
    plot_rows["Porcentaxe"] = plot_rows["Porcentaxe"].fillna(0)

    base = alt.Chart(plot_rows).encode(
        y=alt.Y(
            "Tipo de estrofa:N",
            sort=type_order,
            title=None,
            axis=alt.Axis(labelLimit=250, labelFontSize=10, labelOverlap=False),
        ),
        x=alt.X(
            "Porcentaxe:Q",
            title=tr("Porcentaxe de estrofas"),
            scale=alt.Scale(domain=[0, maximum * 1.2]),
            axis=alt.Axis(format=".0%", orient="top"),
        ),
    )
    bars = base.mark_bar().encode(
        color=alt.Color(
            "Tipo de estrofa:N",
            scale=alt.Scale(domain=color_order),
            legend=None,
        ),
        tooltip=[
            alt.Tooltip("Tipo de estrofa:N", title=tr("Tipo de estrofa")),
            alt.Tooltip("Estrofas:Q", title=tr("Estrofas")),
            alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1%"),
        ],
    ).add_params(alt.selection_point(
        name=selection_name,
        fields=["Tipo de estrofa"],
        toggle=False,
        clear=False,
    ))
    labels = base.transform_filter("datum.Estrofas > 0").mark_text(
        align="left",
        baseline="middle",
        dx=4,
        color="#83858c",
        fontSize=10,
    ).encode(text=alt.Text("Estrofas:Q"))
    return (bars + labels).properties(height=max(400, 22 * len(type_order)))


def percentage_order(rows: pd.DataFrame, types: list[str]) -> list[str]:
    percentages = rows.set_index("Tipo de estrofa")["Porcentaxe"].to_dict()
    return sorted(types, key=lambda name: (-percentages.get(name, 0), name.casefold()))


def selected_distribution(
    counts: pd.DataFrame, language: str, authors: list[str]
) -> pd.DataFrame:
    rows = (
        counts[counts["_language"].eq(language) & counts["Autoría"].isin(authors)]
        .groupby("Tipo de estrofa", as_index=False)["Estrofas"]
        .sum()
    )
    rows["Porcentaxe"] = rows["Estrofas"] / rows["Estrofas"].sum()
    return rows


st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    max-width: none;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
  }
  .st-key-clear_stanza_author_selection button {
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  .st-key-clear_stanza_author_selection button p {
    margin: 0;
    line-height: 1;
  }
</style>
""")

st.session_state.setdefault(f"{PREFIX}_galician", True)
st.session_state.setdefault(f"{PREFIX}_spanish", True)
keep_off_without_spanish(st.session_state, f"{PREFIX}_spanish", SPANISH_DATA.is_file())
title_column, language_column = st.columns([5, 2], vertical_alignment="bottom")
with title_column:
    st.header(tr("Estrofas por autoría"))
with language_column:
    with st.container(horizontal=True, vertical_alignment="top", gap="small"):
        st.checkbox(tr("Galego"), key=f"{PREFIX}_galician", on_change=mark_languages_changed)
        st.checkbox(
            tr("Castelán"), key=f"{PREFIX}_spanish", on_change=mark_languages_changed,
            **spanish_widget_args(SPANISH_DATA.is_file()),
        )
        # What the two checkboxes do. Not the checkbox's help: its icon is
        # inside the label, so a click on it toggled the checkbox.
        st.markdown(
            "",
            help=tr(
                "Coas dúas linguas marcadas, o gráfico da esquerda mostra autorías "
                "en galego e o da dereita autorías en castelán. Cunha soa lingua, "
                "os dous gráficos son desa lingua e comparan dous grupos de autorías."
            ),
            width="content",
        )
languages = [
    language
    for language, key in [("Galego", f"{PREFIX}_galician"), ("Castelán", f"{PREFIX}_spanish")]
    if st.session_state[key]
]
if not languages:
    st.info(tr("Selecciona polo menos unha lingua."))
    st.stop()

order_column, confidence_column, date_column = st.columns(
    3,
    gap="large",
    vertical_alignment="bottom",
)
with order_column:
    order_label_column, order_options_column = st.columns(
        [0.8, 4], gap="small", vertical_alignment="center"
    )
    with order_label_column:
        st.html(f'<div style="font-size:0.875rem;">{tr("Orde")}</div>')
    with order_options_column:
        sort_mode = st.radio(
            tr("Orde"), SORT_OPTIONS, format_func=tr,
            index=1, horizontal=True, label_visibility="collapsed",
            key="stanza_author_order",
        )
with confidence_column:
    if "Castelán" in languages:
        # The Spanish stanzas have no confidence score (as in Estrofas).
        st.html(
            '<div style="display:flex;align-items:baseline;gap:0.5rem;'
            'font-size:0.875rem;margin-bottom:0.1rem;">'
            f"<span>{tr('Confianza mínima.')}</span>"
            '<span style="color:#1c83e1;">'
            f"{tr('Aplícase só ao corpus galego.')}"
            "</span></div>"
        )
    minimum_confidence = st.slider(
        tr("Confianza mínima"),
        min_value=0.0,
        max_value=1.0,
        value=0.75,
        step=0.01,
        label_visibility="collapsed" if "Castelán" in languages else "visible",
        key=f"{PREFIX}_confidence",
    )
with date_column:
    year_range = st.slider(tr("Data"), 1800, 1899, (1800, 1899), key=f"{PREFIX}_years")

galician_df = st.session_state["df"]
galician_df = authors_only(galician_df, st.session_state)  # by author (Agrupar anónimos)
parts = []
if "Galego" in languages:
    parts.append(galician_df.assign(_language="Galego"))
if "Castelán" in languages and SPANISH_DATA.is_file():
    # The date as text, as in the Galician corpus (one column type).
    parts.append(
        load_spanish_data(str(SPANISH_DATA), SPANISH_DATA.stat().st_mtime_ns)
        .assign(date=lambda frame: frame["date"].astype("string"))
    )
all_df = parts[0] if len(parts) == 1 else pd.concat(parts, ignore_index=True, sort=False)
# Count units as in Estrofas (stanza_data.py): a sonnet counts once, as a
# sonnet, and its quatrains and tercets don't count as stanzas of their own.
all_df = add_chart_units(all_df.copy())
years = pd.to_numeric(
    all_df["date"].astype("string").str.extract(r"(\d{4})", expand=False),
    errors="coerce",
)
in_years = year_matches(years, year_range)
# The confidence applies to the Galician stanzas only.
passes = pd.to_numeric(all_df["stzSco"], errors="coerce").ge(minimum_confidence) | all_df[
    "_language"
].eq("Castelán")
# A sonnet that passes is kept whole (stanza_data.whole_passing_units).
df = whole_passing_units(all_df.loc[in_years], passes.loc[in_years]).copy()
stanzas = stanza_units(df.dropna(subset=["author_fullname"]))

counts = (
    stanzas.groupby(["_language", "author_fullname", "_chart_type"], as_index=False)
    .size()
    .rename(columns={
        "author_fullname": "Autoría",
        "_chart_type": "Tipo de estrofa",
        "size": "Estrofas",
    })
)
AUTHOR_OPTIONS = {
    language: all_df.loc[all_df["_language"].eq(language), "author_fullname"]
    .value_counts().index.astype(str).tolist()
    for language in languages
}
# Galician left and Spanish right with both languages; otherwise both panes
# are of the one language, each with its own authors.
pane_languages = side_languages(languages)
mode = "_".join(languages)
carry_authors(st.session_state, languages, mode, PREFIX)
languages_changed = st.session_state.pop(f"{PREFIX}_languages_changed", False)
pane_authors = {}
pane_columns = dict(zip(["left", "right"], st.columns(2, gap="small")))
for number, side in enumerate(["left", "right"]):
    language = pane_languages[side]
    # All the language's authors, by number of verses: the dates and the
    # confidence don't change the options, so a selection outlasts them.
    options = AUTHOR_OPTIONS[language]
    key = f"{PREFIX}_authors_{side}_{mode}"
    # The default authors only when the page opens: after a language is
    # checked or unchecked, a pane that doesn't keep its authors
    # (carry_authors) starts empty, with its placeholder. One language on
    # both sides: its first default author left, its second right; both
    # languages: each language's first.
    first, second = DEFAULT_AUTHORS[language]
    default = second if len(languages) == 1 and number else first
    defaults = (
        {} if key in st.session_state or languages_changed
        else {"default": [default] if default in options else options[:1]}
    )
    placeholder = tr(PLACEHOLDERS[(len(languages), language, side)])
    with pane_columns[side], st.container(key=f"{PREFIX}_pane_{side}"):
        pane_authors[side] = st.multiselect(
            tr("Autoría"), options, placeholder=placeholder,
            label_visibility="collapsed", key=key, **defaults,
        )
        # Spanish authors' chips in the Spanish corpus's color.
        if chip_css := spanish_chip_css(
            key, [language == "Castelán"] * len(pane_authors[side])
        ):
            st.html(chip_css)
        # The placeholder also after the chosen authors (Streamlit shows it
        # only in an empty box).
        st.html(
            f"<style>.st-key-{PREFIX}_pane_{side} "
            '[data-testid="stMultiSelectTagsContainer"] span[role="group"]:not(:empty)::after '
            f'{{ content: "{placeholder}"; color: #9a9ca3; font-size: 0.875rem; '
            "padding-left: 0.5rem; align-self: center; white-space: nowrap; }</style>"
        )
left_column, right_column = pane_columns["left"], pane_columns["right"]
left_authors, right_authors = pane_authors["left"], pane_authors["right"]

left_rows = selected_distribution(counts, pane_languages["left"], left_authors)
right_rows = selected_distribution(counts, pane_languages["right"], right_authors)
color_order = sorted(
    set(left_rows["Tipo de estrofa"]) | set(right_rows["Tipo de estrofa"]),
    key=str.casefold,
)
maximum = max(
    [*left_rows["Porcentaxe"], *right_rows["Porcentaxe"]], default=0
)
left_order = (
    color_order if sort_mode == "Alfabético" else percentage_order(left_rows, color_order)
)
right_order = (
    color_order if sort_mode == "Alfabético" else percentage_order(right_rows, color_order)
)

selected_stanza_groups = []
with left_column:
    if not left_authors:
        st.info(tr("Selecciona polo menos unha autoría."))
    elif left_rows.empty:
        st.info(tr("Non hai datos para esta selección."))
    else:
        left_event = st.altair_chart(
            make_chart(
                left_rows,
                left_order,
                color_order,
                maximum,
                "left_stanza_selection",
            ),
            width="stretch",
            key=(
                "left_stanza_author_chart_"
                f"{st.session_state.get('stanza_author_generation', 0)}"
            ),
            on_select="rerun",
            selection_mode="left_stanza_selection",
        )
        left_types = left_event.selection.get("left_stanza_selection", [])
        if left_types:
            selected_stanza_groups.append(
                (pane_languages["left"], left_authors, str(left_types[-1]["Tipo de estrofa"]))
            )
with right_column:
    if not right_authors:
        st.info(tr("Selecciona polo menos unha autoría."))
    elif right_rows.empty:
        st.info(tr("Non hai datos para esta selección."))
    else:
        right_event = st.altair_chart(
            make_chart(
                right_rows,
                right_order,
                color_order,
                maximum,
                "right_stanza_selection",
            ),
            width="stretch",
            key=(
                "right_stanza_author_chart_"
                f"{st.session_state.get('stanza_author_generation', 0)}"
            ),
            on_select="rerun",
            selection_mode="right_stanza_selection",
        )
        right_types = right_event.selection.get("right_stanza_selection", [])
        if right_types:
            selected_stanza_groups.append(
                (pane_languages["right"], right_authors, str(right_types[-1]["Tipo de estrofa"]))
            )

if selected_stanza_groups:
    stanza_keys = ["_language", "wikidata_key", "book_title", "poem_id", "_chart_unit"]
    selected_parts = [
        df[
            df["_language"].eq(group_language)
            & df["author_fullname"].isin(group_authors)
            & df["_chart_type"].eq(stanza_type)
        ]
        for group_language, group_authors, stanza_type in selected_stanza_groups
    ]
    selected_verses = pd.concat(selected_parts).drop_duplicates().copy()
    selected_verses["_verse_order"] = pd.to_numeric(
        selected_verses["verse_n"],
        errors="coerce",
    )
    selected_verses = selected_verses.sort_values(
        [*stanza_keys, "_verse_order"],
        kind="stable",
    )
    stanza_groups = selected_verses.groupby(
        stanza_keys,
        dropna=False,
        sort=False,
    )
    stanza_table = stanza_groups.head(1).copy()
    stanza_table["Texto"] = stanza_groups["verse_text"].transform(
        lambda verses: " | ".join(verses.dropna().astype(str))
    ).loc[stanza_table.index]
    stanza_table["_verse_count"] = stanza_groups["verse_text"].transform(
        "size"
    ).loc[stanza_table.index]
    first_verses = stanza_groups["verse_n"].transform("first").loc[
        stanza_table.index
    ]
    last_verses = stanza_groups["verse_n"].transform("last").loc[
        stanza_table.index
    ]
    stanza_table["Ver"] = first_verses.astype("Int64").astype("string")
    multiple_verses = first_verses.ne(last_verses)
    stanza_table.loc[multiple_verses, "Ver"] += (
        " - " + last_verses[multiple_verses].astype("Int64").astype("string")
    )

    selection_descriptions = [
        f"{', '.join(group_authors)}: {stanza_type}"
        for _, group_authors, stanza_type in selected_stanza_groups
    ]
    caption_column, clear_column = st.columns(
        [5, 0.4],
        vertical_alignment="center",
    )
    with caption_column:
        st.caption(
            f"{'; '.join(selection_descriptions)} · "
            + ntr("{n} estrofa", "{n} estrofas", len(stanza_table)).format(
                n=len(stanza_table)
            )
        )
    with clear_column:
        if st.button(
            "×",
            key="clear_stanza_author_selection",
            help=tr("Limpar selección"),
        ):
            st.session_state["stanza_author_generation"] = (
                st.session_state.get("stanza_author_generation", 0) + 1
            )
            st.rerun()

    stanza_table = add_poem_display_columns(stanza_table)
    stanza_table = stanza_table.rename(
        columns={
            "author_fullname": "Autoría",
            "book_title": "Obra",
            "date": "Data",
            "stanza_n": "Est",
        }
    )
    stanza_table["ID"] = stanza_table["ID"].astype("string").str.replace(
        r"\.$",
        "",
        regex=True,
    )
    table_columns = [
        "Autoría",
        "Texto",
        "Obra",
        "Título",
        "Data",
        "ID",
        "Est",
        "Ver",
    ]
    row_filter = st.text_input(
        tr("Filtrar filas"),
        placeholder=tr("Para filtrar filas, introduce un termo"),
        label_visibility="collapsed",
        key="stanza_author_table_filter",
    )
    if row_filter:
        matches_filter = (
            stanza_table[table_columns]
            .astype("string")
            .apply(
                lambda column: column.str.contains(
                    row_filter,
                    case=False,
                    regex=False,
                    na=False,
                )
            )
            .any(axis=1)
        )
        stanza_table = stanza_table.loc[matches_filter]

    selection_digest = hashlib.sha1(
        repr(selected_stanza_groups).encode(),
        usedforsecurity=False,
    ).hexdigest()[:10]
    page_df, page = table_page(
        stanza_table,
        "stanza_author_table",
        verse_counts=stanza_table["_verse_count"],
    )
    table_event = st.dataframe(
        reveal(
            page_df[table_columns].assign(Data=shown_dates(page_df["Data"])),
            ["Texto"],
        ),
        width="stretch",
        hide_index=True,
        row_height=120,
        key=f"listing_stanza_author_{selection_digest}_{page}",
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "Texto": st.column_config.TextColumn(tr("Texto"), width=480),
            "Autoría": st.column_config.TextColumn(tr("Autoría"), width=120),
            "Obra": st.column_config.TextColumn(tr("Obra"), width=130),
            "Título": st.column_config.TextColumn(tr("Título")),
            "ID": st.column_config.TextColumn(width=55),
            "Est": st.column_config.NumberColumn(tr("Est"), width=45),
            "Ver": st.column_config.TextColumn(
                tr("Ver"), width=70, alignment="right"
            ),
            "Data": st.column_config.NumberColumn(
                tr("Data"), width=60, format="%d"
            ),
        },
    )

    selected_table_rows = table_event.selection.rows
    if selected_table_rows:
        selected_position = selected_table_rows[0]
        selected_index = page_df.index[selected_position]
        show_complete_poem(all_df, selected_index)
