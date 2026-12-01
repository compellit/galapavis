import html
import json

import altair as alt
import pandas as pd
import streamlit as st

from corpus_io import add_poem_display_columns, same_poem_rows
from language_options import gray_foreign_text, is_foreign
from rhyme_search import poem_from_context
from table_pages import table_page
from tilg_access import reveal
from period_charts import (
    DECADES, WINDOW_YEARS, add_period_columns, author_counts, author_ticks, cell_value_layer,
    MUTED_TEXT, YEARS, period_axis, period_counts, period_label_layer, period_tooltips,
    side_label,
)
from stanza_data import UNIT_KEYS, SPANISH_DATA, add_chart_units, load_spanish_data, stanza_units
from stanza_evolution import (
    COMPARISON_MIN_SHARE, OTHER_TYPES, ROW_HALF_HEIGHT, STANZA_COLUMNS, decade_type_shares,
    ranked_types, row_positions, shared_types, type_shares, yearly_stanza_counts,
)
from url_state import link_tabs, restore_from_url, show_in_url
from date_options import shown_dates
from i18n import LOADING, N_, is_english, ntr, tr, tr_value
from spanish_availability import spanish_missing_help, spanish_widget_args


COLORS = {"Galego": "#1b9e77", "Castelán": "#C43A6B"}
# Single-hue sequential ramps (pale tint -> language colour -> deep shade).
HEATMAP_RAMPS = {
    "Galego": ["#eef8f4", "#1b9e77", "#0b4a37"],
    "Castelán": ["#fbeef3", "#C43A6B", "#5e1532"],
}
NO_DATA_COLOR = "#eceef1"
# A pale blue, as elsewhere in the interface: visible, but quieter than the heatmap.
AUTHOR_BAR_COLOR = "#6aaee8"
# Rows show the most frequent types; the remaining ones share the "outras" row.
TOP_TYPES = 15
# Type rows and author bars share one numeric vertical scale, so that a single
# chart keeps both aligned and stretches to its column: the row at position p
# fills p +/- ROW_HALF_HEIGHT (see row_positions), and the bars rise from
# AUTHOR_BASE by up to AUTHOR_HEIGHT.
AUTHOR_BASE = -3.0
AUTHOR_HEIGHT = 2.6
# In Streamlit the height includes the chart title and the axes.
HEATMAP_HEIGHT = 550
# The compact layout's legend goes below the chart: extra height for it.
COMPACT_LEGEND_HEIGHT = 90
# Midway between the lowest type row and the top of the author bars.
DECADE_LABEL_ROW = (1 - ROW_HALF_HEIGHT + AUTHOR_BASE + AUTHOR_HEIGHT) / 2
# In decade mode, cells write their percentage from this value up.
DECADE_LABEL_MIN = 5
DECADE_TOGGLE_KEY = "estrofas_evolucion_decades"
# URL values of the tabs (?tab=...); the first tab is the default and stays out of the URL.
TAB_SLUGS = {"mapa-de-calor": N_("Mapa de calor"), "comparacion": N_("Comparación")}
# The comparison starts from the types shared by both languages (see shared_types),
# in a grid of COMPARISON_COLUMNS panels per row.
COMPARISON_COLUMNS = 4
# Visitors can replace or add to those types, up to three rows of panels.
COMPARISON_MAX_TYPES = 12
TYPE_PICKER_KEY = "estrofas_evolucion_types"
# The shared scale of the comparison stops at this share (%): a few thinly
# documented decades would otherwise flatten every other line. Higher points
# sit on the top edge as triangles.
COMPARISON_MAX_SHARE = 70
# Name of the click selection of every chart (heatmap cells, comparison points).
SELECTION = "stanza_cells"
# Bumped by the clear button: new chart keys discard the charts' selections.
GENERATION_KEY = "estrofas_evolucion_generation"
RESTRICTED = "[restrinxido]"


def thousands(number: int) -> str:
    """1.234, as Galician writes it (1,234 in English)."""
    if is_english():
        return f"{number:,}"
    return f"{number:,}".replace(",", ".")


def type_label(stanza_type: str) -> str:
    """A stanza type as shown: the type's own name, or "outras" translated."""
    return tr(OTHER_TYPES) if stanza_type == OTHER_TYPES else stanza_type


@st.cache_data(show_spinner=LOADING)
def spanish_yearly_counts(path: str, modified_ns: int) -> pd.DataFrame:
    return yearly_stanza_counts(load_spanish_data(path, modified_ns))


