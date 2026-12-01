"""Data preparation and search helpers for the Spanish rhyme page."""

from __future__ import annotations

import re
import hashlib
import unicodedata

import pandas as pd

from rhyme_phonetics import assonance_key, consonant_key


def rhyme_selection_key(prefix: str, rows: pd.DataFrame) -> str:
    """Reset positional widget selections when the underlying results change."""
    columns = [column for column in [
        "row_id", "echo_row_id", "rhyme_type", "_language", "partner_rhyme_word"
    ] if column in rows]
    digest = hashlib.sha256(
        pd.util.hash_pandas_object(rows[columns], index=False).to_numpy().tobytes()
    ).hexdigest()[:16]
    return f"{prefix}_{digest}"


def selected_row_position(positions: list[int], row_count: int) -> int | None:
    """Ignore selections left over from a different table result."""
    if positions and 0 <= positions[0] < row_count:
        return positions[0]
    return None


POEM_KEYS = ["poem_file"]
PAIR_KEYS = ["poem_file", "rhyme", "_pair_partition"]
RHYME_MAX_GAP = 4
PAIR_ECHO_COLUMNS = [
    "_line_position",
    "verse_number",
    "verse_orig",
    "rhyme_word",
    "rhyme_phon",
    "rhyme_key",
    "rhyme_vowels",
    "assonance_key",
]


def rhyme_letter(index: int) -> str:
    """Return a, ..., z, aa, ... for a zero-based group index."""
    label = ""
    while True:
        index, remainder = divmod(index, 26)
        label = chr(ord("a") + remainder) + label
        if index == 0:
            return label
        index -= 1


def normalized_text(value: object) -> str:
    """Return a forgiving search key while preserving Spanish ñ."""
    text = unicodedata.normalize("NFD", str(value).strip().casefold())
    # Treat accents as optional input, but do not collapse ñ into n.
    text = "".join(
        char for char in text
        if not unicodedata.combining(char) or char == "\N{COMBINING TILDE}"
    )
    return unicodedata.normalize("NFC", text)


def display_title(value: object) -> str:
    """Undo the corpus' filename-like title representation."""
    return re.sub(r"_+", " ", str(value)).strip()


def display_author(value: object) -> str:
    """Separate the inverted surname and first name in corpus metadata."""
    return re.sub(r",(?=\S)", ", ", str(value), count=1).strip()


def comparable_text(value: object) -> str:
    text = display_title(value)
    text = normalized_text(text)
    return " ".join(re.findall(r"[\wñ]+", text, flags=re.UNICODE))


def year_matches(
    years: pd.Series,
    year_range: tuple[int, int],
) -> pd.Series:
    """Match dated rows and keep unknown dates only for the full century."""
    matches = years.between(*year_range).fillna(False)
    if year_range == (1800, 1899):
        matches = matches | years.isna()
    return matches


