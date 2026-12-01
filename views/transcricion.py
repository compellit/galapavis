"""Symbols of the phonetic transcriptions shown by the rhyme search.

Linked from the rhyme page and left out of the sidebar. The table says what
each symbol means when a transcriber writes it (Silaba for Galician,
PyCotovia for Spanish), in the notation of rhyme_phonetics.ending_notation().
Most examples are the transcribers' own endings; a transcriber need not
write every symbol (PyCotovia writes n, not ɱ, before f).
"""

import pandas as pd
import streamlit as st

from i18n import N_, tr


# (IPA, Galician SAMPA, Spanish SAMPA, Galician example, Spanish example).
# An empty symbol or example means the sound does not occur in that language.
SYMBOLS = [
    ("a", "a", "a", ("casa", "ˈa.sa", '"a.sa'), ("casa", "ˈa.sa", '"a.sa')),
    ("e", "e", "e", ("verde", "ˈeɾ.ðe", '"er.De'), ("verde", "ˈeɾ.ðe", '"er.De')),
    ("ɛ", "E", "", ("terra", "ˈɛ.ra", '"E.Ra'), None),
    ("i", "i", "i", ("fío", "ˈi.o", '"i.o'), ("hilo", "ˈi.lo", '"i.lo')),
    ("o", "o", "o", ("lobo", "ˈo.βo", '"o.Bo'), ("lobo", "ˈo.βo", '"o.Bo')),
    ("ɔ", "O", "", ("porta", "ˈɔɾ.ta", '"Or.ta'), None),
    ("u", "u", "u", ("lúa", "ˈu.a", '"u.a'), ("luna", "ˈu.na", '"u.na')),
    ("j", "j", "j", ("pai", "ˈaj", '"aj'), ("aire", "ˈaj.ɾe", '"aj.re')),
    ("w", "w", "w", ("pouco", "ˈow.ko", '"ow.ko'), ("causa", "ˈaw.sa", '"aw.sa')),
    ("p", "p", "p", ("copa", "ˈɔ.pa", '"O.pa'), ("copa", "ˈo.pa", '"o.pa')),
    ("b", "b", "b", ("pomba", "ˈɔm.ba", '"Om.ba'), ("sombra", "ˈom.bɾa", '"om.bra')),
    ("β", "B", "B", ("cabo", "ˈa.βo", '"a.Bo'), ("cabo", "ˈa.βo", '"a.Bo')),
    ("t", "t", "t", ("gato", "ˈa.to", '"a.to'), ("gato", "ˈa.to", '"a.to')),
    ("d", "d", "d", ("onda", "ˈon.da", '"on.da'), ("onda", "ˈon.da", '"on.da')),
    ("ð", "D", "D", ("nado", "ˈa.ðo", '"a.Do'), ("nado", "ˈa.ðo", '"a.Do')),
    ("k", "k", "k", ("boca", "ˈo.ka", '"o.ka'), ("boca", "ˈo.ka", '"o.ka')),
    ("ɡ", "g", "g", ("longo", "ˈoŋ.ɡo", '"oN.go'), ("tengo", "ˈeŋ.ɡo", '"eN.go')),
    ("ɣ", "G", "G", ("lago", "ˈa.ɣo", '"a.Go'), ("lago", "ˈa.ɣo", '"a.Go')),
    ("f", "f", "f", ("bafo", "ˈa.fo", '"a.fo'), ("rifa", "ˈi.fa", '"i.fa')),
    ("θ", "T", "T", ("cruz", "ˈuθ", '"uT'), ("cruz", "ˈuθ", '"uT')),
    ("s", "s", "s", ("casa", "ˈa.sa", '"a.sa'), ("casa", "ˈa.sa", '"a.sa')),
    ("ʃ", "S", "", ("caixa", "ˈaj.ʃa", '"aj.Sa'), None),
    ("x", "", "x", None, ("ojo", "ˈo.xo", '"o.xo')),
    ("tʃ", "tS", "tS", ("racha", "ˈa.tʃa", '"a.tSa'), ("noche", "ˈo.tʃe", '"o.tSe')),
    ("m", "m", "m", ("gama", "ˈa.ma", '"a.ma'), ("gama", "ˈa.ma", '"a.ma')),
    ("n", "n", "n", ("onda", "ˈon.da", '"on.da'), ("luna", "ˈu.na", '"u.na')),
    ("ɲ", "J", "J", ("viño", "ˈi.ɲo", '"i.Jo'), ("niño", "ˈi.ɲo", '"i.Jo')),
    ("ŋ", "N", "N", ("unha", "ˈu.ŋa", '"u.Na'), ("banco", "ˈaŋ.ko", '"aN.ko')),
    ("ɱ", "F", "F", ("trunfo", "ˈuɱ.fo", '"uF.fo'), ("triunfo", "ˈuɱ.fo", '"uF.fo')),
    ("l", "l", "l", ("vela", "ˈɛ.la", '"E.la'), ("vela", "ˈe.la", '"e.la')),
    ("ʎ", "L", "Z", ("filla", "ˈi.ʎa", '"i.La'), ("calle", "ˈa.ʎe", '"a.Ze')),
    ("ɾ", "r", "r", ("caro", "ˈa.ɾo", '"a.ro'), ("caro", "ˈa.ɾo", '"a.ro')),
    ("r", "R", "rr", ("terra", "ˈɛ.ra", '"E.Ra'), ("perro", "ˈe.ro", '"e.rro')),
]


