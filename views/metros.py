import altair as alt
import pandas as pd
import streamlit as st

from corpus_io import add_poem_display_columns, same_poem_rows
from rhyme_search import poem_from_context
from section_tabs import METER_PAGES, page_tabs
from spanish_meters import PAGE_COLUMNS, SPANISH_DATA, load_spanish_data
from tilg_access import reveal
from language_options import gray_foreign_text, is_foreign
from date_options import shown_dates
from i18n import N_, ntr, tr, tr_value, translated_column_config
from spanish_availability import spanish_widget_args
from period_charts import language_label_expr


LANGUAGE_COLORS = {"Galego": "#1b9e77", "Castelán": "#C43A6B"}
RESTRICTED = "[restrinxido]"
# Column names shown translated (translated_column_config).
SHOWN_COLUMNS = [
    N_("Autoría"), N_("Obra"), N_("Título"), N_("Data"), N_("Est"), N_("Ver"),
    N_("Sil"), N_("Texto"), N_("Metro"), N_("Padrón"), N_("Encabalgamento"),
]


# Full width, as the other tabs of "Sílabas métricas" (the tab row stays in
# place when switching), but the chart keeps the width it had with
# Streamlit's side padding (5rem): wider bars would not read better.
st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    max-width: none;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
  }
  @media (min-width: 640px) {
    .st-key-distribution_chart {
      padding: 0 3.75rem;
    }
  }