def galician_yearly_counts(minimum_confidence: float) -> pd.DataFrame:
    rows = st.session_state["df"]
    confidence = pd.to_numeric(rows["stzSco"], errors="coerce")
    rows = rows.loc[confidence.ge(minimum_confidence)].assign(_language="Galego")
    return yearly_stanza_counts(rows)


def comparison_chart(data: pd.DataFrame, stanza_type: str, max_percentage: float) -> alt.LayerChart:
    """One type's share per decade in each language, as one line per language.

    Shares above max_percentage are drawn on the top edge as triangles; the
    tooltip gives their value.
    """
    base = alt.Chart(data).encode(
        x=alt.X(
            "Ano:Q",
            scale=alt.Scale(domain=[DECADES[0], DECADES[-1]]),
            axis=alt.Axis(values=DECADES[::2], format="d", grid=False),
            title=None,
        ),
        y=alt.Y(
            "Porcentaxe:Q",
            # One scale for every panel, so that heights compare across types.
            scale=alt.Scale(domain=[0, max_percentage], clamp=True),
            axis=alt.Axis(labelExpr="datum.label + ' %'", tickCount=4),
            title=None,
        ),
        color=alt.Color(
            "Lingua:N",
            scale=alt.Scale(domain=list(COLORS), range=list(COLORS.values())),
            legend=None,
        ),
    )
    # The points are small: a click takes the nearest one.
    selection = alt.selection_point(
        name=SELECTION, fields=["Ano", "Lingua"], toggle=True, nearest=True
    )
    points = base.mark_point(filled=True, opacity=1, cursor="pointer").encode(
        stroke=alt.when(selection, empty=False).then(alt.value("#262730")).otherwise(
            alt.value(None)
        ),
        strokeWidth=alt.when(selection, empty=False).then(alt.value(2)).otherwise(alt.value(0)),
        shape=alt.condition(
            f"datum.Porcentaxe > {max_percentage}", alt.value("triangle-up"), alt.value("circle")
        ),
        size=alt.condition(f"datum.Porcentaxe > {max_percentage}", alt.value(70), alt.value(25)),
        tooltip=[
            alt.Tooltip("Década:N", title=tr("Década")),
            alt.Tooltip("_language_label:N", title=tr("Lingua")),
            alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1f"),
            alt.Tooltip("Estrofas:Q", title=tr("Estrofas"), format=","),
            alt.Tooltip("Total estrofas:Q", title=tr("Estrofas na década"), format=","),
        ],
    ).add_params(selection)
    return alt.layer(base.mark_line(), points).properties(
        title=alt.Title(stanza_type, anchor="start", fontSize=13), height=180
    )


def show_explanation(text: str) -> None:
    """Show the explanation under the charts, in caption size and grey (the
    theme text colour at 60%)."""
    st.html(
        '<p style="font-size:0.875rem;color:rgba(44,44,44,0.6);margin:0;">'
        + html.escape(text)
        + "</p>"
    )


def type_axis(
    row_types: list[str],
    tick_positions: list[float],
    author_count_expr: str,
    height: int = HEATMAP_HEIGHT,
    show_title: bool = True,
) -> alt.Y:
    """The shared vertical axis: type rows above, the author bar band below.

    author_count_expr turns an axis position in the bar band into an author count.
    show_title False (phones) leaves the width of the title to the cells.
    """
    positions = row_positions(row_types)
    top = max(positions.values())
    y_domain = [AUTHOR_BASE - 0.1, top + 0.5]
    y_scale = alt.Scale(domain=y_domain, nice=False, zero=False)
    # Centre the axis title on the type rows, not on the whole axis, which
    # also spans the author bars: pixel y of the middle row from the top.
    rows_middle = (1 + top) / 2
    title_y = height * (y_domain[1] - rows_middle) / (y_domain[1] - y_domain[0])
    # Row positions index this list of names, from the bottom row up.
    names = json.dumps([""] + [type_label(name) for name in sorted(positions, key=positions.get)])
    return alt.Y(
        "Abaixo:Q",
        scale=y_scale,
        title=tr("Tipo de estrofa") if show_title else None,
        axis=alt.Axis(
            values=sorted(positions.values()) + tick_positions,
            # Type rows show the type; positions in the bar band show author counts.
            labelExpr=(
                f"datum.value >= 1 ? {names}[datum.value] : format(round("
                f"{author_count_expr}), 'd')"
            ),
            labelOverlap=False,
            labelLimit=160,
            ticks=False,
            domain=False,
            grid=False,
            titleY=title_y,
        ),
    )


