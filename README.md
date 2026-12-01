# GALAPAGOSvis

Galician Automatic Poetry Analysis - visual · 🐢👁️

Source code of GALAPAGOSvis, a web app to explore the metrical, rhyme,
stanza and enjambment annotations of a corpus of 19th-century Galician
poetry, developed in the COMPEL project.

The repository includes the openly licensed Galician corpus (CC BY 4.0), so
the app can be installed and run as is. For other data used in the app, contact the authors.

## Run the app

With Python 3.12 or 3.13:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run streamlit_ern.py
```

Then open the address Streamlit prints (by default http://localhost:8501).

## Data

`data/` contains the annotations of six works, extracted from the TEI files
of the public Galician corpus
([gl-corpus-public](https://github.com/compellit/gl-corpus-public),
[10.5281/zenodo.22251987](https://doi.org/10.5281/zenodo.22251987)):

- Rosalía de Castro, *Cantares gallegos* (1st edition) and *Follas novas*
- Manuel Curros Enríquez, *Aires da miña terra* and *O divino sainete*
- Valentín Lamas Carvajal, *Saudades gallegas*
- Eduardo Pondal, *Queixumes dos pinos*

The data are under the CC BY 4.0 license.

The pages and controls for the Spanish corpus are shown disabled.

## Code layout

The interface is in Galician; English is available from the language menu
(the translate icon, or `?lang=en` in the URL). Page and module names are Galician or English.

- `streamlit_ern.py`: entry point (navigation, sidebar, loading of the
  Galician corpus).
- `views/`: one module per page:
  - meter: `metros.py` (metrical syllables), `metros_evolucion.py` (over
    time), `metros_autoria.py` (by author), `acentos.py` (stress patterns);
  - enjambment: `encabalgamento_evolucion.py`, `encabalgamento_autoria.py`;
  - stanzas: `estrofas.py`, `estrofas_evolucion.py`, `estrofas_autoria.py`;
  - rhyme: `rimas.py` (rhyme search), `rimas_autoria.py` (by author);
  - help and options: `axuda_creditos.py`, `opcions.py`, `transcricion.py`,
    `privacidade.py`.
- Data loading: `corpus_io.py`, `rhyme_data.py`, `stanza_data.py`,
  `spanish_meters.py`.
- Analyses used by the pages: `accent_series.py`, `stress_patterns.py`,
  `rhyme_search.py`, `rhyme_phonetics.py`, `rhyme_query_display.py`,
  `stanza_evolution.py`, `stanza_display.py`, `period_charts.py`.
- Global options (sidebar, "Opcións"): `app_options.py`, `date_options.py`,
  `language_options.py`, `cancionero_option.py`.
- Interface helpers: `i18n.py` and `locale/` (translations), `url_state.py`,
  `section_tabs.py`, `table_pages.py`, `ui_values.py`, `author_names.py`.
- Server-side limits: `capacity.py` (concurrent calculations),
  `tilg_access.py` (text quota for a corpus with some access restrictions,
  not included here).
- `spanish_availability.py`: disables the Spanish-corpus controls when its
  data are missing, as in this repository.
- `vendor/silaba_gl`: Galician phonetic transcriber used by the rhyme search.

## Credits

The rhyme search transcribes Galician with Silaba (`vendor/silaba_gl`), by
Marcos Garcia, ported to Python by Anxo Alonso Pérez; see
`vendor/silaba_gl/README.md` for the references. For a standalone transcriber
with an updated API, see our newer tool [Trasgo](https://github.com/compellit/trasgo).

## License

The code is under the GNU General Public License v3.0 (`LICENSE`), except
`vendor/silaba_gl`; the data in `data/` are under CC BY 4.0.
