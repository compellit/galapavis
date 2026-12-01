"""Stress patterns: single verses (Acentos tab) and consecutive verses
(Series acentuais tab, accent_series.py).

The Acentos tab follows the rhyme page (views/rimas.py): filters on top, a
chart of the most frequent patterns of a meter, the verses of the pattern
whose bar is selected, and the poem of the verse selected among them.
"""

import hashlib
import json
import math
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from accent_series import SPANISH_DATA, show_accent_series, spanish_verses
from app_options import authors_only
from cancionero_option import exclude_cancionero
from corpus_io import galician_corpus_path
from date_options import exclude_estimated, shown_date, shown_dates
from i18n import ptr, LOADING, N_, is_english, ntr, tr, tr_value, translated_column_config
from language_options import (
    carry_authors,
    exclude_foreign,
    gray_foreign_text,
    spanish_chip_css,
)
from rhyme_data import increase_session_value
from rhyme_search import poem_from_context, selected_row_position
from stress_patterns import (
    YEAR_RANGE,
    filter_lines,
    galician_lines,
    meter_counts,
    pattern_counts,
    author_pattern_table,
    pattern_lines,
    patterns_lines,
    poem_lines,
    spanish_lines,
)
from spanish_availability import keep_off_without_spanish, spanish_widget_args
from table_pages import table_page
from tilg_access import reveal
from url_state import tab_links

APP_ROOT = Path(__file__).resolve().parent.parent
GALICIAN_DATA_PATH = galician_corpus_path(APP_ROOT)
LANGUAGE_COLORS = {"Galego": "#1b9e77", "Castelán": "#C43A6B"}
TOP_PATTERNS = 15
# The columns around a single chart (Acentos, Comparar por padrón): with the
# page's narrow margins (CSS below), wide side columns keep the chart as wide
# as with the default margins and [1, 3, 1].
CHART_COLUMNS = [1.2, 3, 1.2]
RESTRICTED = "[restrinxido]"
# Column names the tables show (translated_column_config), marked for the
# catalog.
SHOWN_COLUMNS = [
    N_("Estrofa"), N_("Verso"), N_("Texto"), N_("Metro"), N_("Padrón"),
    N_("Título"), N_("Autoría"), N_("Data"),
]
PREFIX = "acentos"
# Keys of the "Comparar por grupo" and "Comparar por padrón" tabs.
CMP = f"{PREFIX}_cmp"
CMP2 = f"{PREFIX}_cmp2"
# A whole corpus, in the "Comparar por grupo" tab.
WHOLE_CORPUS = {"Galego": N_("Corpus GL completo"), "Castelán": N_("Corpus ES completo")}
# The two panes' colors when both are in one language (Rimas, Por autoría).
PANE_COLORS = {"left": "#22d3ee", "right": "#4787e1"}
# Filters each tab keeps while another tab is open (tabs that are not open
# don't run, and Streamlit forgets the state of widgets it doesn't draw).
KEPT_STATE = re.compile(
    rf"^{PREFIX}_(language|years|meter|order|pattern_filter|authors_.+"
    rf"|cmp_(galician|spanish|years|meter|order|separate_filters"
    rf"|pattern_filter(_left|_right)?|authors_.+)"
    rf"|cmp2_(language|years|meter|measure|min_verses|patterns_.+))$"
)


# One shared copy per combination of the sidebar options that shape the
# Galician dataframe; _df is the session's copy of that same dataframe.
@st.cache_resource(max_entries=4, show_spinner=LOADING)
def cached_galician_lines(
    _df: pd.DataFrame, path: str, modified_ns: int, estimated: bool, foreign: bool,
    cancionero: bool,
) -> pd.DataFrame:
    del path, modified_ns, estimated, foreign, cancionero
    return galician_lines(_df)


@st.cache_resource(max_entries=1, show_spinner=LOADING)
def cached_spanish_lines(path: str) -> pd.DataFrame:
    return spanish_lines(spanish_verses(path))


def thousands(number: int) -> str:
    """1.234, as Galician writes it (1,234 in English)."""
    if is_english():
        return f"{number:,}"
    return f"{number:,}".replace(",", ".")


def signature(*parts: object) -> str:
    """A short digest for widget keys, so that selections reset when the
    results behind them change."""
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:12]


REFERENCE_COLOR = "#31333f"


def with_reference(
    all_counts: pd.DataFrame, lines: pd.DataFrame, meter: int
) -> pd.DataFrame:
    """Add each pattern's share in the whole corpus (lines, all dates and
    authors) as "Corpus", the reference marked on the chart."""
    corpus = pattern_counts(lines, meter).set_index("Padrón")["Proporción"]
    return all_counts.assign(
        Corpus=all_counts["Padrón"].map(corpus).fillna(0.0)
    )


def is_subset(authors: list[str], year_range: tuple[int, int]) -> bool:
    """Whether the verses are only part of their corpus (some authors or
    years), so that the corpus is worth marking as a reference."""
    return bool(authors) or tuple(year_range) != YEAR_RANGE


REFERENCE_NOTE = N_(
    "Liña discontinua: porcentaxe do padrón no corpus completo "
    "(todas as autorías, 1800-1899)."
)


def counts_text(
    shown: int,
    total: int,
    meter: int,
    chosen: bool = False,
    by_pattern: bool = False,
    union: bool = False,
) -> str:
    """The counts above a chart.

    chosen: the chart shows the patterns of the "Padróns" filter;
    by_pattern: in the order of the patterns rather than by frequency;
    union: the most frequent patterns of both charts of "Comparar por
    grupo" (pane_rows)."""
    if chosen:
        what = ntr(
            "{n} padrón escollido", "{n} padróns escollidos", shown
        ).format(n=shown)
    elif union and by_pattern:
        what = tr("{n} padróns, os máis frecuentes dos dous grupos").format(n=shown)
    else:
        what = tr("{n} padróns máis frecuentes").format(n=shown)
    if by_pattern:
        text = tr("{what}, por orde de padrón, nos **{total}** versos de **{meter}** sílabas.")
    else:
        text = tr("{what} nos **{total}** versos de **{meter}** sílabas.")
    return text.format(what=what, total=thousands(total), meter=meter)


# The "Orde" radio of the pattern charts.
BY_FREQUENCY = N_("Frecuencia")
BY_PATTERN = N_("Padrón")


def pattern_key(pattern: object) -> tuple[int, ...]:
    """The stressed positions of a pattern as numbers, so that "2 6 10"
    sorts after "2 4 10" and not before "2 6 8"."""
    return tuple(int(p) for p in str(pattern).split() if p.isdigit())


def sort_rows(counts: pd.DataFrame, by_pattern: bool) -> pd.DataFrame:
    """The rows of a chart by pattern, or most frequent first (ties by
    pattern, as in pattern_counts)."""
    keys = counts["Padrón"].map(pattern_key)
    if by_pattern:
        order = sorted(range(len(counts)), key=lambda i: keys.iloc[i])
    else:
        order = sorted(
            range(len(counts)),
            key=lambda i: (-counts["Versos"].iloc[i], keys.iloc[i]),
        )
    return counts.iloc[order].reset_index(drop=True)


def pattern_rows(
    all_counts: pd.DataFrame,
    patterns: list[str],
    lines: pd.DataFrame,
    meter: int,
    by_pattern: bool,
) -> pd.DataFrame:
    """The rows of patterns for a chart, sorted; a pattern missing from
    all_counts (no verses in this selection) gets an empty row, so that
    two charts with the same patterns line up."""
    rows = all_counts.set_index("Padrón").reindex(list(dict.fromkeys(patterns)))
    rows["Versos"] = rows["Versos"].fillna(0).astype(int)
    rows["Proporción"] = rows["Proporción"].fillna(0.0)
    rows = rows.rename_axis("Padrón").reset_index()
    if "Corpus" in all_counts.columns:
        # The corpus share of the empty rows too.
        rows = with_reference(rows.drop(columns="Corpus"), lines, meter)
    return sort_rows(rows, by_pattern)


