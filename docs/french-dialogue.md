# French dialogue in live reader translations

The API flag `BABELING_FRENCH_DIALOGUE=1` enables French to English, German and Italian translations. Restart the API after setting or removing it. The default is off. It covers newly generated live reader translations, including private replacements. It does not change cached pages, catalog batch builds, saved alignments or translation prompts.

A French reporting clause can appear inside a single pair of guillemets. The reader must display the original even when the translation separates the clause. For example, the model sees the following change.

    « Pourquoi ? demanda la fillette. Je n’ai rien fait. »
    « Pourquoi ?» demanda la fillette. «Je n’ai rien fait. »

The copy is made after segmentation, before Luna request serialization. It adds two quote characters to existing sentence slots. All validation, reader payloads and downstream alignment retain the original source. Only a complete, standalone quotation with a recognized clause is eligible. The detector skips nested quotes, dialogue dashes, long paragraphs and multiple recognized clauses. It will miss some legitimate literary forms.

The normal two-attempt budget still applies. Unpaired target quotes in edited paragraphs trigger a correction with the same prepared input. Other invalid responses retry using the original input. An unresolved validation failure follows the existing translation failure path. Balance alone cannot establish correct attribution.

## Release check

Run `python -m unittest services.api.tests.test_french_dialogue services.api.tests.test_translation_pipeline` in the configured API development environment. In staging, verify the example above and unchanged control `« Qui est là ? Je vous entends. »` on the same page. Check the original text, the reporting verb highlight and the reopened page. Compare retry and failure rates with the flag off. Remove the flag and restart for rollback. Pages already generated remain as saved.

Local regression used live Luna and local Pilot 06-251 on matched paragraphs from Project Gutenberg editions [13951](https://www.gutenberg.org/ebooks/13951) and [59859](https://www.gutenberg.org/ebooks/59859). The comparison used the existing catalog structural and unlinked-span checks. Its dialogue metric concerns attribution punctuation on detected examples only. A successful link check does not certify translation quality or general word alignment accuracy.

## Existing books

No catalog migration is required for rollout. The offline catalog pipeline calls the shared request serializer directly. It needs a separate opt-in to use this preprocessing in a future build. For retrospective fixes, identify and review the affected French passages first. Keep correct translations. A punctuation-only correction can be made without synthesis if the translated wording is right. For semantic errors regenerate the affected slots with context and review the resulting edition.

Use the catalog repair staging path to refresh every pair containing a changed edition on that page, validate it and publish the edition and maps together. Keep unrelated pages and language pairs. Confirm saved reading state, vocabulary anchors and highlights against any replacement edition. Never assume that unchanged sentence IDs or even equal token counts make the previous maps valid.

## Offline release rehearsal

Keep the API flag off until staging. With the API and scripts on the Python path, run
`python scripts/rehearse_french_release.py MIRROR_ROOT MIRROR_PINS RESOLVED NEW_OUTPUT`.
Use a new output directory. A successful run writes results.json last. The overlay references existing objects for unchanged pages and assets. The generated local pins are a comparison aid only. Never install them as remote keys.

The rehearsal verifies base pins and page digests, simulates page and pair data in an in-memory SQLite table, exercises the API storage resolver against local objects and compares its responses with inline fallback data. It rolls back each simulated page. It does not run application migrations, connect to PostgreSQL or validate real user records.

### Shared staging checklist after authorization

1. Compare all six base pins, publication state, spelling overlays and reading layouts with a fresh staging snapshot. Compare the corresponding document, block and shared translation rows with the old objects. Stop on drift. Preserve personal translations and private copies.
2. Run `python scripts/french_saved_state.py RESOLVED SNAPSHOT.json` on a restricted export of shared glossary records for the affected page identities. Include sentence and paragraph slices, context_alignment and highlight arrays. Review shifted identifiers and changed context text together. Never coerce null mappings to zero or mutate historical review-card snapshots. This command reports risk and performs no migration.
3. Prepare new immutable reader objects and manifests, resolving unchanged base assets. Back up the actual database values including payload pointers, inline maps, original release identities and overlay data. The local base files cannot substitute for this backup. Under a maintenance window switch the page texts, blocks, incoming references, all affected fallback maps and release identity together. Invalidate cached reader pages. Keep the prior pin set for rollback.
4. Exercise public and signed-in readers, both directions, bookmarks, word selection, blur, definitions, saved vocabulary and restored sessions. Disable bucket reads in an isolated check to verify fallback. Enable the French flag only on staging and compare retry rates against the prior configuration. Verify rollback with the saved database values and pins before requesting production approval.