def band_label(x: alt.X, y: alt.Y) -> alt.Chart:
    """Name the author band at its top left, where the early bars are low."""
    return alt.Chart(
        pd.DataFrame({"Inicio": [YEARS[0] - 0.5], "Abaixo": [AUTHOR_BASE + AUTHOR_HEIGHT]})
    ).mark_text(
        text=tr("Autorías"), align="left", baseline="top", dx=2, fontSize=12, color=MUTED_TEXT,
    ).encode(x=x, y=y)


def type_heatmap(
    data: pd.DataFrame,
    authors: pd.DataFrame,
    row_types: list[str],
    language: str,
    max_percentage: float,
    max_authors: int,
    by_decade: bool,
    title: str,
    compact: bool = False,
) -> alt.LayerChart:
    """Periods across, stanza types up (most frequent on top), each period's share as colour.

    Periods are years (each with a centred window) or decades; by decade, cells
    also write their percentage. Bars below show how many authors the stanzas
    of each period come from.

    compact (for phones): the colour legend goes below the chart and the name
    of the author band inside it, so that the cells keep more of the width
    left by the type names.
    """
    max_authors = max(1, max_authors)
    x, label_positions, label_suffix = period_axis(by_decade)
    ticks = author_ticks(max_authors)
    if compact:
        # Every other count, so that the labels don't crowd the short band.
        ticks = ticks[1::2] or ticks
    tick_positions = [AUTHOR_BASE + AUTHOR_HEIGHT * tick / max_authors for tick in ticks]
    height = HEATMAP_HEIGHT + COMPACT_LEGEND_HEIGHT if compact else HEATMAP_HEIGHT
    y = type_axis(
        row_types,
        tick_positions,
        f"(datum.value - ({AUTHOR_BASE})) / {AUTHOR_HEIGHT} * {max_authors}",
        height,
        show_title=not compact,
    )
    tooltips, total_title = period_tooltips(by_decade, "Estrofas")
    base = alt.Chart(data).encode(
        x=x,
        x2="Fin:Q",
        y=y,
        y2="Arriba:Q",
        tooltip=tooltips + [
            alt.Tooltip("_type_label:N", title=tr("Tipo de estrofa")),
            alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1f"),
            alt.Tooltip("Estrofas:Q", title=tr("Estrofas"), format=","),
            alt.Tooltip("Total estrofas:Q", title=total_title, format=","),
        ],
    )
    # Decade cells are wide enough for a white gap between them.
    cell = {"stroke": "white", "strokeWidth": 1.5} if by_decade else {}
    no_data = base.transform_filter(alt.datum["Total estrofas"] == 0).mark_rect(
        color=NO_DATA_COLOR, **cell
    )
    selection = alt.selection_point(name=SELECTION, fields=["Ano", "Tipo de estrofa"], toggle=True)
    cells = base.transform_filter(alt.datum["Total estrofas"] > 0).mark_rect(
        cursor="pointer", **cell
    ).encode(
        # Outline the selected cells; the others keep their usual edge.
        stroke=alt.when(selection, empty=False).then(alt.value("#262730")).otherwise(
            alt.value("white" if by_decade else None)
        ),
        strokeWidth=alt.when(selection, empty=False).then(alt.value(2)).otherwise(
            alt.value(1.5 if by_decade else 0)
        ),
        color=alt.Color(
            "Porcentaxe:Q",
            scale=alt.Scale(domain=[0, max_percentage], range=HEATMAP_RAMPS[language]),
            legend=(
                alt.Legend(title="%", orient="bottom", direction="horizontal", gradientLength=160)
                if compact
                else alt.Legend(title="%", orient="right", gradientLength=200)
            ),
        )
    ).add_params(selection)
    bars = alt.Chart(authors).transform_calculate(
        Abaixo=f"{AUTHOR_BASE}",
        Arriba=f"{AUTHOR_BASE} + {AUTHOR_HEIGHT} * datum['Autorías'] / {max_authors}",
    ).mark_rect(color=AUTHOR_BAR_COLOR).encode(
        x=x,
        x2="Fin:Q",
        # Every layer uses the same x and y definitions so their axes merge into one.
        y=y,
        y2="Arriba:Q",
        tooltip=tooltips + [
            alt.Tooltip("Autorías:Q", title=tr("Autorías")),
            alt.Tooltip("Total estrofas:Q", title=total_title, format=","),
        ],
    )
    layers = [
        no_data,
        cells,
        bars,
        period_label_layer(x, y, label_positions, label_suffix, DECADE_LABEL_ROW),
        band_label(x, y) if compact else side_label(x, y, "Autorías", AUTHOR_BASE + AUTHOR_HEIGHT / 2),
    ]
    if by_decade:
        layers.append(cell_value_layer(
            data, x, y, "Porcentaxe", ".0f",
            shown=alt.datum.Porcentaxe >= DECADE_LABEL_MIN,
            dark=alt.datum.Porcentaxe > max_percentage * 0.45,
        ))
    # A chart title rather than a line of text above the chart saves vertical space.
    return alt.layer(*layers).properties(
        height=height,
        title=alt.Title(title, anchor="start", fontSize=14, fontWeight=600),
    )


