from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from corpus_io import (
    add_poem_display_columns, correct_galician_corpus, galician_corpus_path, read_corpus,
    same_poem_rows,
)
from cancionero_option import drop_cancionero, exclude_cancionero
from date_options import apply_poem_dates, exclude_estimated, shown_dates
from language_options import LANGUAGE_COLUMN, exclude_foreign, gray_foreign_text, is_foreign
from rhyme_search import poem_from_context
from period_charts import (
    DECADES, WINDOW_YEARS, YEARS, add_period_columns, author_counts, author_ticks,
    cell_value_layer, format_count, language_label_expr, period_axis, period_counts, period_label_layer,
    period_tooltips, side_label,
)
from i18n import LOADING, N_, ntr, tr, tr_value, translated_column_config
from section_tabs import METER_PAGES, page_tabs
from spanish_meters import PAGE_COLUMNS, load_spanish_data
from spanish_availability import spanish_missing_help, spanish_widget_args
from table_pages import table_page
from tilg_access import reveal
from url_state import link_tabs, restore_from_url, show_in_url


GALICIAN_DATA = galician_corpus_path(Path(__file__).resolve().parent.parent)
SPANISH_DATA = Path(__file__).resolve().parent.parent / "data" / "all-poesias-enj-04.with_basewwm_preds.tsv.gz"
COLORS = {"Galego": "#1b9e77", "Castelán": "#C43A6B"}
# Single-hue sequential ramps (pale tint -> language colour -> deep shade).
HEATMAP_RAMPS = {
    "Galego": ["#eef8f4", "#1b9e77", "#0b4a37"],
    "Castelán": ["#fbeef3", "#C43A6B", "#5e1532"],
}
NO_DATA_COLOR = "#eceef1"
# Diverging scale for Galician minus Spanish: Spanish pink below zero, a neutral
# light gray at zero and Galician green above it.
CONTRAST_RAMP = ["#5e1532", "#C43A6B", "#f3f3f5", "#1b9e77", "#0b4a37"]
# Pale language tints for the mirrored author bars of the contrast heatmap.
CONTRAST_BAR_COLORS = {"Galego": "#7fc7aa", "Castelán": "#e597b3"}
# Darker than the scale's neutral midpoint, so that "no data" never reads as "no difference".
CONTRAST_NO_DATA_COLOR = "#d5d8dd"
AUTHOR_COLUMNS = {"Galego": "author_fullname", "Castelán": "author"}
# A pale blue, as elsewhere in the interface: visible, but quieter than the heatmap.
AUTHOR_BAR_COLOR = "#6aaee8"
# Meters and author bars share one numeric vertical scale, so that a single
# chart keeps both aligned and stretches to its column: meter m fills
# m +/- METER_HALF_HEIGHT, and the bars rise from AUTHOR_BASE by up to AUTHOR_HEIGHT.
METER_HALF_HEIGHT = 0.42
AUTHOR_BASE = -4.0
AUTHOR_HEIGHT = 3.6
# In Streamlit the height includes the chart title and the axes.
HEATMAP_HEIGHT = 545
METERS = list(range(2, 15))
METER_LABELS = [str(meter) for meter in METERS]
# Midway between the lowest meter row and the top of the author bars.
DECADE_LABEL_ROW = (METERS[0] - METER_HALF_HEIGHT + AUTHOR_BASE + AUTHOR_HEIGHT) / 2
# In decade mode, cells write their percentage from this value up.
DECADE_LABEL_MIN = 5
DECADE_TOGGLE_KEY = "metros_evolucion_decades"
# URL values of the tabs (?tab=...); the first tab is the default and stays out of the URL.
TAB_SLUGS = {"mapa-de-calor": N_("Mapa de calor"), "contraste": N_("Contraste"), "columnas": N_("Columnas")}
# Columns that correct_galician_corpus reads or fixes.
GALICIAN_CORRECTION_COLUMNS = [
    "author_fullname", "author_firstname", "author_lastname", "book_title", "wikidata_key",
]
# Name of the click selection of every chart (heatmap cells, decade bars).
SELECTION = "meter_cells"
# Bumped by the clear button: new chart keys discard the charts' selections.
GENERATION_KEY = "metros_evolucion_generation"
RESTRICTED = "[restrinxido]"
# Tooltip title of each language's author bars in the contrast heatmap.
AUTHOR_BAR_TITLES = {"Galego": N_("Autorías (galego)"), "Castelán": N_("Autorías (castelán)")}
# Column names shown translated (translated_column_config).
SHOWN_COLUMNS = [
    N_("Lingua"), N_("Autoría"), N_("Obra"), N_("Título"), N_("Data"), N_("Est"),
    N_("Ver"), N_("Sil"), N_("Texto"), N_("Metro"), N_("Padrón"), N_("Encabalgamento"),
]


