"use client";

import { compareLanguages } from "@/types/languageOrder";
import type { LocalClip } from "@/app/hooks/usePronunciation";
import { HeaderActions } from "@/components/mobile/AccountSheet";

import { EmptyCollection } from "@/app/components/EmptyCollection";
import { useLayoutEffect, useRef, useState } from "react";
import { BookOpenText, LayoutGrid, Search, Undo2 } from "lucide-react";
import { VocabularyDictionary } from "./VocabularyDictionary";
import s from "./Vocabulary.module.css";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import { CollectionTools } from "../CollectionTools";
import styles from "../Collections.module.css";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import { ReadingShelf } from "@/app/components/ReadingShelf";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import { useSortDirection } from "@/app/hooks/useSortDirection";
import { useChronologicalSort } from "@/app/hooks/useChronologicalSort";
import { contentCode } from "@/types/langs";
import { getLangLabel, toUiLang } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { LanguageOptions } from "../browse/feature/components/LanguageOptions";
import { displayGutenbergAuthor } from "../browse/feature/types/gutendex";
import { useRecentDocuments } from "../library/feature/hooks/useRecentDocuments";
import type { LibraryGlossaryItem } from "../library/feature/types/glossaryItem";

import { groupMeanings, groupWords, wordKey, type VocabularyWord } from "./feature/meanings";
import { VocabularyCard } from "./feature/components/VocabularyCard";
import { VocabularyReview } from "./feature/components/VocabularyReview";
import { VocabularySkeleton } from "./feature/components/VocabularySkeleton";

const vocabularyGridClass = s.tiles;
const sortOptions = ["recent", "word", "book"] as const;
const groupOptions = ["none", "language", "book"] as const;
type VocabularySort = (typeof sortOptions)[number];
type VocabularyGroup = (typeof groupOptions)[number];

function searchable(text: string) {
  return text.normalize("NFD").replace(/[\p{M}ـ]/gu, "").toLowerCase();
}

function sortEntries(items: VocabularyWord[], sort: VocabularySort, locale: string, direction: 1 | -1) {
  // Chronological ordering is applied before grouping.
  if (sort === "recent") return items;

  const { compare } = new Intl.Collator(locale, { sensitivity: "base" });
  return [...items].sort(
    (a, b) =>
      direction *
      ((sort === "book" ? compare(a.documentTitle, b.documentTitle) : 0) ||
        compare(a.definition.lemma || a.definition.form, b.definition.lemma || b.definition.form))
  );
}

type VocabularyScreenProps = {
  glossaryItems: LibraryGlossaryItem[];
  restore?: (item: LibraryGlossaryItem) => Promise<unknown>;
  unsave?: (id: number) => Promise<unknown>;
  listeningDemoClips?: Record<string, LocalClip>;
  loading?: boolean;
  error?: string | null;
  reload?: () => void;
};

