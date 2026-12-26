# Historical reader archive

On December 12, 2026, the private Railway bucket and local mirror received the same archive under `archive/v1/`. Railway production deployment `6bbf091a-2d69-404e-bd56-3fd800e2d7ec` enabled the archive on December 12. Commit `0b768fcb` brought the archive reader to main. The expanded production release `71a8ae3b-e0c2-46c5-8f04-35222cf303e6` uses that commit and retains every original archive entry. Postgres-bUMo has been retired. Its foreign tables and server are gone. Primary Postgres retains the local release and document mappings. The archive contains shared catalog payloads only. Keep the original copies, active releases and separate recovery snapshot.

## Current configuration

Keep the archive reader, AWS settings and release pins together. The following archive pin matches the December 12 expansion to 69 books. Check live pins before any further change.

```sh
CATALOG_ARCHIVE_SHA256=753e1b6a28c64eb97867c661dc65496989986f225f0e65f7809b0cb90d92c264
```

Current editions still use the pinned release first. For prior editions the primary database retains document layouts, text, stable IDs and personal state. The archive replaces foreign alignment and image lookups. Missing or invalid archive objects return HTTP 503. A bucket outage can affect both current and historical readers.

Keep CATALOG_ARCHIVE_SHA256 set. Unsetting it would send historical lookups to removed foreign tables. To recover the current library, use the post-compaction primary backup with matching release and archive pins. Restoring the old SQL path requires both legacy backups and a new foreign connection. Keep the private recovery key separate from the bucket.

## Original verification record

The local test cluster used a Unix socket with no foreign servers. After the source comparison the old schema was renamed out of reach. The restored catalog was reconciled with production payload references, inline edits, editions and language pairs. No production account data was needed for the reader tests.

- Compared batched SHA-256 fingerprints of all 140,208 alignment records and 3,205 image records with live bUMo. Verified every uploaded object by reading it back before activating the test reader.
- The mirror resolved 150,462 alignment references requiring external data and 5,450 image references. Multiple primary rows may share one archive record.
- Checked 260,760 page and direction combinations against the pinned local release objects, including page identities and matching SQL previews where available. Sampled all 1,000 published directions through the isolated API with the mirror.
- Sampled each current title and each of the four saved historical editions against Railway from the isolated API. Used synthetic memberships. Rehearsed archive to SQL and back on historical samples.
- Checked authorization, glossary, bookmarks, personal overrides, corrupt data and object outages. These were API and object tests. Browser rendering was outside this rehearsal.

## Rebuilding

Restore the catalog-only snapshot with its local copies of both payload tables. Select the temporary cluster using PGHOST, PGPORT and PGDATABASE. Run `python scripts/catalog_archive.py "$HOME/Documents/Babeling Catalog"` with psycopg installed. The builder reads the local snapshot and emits the manifest hash. Each file is named by its SHA-256. Publish only referenced files to the private bucket under the same relative path, using create-only writes, and verify their contents on readback. Publish the manifest last. Compare against live source hashes again before changing the pin. Never use this archive as a substitute for a full database backup.

## Live checks on December 12

The first request during container startup returned 502. After startup the live site served the guest reader, illustration and language pairs. The API matched pinned responses for page 13 across 1,000 published directions and all 50 covers. The running service matched the three staged module hashes. A read-only session inside the deployment called the saved routes with existing membership IDs and rejected foreign SQL. Layout, alignment, image and library reads passed for all four saved historical editions. This exercised the handlers after authentication, without testing the sign-in flow. The bUMo translation, image, document and book scan counters were unchanged. See the [live results](../outputs/volume-audit/production.png).
