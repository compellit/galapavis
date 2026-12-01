"""Phonetic rhyme endings shared by the build scripts and the rhyme page."""

from __future__ import annotations

import os
import re
import sys
import threading
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import pandas as pd


STRESS = "^"
VOWELS = "aeiou"
HIGH_VOWELS = "iu"
ACCENTED_VOWELS = "áéíóú"
# Vowels a user may type, mapped to the plain vowels of the vowel signatures.
PLAIN_VOWELS = str.maketrans("áéíóúàèìòùâêîôûü", "aeiouaeiouaeiouu")
# A vendored copy of Galapre's Silaba (see vendor/silaba_gl/README.md).
SILABA_DIR = Path(os.environ.get(
    "GALAPAVIS_SILABA_DIR",
    Path(__file__).resolve().parent / "vendor" / "silaba_gl",
))
# Silaba options and per-word state, as in Galapre's transcribe_with_silaba.py,
# which produced the corpus transcriptions.
SILABA_OPTIONS = SimpleNamespace(
    l=False, i=True, d=False, p=True, s=False, c=True, t=True, r=False,
    h=False, b=True,
)
SILABA_RESET = {
    "entrada": "", "entrada2": None, "entrada_lem": None,
    "entrada_lem2": None, "entrada_vbex": None, "input_word": "",
    "palavra": "", "deep": "",
}
SILABA_LOCK = threading.Lock()


@lru_cache(maxsize=None)
def spanish_syllables(text: str) -> tuple[str, ...]:
    """Transcribe one Spanish word into PyCotovia syllables, stress marked.

    Corrects three PyCotovia errors: unaccented "ui"/"uy" and "iu" are
    stressed on their second vowel ("ruido": "rru^j" -> "rrwi^", "muy":
    "mu^i" -> "mwi^", "viuda": "bi^w" -> "bju^"); a final "y" after the
    stressed vowel is a glide, as a final "i" already is ("soy": "so^i" ->
    "so^j", like "rey": "rre^j"); and a stressed high vowel before a
    non-high one is a hiatus ("veía": "i^a" -> "i^-a"). Also keeps "ñ" in
    words with a written accent (see below).
    """
    # Imported here so that the rhyme page loads on servers without PyCotovia.
    import pycotovia

    text = text.casefold()
    # PyCotovia reads every "ñ" as "n" in a word with a written accent
    # ("áño": "a^-no", "compañía": "kom-pa-ni^-a"), and the rhyme queries
    # get an accent on their first vowel (stress_first_vowel). Such words are
    # transcribed with "ch" for "ñ", which it keeps ("tS"), and "tS" is then
    # turned back into "J".
    swap_enye = "ñ" in text and "ch" not in text and re.search("[áéíóú]", text)
    if swap_enye:
        phonemes = pycotovia.phonemize(text.replace("ñ", "ch"), lang="es", tra=3)
        words = phonemes.replace("tS", "J").split()
    else:
        words = pycotovia.phonemize(text, lang="es", tra=3).split()
    if not words:
        return ()
    transcription = re.sub(r"u\^[ij]", "wi^", words[-1])
    transcription = re.sub(r"i\^[uw]", "ju^", transcription)
    transcription = re.sub(r"([aeo]\^)i", r"\1j", transcription)
    transcription = re.sub(r"([aeo]\^)u", r"\1w", transcription)
    transcription = re.sub(r"([iu])\^(?=[aeo])", r"\1^-", transcription)
    return tuple(transcription.split("-"))


def stressed_tail(syllables: tuple[str, ...]) -> tuple[str, ...]:
    """Return the syllables from the last stressed vowel, unmarked."""
    stressed = [i for i, syllable in enumerate(syllables) if STRESS in syllable]
    # Unstressed monosyllables such as "y" carry no mark: use the last vowel.
    position = stressed[-1] if stressed else len(syllables) - 1
    if position < 0:
        return ()
    head = syllables[position]
    match = re.search(rf"[{VOWELS}](?=\{STRESS})", head) or re.search(
        rf"[{VOWELS}]", head
    )
    if not match:
        return ()
    return tuple(
        syllable.replace(STRESS, "")
        for syllable in (head[match.start():], *syllables[position + 1:])
    )


def nucleus(syllable: str) -> str | None:
    """Return a syllable's main vowel, preferring a non-high one."""
    vowels = [char for char in syllable if char in VOWELS]
    full = [vowel for vowel in vowels if vowel not in HIGH_VOWELS]
    return (full or vowels or [None])[0]


