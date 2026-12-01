"""Privacy note, linked from the footer and left out of the sidebar."""

from pathlib import Path

import streamlit as st

from corpus_io import REDACTED_GALICIAN_DATA_BASENAME, galician_corpus_path
from i18n import tr


APP_ROOT = Path(__file__).resolve().parent.parent
# Only the university server shows TILG text, within a quota that keeps
# client addresses (tilg_access.py); the commercial server keeps none. Tell
# them apart as the app does when loading its data.
if galician_corpus_path(APP_ROOT).name == REDACTED_GALICIAN_DATA_BASENAME:
    QUOTA_PRIVACY = ""
    # Hosted by a commercial provider: no institution is named.
    MAINTAINER = ""
else:
    MAINTAINER = " (CiTIUS, Universidade de Santiago de Compostela)"  # a name: not translated
    QUOTA_PRIVACY = tr(
        "Para limitar o número de versos do TILG que se amosan a cada "
        "visitante, a aplicación garda o enderezo de rede (IP) desde o que se "
        "fai cada consulta, xunto cos versos deste recurso que se amosaron e a "
        "hora de consulta. Estes datos gárdanse só na memoria do servidor "
        "durante 24 horas, e despois bórranse. Non se usan para ningún outro "
        "fin nin se ceden a ninguén."
    )

# As on the help page, links are not underlined.
st.html(
    """
    <style>
      [data-testid="stMain"] a {
        text-decoration: none;
      }
    </style>
    """
)

st.header(tr("Privacidade"))
no_tracking = tr(
    "A aplicación non usa cookies de seguimento nin recolle estatísticas de uso."
)
server_logs = tr(
    "O servidor web rexistra tamén os enderezos IP das visitas nos seus rexistros de acceso, que se borran automaticamente pasados 15 días."
)
contact = tr(
    "O sitio mantéñeo o proxecto COMPEL{maintainer}. Para calquera pregunta sobre estes datos, ou para pedir o acceso a eles ou a súa supresión, pódese escribir a [pablo.ruiz.fabo@usc.gal](mailto:pablo.ruiz.fabo@usc.gal). Tamén se pode reclamar ante a Axencia Española de Protección de Datos ([aepd.es](https://www.aepd.es))."
).format(maintainer=MAINTAINER)
st.markdown(
    f"""
{no_tracking}

{QUOTA_PRIVACY}

{server_logs}

{contact}
"""
)
