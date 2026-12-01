"""The Castelán controls when a copy of the app has no Spanish data.

The public release of the app has the openly licensed Galician corpus only.
Without a page's Spanish data file, its Castelán controls are shown disabled,
with a tooltip saying that the Spanish data are not included: a checkbox or
toggle is off, and a Galego / Castelán choice stays on Galego. With the files
(the live app), nothing changes.

Each page passes whether its own Spanish file exists (``path.is_file()``).
"""

from __future__ import annotations

from collections.abc import MutableMapping

from i18n import N_, tr

SPANISH_MISSING = N_("Os datos en castelán non están incluídos nesta versión.")


def spanish_missing_help() -> str:
    """The tooltip of a disabled Castelán control."""
    return tr(SPANISH_MISSING)


def spanish_widget_args(available: bool) -> dict:
    """Extra arguments of a Castelán checkbox or toggle, or of a Galego /
    Castelán radio or selectbox: disabled, with the tooltip, without the data."""
    if available:
        return {}
    return {"disabled": True, "help": spanish_missing_help()}


def keep_off_without_spanish(
    state: MutableMapping, key: str, available: bool, value: object = False
) -> None:
    """Without the data, set the control's value before it is drawn: False for
    a Castelán checkbox, "Galego" for a language choice.

    Only for widgets drawn without a default (value=, index=), whose value
    comes from the session state.
    """
    if not available:
        state[key] = value