def spanish_vowel_signature(tail: tuple[str, ...]) -> str | None:
    """Return the assonant signature: stressed vowel and final nucleus.

    Glides are written j/w, so the tail starts with the stressed vowel and
    later vowels in its syllable never count.
    """
    if not tail:
        return None
    vowels = [tail[0][0]]
    if len(tail) > 1:
        final = nucleus(tail[-1])
        if final:
            vowels.append(final)
    return ",".join(vowels)


@lru_cache(maxsize=None)
def spanish_rhyme(word: str) -> tuple[str | None, str | None]:
    """Return the phonetic rhyme ending and vowel signature of a word."""
    # PyCotovia sometimes stresses the adjective in "-mente" adverbs
    # ("míseramente"); the rhyme always falls on "mente".
    if word.casefold().endswith("mente"):
        word = "mente"
    tail = stressed_tail(spanish_syllables(word))
    return (".".join(tail) or None), spanish_vowel_signature(tail)


def galician_tail(
    transcription: object, keep_open_vowels: bool = False
) -> object:
    """Extract Galapre's rhyme tail from the final stressed segment.

    Open and closed e/o are merged unless keep_open_vowels is set.
    """
    if pd.isna(transcription):
        return pd.NA
    accented_tail = str(transcription).split('"')[-1]
    match = re.search(r"(([aeiouEO].*[A-Za-z])|[aeiouEO])", accented_tail)
    if not match:
        return pd.NA
    if keep_open_vowels:
        return match.group(0)
    return match.group(0).replace("E", "e").replace("O", "o")


def galician_vowel_signature(tail: object) -> object:
    """Return the assonant signature used by Galapre."""
    if pd.isna(tail):
        return pd.NA
    vowels = re.findall(r"[aeiou]", str(tail))
    if len(vowels) > 2:
        vowels = [vowels[0], vowels[-1]]
    return ",".join(vowels) if vowels else pd.NA


def assonance_key(vowels: object, ending: object = None) -> object:
    """Return the vowel signature compared for assonance.

    Unstressed final i and u count as e and o (Caparrós, Métrica española,
    7.1.2): "cáliz" assonates with "calle" in a-e, "espíritu" with "lino" in
    i-o. The rule needs a final syllable after the stressed one, so it never
    applies to a one-vowel signature. With the ending, a final i or u right
    after another vowel is dropped instead: it is a glide in "víu", "fui" or
    "fraguou" (signatures i, u, o), although Silaba may write it as a vowel.
    """
    if pd.isna(vowels):
        return pd.NA
    parts = str(vowels).split(",")
    if len(parts) != 2 or parts[1] not in HIGH_VOWELS:
        return str(vowels)
    if isinstance(ending, str):
        plain = ending.replace(".", "").replace("_^", "")
        if re.search(r"[aeiouEO][iu][^aeiouEO]*$", plain):
            return parts[0]
    return f"{parts[0]},{'e' if parts[1] == 'i' else 'o'}"


def final_vowel_merge_applied(key: str, matched_vowels: list[str]) -> bool:
    """Tell whether a vowel query matched a line only through assonance_key.

    That is, a line whose own signature ends in an unstressed i or u where
    the query has e or o (its key never ends in i or u when it has two vowels).
    """
    if len(key.split(",")) != 2:
        return False
    return any(
        len(parts) == 2 and parts[1] in HIGH_VOWELS
        for parts in (str(vowels).split(",") for vowels in matched_vowels)
    )


@lru_cache(maxsize=1)
def silaba():
    """Load Galapre's Silaba transcriber once per process.

    Raises ImportError when the Silaba checkout is not available.
    """
    if str(SILABA_DIR) not in sys.path:
        sys.path.insert(0, str(SILABA_DIR))
    import silaba_py

    return silaba_py, silaba_py.Silaba(SILABA_OPTIONS)


@lru_cache(maxsize=4096)
def galician_transcription(word: str) -> str | None:
    """Transcribe one Galician word with Silaba, or None if it fails."""
    module, transcriber = silaba()
    # The transcriber keeps per-word state, and sessions run in threads.
    with SILABA_LOCK:
        for name, value in SILABA_RESET.items():
            setattr(transcriber, name, value)
        try:
            return transcriber.run(word)
        except module.SilabaError:
            return None


