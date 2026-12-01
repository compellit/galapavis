import altair as alt
import pandas as pd
import streamlit as st

from app_options import authors_only

from corpus_io import POEM_KEY_COLUMNS, add_poem_display_columns, same_poem_rows
from rhyme_search import poem_from_context, year_matches
from section_tabs import METER_PAGES, page_tabs
from spanish_meters import PAGE_COLUMNS, SPANISH_DATA, load_spanish_data
from table_pages import table_page
from tilg_access import reveal
from language_options import gray_foreign_text, is_foreign, spanish_chip_css
from date_options import shown_dates
from i18n import N_, tr, tr_value, translated_column_config
from spanish_availability import keep_off_without_spanish, spanish_widget_args
from period_charts import format_count


RESTRICTED = "[restrinxido]"
SPANISH_COLOR = "#C43A6B"
# Column names shown translated (translated_column_config).
SHOWN_COLUMNS = [
    N_("Autoría"), N_("Obra"), N_("Título"), N_("Data"), N_("Est"), N_("Ver"),
    N_("Sil"), N_("Texto"), N_("Metro"), N_("Padrón"), N_("Encabalgamento"),
]


GALICIAN_KEY = "metros_autoria_galician"
SPANISH_KEY = "metros_autoria_spanish"
# Galician authors by default; Castelán adds the Spanish ones to the
# options, to compare authors of both corpora.
st.session_state.setdefault(GALICIAN_KEY, True)
st.session_state.setdefault(SPANISH_KEY, False)
keep_off_without_spanish(st.session_state, SPANISH_KEY, SPANISH_DATA.is_file())
# Kept while the page is closed (Streamlit forgets the state of widgets it
# doesn't draw).
for language_key in (GALICIAN_KEY, SPANISH_KEY):
    st.session_state[language_key] = st.session_state[language_key]
show_galician = st.session_state[GALICIAN_KEY]
show_spanish = st.session_state[SPANISH_KEY] and SPANISH_DATA.is_file()

# Authors are told apart by corpus ("g:" or "s:" before the name), as in
# encabalgamento_autoria.
galician_rows = authors_only(st.session_state["df"], st.session_state)  # by author (Agrupar anónimos)
galician_rows = galician_rows[
    [column for column in PAGE_COLUMNS if column in galician_rows.columns]
].assign(_language="Galego")
if show_spanish:
    all_df = pd.concat(
        [galician_rows, load_spanish_data(str(SPANISH_DATA))],
        ignore_index=True,
        sort=False,
    )
else:
    all_df = galician_rows
all_df = all_df.rename(columns={"gumper_syllables": "Metro", "author_fullname": "Autor"})
all_df["_author_id"] = (
    all_df["_language"].map({"Galego": "g:", "Castelán": "s:"}) + all_df["Autor"].astype(str)
)
all_df["Metro"] = pd.to_numeric(all_df["Metro"], errors="coerce")
page_tabs(METER_PAGES, "views/metros_autoria.py")
# The languages on the title's row, as in rimas_autoria.
# The years on the title's row too: a rarely changed filter, kept out of the
# way of the charts.
title_column, date_column, language_column = st.columns([4, 3, 2], vertical_alignment="bottom")
with title_column:
    st.header(tr("Metros por autoría"))
with date_column:
    # No visible label: the years at its ends say what it is.
    year_range = st.slider(
        tr("Data"), 1800, 1899, (1800, 1899), key="metros_autoria_years",
        label_visibility="collapsed",
    )
with language_column:
    with st.container(horizontal=True, vertical_alignment="top", gap="small"):
        st.checkbox(tr("Galego"), key=GALICIAN_KEY)
        st.checkbox(tr("Castelán"), key=SPANISH_KEY, **spanish_widget_args(SPANISH_DATA.is_file()))
        # What the two checkboxes do. Not the checkbox's help: its icon is
        # inside the label, so a click on it toggled the checkbox.
        st.markdown(
            "",
            help=tr("Marcar unha lingua permite escoller autorías desa lingua."),
            width="content",
        )

