from pathlib import Path

import streamlit as st

from corpus_io import REDACTED_GALICIAN_DATA_BASENAME, galician_corpus_path
from i18n import tr
from spanish_meters import SPANISH_DATA
from tilg_access import has_tilg_works


APP_ROOT = Path(__file__).resolve().parent.parent
# The commercial server shows no TILG text; the university server shows it
# within a quota. Tell them apart as the app does when loading its data,
# which also tells where the app is hosted.
if galician_corpus_path(APP_ROOT).name == REDACTED_GALICIAN_DATA_BASENAME:
    TILG_DISPLAY = tr(
        "Nestes casos, non se amosa o texto dos poemas, senón exclusivamente "
        "metadatos (título, autor/a, data), e as nosas anotacións prosódicas "
        "automáticas."
    )
    HOSTING = "[strato.es](https://strato.es/)"
else:
    TILG_DISPLAY = tr(
        "Nestes casos, o número de versos que se amosan ten un límite horario "
        "e outro diario por enderezo de rede. Non hai límite para amosar os "
        "metadatos (título, autor/a, data), e as nosas anotacións prosódicas "
        "automáticas."
    )
    HOSTING = "[citius.gal](https://citius.gal/)"

st.html(
    """
    <style>
      [data-testid="stMain"] a {
        text-decoration: none;
      }
    </style>
    """
)

st.header(tr("Axuda e créditos"))
if not has_tilg_works():
    # At the top of the page, as the public release has a small part of the corpus.
    st.markdown(tr(
        "Esta versión pública do código inclúe só os textos en galego con licenza aberta (seis obras), unha pequena parte do corpus da versión en liña."
    ))

st.subheader(tr("Axuda"))
# One text per paragraph, so that a change in one keeps the others' translations.
HELP_PARAGRAPHS = [
    tr(
        "A aplicación permite navegar corpus de poesía do s. XIX en galego e castelán segundo as características prosódicas dos textos (metros, padróns acentuais, encabalgamento, tipos de estrofas etc.). As gráficas son xeralmente interactivas: Premendo na gráfica amósanse nunha táboa os versos que corresponden ás características seleccionadas. Nesa táboa, á súa vez, premendo nun dos versos ábrese (en xeral) unha nova táboa onde se amosa o poema completo do verso, que aparece resaltado."
    ),
    tr(
        "As anotacións prosódicas foron obtidas automaticamente con ferramentas baseadas en procesamento da linguaxe natural (NLP) desenvolvidas no noso proxecto (ver [producións](https://zenodo.org/communities/compel/records?q=&l=list&p=1&s=10&sort=newest)), agás a análise métrica en castelán, efectuada con [Jumper](https://github.com/grmarco/jumper), e a detección de estrofas en castelán, baseada en [Rantanplan](https://github.com/linhd-postdata/rantanplan). A ligazón [*Anotación automática*](https://prf2.org/gl/galapagos/) da barra lateral leva a unha interface web que permite probar as ferramentas."
    ),
    tr(
        "A busca de rimas pódese facer por palabras ou por secuencias ortográficas que representan a rima: a terminación desde a vogal tónica (rima consonante) ou as súas vogais (rima asonante). A busca por secuencias e o tipo de cada par (consonante ou asonante) baséanse na transcrición fonética das terminacións."
    ),
    tr(
        "Os metros foron definidos con **contaxe grave**, habitual en métrica castelá (p. ex. un verso cuxa última sílaba métrica acentuada é a décima clasifícase como de 11 sílabas na interface). Isto facilita a comparación entre os resultados en galego e castelán. Non se utilizou a contaxe aguda, habitual en métrica portuguesa (segundo esta convención, un verso cuxa última sílaba métrica acentuada é a décima clasificaríase como de 10 sílabas métricas)."
    ),
    tr(
        "O título **GALAPAGOS*vis*** da barra lateral permite volver ao inicio e reiniciar a navegación."
    ),
]
st.markdown("\n\n".join(HELP_PARAGRAPHS))