def pattern_filter(
    key: str, options: list[str], container: st.delta_generator.DeltaGenerator
) -> list[str]:
    """The "Padróns" multiselect, its label on top (as "Metro" and "Orde").

    The patterns kept from another selection that are not among options
    (another meter, other authors) are dropped."""
    if key in st.session_state:
        st.session_state[key] = [
            pattern for pattern in st.session_state[key] if pattern in options
        ]
    with container:
        return st.multiselect(
            tr("Padróns"),
            options,
            placeholder=tr("Todos os padróns"),
            key=key,
        )


def order_radio(key: str) -> bool:
    """The "Orde" radio; whether the charts are in the order of the
    patterns."""
    return st.radio(
        tr("Orde"), [BY_FREQUENCY, BY_PATTERN], horizontal=True, format_func=tr,
        key=key,
    ) == BY_PATTERN


def chart_max(counts: pd.DataFrame) -> float:
    """The largest share a chart draws: a bar or a reference marker."""
    shares = [counts["Proporción"].max()]
    if "Corpus" in counts.columns:
        shares.append(counts["Corpus"].max())
    return float(max(shares))


# The height of each bar's row: a fixed step rather than a fixed chart
# height, which the axis ate into, squeezing the rows of short charts until
# Vega hid some of their labels.
ROW_HEIGHT = alt.Step(28)
# Faint vertical guides, and the x axis line.
GUIDE_COLOR = "#ececec"
AXIS_COLOR = "#a3a8b4"


def axis_ticks(largest: float) -> list[float]:
    """Evenly spaced axis values from 0 to just past largest (a share),
    at most about six steps of a whole percentage.

    The steps are such that when Vega hides every other label of
    minor_ticks (and again), the remaining labels still fall on the guides.
    """
    for step in (0.01, 0.02, 0.04, 0.1, 0.2):
        if largest / step <= 6:
            break
    count = max(1, math.ceil(round(largest / step, 9)))
    return [round(step * i, 4) for i in range(count + 1)]


# The labelled ticks between two guides (axis_ticks): whole percentages.
MINOR_STEPS = {0.01: 0.01, 0.02: 0.01, 0.04: 0.01, 0.1: 0.05, 0.2: 0.1}


def minor_ticks(major: list[float]) -> list[float]:
    """Every intermediate tick from 0 to the last guide in major."""
    step = MINOR_STEPS[round(major[1] - major[0], 4)]
    count = round(major[-1] / step)
    return [round(step * i, 4) for i in range(count + 1)]


def pattern_chart(
    counts: pd.DataFrame, color: str, x_max: float | None = None
) -> alt.LayerChart:
    """Horizontal bars of the patterns, most frequent on top, clickable.

    With a "Corpus" column (with_reference), a dashed marker on each bar's
    row shows the pattern's share in the whole corpus, and its value
    follows the bar's on the right. The labels are flush with the right
    edge, so that markers past the bar's end don't run into them.
    x_max is the largest share drawn (chart_max), given to draw two charts
    on one scale.
    """
    reference = "Corpus" in counts.columns
    counts = counts.assign(
        Casos=counts["Versos"].map(thousands),
        Etiqueta=[
            f"{share:.1%} · {thousands(count)}"
            for share, count in zip(counts["Proporción"], counts["Versos"])
        ],
    )
    if reference:
        counts = counts.assign(
            Referencia=counts["Corpus"].map(lambda share: f"{share:.1%}"),
            Diferenza=[
                tr("{points} puntos").format(points=f"{(share - corpus) * 100:+.1f}")
                for share, corpus in zip(counts["Proporción"], counts["Corpus"])
            ],
        )
    order = counts["Padrón"].tolist()
    # Room on the right for the labels: wider with the corpus values.
    domain_max = float(x_max or chart_max(counts)) * (1.6 if reference else 1.4)
    selection = alt.selection_point(name="padron", fields=["Padrón"])
    y = alt.Y(
        "Padrón:N",
        sort=order,
        title=None,
        # Every pattern labelled: Vega would hide labels it finds crowded.
        axis=alt.Axis(labelFontSize=13, labelLimit=240, labelOverlap=False),
    )
    x_scale = alt.Scale(domain=[0, domain_max])
    # Guides and the axis line only across the bars' area, not under the
    # labels on the right.
    ticks = axis_ticks(float(x_max or chart_max(counts)))
    major_step = ticks[1] - ticks[0]
    major_test = (
        f"abs(datum.value / {major_step} - round(datum.value / {major_step})) < 1e-6"
    )
    base = alt.Chart(counts).encode(y=y)
    tooltip = [
        alt.Tooltip("Padrón:N", title=tr("Padrón")),
        # Pre-formatted: Vega would write 7,857 for 7.857.
        alt.Tooltip("Casos:N", title=tr("Versos")),
        alt.Tooltip("Proporción:Q", title=tr("Proporción"), format=".1%"),
    ]
    if reference:
        tooltip += [
            alt.Tooltip("Referencia:N", title=tr("Corpus completo")),
            alt.Tooltip("Diferenza:N", title=tr("Diferenza")),
        ]
    bars = base.mark_bar(color=color, cursor="pointer").encode(
        x=alt.X(
            "Proporción:Q",
            title=None,
            axis=alt.Axis(
                format="%",
                # A label at every whole step (Vega hides every other one
                # where they'd collide); the guides are a layer of their own
                # (guides below), as Vega drops a hidden label's grid line.
                values=minor_ticks(ticks),
                labelOverlap="parity",
                grid=False,
                tickSize={
                    "condition": {"test": major_test, "value": 6},
                    "value": 3,
                },
                domain=False,
                tickColor=AXIS_COLOR,
            ),
            scale=x_scale,
        ),
        opacity=alt.condition(selection, alt.value(1.0), alt.value(0.35)),
        tooltip=tooltip,
    ).add_params(selection)
    # At the plot's bottom edge, whatever height the chart is drawn at.
    axis_line = alt.Chart(pd.DataFrame({"start": [0.0], "end": [ticks[-1]]})).mark_rule(
        color=AXIS_COLOR, y="height"
    ).encode(
        x=alt.X("start:Q", scale=x_scale),
        x2="end:Q",
    )
    guides = alt.Chart(pd.DataFrame({"value": ticks[1:]})).mark_rule(
        color=GUIDE_COLOR
    ).encode(x=alt.X("value:Q", scale=x_scale))
    # The guides under the bars.
    layers = [guides, bars, axis_line]
    # Flush right: every label ends at the right edge of the plot.
    edge = alt.X(datum=domain_max, scale=x_scale)
    if reference:
        markers = base.mark_rule(
            color=REFERENCE_COLOR, strokeDash=[3, 2], strokeWidth=1.5
        ).encode(
            x=alt.X("Corpus:Q", scale=x_scale),
            # From the top to the bottom of the bar's row.
            y=alt.Y("Padrón:N", sort=order, bandPosition=0.1, title=None),
            y2=alt.Y2("Padrón:N", bandPosition=0.9),
            tooltip=tooltip,
        )
        corpus_labels = base.mark_text(
            align="right", baseline="middle", fontSize=12, color=REFERENCE_COLOR
        ).encode(x=edge, text="Referencia:N")
        labels = base.mark_text(
            align="right", baseline="middle", dx=-48, fontSize=12, color="#83858c"
        ).encode(x=edge, text="Etiqueta:N")
        layers += [markers, labels, corpus_labels]
    else:
        labels = base.mark_text(
            align="right", baseline="middle", fontSize=12, color="#83858c"
        ).encode(x=edge, text="Etiqueta:N")
        layers.append(labels)
    return alt.layer(*layers).properties(height=ROW_HEIGHT)