export function VocabularyScreen({
  glossaryItems: entries,
  unsave,
  restore,
  listeningDemoClips,
  loading,
  error,
  reload,
}: VocabularyScreenProps) {
  // Preview screens use sample IDs and must never delete real bookmarks.
  const [removed, setRemoved] = useState<LibraryGlossaryItem[]>([]);
  const [restoring, setRestoring] = useState(false);
  const [restoreFailed, setRestoreFailed] = useState(false);
  const removedIds = new Set(removed.map((item) => item.glossaryItemId));
  const glossaryItems = entries.filter((item) => !removedIds.has(item.glossaryItemId));
  async function removeWord(id: number) {
    const item = glossaryItems.find((entry) => entry.glossaryItemId === id);
    if (!item) return;
    await unsave?.(id);
    setRemoved((current) => [...current, item]);
  }

  async function undo() {
    const item = removed.at(-1);
    if (!item || restoring) return;
    setRestoring(true);
    setRestoreFailed(false);
    try {
      await restore?.(item);
      if (restore) await reload?.();
      setRemoved((current) => current.filter((entry) => entry !== item));
    } catch {
      setRestoreFailed(true);
    } finally {
      setRestoring(false);
    }
  }

  const m = useMessages();
  const prefs = useUserPreferences();
  const app = useBabelingApp();
  const viewKey = unsave ? "babeling.vocabulary.view" : "babeling.preview.vocabulary.view";
  const [dictionary, setDictionary] = useState(true);
  const [dictionaryLanguage, setDictionaryLanguage] = useState("");
  const [book, setBook] = useState("");
  const results = useRef<HTMLDivElement>(null);
  const gridTop = useRef(0);
  useLayoutEffect(() => {
    try {
      setDictionary(localStorage.getItem(viewKey) !== "grid");
    } catch {
      /* Private browsing. */
    }
  }, [viewKey]);
  function changeView(next: boolean) {
    setDictionary(next);
    try {
      localStorage.setItem(viewKey, next ? "dictionary" : "grid");
    } catch {
      /* Keep the in-memory choice. */
    }
  }
  const [languageFilter, setSelectedLanguages] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<VocabularySort>("recent");
  const alphabetical = useSortDirection(m.library);
  const recent = useChronologicalSort(
    m.vocabulary.mostRecentlySaved,
    m.vocabulary.leastRecentlySaved,
    alphabetical.flip
  );
  const [grouping, setGrouping] = useState<VocabularyGroup>("language");
  const waiting = (loading && !entries.length) || (!!unsave && prefs.loading);
  const locale = toUiLang(prefs.uiLang);
  const { compare } = new Intl.Collator(locale, { sensitivity: "base" });
  const numbers = new Intl.NumberFormat(locale);
  const languageName = (code: string) => getLangLabel(code, m.langs);
  const options = [...new Set(glossaryItems.map((item) => item.tgtLang))].sort(compareLanguages);
  const gridLanguages = languageFilter.filter((code) => options.includes(code));
  const lang = options.includes(dictionaryLanguage) ? dictionaryLanguage : gridLanguages[0] || options[0] || "";
  const selectedLanguages = dictionary ? [lang] : gridLanguages;
  const inLanguage = glossaryItems.filter(
    (item) => !selectedLanguages.length || selectedLanguages.includes(item.tgtLang)
  );
  const books = new Map(inLanguage.map((item) => [String(item.definition.documentId), item.documentTitle]));
  const selectedBook = books.has(book) ? book : "";
  const scoped = inLanguage.filter((item) => !selectedBook || String(item.definition.documentId) === selectedBook);
  useLayoutEffect(() => {
    if (!dictionary) results.current?.scrollTo(0, gridTop.current);
  }, [dictionary]);

  const term = searchable(query.trim());
  const matches = scoped.filter(
    ({ definition, documentTitle }) =>
      !term ||
      [definition.form, definition.lemma, definition.gloss, documentTitle].some(
        (value) => value && searchable(value).includes(term)
      )
  );
  // Open the matched usage first, keeping the other meanings accessible.
  const sortedMatches = !dictionary && sort === "recent" ? recent.order(matches, (item) => item.createdAt) : matches;
  const ordered = [...sortedMatches];
  if (term) {
    const matchedItems = new Set(matches);
    const shelfKey = (item: LibraryGlossaryItem) =>
      !dictionary && grouping === "book" ? JSON.stringify([item.definition.documentId, wordKey(item)]) : wordKey(item);
    const matchedWords = new Set(matches.map(shelfKey));
    for (const item of scoped) {
      if (!matchedItems.has(item) && matchedWords.has(shelfKey(item))) ordered.push(item);
    }
  }
  const visible = dictionary || grouping === "none" ? groupWords(ordered) : [];
  const review = groupMeanings(sortedMatches);

  const groups = new Map<string | number, { label: string; language: string; items: LibraryGlossaryItem[] }>();
  if (!dictionary && grouping !== "none") {
    const byLanguage = grouping === "language";
    for (const item of ordered) {
      const key = byLanguage ? item.tgtLang : item.definition.documentId;
      const group = groups.get(key);
      if (group) group.items.push(item);
      else
        groups.set(key, {
          label: byLanguage ? languageName(item.tgtLang) : item.documentTitle,
          language: byLanguage ? item.tgtLang : "",
          items: [item],
        });
    }
  }
  const sections = [...groups.entries()]
    .map(([key, section]) => [key, { ...section, items: groupWords(section.items) }] as const)
    .sort(([, a], [, b]) => grouping === "language" ? compareLanguages(a.language, b.language) : compare(a.label, b.label));
  const showLanguage = grouping !== "language" && selectedLanguages.length !== 1;

  function toggleLanguage(code: string) {
    setBook("");
    gridTop.current = 0;
    results.current?.scrollTo(0, 0);
    if (dictionary) {
      setDictionaryLanguage(code);
      return;
    }
    setSelectedLanguages((current) =>
      current.includes(code) ? current.filter((language) => language !== code) : [...current, code]
    );
  }

  const undoButton = removed.length > 0 && (
    <button type="button" disabled={restoring} aria-label={m.vocabulary.undo} title={m.vocabulary.undo} onClick={undo}>
      <Undo2 size={18} />
    </button>
  );

  return (
    <div className={`${styles.collection} ${readingGrid.pageGutter} ${s.shell} font-sans`}>
      <title>{m.library.glossary}</title>
      <div className={`${readingGrid.pageContent} ${s.content}`}>
        <header className={`${styles.heading} ${readingGrid.masthead}`}>
          <div>
            <h1 id="vocabulary-heading" className="type-page-title-serif">
              {app ? m.library.glossary : m.vocabulary.heading}
            </h1>
            {!app && <p className="mt-2 text-sm text-muted-foreground">{m.vocabulary.introduction}</p>}
          </div>
          <HeaderActions />
          {!waiting && !error && glossaryItems.length > 0 && (
            <VocabularyReview items={review} listeningDemoClips={listeningDemoClips} />
          )}
        </header>
        {restoreFailed && <p role="alert">{m.reader.annotationCard.saveError}</p>}
        {waiting ? (
          <div className={s.results}>
            <VocabularySkeleton label={m.vocabulary.loading} gridClassName={vocabularyGridClass} />
          </div>
        ) : !error && glossaryItems.length === 0 ? (
          <div className={s.results}>
            {undoButton && (
              <button type="button" className="mb-3 flex items-center gap-2" disabled={restoring} onClick={undo}>
                <Undo2 size={18} />
                {m.vocabulary.undo}
              </button>
            )}
            <EmptyVocabulary />
          </div>
        ) : (
          <>
            <div className={s.tools} data-grid={!dictionary}>
              {options.length > 0 && (
                <div className={`${styles.languages} ${s.languages}`}>
                  <LanguageOptions
                    label={m.browse.readingLanguage}
                    languages={options}
                    selected={selectedLanguages}
                    name={languageName}
                    onToggle={toggleLanguage}
                    className="flex w-max [&>button]:px-3"
                  />
                </div>
              )}
              {dictionary && (
                <label className={s.search}>
                  <Search aria-hidden size={16} />
                  <input
                    type="search"
                    dir="auto"
                    aria-label={m.vocabulary.search}
                    placeholder={m.vocabulary.search}
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                  />
                </label>
              )}
              <select
                aria-label={m.vocabulary.book}
                value={selectedBook}
                onChange={(event) => {
                  setBook(event.target.value);
                  results.current?.scrollTo(0, 0);
                }}
              >
                <option value="">{m.browse.allBooks}</option>
                {[...books]
                  .sort((a, b) => compare(a[1], b[1]))
                  .map(([id, title]) => (
                    <option key={id} value={id} dir="auto">
                      {title}
                    </option>
                  ))}
              </select>
              <div className={s.views}>
                <button
                  type="button"
                  aria-label={m.reader.annotationCard.dictionary}
                  title={m.reader.annotationCard.dictionary}
                  aria-pressed={dictionary}
                  onClick={() => changeView(true)}
                >
                  <BookOpenText size={18} />
                </button>
                <button
                  type="button"
                  aria-label={m.vocabulary.grid}
                  title={m.vocabulary.grid}
                  aria-pressed={!dictionary}
                  onClick={() => changeView(false)}
                >
                  <LayoutGrid size={18} />
                </button>
                {undoButton}
              </div>
            </div>
            {!dictionary && (
              <CollectionTools
                className={`flex flex-wrap items-center justify-between gap-3 pb-3 ${sections.length ? "" : "border-b border-border-strong"}`}
                search={{
                  query,
                  onChange: (text) => {
                    setQuery(text);
                    results.current?.scrollTo(0, 0);
                  },
                  label: m.vocabulary.search,
                }}
                flipOrder={sort === "recent" ? recent.flip : alphabetical.flip}
                sort={{
                  label: m.library.sortBy,
                  options: sortOptions,
                  selected: sort,
                  onChange: setSort,
                  labels: {
                    recent: recent.label,
                    word: alphabetical.label(m.vocabulary.word),
                    book: alphabetical.label(m.library.title),
                  },
                }}
                group={{
                  label: m.browse.groupBy,
                  options: groupOptions,
                  selected: grouping,
                  onChange: setGrouping,
                  labels: { language: m.vocabulary.language, book: m.vocabulary.book, none: m.browse.noGrouping },
                }}
              />
            )}
            {error && (
              <div role="alert" className="flex items-center gap-3 py-4">
                {m.vocabulary.loadError}
                <button type="button" onClick={reload} className="underline">
                  {m.reader.footer.retry}
                </button>
              </div>
            )}
            {dictionary && visible.length ? (
              <VocabularyDictionary
                key={JSON.stringify([lang, term, selectedBook])}
                words={sortEntries(visible, "word", contentCode(lang), 1)}
                lang={lang}
                onRemove={removeWord}
              />
            ) : (
              <div
                className={s.results}
                ref={results}
                onScroll={(event) => {
                  gridTop.current = event.currentTarget.scrollTop;
                }}
              >
                {sections.length ? (
                  sections.map(([key, { label, language, items }]) => (
                    <ReadingShelf
                      key={`${grouping}-${key}`}
                      heading={label}
                      language={language}
                      collapsible
                      headingClassName={grouping === "book" ? "italic leading-tight" : undefined}
                      headingDetails={grouping === "book" && <BookDetails item={items[0]} />}
                      count={(items.length === 1 ? m.vocabulary.oneWord : m.vocabulary.manyWords).replace(
                        "{count}",
                        numbers.format(items.length)
                      )}
                    >
                      <VocabularyGrid
                        items={sortEntries(
                          items,
                          sort,
                          sort === "word" && language ? contentCode(language) : locale,
                          alphabetical.direction
                        )}
                        showLanguage={showLanguage}
                        onRemove={removeWord}
                      />
                    </ReadingShelf>
                  ))
                ) : visible.length ? (
                  <div className="pt-4">
                    <VocabularyGrid
                      items={sortEntries(visible, sort, locale, alphabetical.direction)}
                      showLanguage={showLanguage}
                      onRemove={removeWord}
                    />
                  </div>
                ) : (
                  !error && (
                    <div role="status" className="space-y-2 border-b border-border py-5 text-sm">
                      <p>{m.vocabulary.noMatches}</p>
                      <button
                        type="button"
                        className="underline"
                        onClick={() => {
                          setQuery("");
                          setBook("");
                          setSelectedLanguages([]);
                        }}
                      >
                        {m.vocabulary.clearFilters}
                      </button>
                    </div>
                  )
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function EmptyVocabulary() {
  const m = useMessages();
  const { documents, loading, error } = useRecentDocuments({ limit: 1 });
  if (loading) return <VocabularySkeleton label={m.vocabulary.loading} gridClassName={vocabularyGridClass} />;

  const browseCatalog = !error && documents.length === 0;
  return (
    <EmptyCollection
      message={m.vocabulary.empty}
      href={browseCatalog ? "/browse" : "/library"}
      action={browseCatalog ? m.browse.browseCatalog : m.nav.library}
    />
  );
}

function BookDetails({ item }: { item: LibraryGlossaryItem }) {
  const { browse, langs } = useMessages();
  const author = item.documentAuthor && displayGutenbergAuthor(item.documentAuthor);
  const original = item.documentOriginalLang;
  if (!author && !original) return null;

  return (
    <span className="mt-1 block type-book-author text-muted-foreground [overflow-wrap:anywhere]">
      {author}
      {author && original && <span aria-hidden="true"> · </span>}
      {original && (
        <OriginalLanguageCode
          code={original}
          label={browse.originalLanguage.replace("{language}", getLangLabel(original, langs))}
        />
      )}
    </span>
  );
}

function VocabularyGrid({
  items,
  showLanguage,
  onRemove,
}: {
  items: VocabularyWord[];
  showLanguage: boolean;
  onRemove: (id: number) => Promise<void>;
}) {
  return (
    <ul className={`${styles.words} ${vocabularyGridClass}`}>
      {items.map((item) => (
        <VocabularyCard key={item.wordKey} word={item} showLanguage={showLanguage} onRemove={onRemove} />
      ))}
    </ul>
  );
}