def chart_key(name: str, by_decade: bool = True) -> str:
    """Widget key of a chart: a new generation or view starts it unselected."""
    generation = st.session_state.get(GENERATION_KEY, 0)
    return f"estrofas_evolucion_{name}_{int(by_decade)}_{generation}"


def selected_points(event) -> list[dict]:
    return list(event.selection.get(SELECTION, [])) if event is not None else []


def period_years(year: int, by_decade: bool) -> tuple[int, int]:
    """First and last year of the stanzas a heatmap period counts."""
    if by_decade:
        return year, year + 9
    return max(YEARS[0], year - WINDOW_YEARS), min(YEARS[-1], year + WINDOW_YEARS)


def corpus_rows(language: str) -> pd.DataFrame:
    """All verses of a language, with the type and unit each counts as (add_chart_units)."""
    if language == "Galego":
        rows = st.session_state["df"]
        # The shared corpus is a cached object: a new one (other options,
        # updated file) has another identity.
        return galician_unit_rows(rows, (id(rows), len(rows)))
    return spanish_unit_rows(str(SPANISH_DATA), SPANISH_DATA.stat().st_mtime_ns)


# Callers treat these shared copies as read-only.
@st.cache_resource(max_entries=4, show_spinner=LOADING)
def galician_unit_rows(_rows: pd.DataFrame, rows_key: object) -> pd.DataFrame:
    del rows_key
    return add_chart_units(_rows.assign(_language="Galego"))


@st.cache_resource(max_entries=1, show_spinner=LOADING)
def spanish_unit_rows(path: str, modified_ns: int) -> pd.DataFrame:
    # A copy: add_chart_units adds columns, and the loaded corpus is shared.
    return add_chart_units(load_spanish_data(path, modified_ns).copy())


@st.cache_data(max_entries=8, show_spinner=LOADING)
def counted_units(language: str, minimum_confidence: float, rows_key: object) -> pd.DataFrame:
    """The units the charts count (as yearly_stanza_counts): their keys, year and type.

    rows_key identifies the Galician corpus and its options.
    """
    del rows_key
    if language == "Galego":
        rows = st.session_state["df"]
        confidence = pd.to_numeric(rows["stzSco"], errors="coerce")
        rows = rows.loc[confidence.ge(minimum_confidence)].assign(_language="Galego")
    else:
        rows = load_spanish_data(str(SPANISH_DATA), SPANISH_DATA.stat().st_mtime_ns)
    units = stanza_units(add_chart_units(rows[[
        column for column in STANZA_COLUMNS + ["_language"] if column in rows
    ]].copy()))
    years = pd.to_numeric(
        units["date"].astype(str).str.extract(r"(\d{4})", expand=False), errors="coerce"
    )
    valid = years.between(YEARS[0], YEARS[-1])
    return units.loc[valid, UNIT_KEYS + ["_chart_type"]].assign(_year=years[valid].astype(int))


def show_poem(language: str, selected_index: object) -> None:
    """The poem of a listed stanza, with the stanza highlighted, starting two
    verses before it unless the toggle shows the previous ones (as in acentos)."""
    rows = corpus_rows(language)
    selected_verse = rows.loc[selected_index]
    if selected_verse["verse_text"] == RESTRICTED:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))
    poem_df = rows.loc[same_poem_rows(rows, selected_verse)].copy()
    poem_df["_verse_order"] = pd.to_numeric(poem_df["verse_n"], errors="coerce")
    poem_df = poem_df.sort_values("_verse_order", kind="stable")
    # The selected unit: its stanza, or the whole poem for a sonnet.
    highlighted = set(poem_df.index[poem_df["_chart_unit"].eq(selected_verse["_chart_unit"])])
    st.caption(
        tr("Poema {x}").format(x=selected_verse["poem_id"])
        + f" · {selected_verse['book_title']}"
    )
    contextual_poem, omitted_lines = poem_from_context(
        poem_df.assign(row_id=poem_df.index), highlighted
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
                key=f"stanza_evolution_full_poem_{language}_{selected_index}",
            ):
                poem_df = contextual_poem.drop(columns="row_id")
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
    poem_df["Metro"] = pd.to_numeric(poem_df["Metro"], errors="coerce").astype("Int64")
    poem_columns = ["Est", "Ver", "Texto", "Metro", "Padrón", "Tipo de estrofa"]
    poem_style = reveal(poem_df[poem_columns], ["Texto"]).style.apply(
        lambda row: (
            ["background-color: rgba(34, 211, 238, 0.30)"] * len(row)
            if row.name in highlighted
            else [""] * len(row)
        ),
        axis=1,
    )
    poem_style = gray_foreign_text(poem_style, is_foreign(poem_df))
    with st.container(key=f"poem_stanza_evolution_{language}_{selected_index}"):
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