st.subheader(tr("Créditos"))
TILG_REFERENCE = (
    "Santamarina, Antón (dir.), Ernesto González Seoane & María Álvarez de la Granja: "
    "*Tesouro informatizado da lingua galega* (Versión 4.1). Santiago de Compostela: "
    "Instituto da Lingua Galega. [<http://ilg.usc.gal/TILG/>](http://ilg.usc.gal/TILG/)"
)
PUBLIC_REFERENCE = (
    "Ruiz Fabo, Pablo, Anxo Alonso Pérez & Pauline Moreau (2026). "
    "*COMPEL Public Corpus: Galician 19th-Century Poetry* (v1.1.1). "
    "[<https://doi.org/10.5281/zenodo.22251987>](https://doi.org/10.5281/zenodo.22251987). "
    "Santiago de Compostela: Centro Singular de Investigación en Tecnoloxías Intelixentes."
)
funding = tr(
    "**GALAPAGOS*vis*** foi desenvolvido polo proxecto [COMPEL](https://compellit.github.io), co apoio do programa "
    "Marie Skłodowska-Curie Actions da Unión Europea. [Grant ID: 101149659 MSCA-PF](https://cordis.europa.eu/project/id/101149659)"
)
sources = tr("A procedencia dos **textos en galego** é a seguinte:")
tilg_texts = tr(
    "Textos do *Tesouro Informatizado da Lingua Galega* ([TILG](https://ilg.usc.es/TILG/)) aos que tivemos acceso no marco dun acordo co equipo responsable do *Tesouro*, e para os que a redistribución non está permitida. {tilg_display}"
).format(tilg_display=TILG_DISPLAY)
if not has_tilg_works():
    tilg_texts = tr("[Non incluídos nesta versión pública do código.]") + " " + tilg_texts
public_texts = tr(
    "Textos con licenza que permite a redistribución, de fontes como [Galiciana](https://biblioteca.galiciana.gal/clasicos_epub/es/consulta/indice_campo.do?campo=idtitulo) ou [Wikisource](https://gl.wikisource.org/wiki/Portada), que transformamos en TEI no proxecto. Estes textos amósanse na súa totalidade."
)
reference = tr("Referencia: {reference} [Consultado: {date}]")
if SPANISH_DATA.is_file():
    spanish_texts = tr(
        "Os **textos en castelán** corresponden á escolla de textos efectuada no repositorio [https://github.com/linhd-postdata/poesi.as/](https://github.com/linhd-postdata/poesi.as/), coas nosas melloras dos metadatos e despois de implementarmos unha deduplicación do contido."
    )
else:
    spanish_texts = tr(
        "Os **textos en castelán** (non incluídos nesta versión pública do código) corresponden á escolla de textos efectuada no repositorio [https://github.com/linhd-postdata/poesi.as/](https://github.com/linhd-postdata/poesi.as/), coas nosas melloras dos metadatos e despois de implementarmos unha deduplicación do contido."
    )
thanks = tr(
    "Agradecemos a Elisa Fernández Rei (Instituto da Lingua Galega, ILG) o acceso aos textos completos de fontes electrónicas do s. XIX do *Tesouro informatizado da lingua galega* antes citado."
)
if has_tilg_works():
    hosting = tr(
        "A interface foi desenvolvida con [Streamlit](https://streamlit.io/). Aloxado en {hosting}"
    ).format(hosting=HOSTING)
else:
    # The public release of the code runs wherever it is installed.
    hosting = tr("A interface foi desenvolvida con [Streamlit](https://streamlit.io/).")
st.markdown(
    f"""
{funding}

{sources}
- {tilg_texts}
    - {reference.format(reference=TILG_REFERENCE, date="20/09/2026")}
- {public_texts}
    - {reference.format(reference=PUBLIC_REFERENCE, date="23/09/2026")}

{spanish_texts}

{thanks}

{hosting}

"""
)