def prepare_rhyme_rows(
    rows: pd.DataFrame,
    rhyme_notation: str = "local4",
) -> pd.DataFrame:
    """Keep nineteenth-century rows and add pair and display metadata."""
    if rhyme_notation not in {"local4", "source"}:
        raise ValueError("Rhyme notation must be 'local4' or 'source'")
    if rhyme_notation == "source" and "rhyme_scheme_local4" not in rows:
        rows = add_rhyme_notations(rows)
    rows = rows.copy()
    years = pd.to_numeric(
        rows["date"].astype("string").str.extract(r"(\d{4})", expand=False),
        errors="coerce",
    )
    rows = rows.loc[years.between(1800, 1899) | years.isna()].copy()
    rows["year"] = years.loc[rows.index].astype("Int64")
    rows["verse_number"] = pd.to_numeric(
        rows["verse_number"], errors="coerce"
    ).astype("Int64")
    rows["stanza_number"] = pd.to_numeric(
        rows["stanza_number"], errors="coerce"
    ).astype("Int64")
    if "rhyme_scope" not in rows.columns:
        rows["rhyme_scope"] = rows["stanza_number"].astype("string")
    for column in ["rhyme_phon", "rhyme_vowels"]:
        if column not in rows.columns:
            rows[column] = pd.NA
    rows["rhyme_key"] = rows["rhyme_phon"].map(
        consonant_key, na_action="ignore"
    )
    rows["assonance_key"] = [
        assonance_key(vowels, ending)
        for vowels, ending in zip(rows["rhyme_vowels"], rows["rhyme_phon"])
    ]
    # Wherever a line has a phonetic ending, its pair type is derived from the
    # endings rather than taken from the source annotation (Rantanplan, for
    # Spanish, groups some words that do not rhyme, such as "deseo-furor").
    derived_pair_type = (
        rows["rhyme_scope"].eq("poem") | rows["rhyme_phon"].notna()
    )
    rows["_pair_partition"] = rows["rhyme_type"].astype("string")
    rows.loc[derived_pair_type, "_pair_partition"] = "derived"
    rows = rows.sort_values(
        ["poem_file", "stanza_number", "verse_number"], kind="stable"
    ).reset_index(drop=True)
    derived_pair_type = rows["_pair_partition"].eq("derived")
    rows["row_id"] = rows.index
    rows["search_word"] = rows["rhyme_word"].map(normalized_text)
    rows["title_display"] = rows["poem_title"].map(display_title)
    rows["author_display"] = rows["author"].map(display_author)

    poem_keys = ["_language", *POEM_KEYS] if "_language" in rows else POEM_KEYS
    pair_keys = ["_language", *PAIR_KEYS] if "_language" in rows else PAIR_KEYS
    rows["_line_position"] = rows.groupby(
        poem_keys, sort=False, dropna=False
    ).cumcount()
    if "rhyme_scheme_source" not in rows:
        rows["rhyme_scheme_source"] = (
            rows["rhyme_scheme"] if "rhyme_scheme" in rows else rows["rhyme"]
        )

    first_lines = rows.groupby(poem_keys, sort=False)["verse_orig"].transform(
        "first"
    )
    rows["is_incipit"] = [
        comparable_text(title) == comparable_text(first_line)
        for title, first_line in zip(rows["poem_title"], first_lines)
    ]

    valid = (
        rows["rhyme"].notna()
        & ~rows["rhyme"].astype("string").isin(["-", ""])
        & rows["rhyme_word"].notna()
    ) & (
        derived_pair_type
        | rows["rhyme_type"].isin(["consonant", "assonant"])
    )
    pairable = rows.loc[valid].copy()
    groups = pairable.groupby(pair_keys, dropna=False, sort=False)
    pairable["_new_segment"] = groups["_line_position"].diff().gt(RHYME_MAX_GAP)
    pairable["_local_segment"] = pairable.groupby(
        pair_keys, dropna=False, sort=False
    )["_new_segment"].cumsum()
    local_keys = [*pair_keys, "_local_segment"]
    groups = pairable.groupby(
        local_keys if rhyme_notation == "local4" else pair_keys,
        dropna=False,
        sort=False,
    )
    for column in PAIR_ECHO_COLUMNS:
        pairable[f"echo_{column}"] = groups[column].shift(-1)
    pairable["echo_row_id"] = groups["row_id"].shift(-1).astype("Int64")
    derived = pairable["_pair_partition"].eq("derived")
    same_phon = (
        pairable["rhyme_key"].notna()
        & pairable["rhyme_key"].astype("string").eq(
            pairable["echo_rhyme_key"].astype("string")
        )
    ).fillna(False)
    same_vowels = (
        pairable["assonance_key"].notna()
        & pairable["assonance_key"].astype("string").eq(
            pairable["echo_assonance_key"].astype("string")
        )
    ).fillna(False)
    pairable.loc[derived & same_phon, "rhyme_type"] = "consonant"
    pairable.loc[derived & ~same_phon & same_vowels, "rhyme_type"] = "assonant"
    pairable.loc[derived & ~same_phon & ~same_vowels, "echo_row_id"] = pd.NA

    # Assign local display letters only to connected, accepted pairs. Distant
    # recurrences receive fresh letters, while nearby chains can span stanzas.
    pairable["_component"] = groups.ngroup()
    accepted = pairable.loc[pairable["echo_row_id"].notna()]
    members = pd.concat([
        accepted[["row_id", "_component"]],
        accepted[["echo_row_id", "_component"]].rename(
            columns={"echo_row_id": "row_id"}
        ),
    ]).drop_duplicates("row_id").set_index("row_id")["_component"]
    rows["_component"] = rows["row_id"].map(members)
    if "rhyme_scheme_local4" not in rows:
        rows["rhyme_scheme_local4"] = "-"
        for _, poem in rows.groupby(poem_keys, sort=False, dropna=False):
            components = poem["_component"].dropna().unique()
            labels = {component: rhyme_letter(i) for i, component in enumerate(components)}
            rows.loc[poem.index, "rhyme_scheme_local4"] = (
                poem["_component"].map(labels).fillna("-")
            )
    rows["rhyme_scheme"] = rows[
        "rhyme_scheme_local4" if rhyme_notation == "local4" else "rhyme_scheme_source"
    ]

    echo_columns = [
        "row_id",
        *[f"echo_{column}" for column in PAIR_ECHO_COLUMNS],
        "echo_row_id",
    ]
    prepared = rows.merge(pairable[echo_columns], on="row_id", how="left")
    pair_types = pairable.set_index("row_id")["rhyme_type"]
    prepared["rhyme_type"] = prepared["row_id"].map(pair_types).fillna(
        prepared["rhyme_type"]
    )
    return prepared


