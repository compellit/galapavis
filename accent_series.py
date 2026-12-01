"""The accent series (consecutive verses' stress patterns), shown as a tab
of the Acentos page (views/acentos.py)."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from author_names import spanish_author_names
from corpus_io import add_poem_display_columns, read_corpus, same_poem_rows
from date_options import shown_dates
from i18n import LOADING, N_, ntr, tr, tr_value, translated_column_config
from rhyme_search import poem_from_context
from table_pages import table_page
from tilg_access import reveal
from language_options import gray_foreign_text, is_foreign
from spanish_availability import spanish_missing_help


SPANISH_DATA = Path(__file__).resolve().parent / "data" / "all-poesias-enj-04.with_basewwm_preds.tsv.gz"
RESTRICTED = "[restrinxido]"
# Column names the tables show (translated_column_config), marked for the
# catalog.
SHOWN_COLUMNS = [
    N_("Est"), N_("Ver"), N_("Texto"), N_("Metro"), N_("Padrón"), N_("Clase"),
    N_("Autoría"), N_("Obra"), N_("Título"), N_("Data"), N_("ID"), N_("Sílabas"),
    N_("Padrón seguinte"), N_("Versos"), N_("Porcentaxe"),
]


def nineteenth_century(verses: pd.DataFrame) -> pd.DataFrame:
    """Keep nineteenth-century verses with the rhyme pages' criterion.

    A verse is kept when its date has a year between 1800 and 1899 or, when
    undated, its author's century is the nineteenth.
    """
    years = pd.to_numeric(
        verses["date"].astype(str).str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    )
    keep = years.between(1800, 1899)
    if "century_act" in verses.columns:
        author_century = pd.to_numeric(verses["century_act"], errors="coerce")
        keep |= years.isna() & author_century.eq(19)
    return verses.loc[keep]


def metrical_transitions(
    verses: pd.DataFrame,
    *,
    syllable_column: str,
    pattern_column: str,
    poem_columns: list[str],
    verse_column: str,
    text_column: str,
    metadata_columns: list[str],
) -> pd.DataFrame:
    syllables = pd.to_numeric(verses[syllable_column], errors="coerce")
    verse_number = pd.to_numeric(verses[verse_column], errors="coerce")
    same_poem = verses[poem_columns].eq(verses[poem_columns].shift(-1)).all(axis=1)
    consecutive = verse_number.shift(-1).eq(verse_number + 1)

    transitions = pd.DataFrame({
        "Sílabas": syllables,
        "Sílabas seguintes": syllables.shift(-1),
        "Patrón actual": verses[pattern_column],
        "Patrón seguinte": verses[pattern_column].shift(-1),
        "Texto actual": verses[text_column],
        "Texto seguinte": verses[text_column].shift(-1),
    })
    for column in metadata_columns:
        transitions[column] = verses[column]
        transitions[f"{column} seguinte"] = verses[column].shift(-1)
    required = [
        "Sílabas",
        "Sílabas seguintes",
        "Patrón actual",
        "Patrón seguinte",
        "Texto actual",
        "Texto seguinte",
    ]
    return transitions[same_poem & consecutive].dropna(subset=required)


# Shared read-only corpus data avoids serialized and per-session copies.
@st.cache_resource(max_entries=1, show_spinner=LOADING)
def spanish_verses(path: str) -> pd.DataFrame:
    verses = read_corpus(
        path,
        sep="\t",
        usecols=[
            "poem_file",
            "poem_title",
            "verse_number",
            "verse_orig",
            "author",
            "date",
            "century_act",
            "jumper_syllables",
            "jumper_pattern1",
            "pred_majority_vote",
        ],
        low_memory=False,
    )
    verses = nineteenth_century(verses)
    return verses.assign(author=spanish_author_names(verses["author"]))


# Shared read-only corpus data avoids serialized and per-session copies.
@st.cache_resource(max_entries=1, show_spinner=LOADING)
def spanish_transitions(path: str) -> pd.DataFrame:
    verses = spanish_verses(path)
    transitions = metrical_transitions(
        verses,
        syllable_column="jumper_syllables",
        pattern_column="jumper_pattern1",
        poem_columns=["poem_file", "poem_title"],
        verse_column="verse_number",
        text_column="verse_orig",
        metadata_columns=[
            "author",
            "date",
            "poem_file",
            "poem_title",
            "verse_number",
        ],
    )
    return transitions


def sankey_chart(counts: pd.Series, selected_pattern: str) -> go.Figure:
    total = int(counts.sum())
    shown_counts = counts.head(12)
    other_count = int(counts.iloc[12:].sum())
    if other_count:
        shown_counts = pd.concat([shown_counts, pd.Series({tr("Outros"): other_count})])

    target_labels = [
        f"{pattern} · {count / total:.1%}"
        for pattern, count in shown_counts.items()
    ]
    chart_height = max(420, 38 * len(shown_counts))
    node_pad = 14
    plot_height = chart_height - 40
    flow_height = plot_height - node_pad * (len(shown_counts) - 1)
    target_positions = []
    preceding_count = 0
    for index, count in enumerate(shown_counts):
        center = (
            (preceding_count + count / 2) / total * flow_height
            + index * node_pad
        )
        target_positions.append(center / plot_height)
        preceding_count += count

    figure = go.Figure(go.Sankey(
        arrangement="fixed",
        domain=dict(x=[0.08, 1.0]),
        textfont=dict(color="#111111", weight=700, size=14, shadow="none"),
        node=dict(
            pad=node_pad,
            thickness=18,
            label=[selected_pattern, *target_labels],
            x=[0.02] + [0.86] * len(shown_counts),
            y=[0.5, *target_positions],
        ),
        link=dict(
            source=[0] * len(shown_counts),
            target=list(range(1, len(shown_counts) + 1)),
            value=(shown_counts / total * 100).tolist(),
            color="rgba(180, 180, 180, 0.35)",
            customdata=shown_counts.tolist(),
            hovertemplate=(
                "%{source.label} → %{target.label}<br>%{value:.1f}% · "
                + tr("{n} versos").format(n="%{customdata}")
                + "<extra></extra>"
            ),
        ),
    ))
    figure.update_layout(
        height=chart_height,
        margin=dict(l=20, r=20, t=20, b=20),
    )
    return figure


def show_corpus(
    name: str,
    transitions: pd.DataFrame,
    selected_meters: list[int],
    shared_pattern: str | None = None,
    use_shared_pattern: bool = False,
    carried_pattern: str | None = None,
) -> pd.DataFrame | None:
    st.markdown(
        f'<div style="font-size:1.1rem;font-weight:600">{tr_value(name)}</div>',
        unsafe_allow_html=True,
    )
    if not selected_meters:
        return None

    filtered = transitions[transitions["Sílabas"].isin(selected_meters)]
    if filtered.empty:
        st.info(tr("Non hai pares de versos con padróns acentuais dispoñibles."))
        return None

    if use_shared_pattern:
        if shared_pattern is None:
            st.info(tr("Non hai ningún padrón acentual común para esta selección."))
            return None
        selected_pattern = shared_pattern
    else:
        patterns = filtered["Patrón actual"].value_counts().index.tolist()
        if carried_pattern in patterns:
            # Keep showing the pattern of the shared view that was just left.
            st.session_state[f"pattern_{name}"] = carried_pattern
        selected_pattern = st.selectbox(
            tr("Padrón acentual do primeiro verso"),
            patterns,
            key=f"pattern_{name}",
        )
    counts = filtered.loc[
        filtered["Patrón actual"].eq(selected_pattern), "Patrón seguinte"
    ].value_counts()
    total = int(counts.sum())
    st.plotly_chart(sankey_chart(counts, selected_pattern), width="stretch", theme=None)
    st.caption(
        ntr(
            "{n} transición desde o padrón {pattern}.",
            "{n} transicións desde o padrón {pattern}.",
            total,
        ).format(n=total, pattern=selected_pattern)
    )

    with st.expander(tr("Ver todas as continuacións")):
        continuation_table = pd.DataFrame({
                "Padrón seguinte": counts.index,
                "Versos": counts.values,
                "Porcentaxe": (counts / total * 100).values,
            })
        continuation_event = st.dataframe(
            continuation_table,
            hide_index=True,
            width="stretch",
            key=(
                f"continuations_{name}_{selected_pattern}_"
                f"{','.join(str(meter) for meter in selected_meters)}"
            ),
            on_select="rerun",
            selection_mode="multi-row",
            column_config=translated_column_config(
                continuation_table.columns,
                {"Porcentaxe": st.column_config.NumberColumn(format="%.1f%%")},
            ),
        )
    selected_rows = continuation_event.selection.rows
    if not selected_rows:
        return None
    following_patterns = continuation_table.iloc[selected_rows][
        "Padrón seguinte"
    ].tolist()
    return filtered[
        filtered["Patrón actual"].eq(selected_pattern)
        & filtered["Patrón seguinte"].isin(following_patterns)
    ].copy()


def show_complete_poem(
    name: str,
    source_rows: pd.DataFrame,
    selected_index: object,
) -> None:
    selected_verse = source_rows.loc[selected_index]
    if name == "Galego":
        if selected_verse["verse_text"] == RESTRICTED:
            st.info(
                tr("O texto está restrinxido; móstranse os metadatos e as anotacións.")
            )
        same_poem = same_poem_rows(source_rows, selected_verse)
        poem_df = source_rows.loc[same_poem].copy()
        poem_df["_verse_order"] = pd.to_numeric(
            poem_df["verse_n"],
            errors="coerce",
        )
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
            source_rows["poem_file"].eq(selected_verse["poem_file"])
            & source_rows["poem_title"].eq(selected_verse["poem_title"])
        )
        poem_df = source_rows.loc[same_poem].copy()
        poem_df["_verse_order"] = pd.to_numeric(
            poem_df["verse_number"],
            errors="coerce",
        )
        poem_df = poem_df.sort_values("_verse_order", kind="stable")
        poem_title = f"{selected_verse['poem_title']} · {selected_verse['author']}"
        poem_df = poem_df.rename(
            columns={
                "verse_number": "Ver",
                "verse_orig": "Texto",
                "jumper_syllables": "Metro",
                "jumper_pattern1": "Padrón",
                "pred_majority_vote": "Clase",
            }
        )
        poem_columns = ["Ver", "Texto", "Metro", "Padrón", "Clase"]

    selected_position = int(poem_df.index.get_indexer([selected_index])[0])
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
                key=f"accent_series_full_poem_{name}_{selected_index}",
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
    with st.container(key=f"poem_accent_series_{selected_index}"):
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
                "Clase": st.column_config.NumberColumn(
                    width="small",
                    format="%d",
                    alignment="right",
                ),
            }),
        )


def show_transition_table(
    name: str,
    rows: pd.DataFrame,
    source_rows: pd.DataFrame,
) -> None:
    table_df = rows.copy()
    current_meter = pd.to_numeric(table_df["Sílabas"], errors="coerce")
    following_meter = pd.to_numeric(
        table_df["Sílabas seguintes"],
        errors="coerce",
    )
    table_df["Sílabas"] = current_meter.astype("Int64").astype("string")
    table_df["Sílabas"] += (
        " - " + following_meter.astype("Int64").astype("string")
    )
    table_df["Padrón"] = (
        table_df["Patrón actual"].astype("string")
        + " | "
        + table_df["Patrón seguinte"].astype("string")
    )
    table_df["Texto"] = (
        table_df["Texto actual"].astype("string")
        + " | "
        + table_df["Texto seguinte"].astype("string")
    )

    if name == "Galego":
        table_df = add_poem_display_columns(table_df)
        table_df = table_df.rename(
            columns={
                "author_fullname": "Autoría",
                "book_title": "Obra",
                "date": "Data",
            }
        )
        current_verse = pd.to_numeric(table_df["verse_n"], errors="coerce")
        following_verse = pd.to_numeric(
            table_df["verse_n seguinte"],
            errors="coerce",
        )
        table_df["Ver"] = current_verse.astype("Int64").astype("string")
        table_df["Ver"] += " - " + following_verse.astype("Int64").astype("string")
        current_stanza = pd.to_numeric(table_df["stanza_n"], errors="coerce")
        following_stanza = pd.to_numeric(
            table_df["stanza_n seguinte"],
            errors="coerce",
        )
        table_df["Est"] = current_stanza.astype("Int64").astype("string")
        crosses_stanza = current_stanza.ne(following_stanza)
        table_df.loc[crosses_stanza, "Est"] += (
            " - "
            + following_stanza[crosses_stanza].astype("Int64").astype("string")
        )
        table_columns = [
            "Autoría",
            "Texto",
            "Padrón",
            "Obra",
            "Título",
            "Data",
            "ID",
            "Est",
            "Ver",
            "Sílabas",
        ]
    else:
        table_df = table_df.rename(
            columns={
                "author": "Autoría",
                "date": "Data",
                "poem_title": "Obra",
                "poem_file": "ID",
            }
        )
        current_verse = pd.to_numeric(table_df["verse_number"], errors="coerce")
        following_verse = pd.to_numeric(
            table_df["verse_number seguinte"],
            errors="coerce",
        )
        table_df["Ver"] = current_verse.astype("Int64").astype("string")
        table_df["Ver"] += " - " + following_verse.astype("Int64").astype("string")
        table_columns = [
            "Autoría",
            "Texto",
            "Padrón",
            "Obra",
            "Data",
            "ID",
            "Ver",
            "Sílabas",
        ]

    st.caption(
        f"{tr_value(name)} · "
        + ntr("{n} transición", "{n} transicións", len(table_df)).format(n=len(table_df))
    )
    row_filter = st.text_input(
        tr("Filtrar filas"),
        placeholder=tr("Para filtrar filas, introduce un termo"),
        label_visibility="collapsed",
        key=f"transition_filter_{name}",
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

    page_df, page = table_page(table_df, f"transition_table_{name}")
    shown_df = reveal(page_df[table_columns], ["Texto"])
    shown_df = shown_df.assign(
        Autoría=shown_df["Autoría"].map(tr_value),
        Data=shown_dates(shown_df["Data"].astype("string")),
    )
    table_event = st.dataframe(
        shown_df,
        width="stretch",
        hide_index=True,
        key=(
            f"listing_transition_{name}_{rows['Patrón actual'].iloc[0]}_"
            f"{'__'.join(rows['Patrón seguinte'].drop_duplicates())}_{page}"
        ),
        on_select="rerun",
        selection_mode="single-row",
        column_config=translated_column_config(table_columns, {
            "Texto": st.column_config.TextColumn(width="large"),
            "Padrón": st.column_config.TextColumn(width="medium"),
            "Autoría": st.column_config.TextColumn(width="small"),
            "Obra": st.column_config.TextColumn(width="small"),
            "ID": st.column_config.TextColumn(width="small"),
            "Est": st.column_config.TextColumn(width="small", alignment="right"),
            "Ver": st.column_config.TextColumn(width="small", alignment="right"),
            "Sílabas": st.column_config.TextColumn(
                width="small",
                alignment="right",
            ),
            "Data": st.column_config.TextColumn(width="small"),
        }),
    )
    # One poem at a time, as on the other pages.
    selected_rows = table_event.selection.rows
    if selected_rows:
        selected_index = page_df.index[selected_rows[0]]
        show_complete_poem(name, source_rows, selected_index)


def show_accent_series() -> None:
    """Draw the accent series view (formerly the Series acentuais page)."""
    st.header(tr("Series acentuais"))
    st.caption(tr(
        "Padróns acentuais de versos consecutivos dentro do mesmo poema. O filtro "
        "de sílabas aplícase ao primeiro verso; o seguinte pode ter outro metro. "
        "As transicións poden cruzar límites de estrofa. Inclúense os poemas "
        "datados entre 1800 e 1899 e, en castelán, tamén os non datados de "
        "autoría do século XIX."
    ))
    st.html(
        '<p style="color:#1c83e1;font-size:0.875rem;margin:0.15rem 0 0.75rem;">'
        + tr(
            "Os metros foron definidos con <strong>contaxe grave</strong> (p. ex. un "
            "verso cuxa última sílaba métrica acentuada é a décima é clasificado "
            "como de 11 sílabas na interface)."
        )
        + "<br>"
        + tr(
            "Para <strong>amosar os versos</strong>, clicar non nas gráficas senón "
            "nas táboas debaixo destas."
        )
        + "</p>"
    )

    galician_verses = nineteenth_century(st.session_state["df"])
    galician_metadata = [
        "author_fullname",
        "wikidata_key",
        "book_title",
        "date",
        "poem_title",
        "poem_id",
        "ID",
        "Título",
        "stanza_n",
        "verse_n",
    ]
    galician_metadata.extend(
        column
        for column in ["parent_poem_id", "section_title"]
        if column in galician_verses.columns
    )
    galician = metrical_transitions(
        galician_verses,
        syllable_column="gumper_syllables",
        pattern_column="gumper_pattern1",
        poem_columns=["author_fullname", "book_title", "poem_id"],
        verse_column="verse_n",
        text_column="verse_text",
        metadata_columns=galician_metadata,
    )
    if SPANISH_DATA.is_file():
        spanish_source = spanish_verses(str(SPANISH_DATA))
        spanish = spanish_transitions(str(SPANISH_DATA))
    else:
        spanish_source = None
        spanish = None
    meter_options = set(galician["Sílabas"].astype(int))
    if spanish is not None:
        meter_options.update(spanish["Sílabas"].astype(int))
    meter_options = sorted(meter_options)
    selected_meters = st.multiselect(
        tr("Sílabas métricas do primeiro verso"),
        options=meter_options,
        default=[7] if 7 in meter_options else [],
        key="accent_series_meters",
    )
    if not selected_meters:
        st.info(tr("Selecciona polo menos un número de sílabas métricas."))

    # Each mode hides the other's pattern selectors, and Streamlit forgets the
    # choice of a widget that is not shown: keep it, and carry the pattern across
    # when the visitor switches between separate and shared patterns.
    for pattern_key in ("shared_pattern", "pattern_Galego", "pattern_Castelán"):
        if pattern_key in st.session_state:
            st.session_state[pattern_key] = st.session_state[pattern_key]
    use_shared_pattern = st.toggle(
        tr("Amosar o mesmo padrón acentual en galego e castelán"),
        disabled=spanish is None,
        help=spanish_missing_help() if spanish is None else None,
        key="use_shared_pattern",
    )
    shared_before = st.session_state.get("use_shared_pattern_before", use_shared_pattern)
    st.session_state["use_shared_pattern_before"] = use_shared_pattern
    carried_pattern = (
        st.session_state.get("shared_pattern")
        if shared_before and not use_shared_pattern
        else None
    )
    shared_pattern = None
    if use_shared_pattern and selected_meters and spanish is not None:
        galician_filtered = galician[galician["Sílabas"].isin(selected_meters)]
        spanish_filtered = spanish[spanish["Sílabas"].isin(selected_meters)]
        common_patterns = set(galician_filtered["Patrón actual"]) & set(
            spanish_filtered["Patrón actual"]
        )
        galician_counts = galician_filtered["Patrón actual"].value_counts()
        common_patterns = [
            pattern for pattern in galician_counts.index if pattern in common_patterns
        ]
        if common_patterns:
            galician_pattern = st.session_state.get("pattern_Galego")
            if not shared_before and galician_pattern in common_patterns:
                # Start the shared view from the Galician pattern just chosen.
                st.session_state["shared_pattern"] = galician_pattern
            shared_pattern = st.selectbox(
                tr("Padrón acentual do primeiro verso (ambos os corpus)"),
                common_patterns,
                key="shared_pattern",
            )
        else:
            st.warning(tr(
                "Non hai padróns acentuais comúns aos dous corpus para as sílabas "
                "seleccionadas."
            ))

    left, right = st.columns(2, gap="small")
    galician_drilldown = None
    spanish_drilldown = None
    with left:
        galician_drilldown = show_corpus(
            "Galego",
            galician,
            selected_meters,
            shared_pattern,
            use_shared_pattern,
            carried_pattern,
        )
    with right:
        if spanish is not None:
            spanish_drilldown = show_corpus(
                "Castelán",
                spanish,
                selected_meters,
                shared_pattern,
                use_shared_pattern,
                carried_pattern,
            )
        else:
            st.markdown(
                f'<div style="font-size:1.1rem;font-weight:600">{tr("Castelán")}</div>',
                unsafe_allow_html=True,
            )
            st.info(spanish_missing_help())

    if galician_drilldown is not None:
        show_transition_table("Galego", galician_drilldown, galician_verses)
    if spanish_drilldown is not None and spanish_source is not None:
        show_transition_table("Castelán", spanish_drilldown, spanish_source)