def consonant_key(ending: str) -> str:
    """Return a phonetic ending as compared for consonant rhyme.

    Glides (j, w) are ignored, so that "memoria" (o.rja) rhymes with "aurora"
    (o.ra) and "rey" (ej) with "fe" (e): Caparrós counts these as consonant
    rhymes ("consonante simulada" when the glide is in the stressed
    syllable). A glide before the stressed vowel is already outside the
    ending ("canción": on).

    Nasals closing a syllable (n, N, m, F before a consonant, a syllable
    boundary or the end) are merged into one archiphoneme, N: the
    transcriptions assimilate them, but PyCotovia keeps a spelled "m"
    ("solemne" em.ne, "perenne" en.ne). Nasals opening a syllable stay
    distinct (Galician "unha" uN.a, "una" u.na).
    """
    return re.sub(r"[nNmF](?![aeiouEO])", "N", without_glides(ending))


def without_glides(ending: str) -> str:
    return re.sub("[jw]", "", ending)


def nasal_merge_applied(query_ending: str, matched_endings: list[str]) -> bool:
    """Tell whether a match needed coda nasals merged.

    The endings matched the query's consonant_key, so any other difference
    once glides and open vowels are set aside lies in a coda nasal.
    """
    def plain(ending: str) -> str:
        return without_glides(ending).replace("E", "e").replace("O", "o")

    query = plain(query_ending)
    return any(plain(ending) != query for ending in matched_endings)


def galician_word_ending(word: object) -> object:
    """Return the rhyme ending of a Galician word transcribed on its own.

    Spellings Silaba cannot read are normalised (ç -> z, ï/ü -> i/u, grave
    and circumflex accents dropped: "è" -> "e", "câs" -> "cas"). A word
    Silaba leaves unstressed, such as a function word or an old spelling
    without its accent ("unha", "lua"), is stressed on its first syllable:
    at the end of a line, the last word always carries stress.
    """
    if not isinstance(word, str) or not word:
        return pd.NA
    transcription = galician_transcription(
        word.casefold().translate(
            str.maketrans("çïüàèìòùâêîôû", "ziuaeiouaeiou")
        )
    )
    if not transcription:
        return pd.NA
    if '"' not in transcription:
        transcription = '"' + transcription
    return galician_tail(transcription)


@dataclass(frozen=True)
class RhymeQuery:
    """A rhyme-search query as it is matched against the corpus."""

    mode: str  # "consonant" or "assonant"
    key: str  # consonant_key of an ending, or vowel signature such as "u,o"
    # The transcribed ending, before glides and open vowels are merged.
    ending: str | None = field(default=None, compare=False)

    @property
    def column(self) -> str:
        return "rhyme_key" if self.mode == "consonant" else "assonance_key"


def stress_first_vowel(ending: str) -> str:
    """Mark the first vowel as stressed unless the user marked one already.

    A consonant query starts at the stressed vowel, so "ia" means "ía" and
    must not be read as a diphthong.
    """
    if any(char in ACCENTED_VOWELS for char in ending):
        return ending
    return re.sub(
        f"[{VOWELS}]",
        lambda match: ACCENTED_VOWELS[VOWELS.index(match.group(0))],
        ending,
        count=1,
    )


def galician_query_transcription(ending: str) -> str | None:
    """Transcribe a Galician query, stressed on its first vowel.

    The first vowel is accented to stress it (stress_first_vowel), except
    when the query contains "nh": with an accent, Silaba misreads the digraph
    ("únha": "u.na, not uN.a). Such a query is transcribed as written, and its
    first syllable is stressed if Silaba marks none. Transcribing every query
    as written would instead misread others ("axe": "ak.se, not "a.Se).
    """
    if "nh" not in ending.casefold():
        return galician_transcription(stress_first_vowel(ending))
    transcription = galician_transcription(ending)
    if transcription and '"' not in transcription:
        transcription = '"' + transcription
    return transcription


def non_galician_spelling(text: str) -> bool:
    """Tell whether a Galician query uses "j", absent from Galician spelling.

    Silaba reads it as a glide, so "ajs" would wrongly find "máis".
    """
    return "j" in text.casefold()


