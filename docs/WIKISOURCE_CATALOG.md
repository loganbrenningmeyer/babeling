# Adding Wikisource to Find a Book

Research snapshot · 21 December 2026

**Recommendation.** Keep one local search index. Use WS Index to find promising editions, supplement it by language, and run WS Export as an offline production step. Publish each approved EPUB before listing it for import. Gutenberg can keep its own acquisition and caching strategy. The reader never needs a Wikisource HTML parser.

## Coverage and evidence

![Discovery records by language](figures/wikisource-coverage.png)

Gutenberg counts use distinct matching work IDs in the local SQLite snapshot with the same language filter as the API. WS Index counts come from the first response's count field. OPDS counts are Atom entries in downloaded feeds. The units differ and overlap. Only a review and cross-source match can establish how many new readable works Babeling would gain.

[Review sample](wikisource-review.csv) contains the first results page per language, including all returned Arabic and German records. It preserves multilingual matches and links to the underlying text and scan index. These rankings are not a random sample. Every row starts pending.

| Language | Discovery and first checks |
| --- | --- |
| [Arabic](https://wsindex.toolforge.org/books/?languages=ar) | Review رسالة ابن فضلان and من الملوم. Add curated roots from [كتب](https://ar.wikisource.org/wiki/تصنيف:كتب). The previously parsed [كليلة ودمنة](https://ar.wikisource.org/wiki/كليلة_ودمنة) is absent from WS Index. Keep it as a test of this second path. |
| [German](https://wsindex.toolforge.org/books/?languages=de) | Try Chinesische Volksmärchen. Only four of twelve matches point to de.wikisource.org. Check multilingual texts before assigning a primary language. Mine [Fertig](https://de.wikisource.org/wiki/Kategorie:Fertig) selectively for whole works. |
| [Italian](https://wsindex.toolforge.org/books/?languages=it) | Start with Il Principe and [Testi esportabili](https://it.wikisource.org/wiki/Categoria:Testi_esportabili). The inferred OPDS path /opds/it/Testi_esportabili.xml returned 404. Query category members directly. |
| [Spanish](https://wsindex.toolforge.org/books/?languages=es) | Start with Cuentos de la selva and El Lazarillo de Tormes. Check translations, editions and collections against Gutenberg. |
| [French](https://wsindex.toolforge.org/books/?languages=fr) | Supplement with [Bon pour export](https://ws-export.wmcloud.org/opds/fr/Bon_pour_export.xml). Check whether each subpage is a standalone work such as Le Chevalier double or just part of a book. |
| [English](https://wsindex.toolforge.org/books/?languages=en) | Supplement with [Ready for export](https://ws-export.wmcloud.org/opds/en/Ready_for_export.xml). Prioritize missing stories and better editions. WS Index also surfaces transcripts and government documents. |

[Wikimedia's Reader selection criteria](https://meta.wikimedia.org/wiki/Wikisource_Reader_app_(Android)/Selection/en) favor scan-backed editions with complete proofreading, assembled chapters, Wikidata metadata and badges. The hosted JSON service offers search, pagination, native titles, contributors, genres, page views and links. Missing structured data can exclude good books. [OPDS](https://en.wikisource.org/wiki/Help:OPDS) records category membership. The [generation command](https://gitlab.wikimedia.org/toolforge-repos/wsexport/-/blob/main/src/Command/OpdsCommand.php) writes static XML for a specified category. A category alone does not establish a hosted feed.

## From discovery to approval

1. **Collect metadata weekly.** Page through WS Index per language. Construct HTTPS requests to the known host because observed next links used HTTP. Read available feeds and use [categorymembers](https://www.mediawiki.org/wiki/API:Categorymembers) with continuation for selected categories. Restrict final candidates to mainspace. Follow redirects, resolve page IDs and store the discovery paths. Keep the previous snapshot if a feed fails or returns HTML.
2. **Verify the edition.** Prefer [validated pages](https://www.mediawiki.org/wiki/Help:Extension:ProofreadPage) over singly proofread pages. Check the index against the assembled text and chapter list. Route missing scans, mixed languages, ambiguous volumes and incomplete pages to review. Distinguish a self-contained story from a chapter using the contents and the ending. Allow reviewed exceptions for complete unbadged texts. Record a reason for each exclusion.
3. **Check rights separately.** For each target territory, record evidence for the original, translation, editorial additions, illustrations and cover. Review caching, reader display, translations, downloads and audio separately. Follow [Wikimedia reuse terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use/en#7._Licensing_of_Content), including applicable attribution, change notices and share-alike obligations. Preserve source links, contributor history, licenses and chapter revision IDs. Hold uncertain editions out of import. A software license or proofread badge cannot clear a book.
4. **Generate and inspect.** Run EPUBCheck and Babeling's EpubParser. Compare source contents to spine order and extracted chapter headings. Flag empty or repeated sections, scan-only pages, broken images, stray navigation and wrong-language text. Sample the opening, middle and ending against scans. Check Arabic direction, punctuation, diacritics and mixed numbers. Preserve credits in About this edition and the original file while excluding notices from translated reading pages. The earlier Arabic test extracted the final notice as prose.
5. **Publish approved versions.** Record the EPUB digest, exporter version, source revision manifest, review evidence and parser version. Refresh on changed chapter or asset revisions, even when the root is unchanged. Recheck before switching versions. Pin saved reading progress to the original version.

## Hosting and import

Use the public [WS Export](https://wikisource.org/wiki/Wikisource:WS_Export/en) for interactive trials. Both the [public host](https://ws-export.wmcloud.org/robots.txt) and [app host](https://ws-export-app.wmcloud.org/robots.txt) disallow crawling. Avoid bulk requests to them. Observed WS Index download links target the app host with credits=false. Keep credits enabled in Babeling.

For batch production, run a pinned [upstream installation](https://gitlab.wikimedia.org/toolforge-repos/wsexport/-/blob/main/README.md) in a private scheduled worker outside the web request path. Start with the project's Docker setup, configure its database and caches, and verify credit retrieval outside Wikimedia infrastructure. The [CLI](https://gitlab.wikimedia.org/toolforge-repos/wsexport/-/blob/main/src/Command/ExportCommand.php) supports the following invocation from the installed project.

```sh
./bin/console app:export --lang=ar --title='كليلة ودمنة' --format=epub-3 --path=/exports
```

This command was checked against source, not run locally. Compare output against the hosted sample before committing to the worker. If attribution is missing, hold publication and collect verified contributor history. Self-hosting still fetches Wikimedia data. Use an identifying contact, bounded concurrency, caching and backoff per [API guidance](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_API_Usage_Guidelines/en). Measure generation time, peak memory, file size and retries before sizing a permanent service.

Store approved EPUBs in private object storage keyed by edition and digest. Keep searchable metadata on the API volume. Avoid paying for an always-on converter. Queue failures for retry without disrupting search. Keep review decisions and artifact references outside replaceable SQLite builds.

## Babeling changes

- Extend [the catalog builder](../scripts/build_gutenberg_search.py) with an independent approved Wikisource input. Stage each provider separately, validate counts and atomically replace a combined SQLite FTS snapshot. Use persistent source keys such as pg:800 and ws:ar:PAGEID. Retain Wikidata edition and work IDs separately. Merge identical Wikisource pages across feeds. Group cross-provider works only with strong identity evidence. Keep translators, languages, volumes and abridgments selectable.
- Generalize [search](../services/api/src/api/routes/gutenberg_search.py) behind /api/book-catalog with a Gutenberg compatibility route. Match edition language before grouping. Index native titles, aliases and contributors with Arabic search-only normalization for vowel marks and tatweel. Rank exact title and author matches first, then quality and popularity within source and language. Gutenberg downloads and Wikisource views have different scales. Apply stable tie-breaking before pagination.
- Update [result types](../apps/web/app/%28protected%29/browse/feature/types/gutendex.ts), selection state, source labels and [ReadingInput](../apps/web/app/%28protected%29/browse/ReadingInput.tsx). Replace numeric-only IDs and the epubUrl selection check with edition keys and import availability. Show source and translator on each option. Keep a single search field and optional source filter.
- Replace the [client-supplied URL download](../apps/web/app/api/gutendex/download/route.ts) with a server lookup by approved edition key. Enforce source, redirect, size and archive limits. Initially return the EPUB through the existing file import flow. Later pass stored bytes directly to document ingestion to avoid a browser round trip. Carry provenance into the saved document.

## Rollout and verification

Start with Arabic for missing coverage and French for feed overlap. Include a known Gutenberg duplicate, a distinct translation, a standalone story, a broken export and an uncleared title. Test all six languages before enabling each independently. Confirm title and author matching, stable pagination, correct edition selection, cold and cached opens, RTL navigation, credit visibility and uninterrupted Gutenberg access during an outage.

Report unique new works versus the same Gutenberg snapshot separately from alternative editions. Track rejected candidates by reason, successful opens per attempt and chapter completeness on manually checked editions. Keep the previous snapshot and a provider switch for rollback. No import or hosting changes were deployed for this research.