def example_cells(entry: tuple[str, str, str] | None) -> list[str]:
    """Return the word, IPA and SAMPA cells of an example, empty if none."""
    return list(entry) if entry else ["", "", ""]


# Column keys, display labels (translated where shown) and pixel widths.
# Fixed widths, with the table sized to them, keep one-character columns
# narrow.
COLUMNS = [
    ("ipa", N_("AFI"), 45), ("sampa_gl", N_("SAMPA gal"), 85),
    ("sampa_es", N_("SAMPA spa"), 90),
    ("word_gl", N_("Galego"), 78), ("ipa_gl", N_("AFI"), 78), ("x_gl", "SAMPA", 78),
    ("word_es", N_("Castelán"), 78), ("ipa_es", N_("AFI"), 78), ("x_es", "SAMPA", 78),
]
CENTRED = {"ipa", "sampa_gl", "sampa_es"}


def symbols_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            [ipa, gl_sampa, es_sampa, *example_cells(gl), *example_cells(es)]
            for ipa, gl_sampa, es_sampa, gl, es in SYMBOLS
        ],
        columns=[key for key, _, _ in COLUMNS],
    )


st.header(tr("Transcrición fonética"))
st.markdown(
    tr(
        "Na busca por rimas, a secuencia introducida transcríbese "
        "automaticamente e compárase coas terminacións dos versos. A "
        "transcrición pode amosarse no Alfabeto Fonético Internacional (AFI) "
        "ou en SAMPA, que representa os símbolos do AFI con caracteres ASCII. "
        "As terminacións comezan na vogal tónica, marcada con ˈ en AFI e con "
        '" en SAMPA; o punto separa as sílabas.'
    )
    + "\n\n"
    + tr(
        "Na comparación non se distinguen as vogais abertas e fechadas do "
        "galego (ɛ – e, ɔ – o), nin as consoantes nasais en final de sílaba "
        "(arquifonema nasal: n, m, ŋ, ɱ)."
    )
)
st.dataframe(
    symbols_frame(),
    hide_index=True,
    width="content",
    height=38 + 35 * len(SYMBOLS),
    column_config={
        key: st.column_config.TextColumn(
            tr(label),
            width=width,
            alignment="center" if key in CENTRED else "left",
        )
        for key, label, width in COLUMNS
    },
)
