"""Year and decade helpers for the heatmaps of the temporal evolution pages.

Rows hold "Ano" (the year or, by decade, the decade's first year); chart
layers place periods with "Inicio" and "Fin" and rows with "Abaixo" and "Arriba".
"""
import json

import altair as alt
import pandas as pd

from i18n import N_, is_english, tr


MUTED_TEXT = "#808495"
# Each year shows the units published from WINDOW_YEARS before to WINDOW_YEARS
# after it: publication years are sparse, so single years are too uneven.
WINDOW_YEARS = 5
YEARS = list(range(1800, 1900))
DECADES = list(range(1800, 1900, 10))
# Tooltip title of a period's total of units (the unit, by decade): shown translated.
TOTAL_TITLES = {
    ("Versos", True): N_("Versos na década"),
    ("Versos", False): N_("Versos nos anos contados"),
    ("Estrofas", True): N_("Estrofas na década"),
    ("Estrofas", False): N_("Estrofas nos anos contados"),
}
# Language values of the data, shown translated on chart legends.
LANGUAGE_VALUES = [N_("Galego"), N_("Castelán")]


def add_period_columns(rows: pd.DataFrame, by_decade: bool) -> pd.DataFrame:
    """Add each period's rectangle edges and the label of the years it counts.

    "Ano" holds the year or, by decade, the decade's first year.
    """
    rows["Inicio"] = rows["Ano"] - 0.5
    if by_decade:
        rows["Fin"] = rows["Ano"] + 9.5
        rows["Xanela"] = rows["Ano"].astype(str) + "–" + (rows["Ano"] + 9).astype(str)
    else:
        # Overlap the next year slightly: adjacent rectangles otherwise show hairline seams.
        rows["Fin"] = rows["Ano"] + 0.8
        rows["Xanela"] = (
            (rows["Ano"] - WINDOW_YEARS).clip(lower=YEARS[0]).astype(str)
            + "–"
            + (rows["Ano"] + WINDOW_YEARS).clip(upper=YEARS[-1]).astype(str)
        )
    return rows