def show_poem(lines: pd.DataFrame, selected: pd.Series, prefix: str = PREFIX) -> None:
    """The selected verse's poem, starting two verses before it by default,
    with the verse highlighted."""
    poem = poem_lines(lines, selected["poem_key"])
    title = selected["title_display"]
    st.markdown(f"#### {title}")
    year = selected["date_display"]
    year = shown_date(year) if pd.notna(year) and str(year) else tr("s. XIX")
    st.caption(f"{tr_value(selected['author_display'])} · {year}")
    if selected["verse_text"] == RESTRICTED:
        st.info(tr("O texto está restrinxido; móstranse os metadatos e as anotacións."))

    highlight = {int(selected.name)}
    contextual_poem, omitted_lines = poem_from_context(
        poem.assign(row_id=poem.index), highlight
    )
    show_from_start = False
    if omitted_lines:
        with st.container(
            horizontal=True, vertical_alignment="center", gap="small"
        ):
            st.caption(
                tr(
                    "A vista comeza dous versos antes do verso seleccionado. "
                    "Activa para ver desde o inicio:"
                ),
                width="content",
            )
            show_from_start = st.toggle(
                tr("Amosar {n} versos anteriores.").format(n=omitted_lines),
                value=False,
                key=f"{prefix}_full_poem_{signature(selected['poem_key'])}",
            )
    visible = poem if show_from_start else contextual_poem.drop(columns="row_id")
    has_stanzas = visible["stanza_n"].notna().any()
    display = visible.rename(
        columns={
            "stanza_n": "Estrofa",
            "verse_n": "Verso",
            "verse_text": "Texto",
            "meter": "Metro",
            "pattern": "Padrón",
        }
    )[["Estrofa", "Verso", "Texto", "Metro", "Padrón"]]
    if not has_stanzas:
        display = display.drop(columns="Estrofa")
    styled = reveal(display, ["Texto"]).style.apply(
        lambda row: (
            ["background-color: rgba(34, 211, 238, 0.25)"] * len(row)
            if row.name in highlight else [""] * len(row)
        ),
        axis=1,
    )
    styled = gray_foreign_text(styled, visible["foreign"])
    with st.container(key=f"poem_{prefix}_{int(selected.name)}"):
        st.dataframe(
            styled,
            width="stretch",
            hide_index=True,
            height=min(620, 38 + 35 * len(display)),
            column_config=translated_column_config(display.columns, {
                "Estrofa": st.column_config.NumberColumn(width="small"),
                "Verso": st.column_config.NumberColumn(width="small"),
                "Texto": st.column_config.TextColumn(width="large"),
                "Metro": st.column_config.NumberColumn(width="small", format="%d"),
                "Padrón": st.column_config.TextColumn(width="small"),
            }),
        )


def show_pattern_verses(
    lines: pd.DataFrame,
    verses: pd.DataFrame,
    meter: int,
    pattern: str | list[str],
    prefix: str = PREFIX,
    scope: str | None = None,
) -> None:
    """The verses of the selected pattern (or patterns); selecting one opens
    its poem.

    scope names the verses' authors or corpus (the comparison tabs)."""
    if isinstance(pattern, str) or len(pattern) == 1:
        pattern = pattern if isinstance(pattern, str) else pattern[0]
        st.markdown(
            tr("### Versos de {meter} sílabas co padrón {pattern}").format(
                meter=meter, pattern=pattern
            )
        )
    else:
        pattern = ", ".join(pattern)
        st.markdown(
            tr("### Versos de {meter} sílabas cos padróns {patterns}").format(
                meter=meter, patterns=pattern
            )
        )
    if scope:
        st.caption(scope)
    st.caption(
        ntr(
            "{n} verso · selecciona unha fila coa caixa inicial para abrir o "
            "poema completo.",
            "{n} versos · selecciona unha fila coa caixa inicial para abrir o "
            "poema completo.",
            len(verses),
        ).format(n=thousands(len(verses)))
    )
    page_verses, page = table_page(
        verses, f"{prefix}_verses", search_column="verse_text"
    )
    table = pd.DataFrame({
        "Texto": page_verses["verse_text"],
        "Título": page_verses["title_display"],
        "Autoría": page_verses["author_display"].map(tr_value),
        "Data": shown_dates(page_verses["date_display"]),
        "Verso": page_verses["verse_n"],
    })
    event = st.dataframe(
        reveal(table, ["Texto"]),
        width="stretch",
        hide_index=True,
        height=min(520, 38 + 35 * len(table)),
        on_select="rerun",
        selection_mode="single-row",
        # The page's rows (the search box also changes them).
        key=f"listing_{prefix}_{signature(meter, pattern, tuple(page_verses.index))}_{page}",
        column_config=translated_column_config(table.columns, {
            "Texto": st.column_config.TextColumn(width="large"),
            "Título": st.column_config.TextColumn(width="medium"),
            "Autoría": st.column_config.TextColumn(width="medium"),
            "Data": st.column_config.TextColumn(width="small"),
            "Verso": st.column_config.NumberColumn(width="small"),
        }),
    )
    position = selected_row_position(event.selection.rows, len(table))
    if position is not None:
        show_poem(lines, page_verses.iloc[position], prefix)


def contaxe_grave_note() -> None:
    st.html(
        '<p style="color:#1c83e1;font-size:0.875rem;margin:0.15rem 0 0.25rem;">'
        + tr(
            "Os metros foron definidos con <strong>contaxe grave</strong> (p. ex. un "
            "verso cuxa última sílaba métrica acentuada é a décima é clasificado "
            "como de 11 sílabas na interface)."
        )
        + "</p>"
    )


def language_lines(language: str) -> pd.DataFrame | None:
    """The verses of one corpus, or None (with an error) when it is missing."""
    if language == "Galego":
        return cached_galician_lines(
            st.session_state["df"],
            str(GALICIAN_DATA_PATH),
            GALICIAN_DATA_PATH.stat().st_mtime_ns,
            exclude_estimated(st.session_state),
            exclude_foreign(st.session_state),
            exclude_cancionero(st.session_state),
        )
    if SPANISH_DATA.is_file():
        return cached_spanish_lines(str(SPANISH_DATA))
    st.error(tr("Non se atopou o corpus castelán."))
    return None


def date_slider(key: str, label_close: bool = False) -> tuple[int, int]:
    """The "Data" slider, its label on the left (as on the rhyme page).

    With label_close, the label sits right next to the slider instead of
    in a column of its own."""
    if label_close:
        row = st.container(horizontal=True, vertical_alignment="center", gap="small")
        date_label = slider_column = row
    else:
        date_label, slider_column = st.columns(
            [1, 4], vertical_alignment="center", gap="small"
        )
    with date_label:
        st.html(f'<div style="font-size:0.875rem;">{tr("Data")}</div>', width="content")
    with slider_column:
        # The default only for a new slider: a value kept from another tab
        # (KEPT_STATE) can't come with a default too.
        default = {} if key in st.session_state else {"value": YEAR_RANGE}
        return st.slider(
            tr("Data"),
            min_value=YEAR_RANGE[0],
            max_value=YEAR_RANGE[1],
            label_visibility="collapsed",
            key=key,
            **default,
        )