@st.cache_data(show_spinner=LOADING)
def yearly_line_counts(
    path: str, modified_ns: int, syllable_column: str, galician: bool, exclude: bool = True, exclude_foreign_verses: bool = True,
    exclude_cancionero_rows: bool = False,
) -> pd.DataFrame:
    """Lines per year, meter and author (Galician: by the poem's date, without
    estimated dates when ``exclude``, the "Excluír datas estimadas" option,
    without other-language verses when ``exclude_foreign_verses``, and
    without Pérez Ballesteros' Cancionero when ``exclude_cancionero_rows``).

    modified_ns (the file's modification time) is only part of the cache key:
    a data file copied in by hand is read again without restarting the app."""
    del modified_ns
    author_column = AUTHOR_COLUMNS["Galego" if galician else "Castelán"]
    columns = ["date", syllable_column, author_column]
    columns += [column for column in GALICIAN_CORRECTION_COLUMNS if galician and column not in columns]
    if galician:
        header = pd.read_csv(path, sep="\t", nrows=0).columns
        columns += [column for column in ("poem_date", "date_basis", LANGUAGE_COLUMN) if column in header]
    lines = read_corpus(path, sep="\t", usecols=columns)
    if galician:
        # Count the corpus as the rest of the app shows it.
        lines = apply_poem_dates(correct_galician_corpus(lines), exclude=exclude)
        lines = drop_cancionero(lines, exclude=exclude_cancionero_rows)
    years = pd.to_numeric(
        lines["date"].astype(str).str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    )
    syllables = pd.to_numeric(lines[syllable_column], errors="coerce")
    if galician and exclude_foreign_verses:
        syllables = syllables.mask(is_foreign(lines))
    valid = years.between(1800, 1899) & syllables.notna() & syllables.lt(15)
    lines = pd.DataFrame({
        "Ano": years[valid].astype(int),
        "Sílabas": syllables[valid].astype(int),
        "Autoría": lines.loc[valid, author_column].astype(str),
    })
    return lines.groupby(["Ano", "Sílabas", "Autoría"]).size().rename("Versos").reset_index()


