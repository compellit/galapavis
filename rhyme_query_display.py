"""Rhyme-sequence queries shared by the rhyme pages: parsing, description.

Used by the rhyme search (views/rimas.py) and the comparison by authorship
(views/rimas_autoria.py).
"""

from html import escape

import pandas as pd
import streamlit as st

from i18n import tr, with_language
from rhyme_phonetics import (
    RhymeQuery,
    ending_notation,
    final_vowel_merge_applied,
    line_query,
    merged_distinctions,
    nasal_merge_applied,
    non_galician_spelling,
    parse_rhyme_query,
)


def rhyme_line_search(
    rows: pd.DataFrame, row_id: int, mode: str, language: str
) -> tuple[str, str] | None:
    """Search the selected line's rhyme in the current mode."""
    selected = rows.loc[rows["row_id"].eq(row_id)]
    if selected.empty:
        return None
    line = selected.iloc[0]
    query = line_query(
        line["rhyme_word"], line["rhyme_phon"], line["assonance_key"],
        mode, language,
    )
    return None if query is None else (query, str(line["rhyme_word"]))


def neutralized_caption(labels: list[str]) -> str:
    """Name the neutralised differences on one line, or as lines if several.

    Line breaks ("  \\n") rather than a Markdown list keep this detail as
    discreet as the line above it; "\\-" keeps a hyphen from starting a list.
    """
    if len(labels) == 1:
        label = labels[0]
        return tr("Diferenzas neutralizadas: {label}").format(
            label=f"{label[0].lower()}{label[1:]}"
        )
    return tr("Diferenzas neutralizadas:") + "  \n" + "  \n".join(
        f"\\- {label}" for label in labels
    )


def symbols_link() -> None:
    """Link discreetly to the page explaining the transcription symbols.

    A plain relative link: it opens in a new tab, keeping the search, and
    resolves under any base path.
    """
    title = escape(tr("Símbolos da transcrición, con exemplos"))
    st.caption(
        f'<a href="{with_language("transcricion")}" target="_blank" '
        f'title="{title}" '
        'style="color:inherit;text-decoration:none;">'
        f'{escape(tr("ⓘ símbolos"))}</a>',
        unsafe_allow_html=True,
        width="content",
    )


def describe_query(
    query: RhymeQuery,
    language: str,
    nasal_merged: bool = False,
    final_vowels_merged: bool = False,
    notation_key: str = "rimas_rhyme_notation",
) -> None:
    """State the rhyme searched and the distinctions the search ignores.

    nasal_merged tells whether some result matched only because coda
    nasals are merged, and final_vowels_merged whether one matched only
    because an unstressed final i or u counts as e or o; each is listed
    only then, as they rarely matter. notation_key is the session key of
    the IPA/SAMPA selector, one per page.
    """
    labels = {"open_vowels": tr("Vogais abertas e fechadas")}
    neutralized = [labels[code] for code in merged_distinctions(query, language)]
    if nasal_merged:
        neutralized.append(tr("Arquifonema nasal"))
    if final_vowels_merged:
        neutralized.append(tr("Vogais átonas finais *i*/*e* e *u*/*o*"))
    if query.mode == "assonant":
        vowels = query.key.replace(",", "-")
        with st.container(
            horizontal=True, vertical_alignment="center", gap="small"
        ):
            st.caption(
                tr("Busca de rima **asonante**: {vowels}").format(vowels=vowels),
                width="content",
            )
            symbols_link()
    else:
        # The selector follows the sentence but sets its notation; a change
        # reruns the page, so its stored value is current.
        notation = st.session_state.get(notation_key, "AFI")
        ending = ending_notation(query.ending, language, notation)
        # Silaba's SAMPA can contain "_", which Markdown would read as italics.
        ending = ending.replace("_", "\\_")
        with st.container(
            horizontal=True, vertical_alignment="center", gap="small"
        ):
            st.caption(
                tr("Busca de rima **consonante**: [{ending}]").format(
                    ending=ending
                ),
                width="content",
            )
            # The values stay "AFI"/"SAMPA" (ending_notation reads them);
            # only their labels are translated (AFI is IPA in English).
            st.radio(
                tr("Notación"),
                ["AFI", "SAMPA"],
                format_func=tr,
                horizontal=True,
                label_visibility="collapsed",
                key=notation_key,
                width="content",
            )
            symbols_link()
    if neutralized:
        st.caption(neutralized_caption(neutralized))



def parse_sequence(text: str, language: str) -> RhymeQuery | None:
    """Parse a rhyme sequence, showing why when it cannot be searched."""
    # Silaba would read the "j" as a glide and find wrong pairs, while no
    # Galician rhyme can have it.
    if language == "gl" and non_galician_spelling(text):
        st.warning(tr("Non se atoparon pares de rima para esta busca e intervalo."))
        return None
    try:
        query = parse_rhyme_query(text, language)
    except ImportError:
        st.error(
            tr(
                "O transcritor fonético non está dispoñible neste servidor. "
                "Proba unha busca asonante (vogais separadas por espazos)."
            )
        )
        return None
    if query is None:
        st.warning(
            tr(
                "Non se puido interpretar a secuencia. Escribe unha terminación "
                "(p. ex. uro) ou vogais separadas por espazos (p. ex. u o)."
            )
        )
    return query


def merges_applied(query: RhymeQuery, pairs: pd.DataFrame) -> tuple[bool, bool]:
    """Tell whether some pair matched only by a nasal or final-vowel merge.

    The values are describe_query's nasal_merged and final_vowels_merged.
    """
    def matched(column: str) -> list[str]:
        return (
            pairs[f"echo_{column}"].where(pairs["search_is_echo"], pairs[column])
            .dropna().astype(str).tolist()
        )

    nasal_merged = query.mode == "consonant" and nasal_merge_applied(
        query.ending, matched("rhyme_phon")
    )
    final_vowels_merged = query.mode == "assonant" and final_vowel_merge_applied(
        query.key, matched("rhyme_vowels")
    )
    return nasal_merged, final_vowels_merged
