"""Stanza counts and shares for the stanza evolution page (views/estrofas_evolucion.py).

Kept apart from the page, which runs on import, so that they can be tested.
"""
import pandas as pd

from i18n import N_
from period_charts import add_period_columns, period_counts
from stanza_data import add_chart_units, stanza_units


# Columns that counting stanzas by year and author needs.
STANZA_COLUMNS = [
    "wikidata_key", "book_title", "poem_id", "stanza_n", "stzType", "poemStructure",
    "author_fullname", "date",
]
# Heatmap rows show the most frequent types; the remaining ones share this row
# (its name is shown translated: views/estrofas_evolucion.py, type_label).
OTHER_TYPES = N_("outras")
# Heatmap row p fills p +/- ROW_HALF_HEIGHT on the vertical scale.
ROW_HALF_HEIGHT = 0.42
# The comparison starts from the types with at least this share (%) of the
# stanzas of each language over the whole century.
COMPARISON_MIN_SHARE = 1


def yearly_stanza_counts(rows: pd.DataFrame) -> pd.DataFrame:
    """Stanzas per year, type and author.

    As for meters, stanzas without a publication year in 1800-1899 are left out.
    """
    units = stanza_units(add_chart_units(rows[[
        column for column in STANZA_COLUMNS + ["_language"] if column in rows
    ]].copy()))
    years = pd.to_numeric(
        units["date"].astype(str).str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    )
    valid = years.between(1800, 1899)
    units = pd.DataFrame({
        "Ano": years[valid].astype(int),
        "Tipo de estrofa": units.loc[valid, "_chart_type"].astype(str),
        "Autoría": units.loc[valid, "author_fullname"].astype(str),
    })
    return (
        units.groupby(["Ano", "Tipo de estrofa", "Autoría"]).size()
        .rename("Estrofas").reset_index()
    )


def overall_shares(yearly: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Share (%) of each stanza type over the century, one column per language."""
    return pd.concat(
        {
            name: rows.groupby("Tipo de estrofa")["Estrofas"].sum() / rows["Estrofas"].sum() * 100
            for name, rows in yearly.items()
        },
        axis=1,
    ).fillna(0)


def ranked_types(yearly: dict[str, pd.DataFrame]) -> list[str]:
    """Stanza types by the mean of their share in each language, most frequent first.

    Averaging shares rather than pooling counts weighs both languages equally:
    the Spanish corpus has several times more stanzas than the Galician one.
    """
    mean_share = overall_shares(yearly).mean(axis=1)
    return sorted(mean_share.index, key=lambda name: (-mean_share[name], name.casefold()))


def shared_types(yearly: dict[str, pd.DataFrame]) -> list[str]:
    """Types reaching COMPARISON_MIN_SHARE in every language, in ranked_types order."""
    shared = overall_shares(yearly).ge(COMPARISON_MIN_SHARE).all(axis=1)
    return [name for name in ranked_types(yearly) if shared[name]]


def type_shares(yearly: pd.DataFrame, row_types: list[str], by_decade: bool) -> pd.DataFrame:
    """Share of each row type among all stanzas of each period.

    Types outside row_types count towards OTHER_TYPES, so every period adds up to 100.
    """
    yearly = yearly.assign(
        **{"Tipo de estrofa": yearly["Tipo de estrofa"].where(
            yearly["Tipo de estrofa"].isin(row_types), OTHER_TYPES
        )}
    )
    window = period_counts(yearly, "Tipo de estrofa", by_decade, "Estrofas")
    totals = window.sum(axis=1)
    window = window.reindex(columns=row_types + [OTHER_TYPES], fill_value=0)
    shares = window.div(totals.replace(0, float("nan")), axis=0) * 100
    rows = (
        window.stack().rename("Estrofas").to_frame()
        .join(shares.stack().rename("Porcentaxe"))
        .reset_index()
    )
    rows["Total estrofas"] = rows["Ano"].map(totals).astype(int)
    rows["Estrofas"] = rows["Estrofas"].astype(int)
    positions = row_positions(row_types)
    rows["Abaixo"] = rows["Tipo de estrofa"].map(positions) - ROW_HALF_HEIGHT
    rows["Arriba"] = rows["Tipo de estrofa"].map(positions) + ROW_HALF_HEIGHT
    return add_period_columns(rows, by_decade)


def decade_type_shares(yearly: dict[str, pd.DataFrame], types: list[str]) -> pd.DataFrame:
    """Share of each type among all stanzas of each decade, one row per language.

    The share is missing for decades without stanzas, which breaks the lines there.
    """
    frames = []
    for name, rows in yearly.items():
        counts = period_counts(rows, "Tipo de estrofa", True, "Estrofas")
        totals = counts.sum(axis=1)
        frame = (
            counts.reindex(columns=types, fill_value=0)
            .stack().rename("Estrofas").astype(int).reset_index()
        )
        frame["Total estrofas"] = frame["Ano"].map(totals).astype(int)
        frame["Porcentaxe"] = frame["Estrofas"] / frame["Total estrofas"].replace(0, float("nan")) * 100
        frame["Lingua"] = name
        frames.append(frame)
    rows = pd.concat(frames, ignore_index=True)
    rows["Década"] = rows["Ano"].astype(str) + "s"
    return rows


def row_positions(row_types: list[str]) -> dict[str, int]:
    """Vertical position of each row: the first type on top, OTHER_TYPES at 1."""
    names = row_types + [OTHER_TYPES]
    return {name: len(names) - index for index, name in enumerate(names)}
