# Audio First repair pass

This offline planner stages synthesis inputs and manual review records. It has no fleet, publishing, or approval operation. It does not change the controller, the registry, original receipts or the pinned edition. A hold applies to this pass only. Original jobs can still finish.

## Rebuild and check

Run from the repository root with Python 3.11 or newer. Use a fresh destination. Keep previous snapshots for review.

```sh
python3 services/pronunciation/repair_first.py outputs/audio-first/repair-refresh
(cd services/pronunciation && python3 -m unittest -v test_repair_first)
```

The planner requires the original Audio First database, published.json, split-audit/verified.jsonl and split-audit/boundaries.csv. It checks the run signature and file digests and reconciles every frozen span with a read-only SQLite snapshot. New editions require their own audit. Before scheduling any separate generation run, rebuild against the reconciled queue, compare action IDs, receipts and master digests, and hold changes for review. Never load the earlier split-audit proposals directly.

## Scope of automation

- A cut inside a lexical match can move within its original pair of clips, within one sentence, to the uniquely nearest eligible comma, semicolon or colon followed by whitespace. The next clip must start with a letter. Each side needs at least three lexical matches. Numeric endings, ties and unsafe moves are held. The threshold is a conservative staging choice. Text, exterior token positions and the whole-word sequence must survive intact.
- A single detached mark can move to its preceding clip when it occupies a complete token with trailing whitespace. A silent terminal mark can be restored at the paragraph end. No prompt may exceed 260 characters.
- Soft hyphens between letters can be removed and decomposed accents composed to NFC. Only the two exact German inputs with reviewed hashes can lose a garbage suffix. No general brace stripping. The already cleaned Spanish passage requires a timing check.
- Multiple findings on a unit, shared passages, unresolved receipts, uncertain names, sentence or paragraph changes, and matching reuse candidates stay out of automatic passage requests. Missing word forms come from intact text or verified normalization. A word tied to a held split stays held. No inferred spelling correction, word deletion, prosody decision or automatic audio approval.
- Original source and replacement spoken text are separate. For edited text, align against the new spoken form and check the mapping back to visible text before use. Never synthesize a new version under the old receipt.

## Review order

1. Start with priority 1 in manual.csv. Finding numbers are one-based data rows of the frozen boundaries.csv. The paragraph index is zero-based before hiding. Join left_unit and right_unit to receipts.csv for narrator, state, original prompt and master digest. For an accepted job, open http://127.0.0.1:8769/clip/JOB with the local demo running. Check neighboring clips as well. Priority 2 includes broad screening signals and intentional breaks. Held findings do not establish that audio is defective.
2. Check exceptions.csv for quarantines, exclusions and possible retry joins. Word_review.csv lists fragment and debris candidates with job IDs. Number_review.csv groups digit strings for editorial policy. Reuse_review.csv lists possible matches without approving reuse. Word_gaps.csv gives each missing key's disposition. Normalized_words.csv records corrected word forms. Filenames on disk are lowercase.
3. Compare repairs.json with the pinned paragraphs. Each part has a page-relative half-open token interval, the source prompt for that interval, replacement text and lexical timing targets. Requests.jsonl contains one candidate per exact language, voice, kind and text. Passage references identify a finding and zero-based part. Word references identify book, page, language and paragraph. These are offline requests, not accepted takes.
4. Record review decisions separately by run, finding, job and master. Leave undecided cases on hold. Before promotion, audition every replacement, inspect word timing and sentence playback, and verify the join to the untouched neighbors. Keep the original masters available for rollback.
