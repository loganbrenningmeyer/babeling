"use client";

import { EmptyCollection } from "@/app/components/EmptyCollection";
import { useState } from "react";
import { ArrangeBy } from "@/app/components/ArrangeBy";
import { BookSearch } from "@/app/components/BookSearch";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import { ReadingShelf } from "@/app/components/ReadingShelf";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import { useSortDirection } from "@/app/hooks/useSortDirection";
import { useChronologicalSort } from "@/app/hooks/useChronologicalSort";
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

const vocabularyGridClass = "grid gap-3 md:grid-cols-2 xl:grid-cols-3";
const sortOptions = ["recent", "word", "book"] as const;
const groupOptions = ["none", "language", "book"] as const;
type VocabularySort = typeof sortOptions[number];
type VocabularyGroup = typeof groupOptions[number];

function searchable(text: string) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

function sortEntries(items: VocabularyWord[], sort: VocabularySort, locale: string, direction: 1 | -1) {
  // Chronological ordering is applied before grouping.
  if (sort === "recent") return items;

  const { compare } = new Intl.Collator(locale, { sensitivity: "base" });
  return [...items].sort((a, b) => direction * (
    (sort === "book" ? compare(a.documentTitle, b.documentTitle) : 0) ||
    compare(a.definition.lemma || a.definition.form, b.definition.lemma || b.definition.form)
  ));
}

type VocabularyScreenProps = {
  glossaryItems: LibraryGlossaryItem[];
  unsave?: (id: number) => Promise<unknown>;
  listeningDemoClips?: Record<string, string>;
  loading?: boolean;
  error?: string | null;
  reload?: () => void;
};

