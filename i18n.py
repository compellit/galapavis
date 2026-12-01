"""Interface language: Galician (the default, and the language of the code's
strings) or English.

The texts shown to visitors are written in Galician in the code, wrapped in
tr() (ntr() for plurals, ptr() for a text that needs another translation
in one place); the English translations are in
locale/en/LC_MESSAGES/messages.po, compiled to messages.mo, which the app
reads (gettext). A text with no translation is shown in Galician. To update
the catalog after changing texts, see "Translations" in README.md
(scripts/update_translations.sh).

Only what is displayed is translated: dataframe columns, option values and
session-state keys stay in Galician, and pages translate them where they are
shown (labels, column_config, chart titles, format_func).

The language is chosen per session, since Streamlit serves every visitor from
one process (hence no gettext.install()). It is kept in session state and in
the URL parameter "lang" ("?lang=en"; Galician has none), so that a shared
link, a reload or a link opened in a new browser tab keeps it. Links between
pages carry the parameter (language_query, with_language).
"""

from __future__ import annotations

import gettext
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

import streamlit as st

LOCALE_DIR = Path(__file__).parent / "locale"
DOMAIN = "messages"
DEFAULT_LANGUAGE = "gl"
# Language code: its label in the switcher (the code itself, to keep the
# menu small), in the switcher's order.
LANGUAGES = {"gl": "gl", "en": "en"}
LANGUAGE_KEY = "ui_language"
LANGUAGE_PARAM = "lang"


def _translations(language: str) -> gettext.NullTranslations:
    """The compiled catalog of language (Galician needs none).

    Read again when the .mo file changes, so that a running server shows a
    recompiled catalog without a restart.
    """
    if language == DEFAULT_LANGUAGE:
        return gettext.NullTranslations()
    path = LOCALE_DIR / language / "LC_MESSAGES" / f"{DOMAIN}.mo"
    try:
        modified_ns = path.stat().st_mtime_ns
    except OSError:
        modified_ns = 0
    return _load_translations(language, modified_ns)


@lru_cache(maxsize=4)
def _load_translations(language: str, modified_ns: int) -> gettext.NullTranslations:
    """Read the catalog file itself: gettext.translation() keeps its own
    cache by path, which would return the old catalog after a recompile."""
    del modified_ns  # Part of the cache key only.
    path = LOCALE_DIR / language / "LC_MESSAGES" / f"{DOMAIN}.mo"
    try:
        with path.open("rb") as catalog:
            return gettext.GNUTranslations(catalog)
    except OSError:
        return gettext.NullTranslations()


def current_language(state: Mapping | None = None) -> str:
    """The session's interface language ("gl" until the visitor changes it)."""
    if state is None:
        try:
            state = st.session_state
        except Exception:  # noqa: BLE001 - outside a Streamlit run
            return DEFAULT_LANGUAGE
    language = state.get(LANGUAGE_KEY, DEFAULT_LANGUAGE)
    return language if language in LANGUAGES else DEFAULT_LANGUAGE


def is_english() -> bool:
    return current_language() == "en"


def tr(message: str) -> str:
    """message (Galician) in the session's language."""
    return _translations(current_language()).gettext(message)


def ptr(context: str, message: str) -> str:
    """message translated for one use (context), when the same Galician text
    needs another English one there (e.g. the tab "Acentos", "Stress
    patterns", besides the sidebar's "Acentos", "Stress")."""
    return _translations(current_language()).pgettext(context, message)


def ntr(singular: str, plural: str, n: int) -> str:
    """The singular or plural Galician text for n, in the session's language."""
    return _translations(current_language()).ngettext(singular, plural, n)


def N_(message: str) -> str:
    """Mark message for translation where it is defined (a module constant,
    evaluated once for every session) and translate it with tr() where it is
    shown."""
    return message


def sync_language_from_url() -> None:
    """Take the language from the URL, or put the session's language in it.

    Run at the start of every page run (streamlit_ern.py). A "lang" parameter
    (a shared link, a new browser tab) sets the language; links that drop it
    (Streamlit's own page navigation) get it back, so the address bar always
    shows the language that is not the default.
    """
    requested = st.query_params.get(LANGUAGE_PARAM)
    if requested in LANGUAGES:
        st.session_state[LANGUAGE_KEY] = requested
    language = current_language()
    if language == DEFAULT_LANGUAGE:
        if LANGUAGE_PARAM in st.query_params:
            del st.query_params[LANGUAGE_PARAM]
    elif requested != language:
        st.query_params[LANGUAGE_PARAM] = language


def language_query() -> dict[str, str]:
    """The URL parameters that keep the language on a link to another page."""
    language = current_language()
    return {} if language == DEFAULT_LANGUAGE else {LANGUAGE_PARAM: language}


def with_language(href: str) -> str:
    """A relative link (e.g. "privacidade", "./") that keeps the language."""
    query = language_query()
    if not query:
        return href
    separator = "&" if "?" in href else "?"
    return f"{href}{separator}{urlencode(query)}"


def set_language(language: str) -> None:
    """Switch the session to language (a callback of the switcher)."""
    st.session_state[LANGUAGE_KEY] = language
    if language == DEFAULT_LANGUAGE:
        if LANGUAGE_PARAM in st.query_params:
            del st.query_params[LANGUAGE_PARAM]
    else:
        st.query_params[LANGUAGE_PARAM] = language


def tr_value(value: object) -> object:
    """A data value shown as is (e.g. "Galego", "Consonante"), translated
    when the catalog has it; other values (names, numbers, missing values)
    are returned unchanged. For Series.map and format_func. Data values that
    appear in no tr() call are marked for extraction in ui_values.py."""
    if isinstance(value, str) and value:
        return tr(value)
    return value


def translated_column_config(
    columns, config: Mapping[str, object] | None = None
) -> dict[str, object]:
    """column_config for st.dataframe that shows the Galician column names
    of columns translated, keeping each column's own settings in config.

    A column with a label of its own keeps it (translate it with tr() where
    it is set); a column hidden with None stays hidden.
    """
    result: dict[str, object] = dict(config or {})
    for column in columns:
        if not isinstance(column, str):
            continue
        setting = result.get(column, "")
        if setting is None:
            continue
        if setting == "":
            result[column] = tr(column)
        elif isinstance(setting, str):
            result[column] = tr(setting)
        elif isinstance(setting, dict) and not setting.get("label"):
            result[column] = {**setting, "label": tr(column)}
    return result


class LazyText(str):
    """A text translated each time Streamlit converts it with str(), for the
    arguments fixed once for every session, such as show_spinner= in cache
    decorators (Streamlit 1.64 passes the spinner text through str()). Mark
    the text with N_ so that it is extracted."""

    def __str__(self) -> str:
        return tr(str.__str__(self))


# The spinner text of the cached functions: show_spinner=LOADING.
LOADING = LazyText(N_("Cargando…"))
