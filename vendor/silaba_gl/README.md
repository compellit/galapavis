# Silaba (vendored copy)

> For Galician phonetic transcription in other projects, use
> [Trasgo](https://github.com/compellit/trasgo) instead: the maintained
> successor of this code (a port and adaptation of Silaba 0.2), with a
> Python API and a command-line tool. This copy stays here
> only because the app's rhyme data were transcribed with it, and queries
> must be transcribed the same way.

Galician phonetic transcriber used by the rhyme page to transcribe
consonant-rhyme queries (`rhyme_phonetics.galician_transcription()`), so that
queries are transcribed exactly as the corpus was by
`scripts/build_galician_rhyme_search_dataframe.py`.

- Source: `silaba_gl/` in the Galapre repository (COMPEL project),
  commit `0f53cf9`.
- Copied: `silaba_py.py` and only the word lists it loads (`listas/`), without
  the evaluation data and scripts.
- Not modified, except for the docstring at the top of `silaba_py.py`
  (credits and a pointer to Trasgo). When Silaba changes upstream, copy it again and rebuild the
  Galician rhyme dataset with the same version, or queries and corpus may stop
  matching.

Silaba is by Marcos Garcia; the Python port is by Anxo Alonso Pérez.

Garcia, M., & González, I. J. (2012). Automatic Phonetic Transcription by
Phonological Derivation. In *Computational Processing of the Portuguese
Language* (LNCS 7243, pp. 350–361). Springer.
https://doi.org/10.1007/978-3-642-28885-2_39

Garcia, M., & González López, I. (2011). Conversión fonética automática con
información fonológica para el gallego. *Procesamiento del Lenguaje Natural*,
47, 283–291.