export function VocabularyScreen({ glossaryItems: entries, unsave, listeningDemoClips, loading, error, reload }: VocabularyScreenProps) {
  // Preview screens use sample IDs and must never delete real bookmarks.
  const [removed, setRemoved] = useState<Set<number>>(() => new Set());
  const glossaryItems = entries.filter(item => !removed.has(item.glossaryItemId));
  async function removeWord(id: number) {
    await unsave?.(id);
    setRemoved(current => new Set(current).add(id));
  }
  const m = useMessages();
  const prefs = useUserPreferences();
  const [languageFilter, setSelectedLanguages] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<VocabularySort>("recent");
  const alphabetical = useSortDirection(m.library);
  const recent = useChronologicalSort(m.vocabulary.mostRecentlySaved, m.vocabulary.leastRecentlySaved, alphabetical.flip);
  const [grouping, setGrouping] = useState<VocabularyGroup>("language");
  const waiting = loading || prefs.loading;
  const locale = toUiLang(prefs.uiLang);
  const { compare } = new Intl.Collator(locale, { sensitivity: "base" });
  const numbers = new Intl.NumberFormat(locale);
  const languageName = (code: string) => getLangLabel(code, m.langs);
  const options = [...new Set(glossaryItems.map(item => item.tgtLang))]
    .sort((a, b) => compare(languageName(a), languageName(b)));
  const selectedLanguages = languageFilter.filter(code => options.includes(code));
  const term = searchable(query.trim());
  const matches = glossaryItems.filter(({ tgtLang, definition, documentTitle }) =>
    (!selectedLanguages.length || selectedLanguages.includes(tgtLang)) &&
    (!term || [definition.form, definition.lemma, definition.gloss, documentTitle]
      .some(value => value && searchable(value).includes(term)))
  );
  // Open the matched usage first, keeping the other meanings accessible.
  const ordered = [...(sort === "recent" ? recent.order(matches, item => item.createdAt) : matches)];
  if (term) {
    const matchedItems = new Set(matches);
    const shelfKey = (item: LibraryGlossaryItem) => grouping === "book"
      ? JSON.stringify([item.definition.documentId, wordKey(item)]) : wordKey(item);
    const matchedWords = new Set(matches.map(shelfKey));
    for (const item of glossaryItems) {
      if (!matchedItems.has(item) && matchedWords.has(shelfKey(item))) ordered.push(item);
    }
  }
  const visible = grouping === "none" ? groupWords(ordered) : [];
  const matchedIds = new Set(matches.map(item => item.meaningId ?? item.glossaryItemId));
  const review = groupMeanings(ordered).filter(item => matchedIds.has(item.meaningId ?? item.glossaryItemId));

  const groups = new Map<string | number, { label: string; language: string; items: LibraryGlossaryItem[] }>();
  if (grouping !== "none") {
    const byLanguage = grouping === "language";
    for (const item of ordered) {
      const key = byLanguage ? item.tgtLang : item.definition.documentId;
      const group = groups.get(key);
      if (group) group.items.push(item);
      else groups.set(key, {
        label: byLanguage ? languageName(item.tgtLang) : item.documentTitle,
        language: byLanguage ? item.tgtLang : "",
        items: [item],
      });
    }
  }
  const sections = [...groups.entries()].map(([key, section]) =>
    [key, { ...section, items: groupWords(section.items) }] as const
  ).sort(([, a], [, b]) => compare(a.label, b.label));
  const showLanguage = grouping !== "language" && selectedLanguages.length !== 1;

  function toggleLanguage(code: string) {
    setSelectedLanguages(current => current.includes(code)
      ? current.filter(language => language !== code)
      : [...current, code]);
  }

  return (
    <div className={`${readingGrid.pageGutter} min-h-screen pb-12 font-sans`}>
      <title>{m.library.glossary}</title>
      <div className={readingGrid.pageContent}>
        <header className={readingGrid.masthead}>
          <div>
            <h1 id="vocabulary-heading" className="type-page-title-serif">{m.vocabulary.heading}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{m.vocabulary.introduction}</p>
          </div>
          {!waiting && !error && glossaryItems.length > 0 && <VocabularyReview items={review} listeningDemoClips={listeningDemoClips} />}
        </header>
        {waiting ? <VocabularySkeleton label={m.vocabulary.loading} gridClassName={vocabularyGridClass} /> : !error && glossaryItems.length === 0 ? (
          <EmptyVocabulary />
        ) : (
          <>
            {options.length > 0 && (
              <div className="mb-8 flex flex-col items-start gap-1">
                <span className="font-mono text-xs text-muted-foreground">{m.browse.readingLanguage}</span>
                <LanguageOptions label={m.browse.readingLanguage} languages={options}
                  selected={selectedLanguages} name={languageName} onToggle={toggleLanguage}
                  className="flex max-w-full flex-wrap [&>button]:px-3" />
              </div>
            )}
            <section aria-labelledby="vocabulary-heading">
              <div className={`flex flex-wrap items-center justify-between gap-3 pb-3 ${sections.length ? "" : "border-b border-border-strong"}`}>
                <BookSearch query={query} onChange={setQuery} label={m.vocabulary.search} />
                <div className="ms-auto min-w-0 max-w-full">
                  <ArrangeBy
                    flipOrder={sort === "recent" ? recent.flip : alphabetical.flip}
                    sort={{ label: m.library.sortBy, options: sortOptions, selected: sort, onChange: setSort,
                      labels: { recent: recent.label, word: alphabetical.label(m.vocabulary.word), book: alphabetical.label(m.library.title) } }}
                    group={{ label: m.browse.groupBy, options: groupOptions, selected: grouping, onChange: setGrouping,
                      labels: { language: m.vocabulary.language, book: m.vocabulary.book, none: m.browse.noGrouping } }} />
                </div>
              </div>
              {error ? <div role="alert" className="flex items-center gap-3 py-4">
                  {m.vocabulary.loadError}
                  <button type="button" onClick={reload} className="underline">{m.reader.footer.retry}</button>
                </div>
                : sections.length ? sections.map(([key, { label, language, items }]) => (
                  <ReadingShelf key={`${grouping}-${key}`} heading={label} language={language} collapsible
                    headingClassName={grouping === "book" ? "italic leading-tight" : undefined}
                    headingDetails={grouping === "book" && <BookDetails item={items[0]} />}
                    count={(items.length === 1 ? m.vocabulary.oneWord : m.vocabulary.manyWords).replace("{count}", numbers.format(items.length))}>
                    <VocabularyGrid items={sortEntries(items, sort, sort === "word" && language ? toUiLang(language) : locale, alphabetical.direction)}
                      showLanguage={showLanguage} onRemove={removeWord} />
                  </ReadingShelf>
                ))
                : visible.length ? <div className="pt-4">
                  <VocabularyGrid items={sortEntries(visible, sort, locale, alphabetical.direction)} showLanguage={showLanguage} onRemove={removeWord} />
                </div>
                : <div role="status" className="space-y-2 border-b border-border py-5 text-sm">
                  <p>{m.vocabulary.noMatches}</p>
                  <button type="button" className="underline" onClick={() => { setQuery(""); setSelectedLanguages([]); }}>{m.vocabulary.clearFilters}</button>
                </div>}
            </section>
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
    <EmptyCollection message={m.vocabulary.empty}
      href={browseCatalog ? "/browse" : "/library"}
      action={browseCatalog ? m.browse.browseCatalog : m.nav.library} />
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
      {original && <OriginalLanguageCode code={original} label={browse.originalLanguage.replace("{language}", getLangLabel(original, langs))} />}
    </span>
  );
}

function VocabularyGrid({ items, showLanguage, onRemove }: {
  items: VocabularyWord[];
  showLanguage: boolean;
  onRemove: (id: number) => Promise<void>;
}) {
  return (
    <ul className={vocabularyGridClass}>
      {items.map(item => <VocabularyCard key={item.wordKey} word={item} showLanguage={showLanguage} onRemove={onRemove} />)}
    </ul>
  );
}