def meter_selector(
    meters: pd.Series,
    key: str,
    with_counts: bool = True,
    container: st.delta_generator.DeltaGenerator | None = None,
) -> int:
    """The meter selectbox; meters counts the verses of each meter.

    Without counts, the options are the bare numbers (the label says
    "sílabas métricas"). The selectbox goes in container when given,
    otherwise in a narrow column of its own."""
    meter_options = sorted(meters.index)
    if st.session_state.get(key) not in meter_options:
        # The most frequent meter, until the visitor chooses another.
        st.session_state[key] = int(meters.index[0])
    else:
        # The options (and their counts) change with the language, date and
        # author filters, which makes Streamlit draw a new selectbox that
        # forgets the visitor's choice; setting the value keeps it.
        st.session_state[key] = st.session_state[key]
    if container is None:
        container, _ = st.columns([2, 5], gap="large")
    with container:
        return st.selectbox(
            tr("Metro (sílabas métricas)"),
            meter_options,
            format_func=(
                (
                    lambda value: tr("{meter} sílabas · {n} versos").format(
                        meter=value, n=thousands(meters[value])
                    )
                )
                if with_counts
                else str
            ),
            key=key,
        )


def batch_limit(prefix: str, filters: tuple) -> int:
    """How many patterns a chart shows: TOP_PATTERNS more with each
    "Amosar N máis", back to TOP_PATTERNS when the filters change (as in
    Rimas, Por autoría, Síntese)."""
    limit_key = f"{prefix}_limit"
    if st.session_state.get(f"{prefix}_limit_filters") != filters:
        st.session_state[f"{prefix}_limit_filters"] = filters
        st.session_state[limit_key] = TOP_PATTERNS
    return st.session_state[limit_key]


def pattern_pane(
    counts: pd.DataFrame,
    all_counts: pd.DataFrame,
    chart_id: tuple,
    prefix: str,
    color: str,
    x_max: float | None = None,
    limit: int | None = None,
) -> str | None:
    """The chart of the rows in counts (pattern_rows or the first rows of
    all_counts, from pattern_counts), with "Amosar N máis" while limit (the
    batch_limit, None with the "Padróns" filter) leaves patterns of
    all_counts out; returns the pattern whose bar is selected.

    chart_id (the filters, the order...) resets the selection when it
    changes."""
    if all_counts.empty:
        st.info(tr("Non hai versos con padrón acentual para esta selección."))
        return None
    limit_key = f"{prefix}_limit"
    # Past the first batch, the chart scrolls within a fixed height.
    with st.container(
        height=600 if len(counts) > TOP_PATTERNS else "content", border=False
    ):
        event = st.altair_chart(
            pattern_chart(counts, color, x_max),
            width="stretch",
            key=f"{prefix}_chart_{signature(*chart_id)}",
            on_select="rerun",
            selection_mode="padron",
        )
    # The empty rows (pattern_rows) are not patterns of this selection.
    used = counts.loc[counts["Versos"] > 0, "Padrón"]
    st.caption(
        tr("{shown} de {total} padróns").format(shown=len(used), total=len(all_counts))
    )
    remaining = len(all_counts) - limit if limit is not None else 0
    if remaining > 0:
        with st.container(horizontal=True, horizontal_alignment="center"):
            st.button(
                tr("Amosar {n} máis").format(n=min(TOP_PATTERNS, remaining)),
                key=f"{prefix}_more",
                on_click=increase_session_value,
                args=(limit_key, TOP_PATTERNS),
            )
    selected = event.selection.get("padron", [])
    patterns = [item["Padrón"] for item in selected if "Padrón" in item]
    if not patterns or patterns[0] not in set(used):
        return None
    return patterns[0]


def show_patterns() -> None:
    """The Acentos tab."""
    title_column, language_column = st.columns([5, 2], vertical_alignment="bottom")
    with title_column:
        st.header(tr("Padróns acentuais"))
    with language_column:
        language = st.radio(
            tr("Lingua"),
            ["Galego", "Castelán"],
            horizontal=True,
            format_func=tr_value,
            label_visibility="collapsed",
            key=f"{PREFIX}_language",
            **spanish_widget_args(SPANISH_DATA.is_file()),
        )
    contaxe_grave_note()
    lines = language_lines(language)
    if lines is None:
        return

    date_column, author_column = st.columns([1, 1], gap="large")
    with date_column:
        year_range = date_slider(f"{PREFIX}_years")
    with author_column:
        author_options = sorted(
            lines["author_display"].dropna().astype(str).unique(),
            key=str.casefold,
        )
        author_label, author_selector = st.columns(
            [1, 4], vertical_alignment="top", gap="small"
        )
        with author_label:
            st.html(
                '<div style="font-size:0.875rem;height:2rem;display:flex;'
                f'align-items:center;">{tr("Autoría")}</div>'
            )
        with author_selector:
            selected_authors = st.multiselect(
                tr("Autoría"),
                author_options,
                format_func=tr_value,
                max_selections=6,
                placeholder=tr("Escolle autoría"),
                label_visibility="collapsed",
                key=f"{PREFIX}_authors_{language}",
            )
            # Spanish authors' chips in the Spanish corpus's color.
            if chip_css := spanish_chip_css(
                f"{PREFIX}_authors_{language}",
                [language == "Castelán"] * len(selected_authors),
            ):
                st.html(chip_css)

    filtered = filter_lines(lines, year_range, selected_authors)
    meters = meter_counts(filtered)
    if meters.empty:
        st.warning(tr("Non hai versos con padrón acentual para esta selección."))
        return
    # One key for both languages, so that the meter stays when the
    # language changes.
    # The order and the patterns filter on the meter's row.
    # Top-aligned, so that the labels of the three controls line up.
    meter_box, controls_box = st.columns(
        [2, 5], gap="large", vertical_alignment="top"
    )
    meter = meter_selector(meters, f"{PREFIX}_meter", container=meter_box)
    filters = (language, year_range, tuple(selected_authors), meter)
    all_counts = pattern_counts(filtered, meter)
    if is_subset(selected_authors, year_range):
        all_counts = with_reference(all_counts, lines, meter)
    with controls_box:
        with st.container(horizontal=True, vertical_alignment="top", gap="large"):
            by_pattern = order_radio(f"{PREFIX}_order")
            chosen = pattern_filter(
                f"{PREFIX}_pattern_filter",
                all_counts["Padrón"].tolist(),
                st.container(),
            )
    limit = batch_limit(PREFIX, filters)
    if chosen:
        counts = pattern_rows(all_counts, chosen, lines, meter, by_pattern)
    else:
        counts = sort_rows(all_counts.head(limit), by_pattern)
    # The counts, then the dashed marker's note (when the chart has markers).
    # No note about clicking: the pointer shows that the bars are clickable.
    text = counts_text(
        len(counts), int(meters[meter]), meter, bool(chosen), by_pattern
    )
    st.caption(text)
    if "Corpus" in all_counts.columns:
        st.caption(tr(REFERENCE_NOTE))
    _, chart_column, _ = st.columns(CHART_COLUMNS)
    with chart_column:
        pattern = pattern_pane(
            counts,
            all_counts,
            (*filters, by_pattern, tuple(chosen)),
            PREFIX,
            LANGUAGE_COLORS[language],
            limit=None if chosen else limit,
        )
    if pattern is not None:
        show_pattern_verses(
            lines, pattern_lines(filtered, meter, pattern), meter, pattern
        )


