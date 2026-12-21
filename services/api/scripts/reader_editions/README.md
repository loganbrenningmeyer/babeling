# Catalog reading editions

Apply migrations 012 and 013 before deploying the API. To temporarily withdraw a book, run
`SELECT catalog_set_hold('carmen', 'Licensing review');` in a transaction.
The routine saves only its published pairs. The guard rejects attempts to publish
new pairs on a hold. After rights review, restore those same pairs with
`SELECT catalog_set_hold('carmen', NULL);`. This also works for Bambi and other
catalog slugs. Do not edit hold_reason directly. A rights_note is a review note,
never a determination of commercial or territorial clearance.

The December 2026 decisions in books.jsonl address the current five editions
per title. Ranges use physical page numbers (one-based) and inclusive paragraph
ordinals (zero-based). Text and notes stay in Postgres. To reproduce the overlay,
run publish.py with DATABASE_URL set to the PostgreSQL target in the API environment.
The transaction rejects changed sources, signatures and mismatched mixed pages.
It preserves existing holds. Review each new build before updating the manifest.
Removing its catalog_reading_view rows restores the original reading sequence.
Old saved editions with other document IDs keep their original pagination.

Visible folios map to physical page numbers for URLs and bookmarks. On mixed
pages the reader excludes only the reviewed rows when the paragraph count matches.
Both panes retain original token IDs. Offline consumers of document_pages must
apply the same skip and hide fields before narration or vocabulary extraction.

The independent reading editions use a factual source acknowledgement in
About this edition. Keep the provider's header, footer and license under
source_notices for internal review. Do not republish them as branding or
treat a credit as permission to reuse commercial restrictions, artwork or
other protected contributions. Review new inputs before using this policy.