def show_stanza_listing(
    choices: list[tuple[str, int, int, str]], row_types: list[str], minimum_confidence: float
) -> None:
    """The stanzas of the selected cells or points, and the poem of a clicked one.

    choices hold (language, first year, last year, type); the type OTHER_TYPES
    stands for every type outside row_types (the heatmap's rows).
    """
    if not choices:
        return
    choices = sorted(set(choices), key=lambda choice: (choice[0] != "Galego", *choice[1:]))
    rows_key = (
        id(st.session_state["df"]), len(st.session_state["df"]),
        str(SPANISH_DATA), SPANISH_DATA.stat().st_mtime_ns if SPANISH_DATA.is_file() else 0,
    )
    parts = []
    for language in dict.fromkeys(language for language, *_ in choices):
        units = counted_units(language, minimum_confidence, rows_key)
        chosen = pd.Series(False, index=units.index)
        for chosen_language, start, end, stanza_type in choices:
            if chosen_language != language:
                continue
            types = (
                ~units["_chart_type"].isin(row_types)
                if stanza_type == OTHER_TYPES
                else units["_chart_type"].eq(stanza_type)
            )
            chosen |= units["_year"].between(start, end) & types
        units = units.loc[chosen].sort_values("_year", kind="stable")
        # All verses of the chosen units, in the order of the units.
        verses = corpus_rows(language)
        verses = verses.rename_axis("_source_index").reset_index().merge(
            units[UNIT_KEYS + ["_year"]].reset_index(names="_unit_order"), on=UNIT_KEYS
        )
        verses["_verse_order"] = pd.to_numeric(verses["verse_n"], errors="coerce")
        parts.append(verses.sort_values(["_unit_order", "_verse_order"], kind="stable"))
    verses = pd.concat(parts, ignore_index=True)
    groups = verses.groupby(UNIT_KEYS, dropna=False, sort=False)
    table_df = groups.head(1).copy()
    table_df["Texto"] = groups["verse_text"].transform(
        lambda texts: " | ".join(texts.dropna().astype(str))
    ).loc[table_df.index]
    table_df["_verse_count"] = groups["verse_text"].transform("size").loc[table_df.index]
    first_verses = groups["_verse_order"].transform("first").loc[table_df.index].astype("Int64")
    last_verses = groups["_verse_order"].transform("last").loc[table_df.index].astype("Int64")
    table_df["Ver"] = first_verses.astype("string")
    several = first_verses.ne(last_verses).fillna(False)
    table_df.loc[several, "Ver"] += " - " + last_verses[several].astype("string")
    table_df = add_poem_display_columns(table_df)
    table_df = table_df.rename(
        columns={
            "_language": "Lingua",
            "author_fullname": "Autoría",
            "book_title": "Obra",
            "date": "Data",
            "stanza_n": "Est",
            "_chart_type": "Tipo de estrofa",
        }
    )
    table_df["Data"] = table_df["Data"].astype("string")
    table_df["ID"] = table_df["ID"].astype("string").str.replace(r"\.$", "", regex=True)
    table_df["Est"] = pd.to_numeric(table_df["Est"], errors="coerce").astype("Int64")
    table_columns = ["Autoría", "Texto", "Obra", "Título", "Data", "ID", "Est", "Ver"]
    if table_df["Tipo de estrofa"].nunique() > 1:
        table_columns.insert(2, "Tipo de estrofa")
    if table_df["Lingua"].nunique() > 1:
        table_columns.insert(0, "Lingua")

    summary = "; ".join(
        f"{tr_value(language)} · {type_label(stanza_type)} · "
        + (f"{start}–{end}" if start != end else str(start))
        for language, start, end, stanza_type in choices
    )
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.caption(
            f"{tr('Selección:')} {summary} · "
            + ntr("{n} estrofa", "{n} estrofas", len(table_df)).format(
                n=thousands(len(table_df))
            ),
            width="content",
        )
        if st.button("×", key="clear_stanza_evolution_detail", help=tr("Limpar selección")):
            # Altair selections are read-only in Session State; new chart keys
            # discard them.
            st.session_state[GENERATION_KEY] = st.session_state.get(GENERATION_KEY, 0) + 1
            st.rerun()

    row_filter = st.text_input(
        tr("Filtrar filas"),
        placeholder=tr("Para filtrar filas, introduce un termo"),
        label_visibility="collapsed",
        key="stanza_evolution_detail_filter",
    )
    if row_filter:
        matches_filter = (
            table_df[table_columns]
            .astype("string")
            .apply(
                lambda column: column.str.contains(row_filter, case=False, regex=False, na=False)
            )
            .any(axis=1)
        )
        table_df = table_df.loc[matches_filter]

    page_df, page = table_page(
        table_df, "stanza_evolution_table", verse_counts=table_df["_verse_count"]
    )
    # Display copy: show_poem reads the Galician "Lingua" of page_df.
    shown_df = page_df[table_columns].assign(Data=shown_dates(page_df["Data"]))
    if "Lingua" in shown_df:
        shown_df["Lingua"] = shown_df["Lingua"].map(tr_value)
    table_event = st.dataframe(
        reveal(shown_df, ["Texto"]),
        width="stretch",
        hide_index=True,
        row_height=120,
        key=f"listing_stanza_evolution_{hash((tuple(choices), minimum_confidence))}_{page}",
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "Lingua": st.column_config.TextColumn(tr("Lingua"), width=70),
            "Texto": st.column_config.TextColumn(tr("Texto"), width=480),
            "Autoría": st.column_config.TextColumn(tr("Autoría"), width=120),
            "Tipo de estrofa": st.column_config.TextColumn(tr("Tipo de estrofa"), width=110),
            "Obra": st.column_config.TextColumn(tr("Obra"), width=130),
            "Título": st.column_config.TextColumn(tr("Título")),
            "Data": st.column_config.TextColumn(tr("Data"), width=60),
            "ID": st.column_config.TextColumn(width=55),
            "Est": st.column_config.NumberColumn(tr("Est"), width=45),
            "Ver": st.column_config.TextColumn(tr("Ver"), width=70, alignment="right"),
        },
    )
    selected_rows = table_event.selection.rows
    if selected_rows:
        selected_stanza = page_df.iloc[selected_rows[0]]
        show_poem(selected_stanza["Lingua"], selected_stanza["_source_index"])