def add_rhyme_notations(rows: pd.DataFrame) -> pd.DataFrame:
    """Persist original and four-position local letters without display metadata."""
    source = rows.drop(columns="rhyme_scheme_local4", errors="ignore").copy()
    source["_source_order"] = range(len(source))
    prepared = prepare_rhyme_rows(source, rhyme_notation="local4").sort_values(
        "_source_order", kind="stable"
    )
    result = rows.copy()
    for column in ["rhyme_scheme_source", "rhyme_scheme_local4"]:
        result[column] = prepared[column].to_numpy()
    return result


def matching_pairs(
    rows: pd.DataFrame,
    matches: pd.Series,
    echo_matches,
    rhyme_types: list[str],
    year_range: tuple[int, int],
    first_verse_only: bool = True,
) -> pd.DataFrame:
    """Return pairs whose first line matches, and optionally their second.

    ``echo_matches`` is called only for bidirectional searches, since it can
    be costly. ``matched_rhyme_word`` is the rhyme word of the matching line
    and ``partner_rhyme_word`` that of the other line.
    """
    if not rhyme_types:
        return rows.iloc[0:0].copy()
    eligible = (
        rows["rhyme_type"].isin(rhyme_types)
        & year_matches(rows["year"], year_range)
        & rows["echo_row_id"].notna()
    )
    forward = rows.loc[eligible & matches].copy()
    forward["search_is_echo"] = False
    forward["matched_rhyme_word"] = forward["rhyme_word"]
    forward["partner_rhyme_word"] = forward["echo_rhyme_word"]
    forward["matched_rhyme_key"] = forward["rhyme_key"]
    forward["partner_rhyme_key"] = forward["echo_rhyme_key"]
    if first_verse_only:
        return forward

    reverse = rows.loc[eligible & echo_matches()].copy()
    reverse["search_is_echo"] = True
    reverse["matched_rhyme_word"] = reverse["echo_rhyme_word"]
    reverse["partner_rhyme_word"] = reverse["rhyme_word"]
    reverse["matched_rhyme_key"] = reverse["echo_rhyme_key"]
    reverse["partner_rhyme_key"] = reverse["rhyme_key"]
    return (
        pd.concat([forward, reverse], ignore_index=False)
        .drop_duplicates(subset="row_id", keep="first")
        .sort_values(["poem_file", "verse_number"], kind="stable")
    )


