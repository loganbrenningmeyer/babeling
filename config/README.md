# Babeling language registry

Edit `languages.json` in picker order. From the repository root run

```sh
python scripts/generate_languages.py
python scripts/generate_languages.py --check
python -m unittest scripts.test_language_registry
```

Keep the generated web, API and BinaryAlign modules with the manifest. They ship in separate builds without needing the repository root at runtime. The web app type-checks the selected palettes and translated labels. The packaging test checks the API Dockerfile for each declared spaCy model. The Modal image gets its model list from the generated API module.

All current languages work on either side of a personal reading. A beta name such as JAPANESE selects NEXT_PUBLIC_JAPANESE_BETA in the web build and BABELING_JAPANESE_BETA in the API. Keep the local signed-in overrides in api/config.py. Disabling a flag removes new choices while retaining known codes for saved readings.

- Use enabledLanguages for new choices and supportsLanguage for static behavior on existing content. The txt and epub lists cover personal readings. PDF, interface, catalog, dictionary explorer and ELD detection have separate lists. Actual published pairs come from edition manifests.
- The alias is an optional metadata code for imports. The name is used verbatim in prompts. The native name is a label fallback. Speech locale, voice and model are for the live reader. A wordPrefix opts into isolated word extraction.
- The segmenter selects spaCy or a specialized surface implementation. Keep language-specific grammar, morphology and script processing in the implementation. The morphology flag selects reader analysis cards and the betaWorker flag routes alignment requests.
- Adding a language still requires labels, packaged models, a verified dictionary, voice checks and tests. Registration never changes a running batch, provisions a GPU, publishes content or builds a dictionary.

Run the reader tests with the Babeling environment, checkout package paths and prompts configured. Use an empty temporary BABELING_CATALOG_MIRROR for offline catalog tests when the bucket SDK is unavailable. From apps/web run `node_modules/.bin/jiti lib/langs.test.mjs` and `node_modules/.bin/tsc --noEmit`.
