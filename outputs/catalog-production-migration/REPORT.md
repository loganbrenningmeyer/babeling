# December 11 production catalog migration

The production switch published 200 revised language editions across 40 books. Ten books retained their existing editions. The [live verification receipt](verification.json) covers all 103,640 directional page records. Of those, 36,568 use updated alignments. The migration also corrected 259 translated page texts. End-to-end checks compared both the translation previews and the texts on the corresponding reading pages.

## Reader behavior

A fresh catalog open uses the active edition. Existing progress can resume its previous document and page. Historical documents, private reader overrides and saved vocabulary snapshots retain their original identifiers. The deployed reader canary exercised 32 directions across *Candide*, *Le Tour du monde*, *Niebla* and *I promessi sposi* before and after the switch, including the instrument list on *Candide* page 15. A synthetic reader resumed the prior edition and retrieved a saved vocabulary card with its exact word and sentence indices. Canary account writes were rolled back.

The first prepublication canary found the production glossary detail endpoint returning a PostgreSQL datetime to a string field. The API was deployed from the existing production source revision with the [timestamp serialization fix](saved-vocabulary-timestamp.patch), commit `ca639ecd29c02fd6f5e915341d1212b5f15b3ba1`. This was a service deployment from an isolated checkout. The same change is present in the shared workspace and needs to be included in the next Git-based API release.

## Storage and rollback

The catalog database stores the new immutable payloads. The account database stores the revised document and page identities, updated display text, and references to the verified payloads. Current editions are resolved through the active catalog mappings. The source archive plus [rehearsed supplements](../catalog-boundary-targeted/REPORT.md) describe how to reproduce the payloads.

The previous mappings and payloads remain available. The [rollback transaction](rollback.sql) verifies the active release, preserves the newer IDs for readers who have already opened them, and switches the affected mappings back. This transaction was exercised before publication on the same production services using an outer transaction that rolled the rehearsal back.

[Public listing and web cover verification](public-verification.json) · [Catalog verification plot](live-verification.png)
