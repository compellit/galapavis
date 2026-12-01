from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from corpus_io import add_poem_display_columns, read_corpus, same_poem_rows
from i18n import LOADING, N_, ntr, tr, tr_value, translated_column_config
from rhyme_search import poem_from_context
from table_pages import table_page
from tilg_access import reveal
from author_names import spanish_author_names
from language_options import gray_foreign_text, is_foreign, spanish_chip_css
from spanish_availability import spanish_widget_args, spanish_missing_help


SPANISH_DATA = Path(__file__).resolve().parent.parent / "data" / "all-poesias-enj-04.with_basewwm_preds.tsv.gz"
LABELS = [2, 3, 4, 5]
CLASS_COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"]
# Internal values (the chart's color domain); translated where shown.
CLASS_DESCRIPTIONS = {
    "2": N_("2 · ruptura de sintagma"),
    "3": N_("3 · fin de sintagma"),
    "4": N_("4 · fin de proposición"),
    "5": N_("5 · fin de oración"),
}
RESTRICTED = "[restrinxido]"
# Option value of the author selectors that stands for the whole corpus.
WHOLE_CORPUS = N_("Corpus completo")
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


def years_label(years: int) -> str:
    """The time grouping's option label ("5 anos")."""
    return ntr("{n} ano", "{n} anos", years).format(n=years)


# Callers treat this shared corpus as read-only.
@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_spanish_data(path: str) -> pd.DataFrame:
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
    rows["date"] = years.loc[rows.index].astype(int)
    rows["author"] = spanish_author_names(rows["author"])
    return rows.rename(columns={"author": "author_fullname", "pred_majority_vote": "enj"})


