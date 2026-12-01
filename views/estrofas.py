from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from corpus_io import add_poem_display_columns, read_corpus, same_poem_rows
from rhyme_search import poem_from_context
from stanza_data import (
    SPANISH_DATA,
    add_chart_units,
    load_spanish_data,
    stanza_units,
    whole_passing_units,
)
from stanza_display import normalize_rhyme_case
from table_pages import table_page
from tilg_access import reveal
from language_options import gray_foreign_text, is_foreign
from date_options import shown_dates
from i18n import LOADING, N_, ntr, tr, tr_value
from spanish_availability import spanish_widget_args


RESTRICTED = "[restrinxido]"
GALICIAN_RHYMES = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "galician_rhymes.tsv.gz"
)
# Each outlier bar as the help of the outlier toggle names it, by language.
OUTLIER_EXAMPLES = {
    "Galego": N_("{stanza_type} no corpus galego"),
    "Castelán": N_("{stanza_type} no corpus castelán"),
}


@st.cache_resource(max_entries=1, show_spinner=LOADING)
def load_galician_rhymes(path: str, modified_ns: int) -> pd.DataFrame:
    """Load compact TEI rhyme annotations."""
    del modified_ns
    rhymes = read_corpus(path, sep="\t", low_memory=False)
    for column in ["poem_id", "stanza_n", "verse_n"]:
        rhymes[column] = rhymes[column].astype("string")
    return rhymes.rename(columns={"rhyme_scheme": "rhymeScheme"})


