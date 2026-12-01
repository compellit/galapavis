# GALAPAGOSvis

Source code of GALAPAGOSvis, a web app to explore the metrical, rhyme,
stanza and enjambment annotations of a corpus of 19th-century Galician
poetry, developed in the COMPEL project.

The repository includes the openly licensed Galician corpus (CC BY 4.0), so
the app can be installed and run as is. For other data used in the app, contact the authors.

## Run the app

With Python 3.13:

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

## Credits

The rhyme search transcribes Galician with Silaba (`vendor/silaba_gl`), by
Marcos Garcia, ported to Python by Anxo Alonso Pérez; see
`vendor/silaba_gl/README.md` for the references. For a standalone transcriber
with an updated API, see our newer tool [Trasgo](https://github.com/compellit/trasgo).

## License

The code is under the GNU General Public License v3.0 (`LICENSE`), except
`vendor/silaba_gl`; the data in `data/` are under CC BY 4.0.