def make_chart(
    rows: pd.DataFrame,
    bin_width: int,
    *,
    compact: bool = False,
    selection_name: str | None = None,
) -> alt.LayerChart | None:
    plot_rows = rows[["date", "enj"]].copy()
    plot_rows["date"] = pd.to_numeric(plot_rows["date"], errors="coerce")
    plot_rows["enj"] = pd.to_numeric(plot_rows["enj"], errors="coerce")
    plot_rows = plot_rows.dropna(subset=["date", "enj"])
    plot_rows["date"] = plot_rows["date"].astype(int)
    plot_rows["enj"] = plot_rows["enj"].astype(int)
    plot_rows = plot_rows[plot_rows["enj"].isin(LABELS)].copy()
    if plot_rows.empty:
        return None

    first_bin = (int(plot_rows["date"].min()) // bin_width) * bin_width
    plot_rows["bin_start"] = (
        first_bin + ((plot_rows["date"] - first_bin) // bin_width) * bin_width
    )
    plot_rows["Periodo"] = (
        plot_rows["bin_start"].astype(str)
        + "-"
        + (plot_rows["bin_start"] + bin_width - 1).astype(str)
    )

    bin_totals = (
        plot_rows.groupby(["bin_start", "Periodo"], as_index=False)
        .size()
        .rename(columns={"size": "Total versos"})
    )
    counts = (
        plot_rows.groupby(["bin_start", "Periodo", "enj"], as_index=False)
        .size()
        .rename(columns={"enj": "Etiqueta", "size": "Versos"})
    )
    full_index = bin_totals[["bin_start", "Periodo"]].merge(
        pd.DataFrame({"Etiqueta": LABELS}), how="cross"
    )
    relfreqs = full_index.merge(
        counts, on=["bin_start", "Periodo", "Etiqueta"], how="left"
    ).merge(bin_totals, on=["bin_start", "Periodo"], how="left")
    relfreqs["Versos"] = relfreqs["Versos"].fillna(0).astype(int)
    relfreqs["Frecuencia relativa"] = relfreqs["Versos"] / relfreqs["Total versos"]

    z = 1.96
    n = relfreqs["Total versos"]
    p = relfreqs["Frecuencia relativa"]
    denominator = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denominator
    half_width = z * (p * (1 - p) / n + z**2 / (4 * n**2)) ** 0.5 / denominator
    relfreqs["IC inferior"] = (center - half_width).clip(lower=0)
    relfreqs["IC superior"] = (center + half_width).clip(upper=1)
    relfreqs["Etiqueta"] = relfreqs["Etiqueta"].astype(str)
    relfreqs["Clase"] = relfreqs["Etiqueta"].map(CLASS_DESCRIPTIONS)
    period_order = (
        relfreqs[["bin_start", "Periodo"]]
        .drop_duplicates()
        .sort_values("bin_start")["Periodo"]
        .tolist()
    )

    x_axis = (
        alt.Axis(
            labelAngle=-65,
            labelOverlap=False,
            labelFontSize=8,
            labelLimit=65,
            labelPadding=2,
            titleFontSize=11,
        )
        if compact
        else alt.Axis(labelAngle=-45, labelOverlap=False)
    )
    y_axis = alt.Axis(labelFontSize=9, titleFontSize=11) if compact else alt.Undefined

    base = alt.Chart(relfreqs).encode(
        x=alt.X(
            "Periodo:N",
            title=tr("Ano de publicación ({n} anos)").format(n=bin_width),
            sort=period_order,
            axis=x_axis,
        ),
        color=alt.Color(
            "Clase:N",
            scale=alt.Scale(
                domain=[CLASS_DESCRIPTIONS[str(label)] for label in LABELS],
                range=CLASS_COLORS,
            ),
            legend=None,
        ),
    )
    intervals = base.mark_area(opacity=0.2).encode(
        y=alt.Y(
            "IC inferior:Q",
            title=tr("Frecuencia relativa"),
            scale=alt.Scale(domain=[0, 1]),
            axis=y_axis,
        ),
        y2=alt.Y2("IC superior:Q"),
    )
    value_encoding = alt.Y(
        "Frecuencia relativa:Q",
        title=tr("Frecuencia relativa"),
        scale=alt.Scale(domain=[0, 1]),
        axis=y_axis,
    )
    lines = base.mark_line(**({"strokeWidth": 1.8} if compact else {})).encode(
        y=value_encoding,
    )
    points = base.mark_point(size=28 if compact else 45, filled=True).encode(
        y=value_encoding,
        tooltip=[
            alt.Tooltip("Periodo:N", title=tr("Periodo")),
            alt.Tooltip("Etiqueta:N", title=tr("Clase")),
            alt.Tooltip("Versos:Q", title=tr("Versos")),
            alt.Tooltip("Total versos:Q", title=tr("Total versos")),
            alt.Tooltip(
                "Frecuencia relativa:Q", title=tr("Frecuencia relativa"), format=".1%"
            ),
            alt.Tooltip("IC inferior:Q", title=tr("IC 95% inferior"), format=".1%"),
            alt.Tooltip("IC superior:Q", title=tr("IC 95% superior"), format=".1%"),
        ],
    )
    selectors = None
    if selection_name is not None:
        # A line is one Vega mark, so clicking it otherwise returns the series'
        # first row. This invisible layer resolves a segment click to its nearest dot.
        selection = alt.selection_point(
            name=selection_name,
            fields=["Periodo", "Etiqueta"],
            nearest=True,
            on="click",
            toggle=False,
            clear=False,
        )
        selectors = base.mark_point(opacity=0).encode(
            y=value_encoding,
        ).add_params(selection)
    chart = intervals + lines + points
    if selectors is not None:
        chart += selectors
    return chart.properties(height=420 if compact else 520)


def show_legend() -> None:
    items = "\n".join(
        f'      <span><b style="color:{color}">●</b> {tr(CLASS_DESCRIPTIONS[str(label)])}</span>'
        for label, color in zip(LABELS, CLASS_COLORS)
    )
    st.html(f"""
    <div style="display:flex; flex-wrap:wrap; justify-content:center; align-items:center;
                gap:0.4rem 1.25rem;
                font-size:0.9rem; margin:0.25rem 0 0.5rem;">
{items}
    </div>
    """)


def show_corpus(
    name: str,
    rows: pd.DataFrame,
    authors: list[str],
    key: str,
) -> tuple[str, pd.DataFrame, dict[str, str]] | None:
    """One language's chart; returns its clicked dot, as show_full_chart."""
    st.markdown(f"**{tr_value(name)}**")
    author_column, interval_column = st.columns([3, 1], gap="small")
    with author_column:
        selected_authors = st.multiselect(
            tr("Selecciona corpus ou autores"),
            options=[WHOLE_CORPUS, *authors],
            default=[WHOLE_CORPUS],
            # Translates "Corpus completo"; author names stay as they are.
            format_func=tr_value,
            help=tr("Retira Corpus completo para seleccionar autores concretos."),
            label_visibility="collapsed",
            key=f"{key}_authors",
        )
        # Spanish chips (authors and the whole corpus) in the Spanish
        # corpus's color.
        if chip_css := spanish_chip_css(
            f"{key}_authors",
            [name == "Castelán"] * len(selected_authors),
        ):
            st.html(chip_css)
    with interval_column:
        bin_width = st.selectbox(
            tr("Agrupación temporal"),
            options=[5, 10, 25, 50],
            index=0,
            # A page lambda would keep this page's frames alive in widget state.
            format_func=years_label,
            label_visibility="collapsed",
            key=f"{key}_interval",
        )

    if WHOLE_CORPUS not in selected_authors:
        rows = rows[rows["author_fullname"].isin(selected_authors)]
    chart = make_chart(rows, bin_width, compact=True, selection_name="period_selection")
    if chart is None:
        st.info(tr("Non hai datos dispoñibles para esta selección."))
        return None
    chart_event = st.altair_chart(
        chart,
        width="stretch",
        # The clear button bumps the generation of every chart (show_drilldown_table).
        key=f"{key}_evolution_chart_{st.session_state.get('evolution_chart_generation', 0)}",
        on_select="rerun",
        selection_mode="period_selection",
    )
    selected_points = chart_event.selection.get("period_selection", [])
    if not selected_points:
        return None
    return name, rows, selected_points[-1]


def show_full_chart(
    galician_rows: pd.DataFrame,
    galician_authors: list[str],
    spanish_rows: pd.DataFrame,
    spanish_authors: list[str],
) -> tuple[str, pd.DataFrame, dict[str, str]] | None:
    author_column, interval_column, language_column = st.columns([3, 1, 1], gap="small")
    with language_column:
        language = st.selectbox(
            tr("Idioma"),
            options=["Galego", "Castelán"],
            index=0,
            format_func=tr_value,
            label_visibility="collapsed",
            key="full_language",
            **spanish_widget_args(spanish_rows is not None),
        )

    rows, authors = (
        (galician_rows, galician_authors)
        if language == "Galego"
        else (spanish_rows, spanish_authors)
    )
    with author_column:
        selected_authors = st.multiselect(
            tr("Selecciona corpus ou autores"),
            options=[WHOLE_CORPUS, *authors],
            default=[WHOLE_CORPUS],
            # Translates "Corpus completo"; author names stay as they are.
            format_func=tr_value,
            help=tr("Retira Corpus completo para seleccionar autores concretos."),
            label_visibility="collapsed",
            key=f"full_{language}_authors",
        )
        if chip_css := spanish_chip_css(
            f"full_{language}_authors",
            [language == "Castelán"] * len(selected_authors),
        ):
            st.html(chip_css)
    with interval_column:
        bin_width = st.selectbox(
            tr("Agrupación temporal"),
            options=[5, 10, 25, 50],
            index=0,
            # A page lambda would keep this page's frames alive in widget state.
            format_func=years_label,
            label_visibility="collapsed",
            key="full_interval",
        )

    if WHOLE_CORPUS not in selected_authors:
        rows = rows[rows["author_fullname"].isin(selected_authors)]
    chart = make_chart(rows, bin_width, selection_name="period_selection")
    if chart is None:
        st.info(tr("Non hai datos dispoñibles para esta selección."))
        return None
    else:
        show_legend()
        chart_event = st.altair_chart(
            chart,
            width="stretch",
            # Changing the generation gives Streamlit a genuinely empty chart state.
            key=(
                "full_evolution_chart_v5_"
                f"{st.session_state.get('evolution_chart_generation', 0)}"
            ),
            on_select="rerun",
            selection_mode="period_selection",
        )
        selected_points = chart_event.selection.get("period_selection", [])
        if not selected_points:
            return None
        return language, rows, selected_points[-1]


def verse_pair_columns(
    selected_rows: pd.DataFrame,
    corpus_rows: pd.DataFrame,
    *,
    poem_columns: list[str],
    verse_column: str,
    text_column: str,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return 1-based positions and texts for each selected verse and its successor."""
    ordered = corpus_rows.copy()
    ordered["_verse_order"] = pd.to_numeric(
        ordered[verse_column],
        errors="coerce",
    )
    ordered = ordered.sort_values(
        [*poem_columns, "_verse_order"],
        kind="stable",
    )
    poem_groups = ordered.groupby(poem_columns, dropna=False, sort=False)
    ordered["_verse_position"] = poem_groups.cumcount() + 1
    ordered["_next_text"] = poem_groups[text_column].shift(-1)

    pairs = ordered.reindex(selected_rows.index)
    current_positions = pairs["_verse_position"].astype("Int64")
    next_positions = (current_positions + 1).where(pairs["_next_text"].notna())
    return current_positions, next_positions, pairs["_next_text"]


def show_complete_poem(
    language: str,
    rows: pd.DataFrame,
    selected_index: object,
) -> None:
    selected_verse = rows.loc[selected_index]

    if language == "Galego":
        if selected_verse["verse_text"] == RESTRICTED:
            st.info(
                tr("O texto está restrinxido; móstranse os metadatos e as anotacións.")
            )

        same_poem = same_poem_rows(rows, selected_verse)
        poem_df = rows.loc[same_poem].copy()
        poem_df["_verse_order"] = pd.to_numeric(poem_df["verse_n"], errors="coerce")
        poem_df = poem_df.sort_values("_verse_order", kind="stable")
        poem_title = (
            tr("Poema {x}").format(x=selected_verse["poem_id"])
            + f" · {selected_verse['book_title']}"
        )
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
        poem_columns = ["Est", "Ver", "Texto", "Metro", "Padrón", "Clase"]
    else:
        same_poem = (
            rows["poem_file"].eq(selected_verse["poem_file"])
            & rows["poem_title"].eq(selected_verse["poem_title"])
        )
        poem_df = rows.loc[same_poem].copy()
        poem_df["_verse_order"] = pd.to_numeric(
            poem_df["verse_number"],
            errors="coerce",
        )
        poem_df = poem_df.sort_values("_verse_order", kind="stable")
        poem_title = f"{selected_verse['poem_title']} · {selected_verse['author_fullname']}"
        poem_df = poem_df.rename(
            columns={
                "verse_number": "Ver",
                "verse_orig": "Texto",
                "jumper_syllables": "Metro",
                "jumper_pattern1": "Padrón",
                "enj": "Clase",
            }
        )
        poem_columns = ["Ver", "Texto", "Metro", "Padrón", "Clase"]

    selected_positions = poem_df.index.get_indexer([selected_index])
    selected_position = int(selected_positions[0])
    highlighted_indices = {selected_index}
    if 0 <= selected_position < len(poem_df) - 1:
        highlighted_indices.add(poem_df.index[selected_position + 1])

    poem_df["Metro"] = pd.to_numeric(poem_df["Metro"], errors="coerce").astype(
        "Int64"
    )
    poem_df["Clase"] = pd.to_numeric(poem_df["Clase"], errors="coerce").astype(
        "Int64"
    )
    st.caption(poem_title)
    # As in acentos: the view starts two verses before the selected one.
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
                key=f"enjambment_evolution_full_poem_{language}_{selected_index}",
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
    with st.container(key=f"poem_enjambment_evolution_{selected_index}"):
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


def show_drilldown_table(
    language: str,
    rows: pd.DataFrame,
    selected_point: dict[str, str],
    *,
    auto_scroll: bool,
    source: str,
) -> None:
    """The verses of a clicked dot; source names the chart it comes from."""
    period = str(selected_point["Periodo"])
    label = int(selected_point["Etiqueta"])
    period_start, period_end = (int(value) for value in period.split("-", 1))
    years = pd.to_numeric(
        rows["date"].astype(str).str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    )
    labels = pd.to_numeric(rows["enj"], errors="coerce")
    table_df = rows.loc[years.between(period_start, period_end) & labels.eq(label)].copy()

    st.html('<div id="evolution-detail"></div>')
    if auto_scroll:
        # Run only when the selected dot changes, not on table-filter reruns.
        components.html(
            """
            <script>
              window.setTimeout(() => {
                const target = window.parent.document.getElementById("evolution-detail");
                if (target) target.scrollIntoView({behavior: "smooth", block: "start"});
              }, 100);
            </script>
            """,
            height=0,
        )

    header_column, clear_column, back_column = st.columns(
        [5, 0.4, 1],
        vertical_alignment="center",
    )
    with header_column:
        verse_count = ntr("{n} verso", "{n} versos", len(table_df)).format(
            n=len(table_df)
        )
        st.caption(
            f"{tr_value(language)} · {period} · {tr(CLASS_DESCRIPTIONS[str(label)])} "
            f"· {verse_count}"
        )
    with clear_column:
        if st.button(
            "×",
            key="clear_evolution_detail",
            help=tr("Limpar selección"),
        ):
            # Altair selections are read-only in Session State; a new widget key
            # is the reliable way to discard the previous selection.
            st.session_state["evolution_chart_generation"] = (
                st.session_state.get("evolution_chart_generation", 0) + 1
            )
            st.session_state.pop("last_evolution_detail", None)
            st.rerun()
    with back_column:
        st.html(
            '<div style="text-align:right"><a href="#'
            + ("evolution-chart" if source == "full" else "evolution-language-charts")
            + '" '
            'style="color:#6b7280;text-decoration:none">[↑ '
            + tr("Gráfica")
            + "]</a></div>"
        )

    if table_df.empty:
        st.info(tr("Non hai versos para esta selección."))
        return

    if language == "Galego":
        current_positions, next_positions, next_text = verse_pair_columns(
            table_df,
            rows,
            poem_columns=["wikidata_key", "book_title", "poem_id"],
            verse_column="verse_n",
            text_column="verse_text",
        )
        table_df["Texto"] = table_df["verse_text"].astype("string")
        has_next = next_text.notna()
        table_df.loc[has_next, "Texto"] += " | " + next_text[has_next].astype("string")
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
        table_columns = [
            "Autoría",
            "Obra",
            "Título",
            "Data",
            "ID",
            "Est",
            "Ver",
            "Clase",
            "Texto",
        ]
    else:
        current_positions, next_positions, next_text = verse_pair_columns(
            table_df,
            rows,
            poem_columns=["poem_file", "poem_title"],
            verse_column="verse_number",
            text_column="verse_orig",
        )
        table_df["Texto"] = table_df["verse_orig"].astype("string")
        has_next = next_text.notna()
        table_df.loc[has_next, "Texto"] += " | " + next_text[has_next].astype("string")
        table_df = table_df.rename(
            columns={
                "author_fullname": "Autoría",
                "poem_title": "Obra",
                "date": "Data",
                "poem_file": "ID",
                "verse_number": "Ver",
                "enj": "Clase",
            }
        )
        table_columns = [
            "Autoría",
            "Obra",
            "Data",
            "ID",
            "Ver",
            "Clase",
            "Texto",
        ]

    table_df["Ver"] = current_positions.astype("string")
    has_next_position = next_positions.notna()
    table_df.loc[has_next_position, "Ver"] += (
        " - " + next_positions[has_next_position].astype("string")
    )

    row_filter = st.text_input(
        tr("Filtrar filas"),
        placeholder=tr("Para filtrar filas, introduce un termo"),
        label_visibility="collapsed",
        key="evolution_detail_filter",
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

    page_df, page = table_page(table_df, "evolution_detail_table")
    table_event = st.dataframe(
        reveal(page_df[table_columns], ["Texto"]),
        width="stretch",
        hide_index=True,
        key=f"listing_evolution_detail_{source}_{language}_{period}_{label}_{page}",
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
        show_complete_poem(language, rows, selected_index)


st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    max-width: none;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
  }
  .st-key-evolution_top {
    max-width: 800px;
    margin-left: auto;
    margin-right: auto;
  }
  #evolution-chart, #evolution-language-charts, #evolution-detail {
    scroll-margin-top: 1rem;
  }
  .st-key-clear_evolution_detail button {
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  .st-key-clear_evolution_detail button p {
    margin: 0;
    line-height: 1;
  }
</style>
""")

galician_rows = st.session_state["df"]
galician_authors = list(st.session_state["option_map"].values())
# Without the Spanish file, Galician only (spanish_availability).
spanish_rows = load_spanish_data(str(SPANISH_DATA)) if SPANISH_DATA.is_file() else None
spanish_authors = (
    sorted(spanish_rows["author_fullname"].dropna().unique())
    if spanish_rows is not None
    else []
)
with st.container(key="evolution_top"):
    st.html('<div id="evolution-chart"></div>')
    st.header(tr("Sintaxe en fin de verso"))
    full_selection = show_full_chart(
        galician_rows,
        galician_authors,
        spanish_rows,
        spanish_authors,
    )

st.divider()

st.html('<div id="evolution-language-charts"></div>')
show_legend()

# The clicked dot of each chart: the general one and one per language.
selections = {"full": full_selection}
galician_column, spanish_column = st.columns(2, gap="small")
with galician_column:
    selections["galician"] = show_corpus("Galego", galician_rows, galician_authors, "galician")
with spanish_column:
    if spanish_rows is not None:
        selections["spanish"] = show_corpus("Castelán", spanish_rows, spanish_authors, "spanish")
    else:
        st.markdown(f"**{tr_value('Castelán')}**")
        st.info(spanish_missing_help())


def selection_signature(selection: tuple[str, pd.DataFrame, dict[str, str]]) -> tuple:
    language, _, point = selection
    return language, str(point["Periodo"]), str(point["Etiqueta"])


# The table lists the dot clicked last: the chart whose dot changed in this
# run, else the one listed before, while its dot stays selected.
signatures = {
    source: selection_signature(selection)
    for source, selection in selections.items()
    if selection is not None
}
previous = st.session_state.get("evolution_detail_signatures", {})
changed = [source for source in signatures if previous.get(source) != signatures[source]]
active = st.session_state.get("evolution_detail_source")
if changed:
    active = changed[-1]
elif active not in signatures:
    active = next(iter(signatures), None)
st.session_state["evolution_detail_signatures"] = signatures
st.session_state["evolution_detail_source"] = active

if active is None:
    st.session_state.pop("last_evolution_detail", None)
else:
    language, selected_rows, selected_point = selections[active]
    detail = (active, *signatures[active])
    auto_scroll = st.session_state.get("last_evolution_detail") != detail
    st.session_state["last_evolution_detail"] = detail
    show_drilldown_table(
        language,
        selected_rows,
        selected_point,
        auto_scroll=auto_scroll,
        source=active,
    )