def comparison_filters(pane_counts: dict) -> dict[str, list[str]]:
    """The "Padróns" filter of "Comparar por grupo": one for both charts,
    or one above each chart with "Un filtro por gráfico"; returns the
    patterns chosen for each pane of pane_counts (side: (filters,
    all_counts, limit, lines)).

    The toggle stays at the right end of the row in both layouts."""
    toggle_key = f"{CMP}_separate_filters"
    chosen = {}
    if st.session_state.get(toggle_key, False):
        columns = dict(zip(["left", "right"], st.columns(2, gap="medium")))
        for side in ["left", "right"]:
            with columns[side]:
                row = st.container(
                    horizontal=True, vertical_alignment="bottom", gap="small"
                )
            if side in pane_counts:
                chosen[side] = pattern_filter(
                    f"{CMP}_pattern_filter_{side}",
                    pane_counts[side][1]["Padrón"].tolist(),
                    row,
                )
            if side == "right":
                with row:
                    st.toggle(tr("Un filtro por gráfico"), key=toggle_key)
        return chosen
    # The patterns of both panes, the most frequent in both first.
    totals = (
        pd.concat([pane[1].set_index("Padrón")["Versos"] for pane in pane_counts.values()])
        .groupby(level=0).sum()
    )
    options = sorted(
        totals.index, key=lambda pattern: (-totals[pattern], pattern_key(pattern))
    )
    row = st.container(horizontal=True, vertical_alignment="bottom", gap="small")
    shared = pattern_filter(f"{CMP}_pattern_filter", options, row)
    with row:
        st.toggle(tr("Un filtro por gráfico"), key=toggle_key)
    return {side: shared for side in pane_counts}


def show_comparison() -> None:
    """The "Comparar por grupo" tab: the patterns of two panes side by side, as in
    Rimas, Por autoría, Síntese.

    With both languages checked, the left pane is the Galician corpus and
    the right one the Spanish corpus, each whole unless authors are chosen.
    With one language, both panes are that language's, and each needs its
    own authors. The verses of a selected bar are listed below the panes,
    at full width.
    """
    title_column, language_column = st.columns([5, 2], vertical_alignment="bottom")
    with title_column:
        st.header(tr("Comparativa de padróns acentuais"))
    with language_column:
        with st.container(horizontal=True, vertical_alignment="top", gap="small"):
            st.checkbox(tr("Galego"), key=f"{CMP}_galician")
            st.checkbox(
                tr("Castelán"), key=f"{CMP}_spanish", **spanish_widget_args(SPANISH_DATA.is_file())
            )
            # What the two checkboxes do. Not the checkbox's help: its icon
            # is inside the label, so a click on it toggled the checkbox.
            st.markdown(
                "",
                help=tr(
                    "Coas dúas linguas marcadas, o gráfico da esquerda mostra o "
                    "corpus galego e o da dereita o castelán (enteiros, se non se "
                    "escollen autorías). Cunha soa lingua, os dous gráficos son desa "
                    "lingua e comparan dous grupos de autorías."
                ),
                width="content",
            )
    contaxe_grave_note()
    languages = [
        language
        for language, key in [("Galego", f"{CMP}_galician"), ("Castelán", f"{CMP}_spanish")]
        if st.session_state[key]
    ]
    if not languages:
        st.info(tr("Selecciona polo menos unha lingua."))
        return
    corpora = {language: language_lines(language) for language in languages}
    if any(lines is None for lines in corpora.values()):
        return
    two_languages = len(languages) == 2
    if two_languages:
        sides = [
            (
                side,
                language,
                tr("{corpus}. Para filtrar, escolle autorías").format(
                    corpus=tr(WHOLE_CORPUS[language])
                ),
                LANGUAGE_COLORS[language],
            )
            for side, language in [("left", "Galego"), ("right", "Castelán")]
        ]
    else:
        language = languages[0]
        label = {
            "Galego": N_("Autorías en galego {n}"),
            "Castelán": N_("Autorías en castelán {n}"),
        }[language]
        sides = [
            (side, language, tr(label).format(n=number), PANE_COLORS[side])
            for number, side in enumerate(["left", "right"], start=1)
        ]
    mode = "_".join(languages)
    carry_authors(st.session_state, languages, mode, CMP)

    # The meter (left) and the dates (right) above the author selectors.
    # The meter's options depend on the authors, so its column is filled
    # after them.
    meter_column, date_column = st.columns(2, gap="medium", vertical_alignment="bottom")
    with date_column:
        year_range = date_slider(f"{CMP}_years", label_close=True)

    panes = []
    selector_columns = dict(zip(["left", "right"], st.columns(2, gap="medium")))
    for side, language, placeholder, color in sides:
        lines = corpora[language]
        with selector_columns[side]:
            authors = st.multiselect(
                placeholder,
                sorted(
                    lines["author_display"].dropna().astype(str).unique(),
                    key=str.casefold,
                ),
                format_func=tr_value,
                max_selections=6,
                placeholder=placeholder,
                label_visibility="collapsed",
                key=f"{CMP}_authors_{side}_{mode}",
            )
            if chip_css := spanish_chip_css(
                f"{CMP}_authors_{side}_{mode}",
                [language == "Castelán"] * len(authors),
            ):
                st.html(chip_css)
        # The whole corpus of its language only when the panes compare the
        # two languages.
        if not authors and not two_languages:
            filtered = None
        else:
            filtered = filter_lines(lines, year_range, authors)
        scope = (
            tr("Autoría: {authors}").format(
                authors=", ".join(str(tr_value(author)) for author in authors)
            )
            if authors
            else tr(WHOLE_CORPUS[language])
        )
        panes.append((side, language, color, authors, lines, filtered, scope))

    active = [pane[5] for pane in panes if pane[5] is not None]
    meters = (
        pd.concat([meter_counts(filtered) for filtered in active])
        .groupby(level=0).sum().sort_values(ascending=False)
        if active else pd.Series(dtype=int)
    )
    by_pattern = False
    if not meters.empty:
        with meter_column:
            meter_box, order_box = st.columns([1, 2], vertical_alignment="top")
        meter = meter_selector(
            meters, f"{CMP}_meter", with_counts=False, container=meter_box
        )
        with order_box:
            by_pattern = order_radio(f"{CMP}_order")

    pane_counts = {}
    for side, language, color, authors, lines, filtered, scope in panes:
        if filtered is not None and not meters.empty:
            filters = (mode, language, year_range, tuple(authors), meter)
            all_counts = pattern_counts(filtered, meter)
            if is_subset(authors, year_range):
                all_counts = with_reference(all_counts, lines, meter)
            limit = batch_limit(f"{CMP}_{side}", filters)
            pane_counts[side] = (filters, all_counts, limit, lines)
    chosen = {}
    if pane_counts:
        chosen = comparison_filters(pane_counts)
        # The counts are above each chart; the dashed marker's note (when the
        # charts have markers) goes here.
        reference = any(
            is_subset(pane[3], year_range) for pane in panes if pane[5] is not None
        )
        if reference:
            st.caption(tr(REFERENCE_NOTE))

    # In the order of the patterns, the charts without a filter show the
    # most frequent patterns of both, so that their rows line up.
    unfiltered = [
        side for side, pane in pane_counts.items()
        if not chosen[side] and not pane[1].empty
    ]
    union = by_pattern and len(unfiltered) > 1
    union_patterns = [
        pattern
        for side in unfiltered
        for pattern in pane_counts[side][1].head(pane_counts[side][2])["Padrón"]
    ]
    rows = {}
    for side, (filters, all_counts, limit, lines) in pane_counts.items():
        if all_counts.empty:
            rows[side] = all_counts
        elif chosen[side]:
            rows[side] = pattern_rows(all_counts, chosen[side], lines, meter, by_pattern)
        elif union:
            rows[side] = pattern_rows(all_counts, union_patterns, lines, meter, True)
        else:
            rows[side] = sort_rows(all_counts.head(limit), by_pattern)
    # Both charts on one scale, so that their bars compare.
    shown_shares = [chart_max(counts) for counts in rows.values() if not counts.empty]
    x_max = float(max(shown_shares)) if shown_shares else None

    selected = []
    columns = dict(zip(["left", "right"], st.columns(2, gap="medium")))
    for side, language, color, authors, lines, filtered, scope in panes:
        with columns[side]:
            if filtered is None:
                st.info(tr("Selecciona polo menos unha autoría."))
                continue
            if meters.empty:
                st.info(tr("Non hai versos con padrón acentual para esta selección."))
                continue
            prefix = f"{CMP}_{side}"
            filters, all_counts, limit, _ = pane_counts[side]
            counts = rows[side]
            if not all_counts.empty:
                total = int(all_counts["Versos"].sum())
                st.caption(counts_text(
                    len(counts),
                    total,
                    meter,
                    bool(chosen[side]),
                    by_pattern,
                    union and not chosen[side],
                ))
            pattern = pattern_pane(
                counts,
                all_counts,
                (*filters, by_pattern, tuple(counts["Padrón"])),
                prefix,
                color,
                x_max,
                limit=None if chosen[side] else limit,
            )
            if pattern is not None:
                selected.append((side, lines, filtered, pattern, scope))
    # Full width: two verse tables side by side would be too narrow.
    for side, lines, filtered, pattern, scope in selected:
        show_pattern_verses(
            lines,
            pattern_lines(filtered, meter, pattern),
            meter,
            pattern,
            prefix=f"{CMP}_{side}",
            scope=scope,
        )