def find_pairs(
    rows: pd.DataFrame,
    word: str,
    rhyme_types: list[str],
    year_range: tuple[int, int],
    first_verse_only: bool = True,
) -> pd.DataFrame:
    """Find rhyme pairs containing ``word``, optionally only in verse one."""
    key = normalized_text(word)
    if not key:
        return rows.iloc[0:0].copy()
    return matching_pairs(
        rows,
        rows["search_word"].eq(key),
        lambda: rows["echo_rhyme_word"].map(normalized_text).eq(key),
        rhyme_types,
        year_range,
        first_verse_only,
    )


def find_pairs_by_rhyme(
    rows: pd.DataFrame,
    column: str,
    key: str,
    rhyme_types: list[str],
    year_range: tuple[int, int],
    first_verse_only: bool = True,
) -> pd.DataFrame:
    """Find pairs whose rhyme ``column`` (rhyme_key or assonance_key) is key."""
    def equals_key(values: pd.Series) -> pd.Series:
        return values.astype("string").eq(key).fillna(False).astype(bool)

    return matching_pairs(
        rows,
        equals_key(rows[column]),
        lambda: equals_key(rows[f"echo_{column}"]),
        rhyme_types,
        year_range,
        first_verse_only,
    )


def word_variant_key(word: object, ending: object) -> str:
    """Group the spellings of a rhyme word that rhyme alike.

    Accents and case are ignored ("día", "dia", "Día"), but only between
    spellings with the same rhyme ending, so that "esta" and "está" or
    "paso" and "pasó" stay apart. A monosyllable keeps its accent, which
    usually tells two words apart ("nos" and "nós", "pe" and "pé").
    """
    text = str(word)
    ending = "" if pd.isna(ending) else str(ending)
    plain = normalized_text(text)
    if len(re.findall(r"[aeiouy]+", plain)) <= 1 and "." not in ending:
        plain = unicodedata.normalize("NFC", text.strip().casefold())
    return f"{plain}\t{ending}"


def word_keys(pairs: pd.DataFrame, column: str) -> pd.Series:
    """Return the word_variant_key of each pair's word in ``column``.

    The ending is in the column of the same name with "key" for "word"
    (rhyme_word: rhyme_key, partner_rhyme_word: partner_rhyme_key); without
    it, spellings are grouped regardless of their ending.
    """
    endings = pairs.get(
        column.removesuffix("word") + "key", pd.Series(pd.NA, index=pairs.index)
    )
    return pd.Series(
        [word_variant_key(word, ending) for word, ending in zip(pairs[column], endings)],
        index=pairs.index,
        dtype="object",
    )


def variant_label(words: pd.Series) -> str:
    """Name a group of spellings, the most frequent first: "día (dia)".

    Spellings that differ only in case are one variant, written as most
    often in the corpus.
    """
    words = words.astype(str)
    folded = words.str.casefold()
    order = folded.value_counts(sort=False).reset_index()
    order.columns = ["folded", "count"]
    order = order.sort_values(["count", "folded"], ascending=[False, True])
    names = [
        words.loc[folded.eq(variant)].value_counts().index[0]
        for variant in order["folded"]
    ]
    return names[0] + (f" ({', '.join(names[1:])})" if len(names) > 1 else "")