def parse_rhyme_query(text: str, language: str) -> RhymeQuery | None:
    """Interpret a user's rhyme query for language "es" or "gl".

    Vowels separated by spaces ("u o"), or a single vowel, give an assonant
    vowel signature, with accents ignored and a final i or u read as e or o
    (assonance_key). Any other word-like sequence is
    the orthographic ending from the stressed vowel ("uro", "ente", "ía"),
    transcribed as the corpus was. Returns None when the text cannot be
    interpreted.
    """
    text = unicodedata.normalize("NFC", text.strip().casefold())
    tokens = [token for token in re.split(r"[\s,]+", text) if token]
    if not tokens:
        return None
    plain = [token.translate(PLAIN_VOWELS) for token in tokens]
    if all(len(token) == 1 and token in VOWELS for token in plain):
        vowels = plain if len(plain) <= 2 else [plain[0], plain[-1]]
        return RhymeQuery("assonant", assonance_key(",".join(vowels)))
    if len(tokens) > 1 or not re.fullmatch(r"[^\W\d_]+", tokens[0]):
        return None
    if language == "gl" and non_galician_spelling(tokens[0]):
        return None
    if language == "es":
        tail = spanish_rhyme(stress_first_vowel(tokens[0]))[0]
    else:
        tail = galician_tail(
            galician_query_transcription(tokens[0]), keep_open_vowels=True
        )
    if tail is None or pd.isna(tail):
        return None
    merged = str(tail).replace("E", "e").replace("O", "o")
    return RhymeQuery("consonant", consonant_key(merged), str(tail))


def line_query(
    word: object, ending: object, vowels: object, mode: str, language: str
) -> str | None:
    """Return query text that searches a corpus line's rhyme again.

    For a consonant search, this is the shortest orthographic ending of the
    rhyme word that transcribes to the line's phonetic ending ("pecado" ->
    "ado"). Otherwise, or when no ending matches, it is the vowel signature.
    """
    if mode == "consonant" and isinstance(word, str) and isinstance(ending, str):
        word = word.casefold()
        for start in range(len(word) - 1, -1, -1):
            if word[start].translate(PLAIN_VOWELS) not in VOWELS:
                continue
            query = parse_rhyme_query(word[start:], language)
            if query == RhymeQuery("consonant", consonant_key(ending)):
                return word[start:]
    if isinstance(vowels, str) and vowels:
        return vowels.replace(",", " ")
    return None


# SAMPA-to-IPA tables of each transcriber. Galician reverses Galapre's
# IPA-to-SAMPA table for Silaba (rhyme-gl-wk/src/utils.py and
# silaba_gl/evaluate_silaba_csv.py); "_^" is the X-SAMPA non-syllabic mark.
# Spanish uses PyCotovia's own table. The same symbol can differ: Silaba's Z
# is ʒ, PyCotovia's is ʎ.
GALICIAN_IPA = {
    "tS": "tʃ", "dZ": "dʒ", "J": "ɲ", "L": "ʎ", "N": "ŋ", "F": "ɱ",
    "g": "ɡ", "G": "ɣ", "B": "β", "D": "ð", "S": "ʃ", "Z": "ʒ", "T": "θ",
    "R": "r", "r": "ɾ", "E": "ɛ", "O": "ɔ", "_^": "\u032f",
}


@lru_cache(maxsize=2)
def ipa_table(language: str) -> tuple[dict[str, str], re.Pattern]:
    if language == "es":
        import pycotovia

        table = {
            symbol: ipa for symbol, ipa in pycotovia.COTOVIA2IPA.items()
            if symbol != "#"
        }
    else:
        table = GALICIAN_IPA
    symbols = sorted(table, key=len, reverse=True)
    return table, re.compile("|".join(map(re.escape, symbols)))


def ending_notation(ending: str, language: str, notation: str) -> str:
    """Write an ending from the stressed vowel in IPA or SAMPA, with stress.

    A velar nasal between vowels begins its syllable, as in the Galician
    pronunciation database Silaba is evaluated against ("unha": ˈu.ŋa),
    while Silaba closes the previous syllable with it (uN.a). This changes
    only what is shown, not the endings compared.
    """
    ending = re.sub(r"([aeiouEO])N\.(?=[aeiouEO])", r"\1.N", ending)
    if notation == "SAMPA":
        return '"' + ending
    table, pattern = ipa_table(language)
    return "ˈ" + pattern.sub(lambda match: table[match.group(0)], ending)


def merged_distinctions(query: RhymeQuery, language: str) -> list[str]:
    """Name the distinctions the search ignores for this query.

    Only "open_vowels" so far: Galician e/ɛ and o/ɔ, distinct only under
    stress, so listed when the stressed vowel is e or o. Ignoring glides is
    standard metrical practice and is not listed.
    """
    text = query.ending if query.mode == "consonant" else query.key
    found = []
    if language == "gl" and (text or " ")[0] in "eEoO":
        found.append("open_vowels")
    return found
