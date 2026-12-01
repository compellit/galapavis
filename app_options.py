"""Global options in the sidebar's "Opcións" section.

- "Excluír datas estimadas" (on by default): see date_options.py.
- "Excluír outras linguas" (on by default): see language_options.py.
- "Sen *Cancionero* P. Ballesteros" (off by default): see cancionero_option.py.
- "Agrupar anónimos" (off by default): anonymous poems as one more author
  ("Anónimo") in the author selectors and the "Por autoría" pages.

The section's label says how many options differ from their default. An
info icon after "Opcións" links to the page that explains the options
(views/opcions.py); it is placed over the label from outside the expander
(streamlit_ern.py), since a link inside the expander's heading can't be
clicked; the label's "(1 cambiada)" gets a left margin to leave room for it.
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from cancionero_option import EXCLUDE_CANCIONERO_KEY, exclude_cancionero
from corpus_io import not_an_author
from i18n import ntr, tr
from date_options import EXCLUDE_ESTIMATED_KEY, exclude_estimated
from language_options import EXCLUDE_FOREIGN_KEY, exclude_foreign

GROUP_ANONYMOUS_KEY = "group_anonymous"


def group_anonymous(state: Mapping) -> bool:
    """The "Agrupar anónimos" toggle; off until changed."""
    return bool(state.get(GROUP_ANONYMOUS_KEY, False))


def changed_options(state: Mapping) -> int:
    """How many global options differ from their default."""
    return (
        int(not exclude_estimated(state))
        + int(not exclude_foreign(state))
        + int(exclude_cancionero(state))
        + int(group_anonymous(state))
    )


def options_label(state: Mapping) -> str:
    """'Opcións', with ':gray[(1 cambiada)]' / ':gray[(2 cambiadas)]' when changed."""
    changed = changed_options(state)
    if not changed:
        return tr("Opcións")
    count = ntr("({n} cambiada)", "({n} cambiadas)", changed).format(n=changed)
    return f"{tr('Opcións')} :gray[{count}]"


def authors_only(rows: pd.DataFrame, state: Mapping, name_column: str = "author_fullname") -> pd.DataFrame:
    """Rows for the author views: people only, unless anonymous poems are grouped."""
    if group_anonymous(state):
        return rows
    return rows.loc[~not_an_author(rows, name_column=name_column)]


__all__ = [
    "EXCLUDE_CANCIONERO_KEY",
    "EXCLUDE_ESTIMATED_KEY",
    "EXCLUDE_FOREIGN_KEY",
    "GROUP_ANONYMOUS_KEY",
    "authors_only",
    "changed_options",
    "group_anonymous",
    "options_label",
]