def meter_counts(path: str, syllable_column: str, galician: bool) -> pd.DataFrame:
    yearly = yearly_line_counts(path, Path(path).stat().st_mtime_ns, syllable_column, galician, exclude_estimated(st.session_state), exclude_foreign(st.session_state), exclude_cancionero(st.session_state))
    return (
        yearly.assign(Década=yearly["Ano"] // 10 * 10)
        .groupby(["Década", "Sílabas"])["Versos"].sum()
        .reset_index()
    )


def meter_shares(yearly: pd.DataFrame, by_decade: bool) -> pd.DataFrame:
    """Share of each meter among all verses of each period."""
    window = period_counts(yearly, "Sílabas", by_decade)
    totals = window.sum(axis=1)
    window = window.reindex(columns=METERS, fill_value=0)
    shares = window.div(totals.replace(0, float("nan")), axis=0) * 100
    rows = (
        window.stack().rename("Versos").to_frame()
        .join(shares.stack().rename("Porcentaxe"))
        .reset_index()
    )
    rows["Total versos"] = rows["Ano"].map(totals).astype(int)
    rows["Versos"] = rows["Versos"].astype(int)
    rows["Abaixo"] = rows["Sílabas"] - METER_HALF_HEIGHT
    rows["Arriba"] = rows["Sílabas"] + METER_HALF_HEIGHT
    rows["Sílabas"] = rows["Sílabas"].astype(str)
    return add_period_columns(rows, by_decade)


def meter_contrast(galician: pd.DataFrame, spanish: pd.DataFrame) -> pd.DataFrame:
    """Galician minus Spanish share of each meter per period, in percentage points.

    The difference is missing where either language has no verses in the period.
    """
    keys = ["Ano", "Sílabas"]
    rows = galician.drop(columns=["Versos"]).rename(
        columns={"Porcentaxe": "Galego", "Total versos": "Versos galego"}
    ).merge(
        spanish[keys + ["Porcentaxe", "Total versos"]].rename(
            columns={"Porcentaxe": "Castelán", "Total versos": "Versos castelán"}
        ),
        on=keys,
    )
    missing_galician = rows["Versos galego"].eq(0)
    missing_spanish = rows["Versos castelán"].eq(0)
    rows["Diferenza"] = (rows["Galego"] - rows["Castelán"]).where(
        ~missing_galician & ~missing_spanish
    )
    rows["Estado"] = ""
    # Shown in the tooltip (not cached: translated per session).
    rows.loc[missing_spanish, "Estado"] = tr("Sen versos en castelán")
    rows.loc[missing_galician, "Estado"] = tr("Sen versos en galego")
    return rows


def meter_axis(tick_positions: list[float], author_count_expr: str) -> alt.Y:
    """The shared vertical axis: meter rows above, the author bar band below.

    author_count_expr turns an axis position in the bar band into an author count.
    """
    y_domain = [AUTHOR_BASE - 0.1, METERS[-1] + 0.5]
    y_scale = alt.Scale(domain=y_domain, nice=False, zero=False)
    # Centre the axis title on the meter rows, not on the whole axis, which
    # also spans the author bars: pixel y of the middle meter from the top.
    meters_middle = (METERS[0] + METERS[-1]) / 2
    title_y = HEATMAP_HEIGHT * (y_domain[1] - meters_middle) / (y_domain[1] - y_domain[0])
    return alt.Y(
        "Abaixo:Q",
        scale=y_scale,
        title=tr("Sílabas métricas"),
        axis=alt.Axis(
            values=METERS + tick_positions,
            # Meter rows show the meter; positions in the bar band show author counts.
            labelExpr=(
                f"datum.value > 1 ? format(datum.value, 'd') : format(round("
                f"{author_count_expr}), 'd')"
            ),
            labelOverlap=False,
            ticks=False,
            domain=False,
            grid=False,
            titleY=title_y,
        ),
    )


def meter_heatmap(
    data: pd.DataFrame,
    authors: pd.DataFrame,
    language: str,
    max_percentage: float,
    max_authors: int,
    by_decade: bool,
    title: str,
) -> alt.LayerChart:
    """Periods across, meters up (longest on top), each period's share of verses as colour.

    A click on a cell selects its period and meter (SELECTION).

    Periods are years (each with a centred window) or decades; by decade, cells
    also write their percentage. Bars below show how many authors the lines
    of each period come from.
    """
    max_authors = max(1, max_authors)
    x, label_positions, label_suffix = period_axis(by_decade)
    ticks = author_ticks(max_authors)
    tick_positions = [AUTHOR_BASE + AUTHOR_HEIGHT * tick / max_authors for tick in ticks]
    y = meter_axis(
        tick_positions, f"(datum.value - ({AUTHOR_BASE})) / {AUTHOR_HEIGHT} * {max_authors}"
    )
    tooltips, total_title = period_tooltips(by_decade)
    base = alt.Chart(data).encode(
        x=x,
        x2="Fin:Q",
        y=y,
        y2="Arriba:Q",
        tooltip=tooltips + [
            alt.Tooltip("Sílabas:N", title=tr("Sílabas")),
            alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1f"),
            alt.Tooltip("Versos:Q", title=tr("Versos"), format=","),
            alt.Tooltip("Total versos:Q", title=total_title, format=","),
        ],
    )
    # Decade cells are wide enough for a white gap between them.
    cell = {"stroke": "white", "strokeWidth": 1.5} if by_decade else {}
    no_data = base.transform_filter(alt.datum["Total versos"] == 0).mark_rect(
        color=NO_DATA_COLOR, **cell
    )
    selection = cell_selection()
    cells = base.transform_filter(alt.datum["Total versos"] > 0).mark_rect(
        cursor="pointer", **cell
    ).encode(
        **selected_outline(selection, by_decade),
        color=alt.Color(
            "Porcentaxe:Q",
            scale=alt.Scale(domain=[0, max_percentage], range=HEATMAP_RAMPS[language]),
            legend=alt.Legend(title="%", orient="right", gradientLength=200),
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
            alt.Tooltip("Total versos:Q", title=total_title, format=","),
        ],
    )
    layers = [
        no_data,
        cells,
        bars,
        period_label_layer(x, y, label_positions, label_suffix, DECADE_LABEL_ROW),
        side_label(x, y, "Autorías", AUTHOR_BASE + AUTHOR_HEIGHT / 2),
    ]
    if by_decade:
        layers.append(cell_value_layer(
            data, x, y, "Porcentaxe", ".0f",
            shown=alt.datum.Porcentaxe >= DECADE_LABEL_MIN,
            dark=alt.datum.Porcentaxe > max_percentage * 0.45,
        ))
    # A chart title rather than a line of text above the chart saves vertical space.
    return alt.layer(*layers).properties(
        height=HEATMAP_HEIGHT,
        title=alt.Title(title, anchor="start", fontSize=14, fontWeight=600),
    )


def contrast_heatmap(
    data: pd.DataFrame,
    authors: dict[str, pd.DataFrame],
    max_difference: float,
    max_authors: int,
    by_decade: bool,
    title: str,
) -> alt.LayerChart:
    """Periods across, meters up, Galician minus Spanish share of each meter as colour.

    Mirrored bars below show how many authors each language's lines come from:
    Galician upwards, Spanish downwards from the middle of the bar band.
    A click on a cell selects its period and meter (SELECTION).
    """
    max_authors = max(1, max_authors)
    max_difference = max(1, max_difference)
    x, label_positions, label_suffix = period_axis(by_decade)
    middle = AUTHOR_BASE + AUTHOR_HEIGHT / 2
    half = AUTHOR_HEIGHT / 2
    # One tick per side keeps the narrow half-bands legible.
    top_tick = author_ticks(max_authors)[-1:] or [max_authors]
    tick_positions = [middle + side * half * top_tick[0] / max_authors for side in (1, -1)]
    y = meter_axis(tick_positions, f"abs(datum.value - ({middle})) / {half} * {max_authors}")
    tooltips, total_title = period_tooltips(by_decade)
    base = alt.Chart(data).encode(
        x=x,
        x2="Fin:Q",
        y=y,
        y2="Arriba:Q",
        tooltip=tooltips + [
            alt.Tooltip("Sílabas:N", title=tr("Sílabas")),
            alt.Tooltip("Galego:Q", title=tr("Galego (%)"), format=".1f"),
            alt.Tooltip("Castelán:Q", title=tr("Castelán (%)"), format=".1f"),
            alt.Tooltip("Diferenza:Q", title=tr("Diferenza (puntos)"), format="+.1f"),
            alt.Tooltip("Estado:N", title=" "),
        ],
    )
    # Decade cells are wide enough for a white gap between them.
    cell = {"stroke": "white", "strokeWidth": 1.5} if by_decade else {}
    no_data = base.transform_filter("!isValid(datum.Diferenza)").mark_rect(
        color=CONTRAST_NO_DATA_COLOR, **cell
    )
    selection = cell_selection()
    cells = base.transform_filter("isValid(datum.Diferenza)").mark_rect(
        cursor="pointer", **cell
    ).encode(
        **selected_outline(selection, by_decade),
        color=alt.Color(
            "Diferenza:Q",
            scale=alt.Scale(
                domain=[-max_difference, -max_difference / 2, 0, max_difference / 2, max_difference],
                range=CONTRAST_RAMP,
                # The default interpolation passes through blue and lilac on its way to gray.
                interpolate="rgb",
            ),
            legend=alt.Legend(
                # Two lines keep the legend column narrow, especially on phones.
                title=[tr("Diferenza"), tr("(puntos)")],
                orient="right",
                gradientLength=200,
                labelExpr="datum.value > 0 ? '+' + datum.label : datum.label",
            ),
        )
    ).add_params(selection)
    bar_layers = []
    for language, side in (("Galego", 1), ("Castelán", -1)):
        top = f"{middle} + {half} * datum['Autorías'] / {max_authors}"
        bottom = f"{middle} - {half} * datum['Autorías'] / {max_authors}"
        bar_layers.append(
            alt.Chart(authors[language]).transform_calculate(
                Abaixo=f"{middle}" if side > 0 else bottom,
                Arriba=top if side > 0 else f"{middle}",
            ).mark_rect(color=CONTRAST_BAR_COLORS[language]).encode(
                x=x,
                x2="Fin:Q",
                y=y,
                y2="Arriba:Q",
                tooltip=tooltips + [
                    alt.Tooltip("Autorías:Q", title=tr(AUTHOR_BAR_TITLES[language])),
                    alt.Tooltip("Total versos:Q", title=total_title, format=","),
                ],
            )
        )
    layers = [
        no_data,
        cells,
        *bar_layers,
        period_label_layer(x, y, label_positions, label_suffix, DECADE_LABEL_ROW),
        side_label(x, y, "Autorías", middle),
    ]
    if by_decade:
        layers.append(cell_value_layer(
            data, x, y, "Diferenza", "+.0f",
            shown=f"abs(datum.Diferenza) >= {DECADE_LABEL_MIN}",
            dark=f"abs(datum.Diferenza) > {max_difference * 0.45}",
        ))
    # A chart title rather than a line of text above the chart saves vertical space.
    return alt.layer(*layers).properties(
        height=HEATMAP_HEIGHT,
        title=alt.Title(title, anchor="start", fontSize=14, fontWeight=600),
    )


def cell_selection(fields: tuple[str, ...] = ("Ano", "Sílabas")) -> alt.Parameter:
    """Click selection of heatmap cells or decade bars; another click deselects."""
    return alt.selection_point(name=SELECTION, fields=list(fields), toggle=True)


def selected_outline(selection: alt.Parameter, by_decade: bool) -> dict:
    """Encodings that outline the selected heatmap cells in dark gray."""
    # Unselected cells keep their usual edge: a white gap by decade, none by year.
    other_stroke = "white" if by_decade else None
    other_width = 1.5 if by_decade else 0
    return {
        "stroke": alt.when(selection, empty=False).then(alt.value("#262730")).otherwise(
            alt.value(other_stroke)
        ),
        "strokeWidth": alt.when(selection, empty=False).then(alt.value(2)).otherwise(
            alt.value(other_width)
        ),
    }


def chart_key(name: str, by_decade: bool) -> str:
    """Widget key of a chart: a new generation or view starts it unselected."""
    generation = st.session_state.get(GENERATION_KEY, 0)
    return f"metros_evolucion_{name}_{int(by_decade)}_{generation}"


def selected_points(event) -> list[dict]:
    return list(event.selection.get(SELECTION, [])) if event is not None else []


def period_years(year: int, by_decade: bool) -> tuple[int, int]:
    """First and last year of the verses a heatmap period counts."""
    if by_decade:
        return year, year + 9
    return max(YEARS[0], year - WINDOW_YEARS), min(YEARS[-1], year + WINDOW_YEARS)


def heatmap_choices(
    points: list[dict], languages: list[str], by_decade: bool
) -> list[tuple[str, int, int, int]]:
    """(language, first year, last year, meter) of each selected heatmap cell.

    Clicks on other marks of the chart (author bars, labels) have no meter.
    """
    choices = []
    for point in points:
        if point.get("Ano") is None or point.get("Sílabas") is None:
            continue
        start, end = period_years(int(float(point["Ano"])), by_decade)
        meter = int(float(point["Sílabas"]))
        choices += [(language, start, end, meter) for language in languages]
    return choices


@st.cache_resource(max_entries=4, show_spinner=LOADING)
def listing_rows(language: str, _rows: pd.DataFrame, rows_key: object) -> pd.DataFrame:
    """The verses the charts count, with their year ("_year") and meter ("Sil").

    rows_key identifies _rows (the shared corpus, which pandas can't hash).
    """
    del rows_key
    rows = _rows[[column for column in PAGE_COLUMNS if column in _rows.columns]]
    years = pd.to_numeric(
        rows["date"].astype("string").str.extract(r"(\d{4})", expand=False), errors="coerce"
    )
    meters = pd.to_numeric(rows["gumper_syllables"], errors="coerce")
    counted = years.between(YEARS[0], YEARS[-1]) & meters.notna() & meters.lt(15)
    return rows.loc[counted].assign(
        _year=years[counted].astype(int), Sil=meters[counted].astype(int), _language=language
    )


def corpus_rows(language: str) -> pd.DataFrame:
    """The whole corpus of a language, as the poem table shows it."""
    if language == "Galego":
        return st.session_state["df"]
    return load_spanish_data(str(SPANISH_DATA))


def show_poem(language: str, selected_index: object) -> None:
    """The poem of a listed verse (its index in the language's corpus), with the
    verse highlighted, starting two verses before it unless the toggle shows the
    previous ones (as in acentos)."""
    rows = corpus_rows(language)
    selected_verse = rows.loc[selected_index]
    if selected_verse["verse_text"] == RESTRICTED:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))
    poem_df = rows.loc[same_poem_rows(rows, selected_verse)].copy()
    contextual_poem, omitted_lines = poem_from_context(
        poem_df.assign(row_id=poem_df.index), {selected_index}
    )
    st.caption(f"{tr('Poema {x}').format(x=selected_verse['poem_id'])} · {selected_verse['book_title']}")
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
                key=f"meter_evolution_full_poem_{language}_{selected_index}",
            ):
                poem_df = contextual_poem.drop(columns="row_id")
    poem_df = poem_df.rename(
        columns={
            "stanza_n": "Est",
            "verse_n": "Ver",
            "verse_text": "Texto",
            "gumper_syllables": "Metro",
            "gumper_pattern1": "Padrón",
            "enj": "Encabalgamento",
        }
    )
    poem_df["Metro"] = pd.to_numeric(poem_df["Metro"], errors="coerce").round().astype("Int64")
    poem_df["Encabalgamento"] = (
        pd.to_numeric(poem_df["Encabalgamento"], errors="coerce").round().astype("Int64")
    )
    poem_columns = ["Est", "Ver", "Texto", "Metro", "Padrón", "Encabalgamento"]
    if language != "Galego":
        # The Spanish corpus has no stanza numbers.
        poem_columns.remove("Est")
    poem_style = reveal(poem_df[poem_columns], ["Texto"]).style.apply(
        lambda row: (
            ["background-color: rgba(34, 211, 238, 0.30)"] * len(row)
            if row.name == selected_index
            else [""] * len(row)
        ),
        axis=1,
    )
    poem_style = gray_foreign_text(poem_style, is_foreign(poem_df))
    with st.container(key=f"poem_meters_evolution_{language}_{selected_index}"):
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
                    width="small", format="%d", alignment="right"
                ),
            }),
        )