def partner_counts(
    pairs: pd.DataFrame,
    column: str = "partner_rhyme_word",
    by_type: bool = False,
    poems: bool = False,
) -> pd.DataFrame:
    """Aggregate the rhyme words in ``column`` in descending frequency order.

    Spellings of a word that rhyme alike are counted together, on one row
    labelled with all of them (word_variant_key, variant_label); the hidden
    column "_word_key" identifies the row for word_pairs(). With by_type,
    also count each word's consonant and assonant pairs; with poems, the
    poems each word's pairs come from ("Poemas").
    """
    type_columns = {"consonant": "Consonante", "assonant": "Asonante"}
    if pairs.empty:
        return pd.DataFrame(columns=[
            "Palabra rima", "Casos", "Proporción",
            *(type_columns.values() if by_type else []),
            *(["Poemas"] if poems else []), "_word_key",
        ])
    keys = word_keys(pairs, column).rename("_word_key")
    grouped = pairs[column].groupby(keys, sort=False)
    counts = pd.DataFrame({
        "Palabra rima": grouped.agg(variant_label),
        "Casos": grouped.size(),
    })
    if by_type:
        by_rhyme_type = (
            pd.crosstab(keys, pairs["rhyme_type"])
            .reindex(columns=list(type_columns), fill_value=0)
            .rename(columns=type_columns)
        )
        counts = counts.join(by_rhyme_type)
    if poems:
        poem_ids = pairs["_language"].astype(str) + "\t" + pairs["poem_file"].astype(str)
        counts["Poemas"] = poem_ids.groupby(keys, sort=False).nunique()
    counts = (
        counts.rename_axis("_word_key")
        .reset_index()
        .sort_values(["Casos", "Palabra rima"], ascending=[False, True])
        .reset_index(drop=True)
    )
    counts["Proporción"] = counts["Casos"] / counts["Casos"].sum()
    columns = ["Palabra rima", "Casos", "Proporción"]
    if by_type:
        columns += list(type_columns.values())
    if poems:
        columns.append("Poemas")
    return counts[[*columns, "_word_key"]]


def selected_word_key(
    pairs: pd.DataFrame, column: str, selection: object
) -> str | None:
    """Return the word_variant_key of a selected row or word, if in pairs.

    ``selection`` is a key stored from the word table, or a rhyme word, as
    when a poem line starts a search; a word is matched exactly first, then
    ignoring accents and case.
    """
    if selection is None or pd.isna(selection) or pairs.empty:
        return None
    keys = word_keys(pairs, column)
    if selection in set(keys):
        return str(selection)
    words = pairs[column].astype(str)
    for same in (
        words.eq(str(selection)),
        words.map(normalized_text).eq(normalized_text(selection)),
    ):
        if same.any():
            return str(keys.loc[same].value_counts().index[0])
    return None


def word_pairs(pairs: pd.DataFrame, column: str, key: str) -> pd.DataFrame:
    """Return the pairs whose word in ``column`` has word_variant_key key."""
    return pairs.loc[word_keys(pairs, column).eq(key)].copy()


def pair_for_poem_line(
    rows: pd.DataFrame, row_id: int
) -> tuple[str, str | None] | None:
    """Search the selected line's word, with an optional existing partner."""
    selected = rows.loc[rows["row_id"].eq(row_id)]
    if selected.empty:
        return None
    line = selected.iloc[0]
    if pd.isna(line["rhyme_word"]) or not str(line["rhyme_word"]).strip():
        return None
    word = str(line["rhyme_word"])
    if pd.notna(line["echo_row_id"]):
        return word, str(line["echo_rhyme_word"])

    previous = rows.loc[rows["echo_row_id"].eq(row_id)]
    if previous.empty:
        return word, None
    call = previous.iloc[-1]
    return word, str(call["rhyme_word"])


def poem_from_context(
    poem: pd.DataFrame,
    highlighted_row_ids: set[int],
    preceding_lines: int = 2,
) -> tuple[pd.DataFrame, int]:
    """Start a poem view shortly before its first highlighted rhyme line."""
    positions = [
        position
        for position, row_id in enumerate(poem["row_id"])
        if int(row_id) in highlighted_row_ids
    ]
    start = max(min(positions) - preceding_lines, 0) if positions else 0
    return poem.iloc[start:].copy(), start