# Comparar por padrón: the two measures of the switch.
USAGE = N_("Uso do padrón por autoría")
SHARE = N_("Achega de cada autoría ao padrón")
# The usage view leaves out authors with fewer verses of the meter than a
# minimum the visitor sets: a rate on a handful of verses can top the list
# by chance. With 100 verses, a rate around 10% is uncertain by about +-6
# points; 100 keeps the authors of 91-99% of the verses of the main meters
# (November 2026), while minor meters may need a lower minimum.
MIN_VERSES_STEPS = [1, 10, 25, 50, 100, 150, 200, 300, 500]
MIN_VERSES_DEFAULT = 100


def author_chart(
    table: pd.DataFrame, measure: str, color: str, corpus_rate: float
) -> alt.LayerChart:
    """Horizontal bars of the authors (author_pattern_table), clickable.

    With USAGE, the bars are each author's rate of the patterns and one
    dashed line marks the corpus rate. With SHARE, the bars are each
    author's share of the verses with the patterns, and a dashed marker on
    each row the author's share of all the verses of the meter (Esperado).
    """
    value = "Uso" if measure == USAGE else "Achega"
    table = table.assign(
        Casos_txt=[
            ntr("{cases} (en {n} poema)", "{cases} (en {n} poemas)", poems).format(
                cases=thousands(cases), n=thousands(poems)
            )
            for cases, poems in zip(table["Casos"], table["Poemas"])
        ],
        # The author's name as shown ("Anónimo" translated); the selection
        # reads "Autoría", which keeps the data's value.
        _author_label=table["Autoría"].map(tr_value),
        Versos_txt=table["Versos"].map(thousands),
        Etiqueta=[
            f"{share:.1%} · {thousands(cases)}"
            for share, cases in zip(table[value], table["Casos"])
        ],
        Referencia=table["Esperado"].map(lambda share: f"{share:.1%}"),
    )
    order = table["Autoría"].tolist()
    reference_max = corpus_rate if measure == USAGE else float(table["Esperado"].max())
    largest = max(float(table[value].max()), reference_max)
    ticks = axis_ticks(largest)
    domain_max = largest * (1.6 if measure == SHARE else 1.4)
    x_scale = alt.Scale(domain=[0, domain_max])
    selection = alt.selection_point(name="autoria", fields=["Autoría"])
    y = alt.Y(
        "Autoría:N",
        sort=order,
        title=None,
        # Every author named: Vega would hide labels it finds crowded.
        axis=alt.Axis(
            labelFontSize=13,
            labelLimit=260,
            labelOverlap=False,
            # The one author name the interface translates.
            labelExpr=(
                f"datum.label == {json.dumps('Anónimo')} "
                f"? {json.dumps(tr('Anónimo'))} : datum.label"
            ),
        ),
    )
    base = alt.Chart(table).encode(y=y)
    tooltip = [
        alt.Tooltip("_author_label:N", title=tr("Autoría")),
        alt.Tooltip("Casos_txt:N", title=tr("Versos co padrón")),
        alt.Tooltip("Versos_txt:N", title=tr("Versos do metro")),
        alt.Tooltip("Uso:Q", title=tr("Uso"), format=".1%"),
        alt.Tooltip("Achega:Q", title=tr("Achega"), format=".1%"),
    ]
    if measure == SHARE:
        tooltip.append(alt.Tooltip("Referencia:N", title=tr("Esperado")))
    bars = base.mark_bar(color=color, cursor="pointer").encode(
        x=alt.X(
            f"{value}:Q",
            title=None,
            scale=x_scale,
            axis=alt.Axis(
                format="%",
                values=minor_ticks(ticks),
                labelOverlap="parity",
                grid=False,
                domain=False,
                tickColor=AXIS_COLOR,
            ),
        ),
        opacity=alt.condition(selection, alt.value(1.0), alt.value(0.35)),
        tooltip=tooltip,
    ).add_params(selection)
    guides = alt.Chart(pd.DataFrame({"value": ticks[1:]})).mark_rule(
        color=GUIDE_COLOR
    ).encode(x=alt.X("value:Q", scale=x_scale))
    axis_line = alt.Chart(pd.DataFrame({"start": [0.0], "end": [ticks[-1]]})).mark_rule(
        color=AXIS_COLOR, y="height"
    ).encode(x=alt.X("start:Q", scale=x_scale), x2="end:Q")
    edge = alt.X(datum=domain_max, scale=x_scale)
    layers = [guides, bars, axis_line]
    if measure == USAGE:
        layers.append(
            alt.Chart(pd.DataFrame({"rate": [corpus_rate]})).mark_rule(
                color=REFERENCE_COLOR, strokeDash=[3, 2], strokeWidth=1.5
            ).encode(x=alt.X("rate:Q", scale=x_scale))
        )
        layers.append(base.mark_text(
            align="right", baseline="middle", fontSize=12, color="#83858c"
        ).encode(x=edge, text="Etiqueta:N"))
    else:
        layers.append(base.mark_rule(
            color=REFERENCE_COLOR, strokeDash=[3, 2], strokeWidth=1.5
        ).encode(
            x=alt.X("Esperado:Q", scale=x_scale),
            y=alt.Y("Autoría:N", sort=order, bandPosition=0.1, title=None),
            y2=alt.Y2("Autoría:N", bandPosition=0.9),
            tooltip=tooltip,
        ))
        layers.append(base.mark_text(
            align="right", baseline="middle", dx=-48, fontSize=12, color="#83858c"
        ).encode(x=edge, text="Etiqueta:N"))
        layers.append(base.mark_text(
            align="right", baseline="middle", fontSize=12, color=REFERENCE_COLOR
        ).encode(x=edge, text="Referencia:N"))
    return alt.layer(*layers).properties(height=ROW_HEIGHT)


