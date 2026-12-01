from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from app_options import authors_only
from author_names import spanish_author_names

from corpus_io import add_poem_display_columns, read_corpus, same_poem_rows
from i18n import LOADING, N_, ntr, tr, translated_column_config
from rhyme_search import poem_from_context, year_matches
from table_pages import table_page
from tilg_access import reveal
from language_options import gray_foreign_text, is_foreign, spanish_chip_css
from spanish_availability import spanish_widget_args


SPANISH_DATA = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "all-poesias-enj-04.with_basewwm_preds.tsv.gz"
)
RESTRICTED = "[restrinxido]"
# The Spanish corpus's color, as in the charts elsewhere in the app.
SPANISH_COLOR = "#C43A6B"
# The enjambment classes, as the legend below the heatmap lists them.
CLASS_DESCRIPTIONS = [
    N_("1 · ruptura de palabra"),
    N_("2 · ruptura de sintagma"),
    N_("3 · fin de sintagma"),
    N_("4 · fin de proposición"),
    N_("5 · fin de oración"),
]
# Options of the corpus radio (internal values, shown with tr()).
AUTHOR_SCOPES = [N_("Galego"), N_("Galego + Castelán")]
# Table column names, translated where shown (translated_column_config).
SHOWN_COLUMNS = [
    N_("Est"),
    N_("Ver"),
    N_("Texto"),
    N_("Metro"),
    N_("Padrón"),
    N_("Clase"),
    N_("Autoría"),
    N_("Obra"),
    N_("Título"),
    N_("Data"),
]


