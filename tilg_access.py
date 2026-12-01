"""Limit how much TILG verse text each visitor receives.

TILG allows its texts to be read in the app, poem by poem, but not collected as
a whole. Every table that shows Galician verse text therefore passes through
reveal(), which counts the distinct TILG verses sent to each client address and
withholds TILG text once an hourly or daily quota is used up. Verses already
received within the last day can be shown again without counting twice.
"""

import ipaddress
import os
import threading
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from i18n import LOADING, N_, ntr, tr


RESTRICTED = "[restrinxido]"
# The permanent number at the end of a poem's xml:id, with a sub-poem's suffix
# ("pingai-04391-001"): what is left is the work's text code.
POEM_NUMBER_RE = r"-\d{5}(?:-\d{3})?$"
WORKS_PATH = Path(__file__).parent / "data" / "tilg_works.tsv"
# TILG works exempt from the quota, with the label the app shows for them.
OPEN_WORKS_PATH = Path(__file__).parent / "data" / "tilg_open_works.tsv"
# Set GALAPAVIS_TILG_DEBUG=1 to show the visitor's remaining quota.
DEBUG = os.environ.get("GALAPAVIS_TILG_DEBUG", "").strip() == "1"
HOURLY_LIMIT = 3000
DAILY_LIMIT = 10000
HOUR = 3600
DAY = 24 * HOUR
# Stanza and enjambment tables join consecutive verses into one cell.
VERSE_SEPARATOR = " | "
# Shown with tr() (module constants are evaluated once for every session).
LIMIT_MESSAGE = N_(
    "Alcanzouse o límite de versos do corpus TILG que se poden mostrar "
    "nun período de tempo. O texto deses versos volverá estar dispoñible "
    "{when}; mentres, móstranse os metadatos e as anotacións."
)
TOO_LONG_MESSAGE = N_(
    "Esta táboa contén máis versos do corpus TILG dos que se poden mostrar "
    "dunha vez, así que só se mostran os metadatos e as anotacións."
)

# A module global survives reruns and is shared by every session in the
# process, so reloading the page does not reset a client's count.
_lock = threading.Lock()
# client address -> {verse text: time it was first sent}
_ledger: dict[str, dict[str, float]] = {}
_last_sweep = 0.0


@st.cache_resource(max_entries=1, show_spinner=LOADING)
def tilg_verses(
    _corpus: pd.DataFrame, corpus_key: str, works_path: str, works_modified_ns: int
) -> frozenset[str]:
    """Return the verse texts of the works distributed by TILG.

    Works are identified by text code (the prefix of ``poem_xml_id``), since
    a TILG edition can share author and title with a public one (Rosalía's
    Cantares Gallegos: roscan and castro-cantares-1ed). Older lists without
    codes are matched by author key and title. Verses whose text also occurs
    in a public work are left out: they are freely available anyway, and
    counting them would meter the public edition too. So are the verses of
    the TILG works whose ``status`` is ``open`` (see tilg_open_works.tsv):
    they are shown without a quota, though they stay TILG works.
    """
    del corpus_key, works_modified_ns
    works = pd.read_csv(
        works_path, sep="\t", dtype="string", keep_default_na=False
    )
    if "text_code" in works.columns and "poem_xml_id" in _corpus.columns:
        codes = _corpus["poem_xml_id"].astype("string").str.replace(
            POEM_NUMBER_RE, "", regex=True
        )
        is_tilg = codes.isin(set(works["text_code"])).fillna(False).to_numpy(bool)
        if "status" in works.columns:
            open_codes = set(works.loc[works["status"].eq("open"), "text_code"])
            is_open = codes.isin(open_codes).fillna(False).to_numpy(bool)
        else:
            is_open = None
    else:
        is_open = None
        keys = pd.MultiIndex.from_frame(
            _corpus[["wikidata_key", "book_title"]].astype("string").fillna("")
        )
        is_tilg = keys.isin(
            pd.MultiIndex.from_frame(works[["wikidata_key", "book_title"]])
        )
    metered = is_tilg if is_open is None else is_tilg & ~is_open
    texts = _corpus.loc[metered, "verse_text"].dropna().astype(str)
    public = set(_corpus.loc[~is_tilg, "verse_text"].dropna().astype(str))
    # The redacted corpus carries no TILG text to protect.
    return frozenset(texts[texts.ne(RESTRICTED) & ~texts.isin(public)])


def has_tilg_works(path: Path = WORKS_PATH) -> bool:
    """Whether this copy of the app has TILG works: the public release of the
    code has an empty list (header only), as it has no TILG text."""
    if not path.is_file():
        return False
    return len(path.read_text(encoding="utf-8").splitlines()) > 1


def open_work_labels(path: Path = OPEN_WORKS_PATH) -> dict[str, str]:
    """Return text code -> label of the TILG works exempt from the quota."""
    if not path.is_file():
        return {}
    works = pd.read_csv(path, sep="\t", dtype="string", keep_default_na=False)
    return dict(zip(works["text_code"], works["label"]))