st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    max-width: none;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
  }
  /* The year slider's track level with the Galego / Castelán checkboxes,
     and twice their gap away from them: another group of controls. */
  .st-key-metros_autoria_years {
    transform: translateY(0.45rem);
    padding-right: 1rem;
  }
  [class*="st-key-reiniciar_metros_autoria_"] button,
  [class*="st-key-mover_metros_autoria_"] button {
    float: right;
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  [class*="st-key-reiniciar_metros_autoria_"] button p,
  [class*="st-key-mover_metros_autoria_"] button p {
    margin: 0;
    line-height: 1;
  }
  /* « and » are lighter than the arrows at the same size. */
  :is([class*="st-key-mover_metros_autoria_principio_"],
      [class*="st-key-mover_metros_autoria_final_"]) button p {
    font-size: 1rem;
  }
</style>
""")

st.html(
    '<p style="color:#1c83e1;font-size:0.875rem;margin:0.15rem 0 0.75rem;">'
    + tr(
        "Os metros foron definidos con <strong>contaxe grave</strong> (p. ex. un verso cuxa última "
        "sílaba métrica acentuada é a décima é clasificado como de 11 sílabas na interface)."
    )
    + "</p>"
)
# The years shown, as in Rimas and Estrofas por autoría: 1800-1899 by default
# (the data keeps later dates, e.g. posthumous or late press publications);
# undated poems only with the whole century (rhyme_search.year_matches).
all_df = all_df.loc[
    year_matches(
        pd.to_numeric(all_df["date"].astype("string").str.extract(r"(\d{4})")[0], errors="coerce"),
        year_range,
    )
]
# With "contaxe grave" no meter is shorter than 2 syllables; 1 is an
# annotation error.
df = all_df[all_df["Metro"].between(2, 18)].copy()
df["Metro"] = df["Metro"].astype(int)

# First and last year of each author's poems (the poem's own date, else the
# volume's: date_options.apply_poem_dates), shown under each chart's title.
author_years = (
    all_df.assign(year=pd.to_numeric(all_df["date"].astype("string").str.extract(r"(\d{4})")[0], errors="coerce"))
    .dropna(subset=["year"])
    .groupby("_author_id")["year"]
    .agg(["min", "max"])
    .astype(int)
)


def year_span(author_id):
    if author_id not in author_years.index:
        return None
    first, last = author_years.loc[author_id]
    return str(first) if first == last else f"{first}–{last}"


# Author ids ("g:" or "s:" and the name), not option numbers: the numbers
# follow verse counts, which change when the corpus does.
SELECTION_KEY = "autores_metros_autoria_ids"
MAX_AUTHORS = 12
DEFAULT_AUTHORS = [
    "Xoán Manuel Pintos",
    "Rosalía de Castro",
    "Eduardo Pondal",
    "Manuel Curros Enríquez",
    "Valentín Lamas Carvajal",
    "Filomena Dato Muruais",
    "Florencio Vaamonde",
    "Juan Barcia Caballero",
    "Avelina Valladares Núñez",
    "Benito Losada Astray",
]
# Most verses first in each corpus, Galician authors first.
author_options = {}
if show_galician:
    author_options.update(
        {f"g:{author}": author for author in st.session_state["option_map"].values()}
    )
if show_spanish:
    spanish_authors = (
        all_df.loc[all_df["_language"].eq("Castelán"), "Autor"].dropna().astype(str)
        .value_counts().index
    )
    author_options.update({f"s:{author}": author for author in spanish_authors})
if SELECTION_KEY not in st.session_state:
    st.session_state[SELECTION_KEY] = [
        f"g:{author}" for author in DEFAULT_AUTHORS if f"g:{author}" in author_options
    ]
else:
    # The authors of an unchecked corpus leave the selection.
    st.session_state[SELECTION_KEY] = [
        author_id for author_id in st.session_state[SELECTION_KEY]
        if author_id in author_options
    ]


def move_author(author_id, step):
    """Move an author one place earlier (-1) or later (+1) in the selection.

    The charts follow the selection order, so this also reorders the
    multiselect chips. Runs as a callback, before the widget is rebuilt.
    """
    selection = list(st.session_state[SELECTION_KEY])
    i = selection.index(author_id)
    j = i + step
    if 0 <= j < len(selection):
        selection[i], selection[j] = selection[j], selection[i]
        st.session_state[SELECTION_KEY] = selection


def move_author_to_end(author_id, first):
    """Move an author to the start (first) or the end of the selection, so
    that two charts can be brought side by side (each in turn to the
    start). Runs as a callback, as move_author."""
    selection = [other for other in st.session_state[SELECTION_KEY] if other != author_id]
    st.session_state[SELECTION_KEY] = (
        [author_id, *selection] if first else [*selection, author_id]
    )


if not author_options:
    st.info(tr("Selecciona polo menos unha lingua."))
    st.stop()
selected_authors = st.multiselect(
    tr("Selecciona autores/as"),
    options=list(author_options),
    # A page lambda would keep this page's frames alive in widget state.
    format_func=author_options.__getitem__,
    key=SELECTION_KEY,
    max_selections=MAX_AUTHORS,
    label_visibility="collapsed",
)
# Spanish authors' chips in the Spanish corpus's color, as their charts.
if chip_css := spanish_chip_css(
    SELECTION_KEY,
    [author_id.startswith("s:") for author_id in selected_authors],
    SPANISH_COLOR,
):
    st.html(chip_css)
selected_author_names = [author_options[i] for i in selected_authors]


authors_for_distribution = selected_author_names[:MAX_AUTHORS]
author_ids_for_distribution = selected_authors[:MAX_AUTHORS]

if not authors_for_distribution:
    st.info(tr("Selecciona polo menos un autor para ver a distribución."))
else:
    meter_values = list(range(2, 19))
    meter_labels = [str(meter) for meter in meter_values]
    selected_author_meters = []

    for row_start in range(0, len(authors_for_distribution), 2):
        columns = st.columns(2, gap="small")

        row_authors = zip(
            author_ids_for_distribution[row_start : row_start + 2],
            authors_for_distribution[row_start : row_start + 2],
        )
        for column, (author_id, author) in zip(columns, row_authors):
            author_rows = df[df["_author_id"].eq(author_id)].dropna(subset=["Metro"])
            # The poems behind the chart's lines (same key as same_poem_rows).
            author_poems = len(author_rows.drop_duplicates(list(POEM_KEY_COLUMNS)))
            distribution = (
                author_rows
                .groupby("Metro", as_index=False)
                .size()
                .rename(columns={"size": "Versos"})
                .sort_values("Metro")
            )
            distribution["Metro"] = distribution["Metro"].astype(int)
            distribution = (
                pd.DataFrame({"Metro": meter_values})
                .merge(distribution, on="Metro", how="left")
                .fillna({"Versos": 0})
            )
            distribution["Versos"] = distribution["Versos"].astype(int)
            total_versos = distribution["Versos"].sum()
            distribution["Porcentaxe"] = (
                distribution["Versos"] / total_versos if total_versos else 0
            )
            distribution["Metro"] = distribution["Metro"].astype(str)

            bars = (
                alt.Chart(distribution)
                # Spanish authors in the Spanish corpus's color (as
                # elsewhere in the app), Galician ones in the theme's.
                .mark_bar(**(
                    {"color": SPANISH_COLOR} if author_id.startswith("s:") else {}
                ))
                .encode(
                    x=alt.X(
                        "Metro:N",
                        title=tr("Metro"),
                        sort=meter_labels,
                        scale=alt.Scale(domain=meter_labels),
                        axis=alt.Axis(
                            values=meter_labels,
                            labelAngle=0,
                            labelOverlap=False,
                        ),
                    ),
                    y=alt.Y(
                        "Porcentaxe:Q",
                        title=tr("Porcentaxe"),
                        axis=alt.Axis(format="%"),
                    ),
                    tooltip=[
                        alt.Tooltip("Metro:O", title=tr("Metro")),
                        alt.Tooltip("Versos:Q", title=tr("Versos")),
                        alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1%"),
                    ],
                )
            )
            labels = (
                alt.Chart(distribution[distribution["Versos"] > 0])
                .mark_text(
                    angle=300,
                    align="left",
                    baseline="middle",
                    dx=3,
                    dy=-5,
                    fontSize=10,
                    color="#83858c",
                )
                .encode(
                    x=alt.X(
                        "Metro:N",
                        sort=meter_labels,
                        scale=alt.Scale(domain=meter_labels),
                    ),
                    y=alt.Y("Porcentaxe:Q"),
                    text=alt.Text("Versos:Q"),
                )
            )
            meter_selection = alt.selection_point(
                name="metro_seleccionado",
                fields=["Metro"],
                toggle=True,
            )
            chart = (bars + labels).add_params(meter_selection).properties(height=240)

            with column:
                reset_key = f"reiniciar_metros_autoria_{author_id}"
                generation_key = f"xeracion_metros_autoria_{author_id}"
                header = st.container(
                    horizontal=True,
                    horizontal_alignment="left",
                    vertical_alignment="center",
                    gap="small",
                )
                with header:
                    st.markdown(f"**{author}**")
                    if st.button(
                        "×",
                        key=reset_key,
                        help=tr("Limpar selección"),
                    ):
                        st.session_state[generation_key] = (
                            st.session_state.get(generation_key, 0) + 1
                        )
                    position = author_ids_for_distribution.index(author_id)
                    if position > 0:
                        st.button(
                            "«",
                            key=f"mover_metros_autoria_principio_{author_id}",
                            help=tr("Mover ao principio"),
                            on_click=move_author_to_end,
                            args=(author_id, True),
                        )
                        st.button(
                            "←",
                            key=f"mover_metros_autoria_antes_{author_id}",
                            help=tr("Mover antes"),
                            on_click=move_author,
                            args=(author_id, -1),
                        )
                    if position < len(author_ids_for_distribution) - 1:
                        st.button(
                            "→",
                            key=f"mover_metros_autoria_despois_{author_id}",
                            help=tr("Mover despois"),
                            on_click=move_author,
                            args=(author_id, 1),
                        )
                        st.button(
                            "»",
                            key=f"mover_metros_autoria_final_{author_id}",
                            help=tr("Mover ao final"),
                            on_click=move_author_to_end,
                            args=(author_id, False),
                        )
                # Dates, poems and lines under the author's name; the counts
                # are those of the chart (meters 2-18).
                span = year_span(author_id)
                facts = [tr("Datas dos poemas: {years}").format(years=span)] if span else []
                facts += [
                    tr("Poemas: {n}").format(n=format_count(author_poems)),
                    tr("Versos: {n}").format(n=format_count(total_versos)),
                ]
                st.html(
                    '<p style="color:#83858c;font-size:0.85rem;'
                    'margin:-0.6rem 0 0;">'
                    + " · ".join(facts)
                    + "</p>"
                )
                generation = st.session_state.get(generation_key, 0)
                chart_event = st.altair_chart(
                    chart,
                    width="stretch",
                    key=(
                        f"distribucion_metros_autoria_{author_id}_{generation}"
                    ),
                    on_select="rerun",
                    selection_mode="metro_seleccionado",
                )

            selected_meters = [
                int(item["Metro"])
                for item in chart_event.selection.get("metro_seleccionado", [])
                if "Metro" in item
            ]
            if selected_meters:
                selected_author_meters.append((author_id, author, selected_meters))

    if selected_author_meters:
        table_df = pd.concat([
            df[df["_author_id"].eq(author_id) & df["Metro"].isin(meters)]
            for author_id, _, meters in selected_author_meters
        ]).copy()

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
            "Sil",
            "Texto",
        ]

        row_filter = st.text_input(
            tr("Filtrar filas"),
            placeholder=tr("Para filtrar filas, introduce un termo"),
            label_visibility="collapsed",
            key="meter_author_row_filter",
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

        selections = "; ".join(
            f"{author}: {', '.join(str(meter) for meter in sorted(meters))}"
            for _, author, meters in selected_author_meters
        )
        st.caption(f"{tr('Selección:')} {selections}")
        page_df, page = table_page(table_df, "author_verse_table")
        shown_df = reveal(page_df[table_columns], ["Texto"])
        shown_df = shown_df.assign(
        Data=shown_dates(shown_df["Data"]), Autoría=shown_df["Autoría"].map(tr_value)
    )
        table_event = st.dataframe(
            shown_df,
            width="stretch",
            hide_index=True,
            key=f"listing_author_verses_{page}",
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
            if selected_verse["verse_text"] == RESTRICTED:
                st.info(
                    tr(
                        "O texto está restrinxido; móstranse os metadatos e as "
                        "anotacións."
                    )
                )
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
                f"{tr('Poema {x}').format(x=selected_verse['poem_id'])} · "
                f"{selected_verse['book_title']}"
            )
            # As in acentos: the view starts two verses before the selected one.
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
                        key=f"meters_author_full_poem_{selected_index}",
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
            with st.container(key=f"poem_meters_author_{selected_index}"):
                st.dataframe(
                    poem_style,
                    width="stretch",
                    hide_index=True,
                    height=min(600, 38 + 35 * len(poem_df)),
                    column_config=translated_column_config(poem_columns, {
                        "Est": st.column_config.NumberColumn(width="small"),
                        "Ver": st.column_config.NumberColumn(width="small"),
                        "Texto": st.column_config.TextColumn(width="large"),
                        "Metro": st.column_config.NumberColumn(
                            width="small",
                            format="%d",
                        ),
                        "Padrón": st.column_config.TextColumn(width="small"),
                        "Encabalgamento": st.column_config.NumberColumn(
                            width="small",
                            format="%d",
                            alignment="right",
                        ),
                    }),
                )