# Callers treat this shared corpus as read-only.
@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_spanish_data(path: str) -> pd.DataFrame:
    """Load Spanish rows and normalize columns locally for this page only."""
    rows = read_corpus(
        path,
        sep="\t",
        usecols=[
            "date",
            "author",
            "poem_file",
            "poem_title",
            "verse_number",
            "verse_orig",
            "jumper_syllables",
            "jumper_pattern1",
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
    return rows.rename(
        columns={
            "author": "author_fullname",
            "poem_title": "book_title",
            "poem_file": "poem_id",
            "verse_number": "verse_n",
            "verse_orig": "verse_text",
            "jumper_syllables": "gumper_syllables",
            "jumper_pattern1": "gumper_pattern1",
            "pred_majority_vote": "enj",
        }
    ).assign(
        stanza_n=pd.NA,
        wikidata_key=lambda rows: "spanish:" + rows["author_fullname"].astype(str),
        poem_title=lambda rows: rows["book_title"],
        _language="Castelán",
    )


def verse_pair_columns(
    selected_rows: pd.DataFrame,
    corpus_rows: pd.DataFrame,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return 1-based positions and texts for a verse and its successor."""
    poem_columns = ["wikidata_key", "book_title", "poem_id"]
    ordered = corpus_rows.copy()
    ordered["_verse_order"] = pd.to_numeric(ordered["verse_n"], errors="coerce")
    ordered = ordered.sort_values([*poem_columns, "_verse_order"], kind="stable")
    poem_groups = ordered.groupby(poem_columns, dropna=False, sort=False)
    ordered["_verse_position"] = poem_groups.cumcount() + 1
    ordered["_next_text"] = poem_groups["verse_text"].shift(-1)

    pairs = ordered.reindex(selected_rows.index)
    current_positions = pairs["_verse_position"].astype("Int64")
    next_positions = (current_positions + 1).where(pairs["_next_text"].notna())
    return current_positions, next_positions, pairs["_next_text"]


def show_complete_poem(rows: pd.DataFrame, selected_index: object) -> None:
    selected_verse = rows.loc[selected_index]
    if selected_verse["verse_text"] == RESTRICTED:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))

    same_poem = same_poem_rows(rows, selected_verse)
    poem_df = rows.loc[same_poem].copy()
    poem_df["_verse_order"] = pd.to_numeric(poem_df["verse_n"], errors="coerce")
    poem_df = poem_df.sort_values("_verse_order", kind="stable")
    selected_position = int(poem_df.index.get_indexer([selected_index])[0])
    highlighted_indices = {selected_index}
    if 0 <= selected_position < len(poem_df) - 1:
        highlighted_indices.add(poem_df.index[selected_position + 1])

    poem_df = poem_df.rename(
        columns={
            "stanza_n": "Est",
            "verse_n": "Ver",
            "verse_text": "Texto",
            "gumper_syllables": "Metro",
            "gumper_pattern1": "Padrón",
            "enj": "Clase",
        }
    )
    poem_df["Metro"] = pd.to_numeric(poem_df["Metro"], errors="coerce").astype(
        "Int64"
    )
    poem_df["Clase"] = pd.to_numeric(poem_df["Clase"], errors="coerce").astype(
        "Int64"
    )
    poem_columns = ["Est", "Ver", "Texto", "Metro", "Padrón", "Clase"]
    st.caption(
        tr("Poema {x}").format(x=selected_verse["poem_id"])
        + f" · {selected_verse['book_title']}"
    )
    # As in acentos: the view starts two verses before the selection.
    contextual_poem, omitted_lines = poem_from_context(
        poem_df.assign(row_id=poem_df.index), highlighted_indices
    )
    if omitted_lines:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.caption(
                tr(
                    "A vista comeza dous versos antes do verso seleccionado. "
                    "Activa para ver desde o inicio:"
                ),
                width="content",
            )
            if not st.toggle(
                tr("Amosar {n} versos anteriores.").format(n=omitted_lines),
                value=False,
                key=f"enjambment_author_full_poem_{selected_index}",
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
    with st.container(key=f"poem_enjambment_author_{selected_index}"):
        st.dataframe(
            poem_style,
            width="stretch",
            hide_index=True,
            height=min(600, 38 + 35 * len(poem_df)),
            column_config=translated_column_config(
                poem_columns,
                {
                    "Est": st.column_config.NumberColumn(width="small"),
                    "Ver": st.column_config.NumberColumn(width="small"),
                    "Texto": st.column_config.TextColumn(width="large"),
                    "Metro": st.column_config.NumberColumn(width="small", format="%d"),
                    "Padrón": st.column_config.TextColumn(width="small"),
                    "Clase": st.column_config.NumberColumn(
                        width="small",
                        format="%d",
                        alignment="right",
                    ),
                },
            ),
        )


galician_df = st.session_state["df"]
galician_df = authors_only(galician_df, st.session_state).copy()  # by author (Agrupar anónimos)
galician_df["_language"] = "Galego"
spanish_df = load_spanish_data(str(SPANISH_DATA)) if SPANISH_DATA.is_file() else None
df = (
    pd.concat([galician_df, spanish_df], ignore_index=True, sort=False)
    if spanish_df is not None
    else galician_df
)
df["_author_id"] = (
    df["_language"].map({"Galego": "g:", "Castelán": "s:"})
    + df["author_fullname"].astype(str)
)
df["_author_display"] = df["author_fullname"]

# Phones: author names are cut at this width (pixels) so the cells keep room.
COMPACT_AUTHOR_LABEL_LIMIT = 120
# Phones: extra chart height for the legend below the chart.
COMPACT_LEGEND_HEIGHT = 90
# The marker of the selected heatmap cells: a right triangle in the cell's
# top right corner (vega symbol path, drawn from the corner point: legs of
# sqrt(size) / 2 pixels).
SELECTED_CORNER_SHAPE = "M 0 0 L -1 0 L 0 1 Z"
SELECTED_CORNER_SIZE = 576
SELECTED_CORNER_COLOR = "#ff00ff"
# Wide layout: the plot (cells only) is at least this tall (pixels).
WIDE_MIN_PLOT_HEIGHT = 168
# Distance from the top of the plot to the top of the colour gradient: the
# legend title and its gaps (pixels, measured in the rendered chart).
LEGEND_TITLE_HEIGHT = 30

st.header(tr("Sintaxe en fin de verso por autoría"))
# st.caption("Frecuencia relativa de cada etiqueta de encabalgamento para os autores seleccionados.")
st.html("""
<style>
  .st-key-clear_encabalgamento_autoria button {
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  .st-key-clear_encabalgamento_autoria button p {
    margin: 0;
    line-height: 1;
  }
  /* The class selectbox as tall as the toggle beside it (24px, global
     inputs: 32px). */
  .st-key-enj_author_order [data-testid="stSelectbox"] .react-aria-ComboBox > div {
    height: 1.5rem;
    min-height: 1.5rem;
    font-size: 0.875rem;
  }
  /* The heatmap has a compact layout for phones (build_heatmap). 640px is
     where Streamlit stacks the columns. The hidden layout's wrapper goes too,
     or it keeps a gap. */
  [data-testid="stLayoutWrapper"]:has(> .st-key-heatmap_compact) {
    display: none;
  }
  @media (max-width: 640px) {
    [data-testid="stLayoutWrapper"]:has(> .st-key-heatmap_wide) {
      display: none;
    }
    [data-testid="stLayoutWrapper"]:has(> .st-key-heatmap_compact) {
      display: flex;
    }
  }
</style>
""")

galician_authors = list(st.session_state["option_map"].values())
spanish_authors = (
    sorted(spanish_df["author_fullname"].dropna().unique())
    if spanish_df is not None
    else []
)
author_options = {
    f"g:{author}": author for author in galician_authors
}
author_options.update(
    {f"s:{author}": author for author in spanish_authors}
)
author_names = {
    **{f"g:{author}": author for author in galician_authors},
    **{f"s:{author}": author for author in spanish_authors},
}
default_author_names = [
    "Rosalía de Castro",
    "Eduardo Pondal",
    "Manuel Curros Enríquez",
    "Filomena Dato Muruais",
    "Florencio Vaamonde",
    "Xoán Manuel Pintos",
]
default_author_ids = [
    key
    for key, author in author_names.items()
    if key.startswith("g:") and author in default_author_names
]

# The radio options' hover tips (CSS content strings): the texts are filled in
# below, so that the CSS braces need no escaping.
st.html("""
<style>
  .st-key-encabalgamento_author_scope [role="radiogroup"] label {
    position: relative;
  }
  .st-key-encabalgamento_author_scope [role="radiogroup"] label:hover::after {
    position: absolute;
    top: calc(100% + 0.35rem);
    left: 0;
    z-index: 1000;
    width: max-content;
    max-width: 18rem;
    padding: 0.35rem 0.5rem;
    color: white;
    background: #333;
    border-radius: 0.25rem;
    font-size: 0.75rem;
    font-weight: 400;
    line-height: 1.25;
    white-space: normal;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);
    pointer-events: none;
  }
  .st-key-encabalgamento_author_scope [role="radiogroup"] > label:nth-of-type(1):hover::after,
  .st-key-encabalgamento_author_scope [role="radiogroup"] > :nth-child(1) label:hover::after {
    content: "@GALICIAN_ONLY_TIP@";
  }
  .st-key-encabalgamento_author_scope [role="radiogroup"] > label:nth-of-type(2):hover::after,
  .st-key-encabalgamento_author_scope [role="radiogroup"] > :nth-child(2) label:hover::after {
    content: "@BOTH_CORPORA_TIP@";
    right: 0;
    left: auto;
  }
</style>
""".replace(
    "@GALICIAN_ONLY_TIP@", tr("permite escoller autores/as só do corpus galego")
).replace(
    "@BOTH_CORPORA_TIP@",
    tr("permite escoller autores/as do corpus galego e do castelán"),
))

# The corpus radio on the left; the years, a rarely changed filter, on the
# right of the same row.
scope_column, date_column = st.columns([5, 3], vertical_alignment="center")
with scope_column:
    author_scope = st.radio(
        tr("Corpus de autoría"),
        options=AUTHOR_SCOPES,
        format_func=tr,
        index=1 if spanish_df is not None else 0,
        horizontal=True,
        key="encabalgamento_author_scope",
        label_visibility="collapsed",
        **spanish_widget_args(spanish_df is not None),
    )
with date_column:
    # No visible label: the years at its ends say what it is.
    year_range = st.slider(
        tr("Data"), 1800, 1899, (1800, 1899), key="encabalgamento_author_years",
        label_visibility="collapsed",
    )
# The years shown, as in Metros, Rimas and Estrofas por autoría: 1800-1899 by
# default (the Galician data keeps later dates, e.g. posthumous or late press
# publications); undated poems only with the whole century.
df = df.loc[
    year_matches(
        pd.to_numeric(df["date"].astype("string").str.extract(r"(\d{4})")[0], errors="coerce"),
        year_range,
    )
]
available_author_ids = list(author_options)
if author_scope == "Galego":
    available_author_ids = [key for key in available_author_ids if key.startswith("g:")]

selected_authors = st.multiselect(
    tr("Selecciona autores/as"),
    options=available_author_ids,
    # A page lambda would keep this page's frames alive in widget state.
    format_func=author_options.__getitem__,
    default=[key for key in default_author_ids if key in available_author_ids],
    label_visibility="collapsed",
    key="encabalgamento_authors",
)
# Spanish authors' chips in the Spanish corpus's color.
if chip_css := spanish_chip_css(
    "encabalgamento_authors",
    [author_id.startswith("s:") for author_id in selected_authors],
    SPANISH_COLOR,
):
    st.html(chip_css)

selected_author_names = [author_options[i] for i in selected_authors]
selected_rows = df[df["_author_id"].isin(selected_authors)]

if not selected_author_names:
    st.info(tr("Selecciona polo menos un autor para ver o perfil."))
else:
    labels = [1, 2, 3, 4, 5]
    order_controls = st.container(
        horizontal=True,
        horizontal_alignment="center",
        vertical_alignment="center",
        gap="small",
    )
    with order_controls:
        st.html(
            '<div style="font-size:0.875rem;">' + tr("Orde") + "</div>",
            width="content",
        )
        sort_label = st.selectbox(
            tr("Orde"),
            options=labels,
            index=1,
            label_visibility="collapsed",
            width=64,
            key="enj_author_order",
        )
        sort_descending = st.toggle(
            tr("Descendente"), value=True, key="enj_author_descending"
        )

    index = pd.MultiIndex.from_product(
        [selected_authors, labels],
        names=["_author_id", "Etiqueta"],
    )

    total_versos = selected_rows.groupby("_author_id").size()
    counts = (
        selected_rows[selected_rows["enj"].isin(labels)]
        .assign(Etiqueta=lambda rows: rows["enj"].astype(int))
        .groupby(["_author_id", "Etiqueta"])
        .size()
        .reindex(index, fill_value=0)
        .rename("Versos")
        .reset_index()
    )
    counts["Autor"] = counts["_author_id"].map(author_options)
    counts["_author_display"] = counts["_author_id"].map(author_options)
    counts["Total versos"] = counts["_author_id"].map(total_versos)
    counts["Frecuencia relativa"] = counts["Versos"] / counts["Total versos"]
    counts["Etiqueta"] = counts["Etiqueta"].astype(str)
    sorted_author_ids = (
        counts[counts["Etiqueta"].eq(str(sort_label))]
        .sort_values(
            ["Frecuencia relativa", "Autor"],
            ascending=[not sort_descending, True],
        )["_author_id"]
        .tolist()
    )
    sorted_author_display = [author_options[key] for key in sorted_author_ids]

    chart_height = max(240, len(selected_author_names) * 28)
    # Wide layout: rows of a fixed height, so that the plot height is known
    # and the colour gradient can end with the last row of cells.
    row_height = max(28, WIDE_MIN_PLOT_HEIGHT / len(selected_author_names))
    plot_height = row_height * len(selected_author_names)
    cell_selection = alt.selection_point(
        name="cell_selection",
        fields=["_author_id", "Etiqueta"],
        # Keep clicked cells selected so the table can combine several
        # author/class combinations.
        toggle=True,
        clear=False,
    )
    def build_heatmap(compact: bool) -> alt.LayerChart:
        """The author x class heatmap.

        compact (for phones): the colour legend goes horizontally below the
        chart and author names are cut shorter, so that the cells keep most of
        the screen width.
        """
        legend = (
            alt.Legend(orient="bottom", direction="horizontal", gradientLength=160)
            if compact
            # The legend title is above the gradient, at the top of the plot.
            else alt.Legend(
                orient="right",
                gradientLength=plot_height - LEGEND_TITLE_HEIGHT,
            )
        )
        base = alt.Chart(counts).encode(
            x=alt.X(
                "Etiqueta:N",
                title=tr("Clase de fin de verso"),
                sort=[str(label) for label in labels],
                axis=alt.Axis(labelAngle=0, labelOverlap=False),
            ),
            y=alt.Y(
                "_author_display:N",
                title=None if compact else tr("Autoría"),
                sort=sorted_author_display,
                axis=alt.Axis(labelLimit=COMPACT_AUTHOR_LABEL_LIMIT if compact else 360),
            ),
        )
        cells = base.mark_rect().encode(
            color=alt.Color(
                "Frecuencia relativa:Q",
                title=tr("Frec. rel."),
                scale=alt.Scale(scheme="viridis"),
                legend=legend,
            ),
        )
        # The selected cells get a small magenta triangle in their top right
        # corner (a folded corner), which hides little of the cell colour.
        corner_x = base.encoding.x.copy()
        corner_x.bandPosition = 1
        corner_y = base.encoding.y.copy()
        corner_y.bandPosition = 0
        corners = base.mark_point(
            shape=SELECTED_CORNER_SHAPE,
            size=SELECTED_CORNER_SIZE,
            filled=True,
            color=SELECTED_CORNER_COLOR,
            opacity=1,
            strokeWidth=0,
        ).encode(
            x=corner_x,
            y=corner_y,
            opacity=alt.when(cell_selection, empty=False)
            .then(alt.value(1))
            .otherwise(alt.value(0)),
        )
        # A transparent layer above the cells and the corners takes the clicks
        # and the tooltips.
        clickable = (
            base.mark_rect(fill="transparent")
            .encode(
                tooltip=[
                    alt.Tooltip("Autor:N", title=tr("Autor")),
                    alt.Tooltip("Etiqueta:N", title=tr("Etiqueta")),
                    alt.Tooltip("Versos:Q", title=tr("Versos")),
                    alt.Tooltip("Total versos:Q", title=tr("Total versos")),
                    alt.Tooltip(
                        "Frecuencia relativa:Q",
                        title=tr("Frecuencia relativa"),
                        format=".1%",
                    ),
                ],
            )
            .add_params(cell_selection)
        )
        return (
            alt.layer(cells, corners, clickable)
            # In Streamlit the height includes the axes and the legend: room
            # for the legend below.
            .properties(
                height=chart_height + COMPACT_LEGEND_HEIGHT
                if compact
                else alt.Step(row_height)
            )
            .configure_view(stroke=None)
        )

    # Both layouts are drawn; the page CSS shows the compact one on phones only.
    # Only the visible chart can be clicked, so their selections are merged.
    generation = st.session_state.get("encabalgamento_autoria_generation", 0)
    selected_cells = []
    for layout, compact in (("wide", False), ("compact", True)):
        with st.container(
            key=f"heatmap_{layout}",
            horizontal=True,
            horizontal_alignment="center",
        ):
            chart_event = st.altair_chart(
                build_heatmap(compact),
                # Five classes do not need the full page width; keeping the
                # chart compact also makes the cells easier to compare at a
                # glance. On phones it takes the whole width.
                width="stretch" if compact else 700,
                key=(
                    "encabalgamento_autoria_heatmap_"
                    + ("compact_" if compact else "")
                    + str(generation)
                ),
                on_select="rerun",
                selection_mode="cell_selection",
            )
        selected_cells += chart_event.selection.get("cell_selection", [])
    class_legend = " &nbsp;|&nbsp; ".join(tr(text) for text in CLASS_DESCRIPTIONS)
    st.html(f"""
    <div style="text-align:center; color:#888; font-size:0.875rem;">
      {class_legend}
    </div>
    """)

    if selected_cells:
        selection_pairs = {
            (str(cell["_author_id"]), int(cell["Etiqueta"]))
            for cell in selected_cells
        }
        enj_values = pd.to_numeric(df["enj"], errors="coerce")
        selected_mask = pd.Series(False, index=df.index)
        for author_id, label in selection_pairs:
            selected_mask |= df["_author_id"].eq(author_id) & enj_values.eq(label)
        table_df = df.loc[selected_mask].copy()
        selection_description = "; ".join(
            f"{author_options[author_id]} · " + tr("Clase {n}").format(n=label)
            for author_id, label in sorted(selection_pairs)
        )

        caption_column, clear_column = st.columns(
            [5, 0.4],
            vertical_alignment="center",
        )
        with caption_column:
            verse_count = ntr("{n} verso", "{n} versos", len(table_df)).format(
                n=len(table_df)
            )
            st.caption(f"{selection_description} · {verse_count}")
        with clear_column:
            if st.button(
                "×",
                key="clear_encabalgamento_autoria",
                help=tr("Limpar selección"),
            ):
                st.session_state["encabalgamento_autoria_generation"] = (
                    st.session_state.get("encabalgamento_autoria_generation", 0) + 1
                )
                st.rerun()

        current_positions, next_positions, next_text = verse_pair_columns(
            table_df,
            df,
        )
        table_df["Texto"] = table_df["verse_text"].astype("string")
        has_next = next_text.notna()
        table_df.loc[has_next, "Texto"] += " | " + next_text[has_next].astype(
            "string"
        )
        table_df = add_poem_display_columns(table_df)
        table_df = table_df.rename(
            columns={
                "author_fullname": "Autoría",
                "book_title": "Obra",
                "date": "Data",
                "stanza_n": "Est",
                "verse_n": "Ver",
                "enj": "Clase",
            }
        )
        table_df["ID"] = table_df["ID"].astype("string").str.replace(
            r"\.$",
            "",
            regex=True,
        )
        table_df["Ver"] = current_positions.astype("string")
        has_next_position = next_positions.notna()
        table_df.loc[has_next_position, "Ver"] += (
            " - " + next_positions[has_next_position].astype("string")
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
            "Clase",
        ]

        row_filter = st.text_input(
            tr("Filtrar filas"),
            placeholder=tr("Para filtrar filas, introduce un termo"),
            label_visibility="collapsed",
            key="encabalgamento_autoria_filter",
        )
        if row_filter:
            matches_filter = (
                table_df[table_columns]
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
            table_df = table_df.loc[matches_filter]

        page_df, page = table_page(table_df, "enjambment_author_table")
        table_event = st.dataframe(
            reveal(page_df[table_columns], ["Texto"]),
            width="stretch",
            hide_index=True,
            key=(
                "listing_enjambment_author_"
                + "_".join(
                    f"{author_id}_{label}"
                    for author_id, label in sorted(selection_pairs)
                )
                + f"_{page}"
            ),
            on_select="rerun",
            selection_mode="single-row",
            column_config=translated_column_config(
                table_columns,
                {
                    "Texto": st.column_config.TextColumn(width="large"),
                    "Autoría": st.column_config.TextColumn(width="small"),
                    "Obra": st.column_config.TextColumn(width="small"),
                    "ID": st.column_config.TextColumn(width="small"),
                    "Est": st.column_config.NumberColumn(width="small"),
                    "Ver": st.column_config.TextColumn(
                        width="small",
                        alignment="right",
                    ),
                    "Clase": st.column_config.NumberColumn(width="small", format="%d"),
                    "Data": st.column_config.NumberColumn(width="small", format="%d"),
                },
            ),
        )

        selected_table_rows = table_event.selection.rows
        if selected_table_rows:
            selected_position = selected_table_rows[0]
            selected_index = page_df.index[selected_position]
            show_complete_poem(df, selected_index)