st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    max-width: none;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
  }
  /* Lifted onto the line of the tabs; the bottom margin gives back the
     height of its line, so the picker starts at the top of the tab panel. */
  .st-key-comparison_legend {
    margin-top: -3.1rem;
    margin-bottom: -0.3rem;
    /* It spans the whole line: clicks go through to the tab links. */
    pointer-events: none;
  }
  /* Its wrapper ends up empty: also give back the gap that follows it. */
  [data-testid="stLayoutWrapper"]:has(> .st-key-comparison_legend) {
    margin-bottom: -1rem;
  }
  .st-key-clear_stanza_evolution_detail button {
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  .st-key-clear_stanza_evolution_detail button p {
    margin: 0;
    line-height: 1;
  }
  .st-key-comparison_legend p {
    text-align: right;
  }
  /* The heatmaps have a compact layout for phones (type_heatmap). 640px is
     where Streamlit stacks the columns. The hidden layout's wrapper goes too,
     or it keeps a gap. */
  [data-testid="stLayoutWrapper"]:has(> [class*="st-key-heatmap_compact_"]) {
    display: none;
  }
  @media (max-width: 640px) {
    [data-testid="stLayoutWrapper"]:has(> [class*="st-key-heatmap_wide_"]) {
      display: none;
    }
    [data-testid="stLayoutWrapper"]:has(> [class*="st-key-heatmap_compact_"]) {
      display: flex;
    }
  }
</style>
""")

# Shared links can open a tab and the decade view: ?tab=comparacion, ?decadas=1.
restore_from_url("decadas", DECADE_TOGGLE_KEY, {"1": True})
# Keep the decade choice while the toggle is hidden on the Comparación tab.
if DECADE_TOGGLE_KEY in st.session_state:
    st.session_state[DECADE_TOGGLE_KEY] = st.session_state[DECADE_TOGGLE_KEY]
# The controls share the title row, as in rimas, to leave the height to the charts.
# Wrapping containers move them under the title when the page is too narrow.
with st.container(
    horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", gap="medium"
):
    st.header(tr("Evolución temporal de estrofas"), width="content")
    with st.container(
        horizontal=True, vertical_alignment="center", gap="small", width="content"
    ):
        show_galician = st.checkbox(
            tr("Galego"), value=True, key="stanza_evolution_galician", width="content"
        )
        show_spanish = st.checkbox(
            tr("Castelán"), value=SPANISH_DATA.is_file(), key="stanza_evolution_spanish",
            width="content", **spanish_widget_args(SPANISH_DATA.is_file()),
        )
        # Filled once the open tab is known: only the heatmaps have a yearly view.
        decade_control = st.container(width="content")
        # Beside the slider rather than above it, which keeps the row as low as the toggles.
        st.html(
            '<div style="font-size:0.875rem;">'
            + tr("Confianza mínima<br>(só corpus galego)")
            + "</div>",
            width="content",
        )
        minimum_confidence = st.slider(
            tr("Confianza mínima (só corpus galego)"),
            label_visibility="collapsed",
            min_value=0.0,
            max_value=1.0,
            value=0.75,
            step=0.01,
            key="stanza_evolution_confidence",
            width=150,
        )

languages = [name for name, shown in [("Galego", show_galician), ("Castelán", show_spanish)] if shown]
if not languages:
    st.info(tr("Selecciona polo menos un corpus."))
    st.stop()
if show_spanish and not SPANISH_DATA.is_file():
    st.error(tr("Non se atopou o corpus: {corpus}").format(corpus=tr("Castelán")))
    st.stop()

yearly = {}
if show_galician:
    yearly["Galego"] = galician_yearly_counts(minimum_confidence)
if show_spanish:
    yearly["Castelán"] = spanish_yearly_counts(str(SPANISH_DATA), SPANISH_DATA.stat().st_mtime_ns)
empty = [name for name, rows in yearly.items() if rows.empty]
if empty:
    st.info(
        tr("Non hai estrofas con esta confianza mínima: {languages}").format(
            languages=", ".join(tr_value(name) for name in empty)
        )
    )
    st.stop()

tabs = link_tabs(
    "views/estrofas_evolucion.py", {slug: tr(label) for slug, label in TAB_SLUGS.items()}
)
heatmap_tab, comparison_tab = tabs

by_decade = False
if heatmap_tab.open:
    with decade_control:
        # Only the heatmaps have a yearly view; Comparación is always by decade.
        # No help icon: the caption under the heatmaps explains each mode.
        by_decade = st.toggle(
            tr("Por décadas"), value=False, key=DECADE_TOGGLE_KEY, width="content"
        )

# Keep the address bar in step, so copying it links to this view.
show_in_url("decadas", "1" if by_decade else None)
# (language, first year, last year, type) of every selected cell or point.
choices = []
row_types = ranked_types(yearly)[:TOP_TYPES]

if heatmap_tab.open:
    with heatmap_tab:
        shares = {name: type_shares(rows, row_types, by_decade) for name, rows in yearly.items()}
        # Display only: the cell selection reads the Galician "Tipo de estrofa".
        for rows in shares.values():
            rows["_type_label"] = rows["Tipo de estrofa"].map(type_label)
        authors = {name: author_counts(rows, by_decade, "Estrofas") for name, rows in yearly.items()}
        # Shared scales keep intensities comparable across languages.
        max_heatmap = max(1, max(rows["Porcentaxe"].max() for rows in shares.values()))
        max_authors = int(max(rows["Autorías"].max() for rows in authors.values()))
        heatmap_columns = st.columns(len(languages), gap="medium")
        for column, name in zip(heatmap_columns, languages):
            stanza_count = int(yearly[name]["Estrofas"].sum())
            heatmap_title = ntr(
                "{language} ({n} estrofa)", "{language} ({n} estrofas)", stanza_count
            ).format(language=tr_value(name), n=thousands(stanza_count))
            # Both layouts are drawn; the page CSS shows the compact one on phones only.
            for layout, compact in (("wide", False), ("compact", True)):
                with column, st.container(key=f"heatmap_{layout}_{name}"):
                    event = st.altair_chart(
                        type_heatmap(
                            shares[name], authors[name], row_types, name, max_heatmap,
                            max_authors, by_decade, heatmap_title, compact=compact,
                        ),
                        width="stretch",
                        key=chart_key(f"heatmap_{layout}_{name}", by_decade),
                        on_select="rerun",
                        selection_mode=SELECTION,
                    )
                # Clicks on other marks (author bars, labels) have no type.
                for point in selected_points(event):
                    if point.get("Ano") is None or point.get("Tipo de estrofa") is None:
                        continue
                    start, end = period_years(int(float(point["Ano"])), by_decade)
                    choices.append((name, start, end, str(point["Tipo de estrofa"])))

        ranking = tr(
            "Móstranse os {n} tipos máis frecuentes (segundo a media da porcentaxe que "
            "representan en cada lingua activa); os demais agrúpanse en \"outras\"."
        ).format(n=TOP_TYPES)
        if by_decade:
            show_explanation(
                tr(
                    "Cada columna agrupa as estrofas dunha década. A cor e o número indican "
                    "a porcentaxe que representa cada tipo sobre esas estrofas (o número, "
                    "a partir do {minimum} %). En gris, décadas sen estrofas. "
                    "{ranking} As barras inferiores indican de cantas autorías proceden esas "
                    "estrofas."
                ).format(minimum=DECADE_LABEL_MIN, ranking=ranking),
            )
        else:
            show_explanation(
                tr(
                    "Cada ano conta as estrofas publicadas entre {years} anos antes e "
                    "{years} anos despois. A cor indica a porcentaxe que representa "
                    "cada tipo sobre esas estrofas. En gris, anos sen estrofas nese intervalo. "
                    "{ranking} As barras inferiores indican de cantas autorías proceden esas "
                    "estrofas."
                ).format(years=WINDOW_YEARS, ranking=ranking),
            )

if comparison_tab.open:
    with comparison_tab:
        if not SPANISH_DATA.is_file():
            st.info(spanish_missing_help())
        elif len(languages) < 2:
            st.info(tr("A comparación necesita os dous corpus: activa Galego e Castelán."))
        else:
            ranked = ranked_types(yearly)
            # Start from the types shared by both languages; later runs keep the
            # visitor's choice. Streamlit drops chosen types that the confidence
            # filter removes from the options (see test_stanza_evolution.py).
            if TYPE_PICKER_KEY not in st.session_state:
                st.session_state[TYPE_PICKER_KEY] = shared_types(yearly)
            # The legend sits on the line of the tabs, at its right end (see the
            # page style), leaving the picker a whole line, as its chips need.
            with st.container(key="comparison_legend"):
                st.html(
                    '<p style="font-size:0.875rem;margin:0;">'
                    + "&emsp;".join(
                        f'<span style="color:{color};font-weight:600;">━ {tr_value(name)}</span>'
                        for name, color in COLORS.items()
                    )
                    + "</p>"
                )
            with st.container(key="stanza_type_picker"):
                chosen = st.multiselect(
                    tr("Tipos de estrofa"),
                    ranked,
                    max_selections=COMPARISON_MAX_TYPES,
                    key=TYPE_PICKER_KEY,
                    placeholder=tr("Escolle tipos de estrofa"),
                    label_visibility="collapsed",
                )
            if not chosen:
                st.info(tr("Escolle polo menos un tipo de estrofa."))
                st.stop()
            # Panels follow the ranking, whatever the order of choice.
            types = [name for name in ranked if name in chosen]
            data = decade_type_shares(yearly, types)
            # Display only: the point selection reads the Galician "Lingua".
            data["_language_label"] = data["Lingua"].map(tr_value)
            max_percentage = min(COMPARISON_MAX_SHARE, max(1, data["Porcentaxe"].max() * 1.05))
            for row_start in range(0, len(types), COMPARISON_COLUMNS):
                columns = st.columns(COMPARISON_COLUMNS, gap="medium")
                for column, stanza_type in zip(
                    columns, types[row_start : row_start + COMPARISON_COLUMNS]
                ):
                    with column:
                        event = st.altair_chart(
                            comparison_chart(
                                data[data["Tipo de estrofa"].eq(stanza_type)],
                                stanza_type,
                                max_percentage,
                            ),
                            width="stretch",
                            key=chart_key(f"comparison_{stanza_type}"),
                            on_select="rerun",
                            selection_mode=SELECTION,
                        )
                    choices += [
                        (point["Lingua"], int(float(point["Ano"])), int(float(point["Ano"])) + 9,
                         stanza_type)
                        for point in selected_points(event)
                        if point.get("Lingua") and point.get("Ano") is not None
                    ]
            show_explanation(
                tr(
                    "Cada punto indica a porcentaxe que representa o tipo sobre as estrofas "
                    "da década en cada lingua. De partida móstranse os tipos que superan o "
                    "{minimum} % das estrofas de cada lingua no conxunto do século; "
                    "no selector pódense escoller outros, até {maximum_types}. Os paneis "
                    "ordénanse segundo a media das porcentaxes de cada tipo nas dúas linguas e "
                    "comparten escala, até o {maximum_share} %: os triángulos no bordo superior "
                    "marcan porcentaxes maiores, cuxo valor aparece ao pasar o rato. As liñas "
                    "interrómpense nas décadas sen estrofas."
                ).format(
                    minimum=COMPARISON_MIN_SHARE,
                    maximum_types=COMPARISON_MAX_TYPES,
                    maximum_share=COMPARISON_MAX_SHARE,
                ),
            )

show_stanza_listing(choices, row_types, minimum_confidence)
