"""What the global options in the sidebar's "Opcións" section do.

Linked from the info icon next to "Opcións" (app_options.OPTIONS_INFO_LINK)
and left out of the sidebar. The options themselves are in date_options.py,
language_options.py, cancionero_option.py and app_options.py.
"""

import streamlit as st

from i18n import tr


st.header(tr("Opcións"))

st.markdown(
    tr(
        "As opcións do menú lateral afectan a todas as páxinas. Cando algunha non "
        "ten o valor predeterminado, o título «Opcións» indícao, por exemplo "
        "«(1 cambiada)»."
    )
)

st.markdown(
    tr(
        "**Excluír datas estimadas** (activada por defecto)  \n"
        "Os poemas foron datados pola súa propia fonte, pola data que figura no "
        "texto ou nunha nota, ou pola data do libro en que se publicaron. Algúns "
        "non teñen ningunha destas datas, e a súa data é unha estimación (por "
        "exemplo, o punto medio das datas dos outros poemas do volume). Por "
        "defecto quedan fóra das táboas e dos gráficos; coa opción desactivada "
        "cóntanse, e a súa data aparece como p. ex. «1875 (estimada)»."
    )
)

st.markdown(
    tr(
        "**Excluír outras linguas** (activada por defecto)  \n"
        "Algúns poemas en galego teñen versos en castelán ou en latín, como os "
        "diálogos bilingües de *A gaita gallega*, de Xoán Manuel Pintos. Estes "
        "versos móstranse sempre en gris. Coa opción activada exclúense das "
        "medidas de métrica, acentuación, encabalgamento e rima: o encabalgamento "
        "só se conta entre dous versos en galego, e nas páxinas de rima quedan "
        "fóra as súas palabras e os pares de rima que forman cun verso en galego. "
        "Os tipos de estrofa cóntanse se a estrofa ten algún verso en galego. Coa "
        "opción desactivada, os versos noutras linguas cóntanse como os demais, pero a súa "
        "análise foi feita coas ferramentas para o galego e espérase que teñan erros. Os poemas sen ningún verso en galego non forman parte do "
        "corpus."
    )
)

st.markdown(
    tr(
        "**Sen *Cancionero* P. Ballesteros** (desactivada por defecto)  \n"
        "O *Cancionero popular gallego* (1885–1886), de Xosé Pérez Ballesteros, "
        "recolle cantares populares, e no corpus cada cantar (en xeral unha soa "
        "estrofa) foi computado como un poema. Por iso supón máis da metade do "
        "cómputo de poemas do corpus, e arredor de 20% dos versos e 33% das "
        "estrofas da década de 1880. Coa opción activada, as súas estrofas quedan "
        "fóra de todas as táboas e gráficos."
    )
)

st.markdown(
    tr(
        "**Agrupar anónimos** (desactivada por defecto)  \n"
        "Mostra os poemas sen autoría coñecida como unha autoría máis, «Anónimo», "
        "nos selectores de autoría e nas páxinas «Por autoría». Son textos moi "
        "diversos (populares, de distintas épocas), non a obra dunha persoa, polo "
        "que por defecto non aparecen nesas vistas. Nas demais páxinas cóntanse "
        "sempre."
    )
)
