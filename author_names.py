"""How the Spanish corpus's author names are shown in the app.

The Spanish corpus writes names as "Surname,First name" (or "Surname, First
name"); the app shows them as "First name Surname", like the Galician
corpus: "Bécquer,Gustavo Adolfo" -> "Gustavo Adolfo Bécquer". Names with no
comma (pseudonyms such as "Bellatrix") stay as they are.

Authors in both corpora take the Galician corpus's form of their name with
SPANISH_SUFFIX, so that the two entries read alike and can still be told
apart where both corpora are mixed: "Castro,Rosalía de" -> "Rosalía de
Castro ES". Name matching cannot find these authors (Pastor Díaz is
"Nicomedes Pastor Díaz y Corbelle" in the Spanish corpus), so they are listed
by hand in GALICIAN_FORMS.

The data files keep their names; the loaders of the Spanish data apply
spanish_author_name.
"""

from __future__ import annotations

import pandas as pd

# Added to the Spanish entry of an author in both corpora.
SPANISH_SUFFIX = " ES"

# Spanish corpus name ("Surname, First name") -> Galician corpus name, for the
# authors in both corpora.
GALICIAN_FORMS = {
    "Castro, Rosalía de": "Rosalía de Castro",
    "Pastor Díaz y Corbelle, Nicomedes": "Nicomedes Pastor Díaz",
    "Abente y Lago, Victorino": "Victorino Abente",
}


def spanish_author_name(value: object) -> object:
    """The app's name for a Spanish corpus author (see the module docstring).

    Missing values are returned unchanged."""
    if value is None or pd.isna(value):
        return value
    name = str(value).strip()
    if "," not in name:
        return name
    surname, first_name = (part.strip() for part in name.split(",", 1))
    galician_form = GALICIAN_FORMS.get(f"{surname}, {first_name}")
    if galician_form:
        return galician_form + SPANISH_SUFFIX
    return f"{first_name} {surname}".strip()


def spanish_author_names(names: pd.Series) -> pd.Series:
    """spanish_author_name for a column, as strings."""
    return names.map(spanish_author_name).astype("string")