</style>
""")
page_tabs(METER_PAGES, "views/metros.py")
st.header(tr("Distribución dos metros"))
#st.caption("Unha primeira aproximación á variedade de metros do corpus.")
st.html(
    '<p style="font-size:0.875rem;margin:0.15rem 0 0.75rem;">'
    '<span style="color:#808495;">'
    + tr("Porcentaxe de versos con cada metro (número de sílabas métricas).")
    + "</span> "
    '<span style="color:#1c83e1;">'
    + tr(
        "Os metros foron definidos con <strong>contaxe grave</strong> (p. ex. un verso cuxa última sílaba "
        "métrica acentuada é a décima é clasificado como de 11 sílabas métricas na interface)."
    )
    + "</span>"
    "</p>"
)

galician_control, spanish_control, _ = st.columns([1, 1, 5], gap="small")
with galician_control:
    show_galician = st.toggle(tr("Galego"), value=True, key="metros_galician")
with spanish_control:
    show_spanish = st.toggle(
        tr("Castelán"), value=False, key="metros_spanish",
        **spanish_widget_args(SPANISH_DATA.is_file()),
    )
active_languages = [
    language for language, enabled in
    [("Galego", show_galician), ("Castelán", show_spanish)] if enabled
]
if not active_languages:
    st.info(tr("Selecciona polo menos un corpus."))
    st.stop()
# Copy only the columns this page uses: concurrent visitors each hold their
# own copy while the page runs, and the full corpus is several times wider.
galician_df = (
    st.session_state["df"][
        [column for column in PAGE_COLUMNS if column in st.session_state["df"].columns]
    ].copy()
    if show_galician else pd.DataFrame()
)
galician_df["_language"] = "Galego"
spanish_df = load_spanish_data(str(SPANISH_DATA)) if show_spanish and SPANISH_DATA.is_file() else None
all_df = pd.concat([galician_df, spanish_df], ignore_index=True, sort=False) if spanish_df is not None else galician_df
all_df["Metro"] = pd.to_numeric(all_df["gumper_syllables"], errors="coerce")
all_df["Autor"] = all_df["author_fullname"]
# With "contaxe grave" no meter is shorter than 2 syllables; 1 is an
# annotation error.
df = all_df[all_df["Metro"].between(2, 18)].copy()
df["Metro"] = df["Metro"].astype(int)

df = df[df["_language"].isin(active_languages)].copy()

meter_values = list(range(2, 16))
meter_labels = [str(meter) for meter in meter_values]
distribution = (
    df.groupby(["_language", "Metro"])
    .size()
    .rename("Versos")
    .reset_index()
)
complete = pd.MultiIndex.from_product(
    [active_languages, meter_values], names=["_language", "Metro"]
).to_frame(index=False)
distribution = complete.merge(distribution, how="left", on=["_language", "Metro"])
distribution["Versos"] = distribution["Versos"].fillna(0).astype(int)
totals = distribution.groupby("_language")["Versos"].transform("sum")
distribution["Porcentaxe"] = distribution["Versos"] / totals.replace(0, float("nan"))
distribution["Porcentaxe"] = distribution["Porcentaxe"].fillna(0)
distribution["Metro"] = distribution["Metro"].astype(str)
# For the tooltip only: the selection reads the Galician "_language".
distribution["_language_label"] = distribution["_language"].map(tr_value)

bars = (
    alt.Chart(distribution)
    .mark_bar()
    .encode(
        x=alt.X(
            "Metro:N",
            title=tr("Metro"),
            sort=meter_labels,
            scale=alt.Scale(domain=meter_labels),
            axis=alt.Axis(values=meter_labels, labelAngle=0, labelOverlap=False),
        ),
        xOffset=alt.XOffset("_language:N", sort=active_languages) if len(active_languages) > 1 else alt.Undefined,
        y=alt.Y("Porcentaxe:Q", title=tr("Porcentaxe"), axis=alt.Axis(format="%")),
        color=alt.Color(
            "_language:N",
            title=None,
            scale=alt.Scale(domain=active_languages, range=[LANGUAGE_COLORS[name] for name in active_languages]),
            legend=(
                alt.Legend(orient="right", labelExpr=language_label_expr())
                if len(active_languages) > 1 else None
            ),
        ),
        tooltip=[
            alt.Tooltip("_language_label:N", title=tr("Corpus")),
            alt.Tooltip("Metro:O", title=tr("Metro")),
            alt.Tooltip("Versos:Q", title=tr("Versos")),
            alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1%"),
        ],
    )
)
labels = (
    alt.Chart(distribution[distribution["Versos"] > 0])
    .mark_text(
        angle=315 if len(active_languages) > 1 else 0,
        align="left" if len(active_languages) > 1 else "center",
        baseline="bottom",
        dy=-5,
        fontSize=10,
        color="#83858c",
    )
    .encode(
        x=alt.X("Metro:N", sort=meter_labels, scale=alt.Scale(domain=meter_labels)),
        xOffset=alt.XOffset("_language:N", sort=active_languages) if len(active_languages) > 1 else alt.Undefined,
        y=alt.Y("Porcentaxe:Q"),
        color=alt.Color("_language:N", scale=alt.Scale(domain=active_languages, range=[LANGUAGE_COLORS[name] for name in active_languages]), legend=None),
        text=alt.Text("Versos:Q"),
    )
)
meter_selection = alt.selection_point(
    name="metro_seleccionado",
    fields=["Metro", "_language"],
    toggle=True,
)
chart = (bars + labels).add_params(meter_selection)
with st.container(key="distribution_chart"):
    chart_event = st.altair_chart(
        chart,
        width="stretch",
        key="distribucion_metros",
        on_select="rerun",
        selection_mode="metro_seleccionado",
    )

selected_bars = chart_event.selection.get("metro_seleccionado", [])
selected_meters = sorted({int(item["Metro"]) for item in selected_bars if "Metro" in item})
if selected_bars:
    selected_pairs = {(int(item["Metro"]), item.get("_language")) for item in selected_bars}
    pair_index = pd.MultiIndex.from_frame(df[["Metro", "_language"]])
    table_df = df.loc[pair_index.isin(selected_pairs)].copy()
else:
    table_df = df.copy()

table_df["Texto"] = table_df["verse_text"]
table_df = add_poem_display_columns(table_df)

table_df = table_df.rename(
    columns={
        "Autor": "Autoría",
        "book_title": "Obra",
        "date": "Data",
        "stanza_n": "Est",
        "verse_n": "Ver",
        "Metro": "Sil",
    }
)
table_df["ID"] = table_df["ID"].astype("string").str.replace(r"\.$", "", regex=True)
table_columns = [
    "Autoría",
    "Obra",
    "Título",
    "Data",
    "ID",
    "Est",
    "Ver",
    "Sil",
    "Texto",
]

search_control, _, page_label, page_control = st.columns(
    [9, 0.8, 0.65, 1.5], gap="small", vertical_alignment="center"
)
page_label.html(f'<span style="font-weight:400;font-size:0.875rem;">{tr("Páxina")}</span>')
row_filter = search_control.text_input(
    tr("Filtrar filas"),
    placeholder=tr("Para filtrar filas, introduce un termo"),
    label_visibility="collapsed",
    key="meter_row_filter",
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

if selected_meters:
    meter_list = ", ".join(str(meter) for meter in sorted(selected_meters))
    st.caption(tr("Metro seleccionado: {meters}").format(meters=meter_list))
# else:
#     st.caption("Preme nunha barra para filtrar a táboa por metro. Selecciona unha fila para ver o poema completo e destacar ese verso.")
# st.caption("Selecciona unha fila para ver o poema completo e destacar ese verso.")

# Filter the complete result set before slicing the rows sent to the browser.
page_size = 100
filter_signature = (tuple(active_languages), tuple(sorted(
    (int(item["Metro"]), item.get("_language", "")) for item in selected_bars
)), row_filter)
if st.session_state.get("metros_filter_signature") != filter_signature:
    st.session_state["metros_filter_signature"] = filter_signature
    st.session_state["metros_page"] = 1
    st.session_state["metros_table_revision"] = st.session_state.get("metros_table_revision", 0) + 1
page_count = max(1, (len(table_df) + page_size - 1) // page_size)
st.session_state["metros_page"] = min(st.session_state.get("metros_page", 1), page_count)
page = page_control.number_input(
    tr("Páxina"), min_value=1, max_value=page_count, step=1,
    key="metros_page", label_visibility="collapsed",
)
start = (page - 1) * page_size
page_df = table_df.iloc[start:start + page_size]
st.caption(
    ntr(
        "{n} verso · Páxina {page} de {pages} · Máx {size} filas por páxina",
        "{n} versos · Páxina {page} de {pages} · Máx {size} filas por páxina",
        len(table_df),
    ).format(n=f"{len(table_df):,}", page=page, pages=page_count, size=page_size)
)

shown_df = reveal(page_df[table_columns], ["Texto"])
shown_df = shown_df.assign(
        Data=shown_dates(shown_df["Data"]), Autoría=shown_df["Autoría"].map(tr_value)
    )
table_event = st.dataframe(
    shown_df,
    width="stretch",
    hide_index=True,
    key=f"listing_verses_{st.session_state["metros_table_revision"]}_{page}",
    on_select="rerun",
    selection_mode="single-row",
    column_config=translated_column_config(table_columns, {
        "Texto": st.column_config.TextColumn(width="large"),
        "Autoría": st.column_config.TextColumn(width="small"),
        "Obra": st.column_config.TextColumn(width="small"),
        "ID": st.column_config.TextColumn(width="small", alignment="right"),
        "Est": st.column_config.NumberColumn(width="small"),
        "Ver": st.column_config.NumberColumn(width="small"),
        "Sil": st.column_config.NumberColumn(width="small"),
        "Data": st.column_config.NumberColumn(width="small", format="%d"),
    }),
)

selected_rows = table_event.selection.rows
if selected_rows:
    selected_position = selected_rows[0]
    selected_index = page_df.index[selected_position]
    selected_verse = all_df.loc[selected_index]

    is_restricted = selected_verse["verse_text"] == RESTRICTED
    if is_restricted:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))
    same_poem = same_poem_rows(all_df, selected_verse)
    poem_df = all_df.loc[same_poem].copy()
    poem_df = poem_df.rename(
        columns={
            "stanza_n": "Est",
            "verse_n": "Ver",
            "verse_text": "Texto",
            "gumper_pattern1": "Padrón",
            "enj": "Encabalgamento",
        }
    )
    poem_df["Metro"] = poem_df["Metro"].round().astype("Int64")
    poem_df["Encabalgamento"] = (
        poem_df["Encabalgamento"].round().astype("Int64")
    )
    poem_columns = [
        "Est",
        "Ver",
        "Texto",
        "Metro",
        "Padrón",
        "Encabalgamento",
    ]
    st.caption(
        f"{tr('Poema {x}').format(x=selected_verse['poem_id'])} · {selected_verse['book_title']}"
    )
    # As in acentos: the view starts two verses before the selection.
    contextual_poem, omitted_lines = poem_from_context(
        poem_df.assign(row_id=poem_df.index), {selected_index}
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
                key=f"meters_full_poem_{selected_index}",
            ):
                poem_df = contextual_poem.drop(columns="row_id")
    poem_style = reveal(poem_df[poem_columns], ["Texto"]).style.apply(
        lambda row: (
            ["background-color: rgba(34, 211, 238, 0.30)"] * len(row)
            if row.name == selected_index
            else [""] * len(row)
        ),
        axis=1,
    )
    poem_style = gray_foreign_text(poem_style, is_foreign(poem_df))
    with st.container(key=f"poem_meters_{selected_index}"):
        st.dataframe(
            poem_style,
            width="stretch",
            hide_index=True,
            height=min(600, 38 + 35 * len(poem_df)),
            column_config=translated_column_config(poem_columns, {
                "Est": st.column_config.NumberColumn(width="small"),
                "Ver": st.column_config.NumberColumn(width="small"),
                "Texto": st.column_config.TextColumn(width="large"),
                "Metro": st.column_config.NumberColumn(width="small", format="%d"),
                "Padrón": st.column_config.TextColumn(width="small"),
                "Encabalgamento": st.column_config.NumberColumn(
                    width="small",
                    format="%d",
                    alignment="right",
                ),
            }),
        )


if False:
    option_map = st.session_state["option_map"]

    selected_authors = st.multiselect(
        "Selecciona autores/as",
        options=list(option_map.keys()),
        format_func=lambda x: option_map[x],
        default=list(range(5)),
        max_selections=6,
    )


if False:
    selected_author_names = [option_map[i] for i in selected_authors]

    st.subheader("Evolución no século XIX")

    metros_por_tempo = df[df["Autor"].isin(selected_author_names)].copy()
    metros_por_tempo["date"] = pd.to_numeric(metros_por_tempo["date"], errors="coerce")
    metros_por_tempo["Metro"] = pd.to_numeric(
        metros_por_tempo["Metro"],
        errors="coerce",
    )
    metros_por_tempo = metros_por_tempo.dropna(subset=["date", "Metro"])
    metros_por_tempo["date"] = metros_por_tempo["date"].astype(int)
    metros_por_tempo["Metro"] = metros_por_tempo["Metro"].astype(int)
    metros_por_tempo = metros_por_tempo[metros_por_tempo["date"].between(1801, 1900)]

    if metros_por_tempo.empty:
        st.info("Non hai datos do século XIX para os autores seleccionados.")
    else:
        bin_width = 5
        metros_por_tempo["Periodo inicio"] = (
            1801 + ((metros_por_tempo["date"] - 1801) // bin_width) * bin_width
        )
        metros_por_tempo["Periodo"] = (
            metros_por_tempo["Periodo inicio"].astype(str)
            + "-"
            + (metros_por_tempo["Periodo inicio"] + bin_width - 1).astype(str)
        )

        evolucion_metros = (
            metros_por_tempo.groupby(
                ["Autor", "Periodo inicio", "Periodo"],
                as_index=False,
            )["Metro"]
            .nunique()
            .rename(columns={"Metro": "Número de metros"})
        )
        evolucion_metros_todos = (
            metros_por_tempo.groupby(
                ["Periodo inicio", "Periodo"],
                as_index=False,
            )["Metro"]
            .nunique()
            .rename(columns={"Metro": "Número de metros"})
        )
        evolucion_metros_todos["Autor"] = "Todos"
        evolucion_metros = pd.concat(
            [evolucion_metros, evolucion_metros_todos],
            ignore_index=True,
        )
        period_order = (
            evolucion_metros[["Periodo inicio", "Periodo"]]
            .drop_duplicates()
            .sort_values("Periodo inicio")["Periodo"]
            .tolist()
        )

        evolucion_chart = (
            alt.Chart(evolucion_metros)
            .mark_line(point=True)
            .encode(
                x=alt.X(
                    "Periodo:N",
                    title="Ano de publicación (5 anos)",
                    sort=period_order,
                    axis=alt.Axis(labelAngle=-45),
                ),
                y=alt.Y("Número de metros:Q", title="Número de metros"),
                color=alt.Color("Autor:N", title="Autor"),
                tooltip=[
                    alt.Tooltip("Autor:N"),
                    alt.Tooltip("Periodo:N"),
                    alt.Tooltip("Número de metros:Q"),
                ],
            )
            .properties(height=360)
        )

        st.altair_chart(evolucion_chart, width="stretch")