def period_counts(
    yearly: pd.DataFrame, column: str, by_decade: bool, unit: str = "Versos"
) -> pd.DataFrame:
    """Units (verses or stanzas, the yearly column unit) per period and value of column.

    Periods are decades, or years with the units of a centred window around each.
    """
    if by_decade:
        return (
            yearly.assign(Ano=yearly["Ano"] // 10 * 10)
            .pivot_table(index="Ano", columns=column, values=unit, aggfunc="sum")
            .reindex(pd.Index(DECADES, name="Ano"))
            .fillna(0)
        )
    counts = (
        yearly.pivot_table(index="Ano", columns=column, values=unit, aggfunc="sum")
        .reindex(pd.Index(YEARS, name="Ano"))
        .fillna(0)
    )
    return counts.rolling(2 * WINDOW_YEARS + 1, center=True, min_periods=1).sum()


def author_counts(yearly: pd.DataFrame, by_decade: bool, unit: str = "Versos") -> pd.DataFrame:
    """Number of authors with units in each period."""
    window = period_counts(yearly, "Autoría", by_decade, unit)
    rows = pd.DataFrame({
        "Autorías": window.gt(0).sum(axis=1),
        f"Total {unit.lower()}": window.sum(axis=1).astype(int),
    }).reset_index()
    rows = add_period_columns(rows, by_decade)
    if by_decade:
        # Separate the decade bars slightly so they read as bars.
        rows["Inicio"] += 0.6
        rows["Fin"] -= 0.6
    return rows


def author_ticks(max_authors: int) -> list[int]:
    step = 10 if max_authors > 15 else 5
    return list(range(step, max_authors + 1, step))


def period_axis(by_decade: bool) -> tuple[alt.X, list[float], str]:
    """The year axis, with the positions and suffix of its decade labels."""
    # Year labels mark each decade's first year; decade labels sit at the centre of its cell.
    label_positions = [decade + 4.5 for decade in DECADES] if by_decade else DECADES
    label_offset = 4.5 if by_decade else 0
    label_suffix = "s" if by_decade else ""
    x_scale = alt.Scale(domain=[YEARS[0] - 0.5, YEARS[-1] + 0.5], nice=False, zero=False)
    x = alt.X(
        "Inicio:Q",
        scale=x_scale,
        title=tr("Ano"),
        axis=alt.Axis(
            values=label_positions,
            labelExpr=f"format(datum.value - {label_offset}, 'd') + '{label_suffix}'",
            grid=False,
            domain=False,
            tickColor="#83858c",
        ),
    )
    return x, label_positions, label_suffix


def period_tooltips(by_decade: bool, unit: str = "Versos") -> tuple[list[alt.Tooltip], str]:
    """Tooltips naming the period, and the title for its total of units
    (unit: "Versos" or "Estrofas"), in the interface language."""
    total_title = tr(TOTAL_TITLES.get((unit, by_decade), unit))
    if by_decade:
        return [alt.Tooltip("Xanela:N", title=tr("Década"))], total_title
    return [
        alt.Tooltip("Ano:Q", title=tr("Ano"), format="d"),
        alt.Tooltip("Xanela:N", title=tr("Anos contados")),
    ], total_title


def period_label_layer(
    x: alt.X, y: alt.Y, label_positions: list[float], label_suffix: str, position: float
) -> alt.Chart:
    """Repeat the decade labels at vertical position, between the heatmap and the bars.

    The x axis itself sits under the bars, too far from the heatmap rows to read them.
    """
    # About 36 px per label, as the axis below needs for "1800" or "1800s".
    label_px = 36
    return alt.Chart(
        pd.DataFrame({
            "Inicio": label_positions,
            "Abaixo": [position] * len(DECADES),
            "Década": DECADES,
            "Etiqueta": [f"{decade}{label_suffix}" for decade in DECADES],
        })
    ).transform_filter(
        # Text marks do not thin out like axis labels: keep every decade only
        # when there is room, as the axis below does.
        f"(datum['Década'] - 1800) % (width >= {10 * label_px} ? 10 : "
        f"width >= {5 * label_px} ? 20 : 40) == 0"
    ).mark_text(fontSize=11, color=MUTED_TEXT).encode(x=x, y=y, text="Etiqueta:N")


def side_label(x: alt.X, y: alt.Y, text: str, position: float) -> alt.Chart:
    """Name a band on the right, in the column of the heatmap legend.

    text is in Galician (e.g. "Autorías"), shown translated.
    """
    return alt.Chart(
        pd.DataFrame({"Inicio": [YEARS[-1] + 0.5], "Abaixo": [position]})
    ).mark_text(
        text=tr(text), align="left", baseline="middle", dx=18, fontSize=12, color=MUTED_TEXT,
    ).encode(x=x, y=y)


def cell_value_layer(
    data: pd.DataFrame,
    x: alt.X,
    y: alt.Y,
    field: str,
    text_format: str,
    shown,
    dark,
) -> alt.Chart:
    """Write a value at the centre of each decade cell where shown, light on dark cells."""
    return alt.Chart(data).transform_filter(shown).transform_calculate(
        Inicio="datum.Inicio + 5",
        Abaixo="(datum.Abaixo + datum.Arriba) / 2",
    ).mark_text(fontSize=11).encode(
        x=x,
        y=y,
        text=alt.Text(f"{field}:Q", format=text_format),
        color=alt.condition(dark, alt.value("white"), alt.value("#2c2c2c")),
    )


def language_label_expr(field: str = "datum.label") -> str:
    """A Vega expression showing the language values of the data ("Galego",
    "Castelán") in the interface language, for a legend's or axis's
    labelExpr: the data keep the Galician values, which selections return."""
    expression = field
    for value in LANGUAGE_VALUES:
        expression = f"{field} == {json.dumps(value, ensure_ascii=False)} ? {json.dumps(tr(value), ensure_ascii=False)} : {expression}"
    return expression


def format_count(n: int) -> str:
    """n with thousands separated as the interface language writes them
    (Galician 1.234, English 1,234)."""
    text = f"{int(n):,}"
    return text if is_english() else text.replace(",", ".")