def bar_labels_help(patterns: list[str], measure: str | None) -> str:
    """What the figures of the author chart mean in this measure: the help
    tooltip of "Etiquetas das barras" and of the caption above the chart.
    With no measure, what "Uso" and "Achega" mean: the help of the measure
    switch."""
    several = len(patterns) > 1
    if several:
        usage = tr(
            "**Uso**{where}: porcentaxe dos versos da autoría co metro escollido que "
            "teñen algún dos padróns escollidos."
        )
        share = tr(
            "**Achega**{where}: proporción dos versos do corpus "
            "cos padróns escollidos escritos pola autoría."
        )
    else:
        usage = tr(
            "**Uso**{where}: porcentaxe dos versos da autoría co metro escollido que "
            "teñen o padrón."
        )
        share = tr(
            "**Achega**{where}: proporción dos versos do corpus "
            "co padrón escollido escritos pola autoría."
        )
    if measure is None:
        # The measure switch: what each measure is, without the chart's marks.
        return f"{usage.format(where='')}\n\n{share.format(where='')}"
    hover = tr(" (ao pasar o rato por unha barra)")
    if measure == USAGE:
        parts = [
            usage.format(where=tr(" (barras)")),
            tr("**Liña discontinua**: porcentaxe dos padróns escollidos en todo o corpus.")
            if several
            else tr("**Liña discontinua**: porcentaxe do padrón en todo o corpus."),
            share.format(where=hover),
        ]
    else:
        parts = [
            share.format(
                where=tr(" (barras; achega aos padróns)")
                if several
                else tr(" (barras; achega ao padrón)")
            ),
            tr(
                "**Esperado** (liña discontinua de cada barra; achega ao metro): "
                "proporción dos versos do corpus co metro escollido escritos pola "
                "autoría. Chamamos esta proporción \"esperado\" porque, se a autoría "
                "non tivese preferencia por ningún padrón dentro do metro, podería "
                "esperarse que a súa achega aos padróns fose esta mesma. Unha "
                "autoría que escribiu o 10% dos versos de 11 sílabas do corpus "
                "escribiría tamén arredor do 10% dos versos cos padróns."
            )
            if several
            else tr(
                "**Esperado** (liña discontinua de cada barra; achega ao metro): "
                "proporción dos versos do corpus co metro escollido escritos pola "
                "autoría. Chamamos esta proporción \"esperado\" porque, se a autoría "
                "non tivese preferencia por ningún padrón dentro do metro, podería "
                "esperarse que a súa achega ao padrón fose esta mesma. Unha "
                "autoría que escribiu o 10% dos versos de 11 sílabas do corpus "
                "escribiría tamén arredor do 10% dos versos co padrón."
            ),
            usage.format(where=hover),
        ]
    return "\n\n".join(parts)


def corpus_totals(
    meter: int, patterns: list[str], table: pd.DataFrame, corpus_rate: float, poems: int
) -> None:
    """Beside the author chart: the corpus totals behind its figures
    (author_pattern_table), so that visitors can judge how robust they are;
    poems is the number of poems with the patterns, as the verses with a
    pattern often cluster in a few poems. A caption in a faint box (CSS
    below), not to draw the eye from the chart."""
    if len(patterns) > 1:
        cases = ntr(
            "Total cos padróns escollidos: **{cases}** ({rate}) en **{n}** poema",
            "Total cos padróns escollidos: **{cases}** ({rate}) en **{n}** poemas",
            poems,
        )
    else:
        cases = ntr(
            "Total co padrón escollido: **{cases}** ({rate}) en **{n}** poema",
            "Total co padrón escollido: **{cases}** ({rate}) en **{n}** poemas",
            poems,
        )
    verses = tr("Total versos de **{meter}** sílabas: **{total}**").format(
        meter=meter, total=thousands(int(table["Versos"].sum()))
    )
    cases = cases.format(
        cases=thousands(int(table["Casos"].sum())),
        rate=f"{corpus_rate:.1%}",
        n=thousands(poems),
    )
    with st.container(key=f"{CMP2}_totals"):
        st.caption(f"{verses}  \n{cases}")