def address_key(address: str) -> str:
    """Group an address with the others its owner can freely switch to."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if parsed.version == 6 and parsed.ipv4_mapped:
        return str(parsed.ipv4_mapped)
    if parsed.version == 6:
        # A single connection or server is usually given a whole /64 block.
        return str(ipaddress.ip_network(f"{parsed}/64", strict=False))
    return str(parsed)


def client_key() -> str:
    """Identify the visitor's address as seen by the reverse proxy."""
    # The reverse proxy appends the connecting address to any X-Forwarded-For
    # value the browser sent, so only the last entry can be trusted.
    forwarded = st.context.headers.get("X-Forwarded-For", "")
    if forwarded:
        return address_key(forwarded.split(",")[-1].strip())
    return address_key(st.context.ip_address or "localhost")


def _sweep(now: float) -> None:
    """Drop entries older than a day, and clients with none left."""
    global _last_sweep
    if now - _last_sweep < 300:
        return
    _last_sweep = now
    for client in list(_ledger):
        seen = _ledger[client]
        for verse in [verse for verse, sent in seen.items() if now - sent > DAY]:
            del seen[verse]
        if not seen:
            del _ledger[client]


def _admit(client: str, verses: set[str], now: float) -> float | None:
    """Record verses if the quota allows; otherwise return seconds to wait."""
    with _lock:
        _sweep(now)
        seen = _ledger.setdefault(client, {})
        new = verses.difference(seen)
        if not new:
            return None
        times = sorted(sent for sent in seen.values() if now - sent <= DAY)
        last_hour = [sent for sent in times if now - sent <= HOUR]
        wait = 0.0
        # Room frees up as the oldest counted verses leave each window.
        if len(last_hour) + len(new) > HOURLY_LIMIT:
            excess = len(last_hour) + len(new) - HOURLY_LIMIT
            wait = max(wait, last_hour[excess - 1] + HOUR - now)
        if len(times) + len(new) > DAILY_LIMIT:
            excess = len(times) + len(new) - DAILY_LIMIT
            wait = max(wait, times[excess - 1] + DAY - now)
        if wait:
            return wait
        seen.update(dict.fromkeys(new, now))
        return None


def quota_left(client: str, now: float) -> tuple[int, int]:
    """Return the verses client may still receive this hour and today."""
    with _lock:
        sent = list(_ledger.get(client, {}).values())
    last_hour = sum(now - time_sent <= HOUR for time_sent in sent)
    last_day = sum(now - time_sent <= DAY for time_sent in sent)
    return HOURLY_LIMIT - last_hour, DAILY_LIMIT - last_day


def show_debug_status() -> None:
    """Show the visitor's address and remaining quota when debugging."""
    if not DEBUG or not st.session_state.get("tilg_verses"):
        return
    client = client_key()
    hour, day = quota_left(client, time.time())
    st.sidebar.caption(
        f"TILG: {hour} left this hour · {day} left today · client {client}"
    )


def _when(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    if minutes < 90:
        if minutes == 1:
            return tr("dentro dun minuto")
        return ntr(
            "dentro de {n} minuto", "dentro de {n} minutos", minutes
        ).format(n=minutes)
    hours = round(minutes / 60)
    return ntr("dentro de {n} hora", "dentro de {n} horas", hours).format(n=hours)


def _translate_restricted(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Show the RESTRICTED placeholder in the session's language.

    reveal() returns a frame meant only for display, so the placeholder can be
    translated there; the data and the comparisons with RESTRICTED keep the
    Galician value. Cells may join several verses (VERSE_SEPARATOR).
    """
    shown = tr(RESTRICTED)
    if shown == RESTRICTED:
        return frame
    present = [column for column in columns if column in frame.columns]
    if not present:
        return frame
    frame = frame.copy()
    for column in present:
        values = frame[column]
        is_text = values.map(lambda value: isinstance(value, str))
        if is_text.any():
            frame.loc[is_text, column] = values[is_text].str.replace(
                RESTRICTED, shown, regex=False
            )
    return frame


def reveal(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Return frame as it may be shown, with TILG text withheld over quota.

    The RESTRICTED placeholder (withheld here, or already in the redacted
    corpus) is shown in the session's language.
    """
    return _translate_restricted(_withhold(frame, columns), columns)


def _withhold(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """frame with TILG text replaced by RESTRICTED once over quota."""
    verses_of_interest = st.session_state.get("tilg_verses", frozenset())
    if not verses_of_interest or frame.empty:
        return frame
    hits: dict[str, pd.Index] = {}
    verses: set[str] = set()
    for column in columns:
        parts = (
            frame[column]
            .reset_index(drop=True)
            .dropna()
            .astype(str)
            .str.split(VERSE_SEPARATOR, regex=False)
            .explode()
        )
        is_tilg = parts.map(verses_of_interest.__contains__).astype(bool)
        if is_tilg.any():
            hits[column] = parts.index[is_tilg].unique()
            verses.update(parts[is_tilg])
    if not verses:
        return frame
    if len(verses) > min(HOURLY_LIMIT, DAILY_LIMIT):
        st.info(tr(TOO_LONG_MESSAGE))
    else:
        wait = _admit(client_key(), verses, time.time())
        if wait is None:
            return frame
        st.info(tr(LIMIT_MESSAGE).format(when=_when(wait)))
    shown = frame.copy()
    for column, positions in hits.items():
        shown.iloc[positions, shown.columns.get_loc(column)] = RESTRICTED
    return shown