def show_complete_poem(
    rows: pd.DataFrame,
    selected_index: object,
    whole_poem: bool = False,
) -> None:
    selected_verse = rows.loc[selected_index]
    if selected_verse["verse_text"] == RESTRICTED:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))

    same_poem = same_poem_rows(rows, selected_verse)
    poem_df = rows.loc[same_poem].copy()
    poem_df["_verse_order"] = pd.to_numeric(poem_df["verse_n"], errors="coerce")
    poem_df = poem_df.sort_values("_verse_order", kind="stable")
    highlighted_indices = (
        set(poem_df.index)
        if whole_poem
        else set(
            poem_df.index[
                poem_df["stanza_n"].eq(selected_verse["stanza_n"])
            ]
        )
    )
    poem_df = poem_df.rename(
        columns={
            "stanza_n": "Est",
            "verse_n": "Ver",
            "verse_text": "Texto",
            "gumper_syllables": "Metro",
            "gumper_pattern1": "Padrón",
            "rhymeScheme": "Rima",
            "stzType": "Tipo de estrofa",
        }
    )
    poem_df["Metro"] = pd.to_numeric(poem_df["Metro"], errors="coerce").astype(
        "Int64"
    )
    poem_df["Rima"] = normalize_rhyme_case(
        poem_df["Rima"], poem_df["Metro"]
    )
    poem_columns = [
        "Est",
        "Ver",
        "Texto",
        "Metro",
        "Padrón",
        "Rima",
        "Tipo de estrofa",
    ]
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
                    "A vista comeza dous versos antes da estrofa seleccionada. "
                    "Activa para ver desde o inicio:"
                ),
                width="content",
            )
            if not st.toggle(
                tr("Amosar {n} versos anteriores.").format(n=omitted_lines),
                value=False,
                key=f"stanza_full_poem_{selected_index}",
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
    with st.container(key=f"poem_stanza_{selected_index}"):
        st.dataframe(
            poem_style,
            width="stretch",
            hide_index=True,
            height=min(600, 38 + 35 * len(poem_df)),
            column_config={
                "Est": st.column_config.NumberColumn(tr("Est"), width=42),
                "Ver": st.column_config.NumberColumn(tr("Ver"), width=42),
                "Texto": st.column_config.TextColumn(tr("Texto"), width=440),
                "Metro": st.column_config.NumberColumn(
                    tr("Metro"), width=58, format="%d"
                ),
                "Padrón": st.column_config.TextColumn(tr("Padrón"), width=100),
                "Rima": st.column_config.TextColumn(tr("Rima"), width=50),
                "Tipo de estrofa": st.column_config.TextColumn(
                    tr("Tipo de estrofa"), width=135
                ),
            },
        )


galician_df = st.session_state["df"].copy()
if GALICIAN_RHYMES.is_file():
    rhyme_keys = [
        "wikidata_key", "book_title", "poem_id", "stanza_n", "verse_n"
    ]
    for rhyme_key in ["poem_id", "stanza_n", "verse_n"]:
        galician_df[rhyme_key] = galician_df[rhyme_key].astype("string")
    galician_df = galician_df.merge(
        load_galician_rhymes(
        str(GALICIAN_RHYMES),
        GALICIAN_RHYMES.stat().st_mtime_ns,
        ),
        on=rhyme_keys,
        how="left",
        validate="one_to_one",
    )
else:
    galician_df["rhymeScheme"] = pd.NA
galician_df["_language"] = "Galego"
spanish_df = (
    load_spanish_data(str(SPANISH_DATA), SPANISH_DATA.stat().st_mtime_ns)
    if SPANISH_DATA.is_file()
    else None
)
all_df = (
    pd.concat([galician_df, spanish_df], ignore_index=True, sort=False)
    if spanish_df is not None
    else galician_df
)
df = add_chart_units(all_df.copy()).rename(columns={"stzType": "Tipo de estrofa"})

st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    padding-left: 2rem;
    padding-right: 2rem;
  }
  .st-key-clear_stanza_selection button {
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  .st-key-clear_stanza_selection button p {
    margin: 0;
    line-height: 1;
  }
  @media (max-width: 640px) {
    [data-testid="stMainBlockContainer"] {
      padding-left: 0.75rem;
      padding-right: 0.75rem;
    }
  }
</style>
""")
st.header(tr("Distribución de estrofas"))
galician_control, spanish_control, clip_control, _ = st.columns(
    [1, 1, 1.5, 3.5], gap="small"
)
with galician_control:
    show_galician = st.toggle(tr("Galego"), value=True, key="stanzas_galician")
with spanish_control:
    show_spanish = st.toggle(
        tr("Castelán"), value=False, key="stanzas_spanish",
        **spanish_widget_args(SPANISH_DATA.is_file()),
    )
# The outlier toggle is rendered further down, once the distribution (which its
# tooltip names) is known; the column keeps its place next to the corpus toggles.
active_languages = [
    language
    for language, enabled in [
        ("Galego", show_galician),
        ("Castelán", show_spanish),
    ]
    if enabled
]
if not active_languages:
    st.info(tr("Selecciona polo menos un corpus."))
    st.stop()

caption_column, confidence_column = st.columns(
    2,
    gap="large",
    vertical_alignment="center",
)
with caption_column:
    st.caption(
        tr(
            "Porcentaxe de estrofas por tipo en cada corpus; as cifras sobre as "
            "barras indican o número de estrofas. **Galego: esquerda. Castelán: "
            "dereita.**"
        )
    )
with confidence_column:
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
        label_visibility="collapsed",
        key="stanza_min_confidence",
    )
confidence = pd.to_numeric(df["stzSco"], errors="coerce")
df = df.loc[
    df["_language"].isin(active_languages)
    & (
        df["_language"].eq("Castelán")
        | confidence.ge(minimum_confidence)
    )
].copy()

estrofas = stanza_units(df)

distribution = (
    estrofas.groupby(["_language", "_chart_type"])
    .size()
    .rename("Estrofas")
    .reset_index()
    .rename(columns={"_chart_type": "Tipo de estrofa"})
)
totals = distribution.groupby("_language")["Estrofas"].transform("sum")
distribution["Porcentaxe"] = distribution["Estrofas"] / totals
type_order = sorted(
    distribution["Tipo de estrofa"].unique(), key=str.casefold
)
complete = pd.MultiIndex.from_product(
    [active_languages, type_order],
    names=["_language", "Tipo de estrofa"],
).to_frame(index=False)
distribution = complete.merge(
    distribution,
    on=["_language", "Tipo de estrofa"],
    how="left",
)
distribution[["Estrofas", "Porcentaxe"]] = distribution[
    ["Estrofas", "Porcentaxe"]
].fillna(0)
distribution["Estrofas"] = distribution["Estrofas"].astype(int)
distribution = distribution.rename(columns={"_language": "Lingua"})
# Display only: the chart selection reads the Galician "Lingua".
distribution["_language_label"] = distribution["Lingua"].map(tr_value)


def outlier_bars(values: pd.Series) -> pd.Index:
    """Bars far above the rest: scanning down from the tallest, each bar more
    than twice the height of the next one is an outlier; the scan stops at the
    first bar that is not, so gaps further down the tail never count."""
    heights = values[values.gt(0)].sort_values(ascending=False)
    outliers = []
    for position in range(len(heights) - 2):
        if heights.iloc[position] > 2 * heights.iloc[position + 1]:
            outliers.append(heights.index[position])
        else:
            break
    return pd.Index(outliers)


outliers = outlier_bars(distribution["Porcentaxe"])
if len(outliers):
    outlier_rows = distribution.loc[outliers]
    examples = [
        tr(OUTLIER_EXAMPLES[row["Lingua"]]).format(stanza_type=row["Tipo de estrofa"])
        for _, row in outlier_rows.iterrows()
    ]
    if len(examples) == 1:
        example_text = tr(", como a de {example}").format(example=examples[0])
    else:
        example_text = tr(", como as de {examples} e {last}").format(
            examples=", ".join(examples[:-1]), last=examples[-1]
        )
else:
    example_text = ""
# The help apart, after the toggle: the toggle's own help icon is inside
# its label, so a click on it switched the toggle.
with clip_control, st.container(horizontal=True, vertical_alignment="top", gap="small"):
    clip_outliers = st.toggle(tr("Recortar atípicas"), value=True, key="stanzas_clip_outliers")
    st.markdown(
        "",
        help=tr(
            "Recorta as barras que quedan moi por riba do resto da distribución "
            "(máis do dobre da barra seguinte){examples}, para que as demais "
            "se poidan comparar mellor. As barras recortadas levan a súa cifra real."
        ).format(examples=example_text),
        width="content",
    )
clipped = clip_outliers and len(outliers) > 0
distribution["_clipped"] = False
if clipped:
    distribution.loc[outliers, "_clipped"] = True
    tallest_kept = distribution.loc[~distribution["_clipped"], "Porcentaxe"].max()
    # Room above the clipped bar for its rotated count and share.
    clip_height = tallest_kept * 1.2
    y_top = tallest_kept * 1.7
else:
    clip_height = None
    y_top = distribution["Porcentaxe"].max() * 1.15
# Plotted height: the real share, or the clip height for an outlier bar.
distribution["_plotted"] = distribution["Porcentaxe"]
if clipped:
    distribution.loc[distribution["_clipped"], "_plotted"] = clip_height

stanza_selection = alt.selection_point(
    name="stanza_selection",
    fields=["Tipo de estrofa", "Lingua"],
    toggle=False,
    clear=False,
)
bars = alt.Chart(distribution).mark_bar().encode(
    x=alt.X(
        "Tipo de estrofa:N",
        sort=type_order,
        title=tr("Tipo de estrofa"),
        axis=alt.Axis(labelAngle=-60, labelOverlap=False, labelLimit=350),
    ),
    xOffset=alt.XOffset("Lingua:N", sort=active_languages),
    y=alt.Y(
        "_plotted:Q",
        title=tr("Porcentaxe de estrofas"),
        axis=alt.Axis(format="%"),
        scale=alt.Scale(domain=[0, y_top]),
    ),
    color=alt.Color(
        "Tipo de estrofa:N",
        legend=None,
        sort=type_order,
        scale=alt.Scale(domain=type_order),
    ),
    tooltip=[
        alt.Tooltip("Tipo de estrofa:N", title=tr("Tipo de estrofa")),
        alt.Tooltip("_language_label:N", title=tr("Lingua")),
        alt.Tooltip("Estrofas:Q", title=tr("Estrofas")),
        alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1%"),
    ],
).add_params(stanza_selection)
count_labels = alt.Chart(
    distribution.loc[distribution["Estrofas"].gt(0) & ~distribution["_clipped"]]
).mark_text(
    angle=300,
    align="left",
    baseline="middle",
    dx=3,
    dy=-5,
    fontSize=9,
    color="#83858c",
).encode(
    x=alt.X("Tipo de estrofa:N", sort=type_order),
    xOffset=alt.XOffset("Lingua:N", sort=active_languages),
    y=alt.Y("_plotted:Q"),
    text=alt.Text("Estrofas:Q"),
)
chart = bars + count_labels
if clipped:
    clipped_rows = distribution.loc[distribution["_clipped"]].copy()
    # Axis-break mark: two parallel diagonal white strokes across the clipped
    # bar below its end (white is the chart background in the app's fixed light
    # theme), the usual sign of an interrupted bar.
    break_rows = pd.concat(
        [clipped_rows.assign(_break=clip_height * f) for f in (0.83, 0.88)]
    )
    break_marks = alt.Chart(break_rows).mark_text(
        text="\u2014",
        angle=335,
        fontSize=18,
        fontWeight="bold",
        color="white",
    ).encode(
        x=alt.X("Tipo de estrofa:N", sort=type_order),
        xOffset=alt.XOffset("Lingua:N", sort=active_languages),
        y=alt.Y("_break:Q"),
    )
    chart += break_marks
    # Real count and share at the clipped bar's end (the axis cannot show them),
    # rotated like the other count labels. A text mark has a single weight, so
    # the bold share is a second mark placed after the count along the same
    # rotated line (offset estimated from the count's width; Vega applies dx
    # and dy in the rotated text's own frame).
    label_style = {"angle": 300, "align": "left", "baseline": "middle", "fontSize": 9}
    for _, row in clipped_rows.iterrows():
        one_row = clipped_rows.loc[[row.name]].assign(_share=f"({row['Porcentaxe']:.1%})")
        position = {
            "x": alt.X("Tipo de estrofa:N", sort=type_order),
            "xOffset": alt.XOffset("Lingua:N", sort=active_languages),
            "y": alt.Y("_plotted:Q"),
        }
        # Digits are about 4.6 px wide at font size 9, plus about 3 px of space.
        count_width = 4.6 * len(str(row["Estrofas"])) + 3
        chart += alt.Chart(one_row).mark_text(
            dx=3, dy=-5, color="#83858c", **label_style
        ).encode(text=alt.Text("Estrofas:Q"), **position)
        chart += alt.Chart(one_row).mark_text(
            dx=3 + count_width,
            dy=-5,
            color="#31333f",
            fontWeight="bold",
            **label_style,
        ).encode(text=alt.Text("_share:N"), **position)
if len(active_languages) == 2:
    middle_ticks = (
        alt.Chart(pd.DataFrame({"Tipo de estrofa": type_order}))
        .mark_tick(
            orient="vertical",
            size=8,
            thickness=1,
            color="#83858c",
            opacity=0.65,
        )
        .encode(
            x=alt.X("Tipo de estrofa:N", sort=type_order),
            y=alt.YDatum(0),
            yOffset=alt.value(4),
        )
    )
    chart += middle_ticks
chart_event = st.altair_chart(
    chart.properties(height=430),
    width="stretch",
    key=(
        "stanza_distribution_"
        f"{st.session_state.get('stanza_chart_generation', 0)}"
    ),
    on_select="rerun",
    selection_mode="stanza_selection",
)

selected_types = chart_event.selection.get("stanza_selection", [])
if selected_types:
    selected_type = str(selected_types[-1]["Tipo de estrofa"])
    selected_language = str(selected_types[-1]["Lingua"])
    selected_confidence = pd.to_numeric(all_df["stzSco"], errors="coerce")
    # Same units as the chart: a sonnet is one row in both languages, listed
    # whole when it passes the confidence threshold.
    in_language = all_df["_language"].eq(selected_language)
    selected_verses = add_chart_units(all_df[in_language].copy())
    selected_verses = whole_passing_units(
        selected_verses,
        selected_verses["_language"].eq("Castelán")
        | selected_confidence[in_language].ge(minimum_confidence),
    )
    selected_verses = selected_verses[
        selected_verses["_chart_type"].eq(selected_type)
    ].copy()
    stanza_keys = ["wikidata_key", "book_title", "poem_id", "_chart_unit"]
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
    first_verses = stanza_groups["verse_n"].transform("first").loc[stanza_table.index]
    last_verses = stanza_groups["verse_n"].transform("last").loc[stanza_table.index]
    stanza_table["Ver"] = first_verses.astype("Int64").astype("string")
    multiple_verses = first_verses.ne(last_verses)
    stanza_table.loc[multiple_verses, "Ver"] += (
        " - " + last_verses[multiple_verses].astype("Int64").astype("string")
    )

    caption_column, clear_column = st.columns(
        [5, 0.4],
        vertical_alignment="center",
    )
    with caption_column:
        st.caption(
            f"{selected_type} · {tr_value(selected_language)} · "
            + ntr("{n} estrofa", "{n} estrofas", len(stanza_table)).format(
                n=len(stanza_table)
            )
        )
    with clear_column:
        if st.button(
            "×",
            key="clear_stanza_selection",
            help=tr("Limpar selección"),
        ):
            st.session_state["stanza_chart_generation"] = (
                st.session_state.get("stanza_chart_generation", 0) + 1
            )
            st.rerun()

    stanza_table = add_poem_display_columns(stanza_table)
    stanza_table = stanza_table.rename(
        columns={
            "author_fullname": "Autoría",
            "book_title": "Obra",
            "date": "Data",
            "stanza_n": "Est",
            "stzType": "Tipo de estrofa",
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
        key="stanza_table_filter",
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

    page_df, page = table_page(
        stanza_table,
        "stanza_table",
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
        key=f"listing_stanza_{selected_language}_{selected_type}_{page}",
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
        show_complete_poem(
            all_df,
            selected_index,
            whole_poem=(
                selected_verses.loc[selected_index, "_chart_unit"] == "poem"
            ),
        )