def show_authors() -> None:
    """The "Comparar por padrón" tab: for a meter and one or more of its patterns,
    each author's use of them (USAGE) or share of them (SHARE)."""
    title_column, language_column = st.columns([5, 2], vertical_alignment="bottom")
    with title_column:
        st.header(tr("Padróns acentuais por autoría"))
    with language_column:
        language = st.radio(
            tr("Lingua"),
            ["Galego", "Castelán"],
            horizontal=True,
            format_func=tr_value,
            label_visibility="collapsed",
            key=f"{CMP2}_language",
            **spanish_widget_args(SPANISH_DATA.is_file()),
        )
    contaxe_grave_note()
    lines = language_lines(language)
    if lines is None:
        return
    meter_column, date_column = st.columns(2, gap="medium", vertical_alignment="bottom")
    with date_column:
        year_range = date_slider(f"{CMP2}_years", label_close=True)
    filtered = filter_lines(lines, year_range)
    meters = meter_counts(filtered)
    if meters.empty:
        st.warning(tr("Non hai versos con padrón acentual para esta selección."))
        return
    with meter_column:
        meter_box, _ = st.columns([1, 2])
    meter = meter_selector(meters, f"{CMP2}_meter", with_counts=False, container=meter_box)

    counts = pattern_counts(filtered, meter)
    shares = dict(zip(counts["Padrón"], counts["Proporción"]))
    options = counts["Padrón"].tolist()
    # One key for both languages, so that the patterns stay when the
    # language changes (the meter's key is shared too).
    patterns_key = f"{CMP2}_patterns_{meter}"
    if patterns_key not in st.session_state:
        # The most frequent pattern, until the visitor chooses others.
        st.session_state[patterns_key] = options[:1]
    else:
        # A pattern kept from the other language or other dates may not
        # occur here; if none of the chosen ones does, the most frequent.
        chosen = st.session_state[patterns_key]
        kept = [pattern for pattern in chosen if pattern in shares]
        st.session_state[patterns_key] = kept if kept or not chosen else options[:1]
    patterns = st.multiselect(
        tr("Padróns acentuais"),
        options,
        format_func=lambda pattern: f"{pattern} · {shares[pattern]:.1%}",
        max_selections=6,
        placeholder=tr("Escolle padróns"),
        key=patterns_key,
    )
    # The minimum only matters for the usage view, so it shows only there,
    # on the switch's line.
    measure_column, minimum_column = st.columns([3, 2], vertical_alignment="center")
    with measure_column:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            measure = st.radio(
                tr("Medida"),
                [USAGE, SHARE],
                horizontal=True,
                format_func=tr,
                label_visibility="collapsed",
                key=f"{CMP2}_measure",
                width="content",
            )
            # What "Uso" and "Achega" mean, after the switch: a help icon
            # inside the collapsed label isn't shown.
            st.markdown("", help=bar_labels_help(patterns, None), width="content")
    min_verses = st.session_state.get(f"{CMP2}_min_verses", MIN_VERSES_DEFAULT)
    if measure == USAGE:
        with minimum_column:
            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                st.html(
                    f'<div style="font-size:0.875rem;">{tr("Mínimo de versos")}</div>',
                    width="content",
                )
                # The default only for a new slider (KEPT_STATE).
                default = (
                    {} if f"{CMP2}_min_verses" in st.session_state
                    else {"value": MIN_VERSES_DEFAULT}
                )
                min_verses = st.select_slider(
                    tr("Mínimo de versos"),
                    MIN_VERSES_STEPS,
                    label_visibility="collapsed",
                    key=f"{CMP2}_min_verses",
                    **default,
                )
    if not patterns:
        st.info(tr("Selecciona polo menos un padrón."))
        return

    # The authors only (people), unless "Agrupar anónimos" is on; the
    # corpus rate and the shares still count every verse.
    table, corpus_rate = author_pattern_table(filtered, meter, patterns)
    poems = int(table["Poemas"].sum())
    single = len(patterns) == 1
    people = authors_only(table, st.session_state, name_column="Autoría")
    if measure == USAGE:
        people = people.loc[people["Versos"].ge(min_verses)]
        people = people.sort_values(["Uso", "Casos"], ascending=False, kind="stable")
        explanation = (
            tr(
                "Porcentaxe dos versos de **{meter}** sílabas de cada autoría "
                "co padrón (só autorías con polo menos {min_verses} versos de "
                "{meter} sílabas). Liña discontinua: porcentaxe do padrón en "
                "todo o corpus ({rate})."
            )
            if single
            else tr(
                "Porcentaxe dos versos de **{meter}** sílabas de cada autoría "
                "cos padróns (só autorías con polo menos {min_verses} versos de "
                "{meter} sílabas). Liña discontinua: porcentaxe dos padróns en "
                "todo o corpus ({rate})."
            )
        ).format(meter=meter, min_verses=min_verses, rate=f"{corpus_rate:.1%}")
    else:
        people = people.loc[people["Casos"].gt(0)]
        people = people.sort_values(["Achega", "Versos"], ascending=False, kind="stable")
        explanation = (
            tr(
                "Porcentaxe dos versos co padrón escritos por cada autoría. "
                "Liña discontinua: porcentaxe de todos os versos de **{meter}** "
                "sílabas que escribiu esa autoría. Se a barra a supera, a autoría "
                "usa o padrón en maior proporción do que se podería esperar pola "
                "súa achega ao metro escollido; se non chega, en menor proporción."
            )
            if single
            else tr(
                "Porcentaxe dos versos cos padróns escritos por cada autoría. "
                "Liña discontinua: porcentaxe de todos os versos de **{meter}** "
                "sílabas que escribiu esa autoría. Se a barra a supera, a autoría "
                "usa os padróns en maior proporción do que se podería esperar pola "
                "súa achega ao metro escollido; se non chega, en menor proporción."
            )
        ).format(meter=meter)
    st.caption(
        explanation,
        help=bar_labels_help(patterns, measure),
    )
    if people.empty:
        st.info(tr("Non hai versos con padrón acentual para esta selección."))
        return

    filters = (language, year_range, meter, tuple(patterns), measure, min_verses)
    shown = people.head(batch_limit(CMP2, filters))
    # The totals on the left, the note on the right, next to the bar labels
    # it explains.
    totals_column, chart_column, note_column = st.columns(CHART_COLUMNS)
    with totals_column:
        corpus_totals(meter, patterns, table, corpus_rate, poems)
    with note_column:
        # A caption, so that it doesn't draw the eye from the chart.
        st.caption(tr("Etiquetas das barras"), help=bar_labels_help(patterns, measure))
    with chart_column:
        with st.container(
            height=600 if len(shown) > TOP_PATTERNS else "content", border=False
        ):
            event = st.altair_chart(
                author_chart(shown, measure, LANGUAGE_COLORS[language], corpus_rate),
                width="stretch",
                key=f"{CMP2}_chart_{signature(*filters)}",
                on_select="rerun",
                selection_mode="autoria",
            )
        st.caption(
            tr("{shown} de {total} autorías").format(shown=len(shown), total=len(people))
        )
        remaining = len(people) - len(shown)
        if remaining > 0:
            with st.container(horizontal=True, horizontal_alignment="center"):
                st.button(
                    tr("Amosar {n} máis").format(n=min(TOP_PATTERNS, remaining)),
                    key=f"{CMP2}_more",
                    on_click=increase_session_value,
                    args=(f"{CMP2}_limit", TOP_PATTERNS),
                )
    selected = [
        item["Autoría"] for item in event.selection.get("autoria", []) if "Autoría" in item
    ]
    if not selected or selected[0] not in set(shown["Autoría"]):
        return
    author = selected[0]
    verses = patterns_lines(filtered, meter, patterns)
    show_pattern_verses(
        lines,
        verses.loc[verses["author_display"].eq(author)],
        meter,
        patterns,
        prefix=CMP2,
        scope=tr("Autoría: {authors}").format(authors=tr_value(author)),
    )


st.html(
    """
    <style>
      /* The compact button of Rimas, Por autoría, Síntese. */
      :is(.st-key-acentos_more, .st-key-acentos_cmp_left_more,
          .st-key-acentos_cmp_right_more, .st-key-acentos_cmp2_more) button {
        min-height: 1.6rem;
        height: 1.6rem;
        padding: 0 0.6rem;
      }
      :is(.st-key-acentos_more, .st-key-acentos_cmp_left_more,
          .st-key-acentos_cmp_right_more, .st-key-acentos_cmp2_more) button p {
        font-size: 0.8rem;
        line-height: 1.2;
        margin: 0;
        display: inline-block;
        transform: translateY(-2px);
      }
      /* Comparar por padrón: the corpus totals beside the chart. */
      /* Its text flush with the caption above it (the border and padding
         stand out to the left), and only as wide as its text. */
      .st-key-acentos_cmp2_totals {
        border: 1px solid rgba(128, 128, 128, 0.15);
        border-radius: 0.4rem;
        padding: 0.35rem 0.6rem;
        margin-left: calc(-0.6rem - 1px);
        width: fit-content;
        max-width: calc(100% + 0.6rem + 1px);
      }
      .st-key-acentos_cmp2_totals [data-testid="stCaptionContainer"] {
        margin-bottom: 0;
      }
      /* All the tabs as wide as the page allows (narrower margins than
         the other pages), for room around the charts. */
      [data-testid="stMainBlockContainer"] {
        max-width: none;
        padding-left: 1.25rem;
        padding-right: 1.25rem;
      }
      [data-testid="stMainBlockContainer"] h3,
      [data-testid="stMainBlockContainer"] h4 {
        font-size: 1.25rem;
        line-height: 1.3;
      }
    </style>
    """
)
st.session_state.setdefault(f"{CMP}_galician", True)
st.session_state.setdefault(f"{CMP}_spanish", True)
keep_off_without_spanish(st.session_state, f"{CMP}_spanish", SPANISH_DATA.is_file())
for language_key in (f"{PREFIX}_language", f"{CMP2}_language"):
    keep_off_without_spanish(st.session_state, language_key, SPANISH_DATA.is_file(), "Galego")
for state_key in list(st.session_state.keys()):
    if KEPT_STATE.match(str(state_key)):
        st.session_state[state_key] = st.session_state[state_key]
# Only the open tab runs: the accent series are slow to compute.
# URL values of the tabs (?tab=...); the first tab is the default and stays
# out of the URL.
TAB_SLUGS = {
    "acentos": N_("Acentos"),
    "series-acentuais": N_("Series acentuais"),
    "comparar-por-grupo": N_("Comparar por grupo"),
    "comparar-por-padron": N_("Comparar por padrón"),
}
tab_labels = {slug: tr(label) for slug, label in TAB_SLUGS.items()}
# "Acentos" is also the sidebar entry, "Stress" in English; the tab is about
# patterns.
tab_labels["acentos"] = ptr("tab", "Acentos")
open_slug = tab_links("views/acentos.py", tab_labels)
if open_slug == "acentos":
    show_patterns()
elif open_slug == "series-acentuais":
    show_accent_series()
elif open_slug == "comparar-por-grupo":
    show_comparison()
else:
    show_authors()
