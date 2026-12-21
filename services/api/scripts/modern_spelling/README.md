# Modern spelling for the cleaned catalog

This is a display overlay for shared catalog alignments. Keep the original page strings, stored alignments, EPUB blocks, page numbers, private translations and saved review snapshots. There is no reader setting. Readers see the same spelling in either pane. The unaligned loading preview, raw source downloads and bibliographic metadata remain original.

## Release sequence

Use the API environment from services/api. The target needs the existing reading editions and holds from 012 and 013. Apply migrations/015_catalog_spelling.sql before serving the updated API. The empty table leaves all pages unchanged. Deploy compatible web and API code before activating the overlay.

* With PYTHONPATH=src, BABELING_CATALOG_MIRROR and the published CATALOG_BUCKET_RELEASES set, run python scripts/modern_spelling/verify.py. The mirror check validates the object and pane fingerprints, both directions and all four references on every candidate page.
* With DATABASE_URL and the same pins set, run python scripts/modern_spelling/publish.py for a transactional rehearsal. It writes the replacement set and rolls it back. The script checks the frozen manifest digest, exact document and page IDs, build and release identity, source hashes, active layouts, exclusions and holds. A changed release requires a fresh candidate.
* For an approved release, run python scripts/modern_spelling/publish.py --apply once. Publication replaces only catalog_spelling in a single transaction. Reload reader sessions and invalidate cached page responses after activation or rollback.
* To return to the original edition, empty catalog_spelling in a transaction. Keep the table until the API no longer uses it. To restore another approved overlay, republish its compatible manifest. No retranslation or realignment is involved.

## Coordinates

The bundled core-v1 snapshot contains 23,357 replacements on 6,415 pages of 72 titles. Each gzip JSONL row records the original-language document and physical page, release and text hashes, and ordered edits. The fields of an edit are start, end exclusive, original, modern, sentence ID and paragraph ID. Coordinates refer to the immutable alignment. The 825 multi-token compounds become single display words with the last member's trailing space. Rebuild both link maps and sentence/paragraph membership in display coordinates. originalWords holds pre-edit spellings for EPUB styling. sourceWordIds maps display tokens back to original anchors on grouped pages. Store original anchors with modern context snapshots. Use the display index for local interaction.

This manifest was prepared from the December 2026 cleaned candidate with verified original-pane and physical text hashes added. It excludes held books, skipped pages and hidden paragraphs. It is not a dictionary of replacement rules for other texts.

## Checks on the feature branch

Used an isolated PostgreSQL cluster with ORM tables, the catalog reading migrations, a local copy of source pages and edition layouts, fixture memberships and sample shared translation rows. Tested schema reapplication, rollback, publication twice, changed source and hold rejection, and removal followed by rollback. Checked public and signed-in route handlers against the pinned local mirror for Alice in Wonderland (English/French) and Pinocchio (Italian/English), both directions. Verified underlying translation rows stayed original.

The Chrome component harness used actual HoverText, dictionary and vocabulary builders with the two sample alignments and fixture definition data. Clicked today, yesterday after the compound, and sé. Verified hover highlights, real dictionary lookups and duplicate-safe glossary saves through the API handlers in local PostgreSQL. This is component and handler testing. It does not exercise hosted login, billing, audio generation or a live deployment.

To repeat the manual interaction check, use Alice physical page 12. Hover today and verify the French partner. Save today and yesterday, reload, check the saved occurrence, switch sides and verify the same links. On Pinocchio physical page 12, inspect both occurrences in fra sé e sé. Check a personal translation separately. Existing historical vocabulary snapshots retain their original text.