def show_verse_listing(choices: list[tuple[str, int, int, int]]) -> None:
    """The verses of the selected cells or bars, and the poem of a clicked verse."""
    if not choices:
        return
    choices = sorted(set(choices), key=lambda choice: (choice[0] != "Galego", *choice[1:]))
    parts = []
    for language in dict.fromkeys(language for language, *_ in choices):
        rows = corpus_rows(language)
        # The shared corpora are cached objects: a new one (other options,
        # updated file) has another identity.
        counted = listing_rows(language, rows, (id(rows), len(rows)))
        chosen = pd.Series(False, index=counted.index)
        for chosen_language, start, end, meter in choices:
            if chosen_language == language:
                chosen |= counted["_year"].between(start, end) & counted["Sil"].eq(meter)
        parts.append(counted.loc[chosen].sort_values("_year", kind="stable"))
    table_df = pd.concat(parts).rename_axis("_source_index").reset_index()
    table_df["Texto"] = table_df["verse_text"]
    table_df = add_poem_display_columns(table_df)
    table_df = table_df.rename(
        columns={
            "_language": "Lingua",
            "author_fullname": "Autoría",
            "book_title": "Obra",
            "date": "Data",
            "stanza_n": "Est",
            "verse_n": "Ver",
        }
    )
    table_df["Data"] = table_df["Data"].astype("string")
    table_df["ID"] = table_df["ID"].astype("string").str.replace(r"\.$", "", regex=True)
    table_df["Est"] = pd.to_numeric(table_df["Est"], errors="coerce").astype("Int64")
    table_columns = ["Autoría", "Obra", "Título", "Data", "ID", "Est", "Ver", "Sil", "Texto"]
    if table_df["Est"].isna().all():
        # The Spanish corpus has no stanza numbers.
        table_columns.remove("Est")
    if table_df["Lingua"].nunique() > 1:
        table_columns.insert(0, "Lingua")

    st.html('<div id="meter-evolution-detail"></div>')
    summary = "; ".join(
        tr("{language} · {meter} sílabas · {years}").format(
            language=tr_value(language),
            meter=meter,
            years=f"{start}–{end}" if start != end else str(start),
        )
        for language, start, end, meter in choices
    )
    verse_count = ntr("{n} verso", "{n} versos", len(table_df)).format(
        n=format_count(len(table_df))
    )
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.caption(
            f"{tr('Selección:')} {summary} · {verse_count}",
            width="content",
        )
        if st.button("×", key="clear_meter_evolution_detail", help=tr("Limpar selección")):
            # Altair selections are read-only in Session State; new chart keys
            # discard them.
            st.session_state[GENERATION_KEY] = st.session_state.get(GENERATION_KEY, 0) + 1
            st.rerun()

    row_filter = st.text_input(
        tr("Filtrar filas"),
        placeholder=tr("Para filtrar filas, introduce un termo"),
        label_visibility="collapsed",
        key="meter_evolution_detail_filter",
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

    page_df, page = table_page(table_df, "meter_evolution_table")
    shown_df = reveal(page_df[table_columns], ["Texto"])
    shown_df = shown_df.assign(
        Data=shown_dates(shown_df["Data"]), Autoría=shown_df["Autoría"].map(tr_value)
    )
    if "Lingua" in shown_df.columns:
        # Display only: show_poem reads the Galician value from page_df.
        shown_df = shown_df.assign(Lingua=shown_df["Lingua"].map(tr_value))
    table_event = st.dataframe(
        shown_df,
        width="stretch",
        hide_index=True,
        key=f"listing_meter_evolution_{hash(tuple(choices))}_{page}",
        on_select="rerun",
        selection_mode="single-row",
        column_config=translated_column_config(table_columns, {
            "Lingua": st.column_config.TextColumn(width="small"),
            "Texto": st.column_config.TextColumn(width="large"),
            "Autoría": st.column_config.TextColumn(width="small"),
            "Obra": st.column_config.TextColumn(width="small"),
            "Data": st.column_config.TextColumn(width="small"),
            "ID": st.column_config.TextColumn(width="small", alignment="right"),
            "Est": st.column_config.NumberColumn(width="small"),
            "Ver": st.column_config.NumberColumn(width="small"),
            "Sil": st.column_config.NumberColumn(width="small"),
        }),
    )
    selected_rows = table_event.selection.rows
    if selected_rows:
        selected_verse = page_df.iloc[selected_rows[0]]
        show_poem(selected_verse["Lingua"], selected_verse["_source_index"])


st.html("""
<style>
  [data-testid="stMainBlockContainer"] {
    max-width: none;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
  }
  .st-key-clear_meter_evolution_detail button {
    min-height: 1.25rem;
    height: 1.25rem;
    padding: 0 0.2rem;
    font-size: 0.8rem;
    line-height: 1;
  }
  .st-key-clear_meter_evolution_detail button p {
    margin: 0;
    line-height: 1;
  }
</style>
""")

# Shared links can open a tab and the decade view: ?tab=contraste&decadas=1
# (the tab: link_tabs).
restore_from_url("decadas", DECADE_TOGGLE_KEY, {"1": True})
# Keep the decade choice while the toggle is hidden on the Columnas tab.
if DECADE_TOGGLE_KEY in st.session_state:
    st.session_state[DECADE_TOGGLE_KEY] = st.session_state[DECADE_TOGGLE_KEY]
page_tabs(METER_PAGES, "views/metros_evolucion.py")
# The controls share the title row, as in rimas, to leave the height to the charts.
# Wrapping containers move them under the title when the page is too narrow.
with st.container(
    horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", gap="medium"
):
    st.header(tr("Evolución temporal de metros"), width="content")
    with st.container(
        horizontal=True, vertical_alignment="center", gap="small", width="content"
    ):
        show_galician = st.checkbox(
            tr("Galego"), value=True, width="content", key="metros_evolucion_galician"
        )
        show_spanish = st.checkbox(
            tr("Castelán"), value=SPANISH_DATA.is_file(), width="content",
            key="metros_evolucion_spanish", **spanish_widget_args(SPANISH_DATA.is_file()),
        )
        # Filled once the open tab is known: only the heatmaps have a yearly view.
        decade_control = st.container(width="content")
st.html(
    '<p style="color:#1c83e1;font-size:0.875rem;margin:0.15rem 0 0.75rem;">'
    + tr(
        "Os metros foron definidos con <strong>contaxe grave</strong> (p. ex. un verso cuxa última "
        "sílaba métrica acentuada é a décima é clasificado como de 11 sílabas na interface)."
    )
    + "</p>"
)

sources = []
if show_galician:
    sources.append(("Galego", GALICIAN_DATA, "gumper_syllables"))
if show_spanish:
    sources.append(("Castelán", SPANISH_DATA, "jumper_syllables"))

if not sources:
    st.info(tr("Selecciona polo menos un corpus."))
else:
    unavailable = [name for name, path, _ in sources if not path.is_file()]
    if unavailable:
        st.error(tr("Non se atopou o corpus: {corpora}").format(
            corpora=", ".join(tr_value(name) for name in unavailable)
        ))
        st.stop()

    counts = []
    for name, path, syllable_column in sources:
        source_counts = meter_counts(str(path), syllable_column, name == "Galego")
        source_counts["Corpus"] = name
        counts.append(source_counts)
    counts = pd.concat(counts, ignore_index=True)

    totals = (
        counts.groupby(["Década", "Corpus"])["Versos"]
        .sum()
        .rename("Total versos")
        .reset_index()
    )
    complete = pd.MultiIndex.from_product(
        [DECADES, METERS, [name for name, _, _ in sources]],
        names=["Década", "Sílabas", "Corpus"],
    ).to_frame(index=False)
    chart_data = complete.merge(counts, how="left", on=["Década", "Sílabas", "Corpus"])
    chart_data = chart_data.merge(totals, how="left", on=["Década", "Corpus"])
    chart_data["Versos"] = chart_data["Versos"].fillna(0).astype(int)
    chart_data["Total versos"] = chart_data["Total versos"].fillna(0).astype(int)
    chart_data["Porcentaxe"] = (
        chart_data["Versos"] / chart_data["Total versos"].replace(0, float("nan")) * 100
    ).fillna(0)
    chart_data["Sílabas"] = chart_data["Sílabas"].astype(str)

    tabs = link_tabs(
        "views/metros_evolucion.py", {slug: tr(label) for slug, label in TAB_SLUGS.items()}
    )
    heatmap_tab, contrast_tab, columns_tab = tabs

    by_decade = False
    if heatmap_tab.open or contrast_tab.open:
        with decade_control:
            # Only the heatmaps have a yearly view; Columnas is always by decade.
            # No help icon: the caption under the heatmaps explains each mode.
            by_decade = st.toggle(
                tr("Por décadas"), value=False, key=DECADE_TOGGLE_KEY, width="content"
            )

    # Keep the address bar in step, so copying it links to this view.
    show_in_url("decadas", "1" if by_decade else None)
    # (language, first year, last year, meter) of every selected cell or bar.
    choices = []

    if contrast_tab.open:
        with contrast_tab:
            if not SPANISH_DATA.is_file():
                st.info(spanish_missing_help())
            elif len(sources) < 2:
                st.info(tr("O contraste necesita os dous corpus: activa Galego e Castelán."))
            else:
                yearly = {
                    name: yearly_line_counts(str(path), Path(path).stat().st_mtime_ns, syllable_column, name == "Galego", exclude_estimated(st.session_state), exclude_foreign(st.session_state), exclude_cancionero(st.session_state))
                    for name, path, syllable_column in sources
                }
                contrast = meter_contrast(
                    meter_shares(yearly["Galego"], by_decade),
                    meter_shares(yearly["Castelán"], by_decade),
                )
                authors = {name: author_counts(rows, by_decade) for name, rows in yearly.items()}
                event = st.altair_chart(
                    contrast_heatmap(
                        contrast,
                        authors,
                        float(contrast["Diferenza"].abs().max()),
                        int(max(rows["Autorías"].max() for rows in authors.values())),
                        by_decade,
                        tr(
                            "Galego − Castelán (verde: o metro pesa máis en galego; "
                            "rosa: pesa máis en castelán)"
                        ),
                    ),
                    width="stretch",
                    key=chart_key("contrast", by_decade),
                    on_select="rerun",
                    selection_mode=SELECTION,
                )
                # A cell compares both languages: list the verses of both.
                choices += heatmap_choices(
                    selected_points(event), ["Galego", "Castelán"], by_decade
                )
                if by_decade:
                    st.caption(tr(
                        "Cada columna agrupa os versos dunha década. A cor indica a diferenza, "
                        "en puntos porcentuais, entre a porcentaxe que representa cada metro en "
                        "galego e en castelán. O número indícaa a partir de {minimum} puntos. "
                        "En gris, períodos sen versos nalgunha das linguas. As barras inferiores "
                        "indican de cantas autorías proceden os versos de cada lingua: galego "
                        "cara arriba, castelán cara abaixo."
                    ).format(minimum=DECADE_LABEL_MIN))
                else:
                    st.caption(tr(
                        "Cada ano conta os versos publicados entre {window} anos antes e "
                        "{window} anos despois. A cor indica a diferenza, en puntos porcentuais, "
                        "entre a porcentaxe que representa cada metro en galego e en castelán. "
                        "En gris, períodos sen versos nalgunha das linguas. As barras inferiores "
                        "indican de cantas autorías proceden os versos de cada lingua: galego "
                        "cara arriba, castelán cara abaixo."
                    ).format(window=WINDOW_YEARS))

    if heatmap_tab.open:
        with heatmap_tab:
            yearly = {
                name: yearly_line_counts(str(path), Path(path).stat().st_mtime_ns, syllable_column, name == "Galego", exclude_estimated(st.session_state), exclude_foreign(st.session_state), exclude_cancionero(st.session_state))
                for name, path, syllable_column in sources
            }
            shares = {name: meter_shares(rows, by_decade) for name, rows in yearly.items()}
            authors = {name: author_counts(rows, by_decade) for name, rows in yearly.items()}
            # Shared scales keep intensities comparable across languages.
            max_heatmap = max(1, max(rows["Porcentaxe"].max() for rows in shares.values()))
            max_authors = int(max(rows["Autorías"].max() for rows in authors.values()))
            heatmap_columns = st.columns(len(sources), gap="medium")
            for column, (name, _, _) in zip(heatmap_columns, sources):
                language_totals = totals[totals["Corpus"].eq(name)]["Total versos"].sum()
                with column:
                    event = st.altair_chart(
                        meter_heatmap(
                            shares[name], authors[name], name, max_heatmap, max_authors,
                            by_decade,
                            ntr(
                                "{language} ({n} verso)", "{language} ({n} versos)",
                                int(language_totals),
                            ).format(
                                language=tr_value(name),
                                n=format_count(language_totals),
                            ),
                        ),
                        width="stretch",
                        key=chart_key(f"heatmap_{name}", by_decade),
                        on_select="rerun",
                        selection_mode=SELECTION,
                    )
                choices += heatmap_choices(selected_points(event), [name], by_decade)
            if by_decade:
                st.caption(tr(
                    "Cada columna agrupa os versos dunha década. A cor e o número indican "
                    "a porcentaxe que representa cada metro sobre eses versos (o número, "
                    "a partir do {minimum} %). En gris, décadas sen versos. "
                    "As barras inferiores indican de cantas autorías proceden eses versos."
                ).format(minimum=DECADE_LABEL_MIN))
            else:
                st.caption(tr(
                    "Cada ano conta os versos publicados entre {window} anos antes e "
                    "{window} anos despois. A cor indica a porcentaxe que representa "
                    "cada metro sobre eses versos. En gris, anos sen versos nese intervalo. "
                    "As barras inferiores indican de cantas autorías proceden eses versos."
                ).format(window=WINDOW_YEARS))

    if columns_tab.open:
        with columns_tab:
            max_percentage = max(1, chart_data["Porcentaxe"].max() * 1.05)
            for row_start in range(0, len(DECADES), 2):
                columns = st.columns(2, gap="small")
                for column_index, (column, decade) in enumerate(
                    zip(columns, DECADES[row_start : row_start + 2])
                ):
                    # The tooltip's language label; the selection reads "Corpus".
                    subset = chart_data[chart_data["Década"].eq(decade)].assign(
                        _corpus_label=lambda rows: rows["Corpus"].map(tr_value)
                    )
                    decade_totals = totals[totals["Década"].eq(decade)].set_index("Corpus")["Total versos"]
                    counts_label = "; ".join(
                        f"{tr_value(name)}: {format_count(decade_totals.get(name, 0))}"
                        for name, _, _ in sources
                    )
                    bar_selection = cell_selection(("Sílabas", "Corpus"))
                    chart = (
                        alt.Chart(subset)
                        .mark_bar(cursor="pointer")
                        .encode(
                            x=alt.X(
                                "Sílabas:N",
                                sort=METER_LABELS,
                                scale=alt.Scale(domain=METER_LABELS),
                                axis=alt.Axis(
                                    values=METER_LABELS,
                                    labelAngle=0,
                                    labelOverlap=False,
                                    ticks=True,
                                    tickBand="center",
                                    tickSize=3,
                                    tickColor="#83858c",
                                    labelPadding=1,
                                ),
                                title=tr("Sílabas métricas"),
                            ),
                            xOffset=alt.XOffset("Corpus:N", sort=[name for name, _, _ in sources]),
                            y=alt.Y("Porcentaxe:Q", scale=alt.Scale(domain=[0, max_percentage]), title=tr("Porcentaxe (%)")),
                            color=alt.Color(
                                "Corpus:N",
                                title=None,
                                legend=(
                                    alt.Legend(orient="right", labelExpr=language_label_expr())
                                    if column_index == 1
                                    else alt.Legend(
                                        orient="right",
                                        labelColor="transparent",
                                        symbolOpacity=0,
                                    )
                                ),
                                scale=alt.Scale(domain=list(COLORS), range=list(COLORS.values())),
                            ),
                            opacity=alt.when(bar_selection).then(alt.value(1.0)).otherwise(
                                alt.value(0.35)
                            ),
                            tooltip=[
                                alt.Tooltip("_corpus_label:N", title=tr("Corpus")),
                                alt.Tooltip("Sílabas:N", title=tr("Sílabas")),
                                alt.Tooltip("Versos:Q", title=tr("Versos")),
                                alt.Tooltip("Total versos:Q", title=tr("Total versos")),
                                alt.Tooltip("Porcentaxe:Q", title=tr("Porcentaxe"), format=".1f"),
                            ],
                        )
                        .add_params(bar_selection)
                        .properties(height=230)
                    )
                    with column:
                        # 14px, as the labels of the controls.
                        st.html(
                            '<p style="font-size:0.875rem;margin:0;">'
                            f"<b>{decade}s</b> "
                            '<span style="color:rgba(44,44,44,0.6);">'
                            f"({counts_label})</span></p>"
                        )
                        event = st.altair_chart(
                            chart,
                            width="stretch",
                            key=chart_key(f"columns_{decade}", True),
                            on_select="rerun",
                            selection_mode=SELECTION,
                        )
                    choices += [
                        (point["Corpus"], decade, decade + 9, int(point["Sílabas"]))
                        for point in selected_points(event)
                        if point.get("Corpus") and point.get("Sílabas") is not None
                    ]

    show_verse_listing(choices)
