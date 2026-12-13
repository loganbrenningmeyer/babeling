"use client";

import { useState, useTransition } from "react";
import useSWR from "swr";
import { useRouter } from "next/navigation";
import { useAuth } from "@clerk/nextjs";
import Image from "next/image";
import { BookOpen, Check } from "lucide-react";
import { TRANSLATION_LANGS } from "@/types/langs";
import { ReadingFilterToggle } from "@/app/components/ReadingFilterToggle";
import { ReadingViewSwitch } from "@/app/components/ReadingViewSwitch";
import caption from "@/app/components/ReadingCaption.module.css";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { ReadingShelf } from "@/app/components/ReadingShelf";
import { BookSearch } from "@/app/components/BookSearch";
import { ArrangeBy } from "@/app/components/ArrangeBy";
import { LanguagePair } from "@/app/components/LanguagePair";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import { getLangColors } from "@/lib/langs";
import { FittingLanguageOptions } from "./feature/components/FittingLanguageOptions";
import { useMessages } from "@/app/hooks/useMessages";
import { useSortDirection } from "@/app/hooks/useSortDirection";
import { toUiLang } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { AddTextPicker } from "./AddTextPicker";
import type { InputSelection } from "./feature/components/TabbedInputCard";
import { ReadingSelectionWidget } from "./ReadingSelectionWidget";
import { ReadingLanguagePicker } from "./ReadingLanguagePicker";
import { ReadingInput } from "./ReadingInput";
import { defaultReadingLanguage, rankedLanguages, resolveReferenceLanguage } from "./readingLanguage";
import { compareAuthors } from "@/lib/compareAuthors";
import { coverFraming } from "@/lib/coverFraming";
import { openEdition } from "./open";
import style from "./Catalog.module.css";

export type Book = {
  id: string;
  author: string;
  authorSortName: string;
  original: string;
  genres: string[];
  cover: string | null;
  editions: Record<string, { title: string; totalPages: number; references: string[] }>;
};
type CatalogLibrary = Record<string, Record<string, { reference: string | null; page: number }>>;

async function fetchCatalogLibrary(): Promise<CatalogLibrary> {
  const res = await fetch("/api/catalog/library", { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load catalog library status.");
  return res.json();
}

export default function Catalog({ books, initialInput, initialBookId }: { books: Book[]; initialInput?: "find" | "paste"; initialBookId?: string }) {
  const { isSignedIn, userId } = useAuth();
  const { data: library, isLoading: libraryLoading } = useSWR(userId ? ["catalog-library", userId] : null, fetchCatalogLibrary);
  const router = useRouter();
  const prefs = useUserPreferences();
  const m = useMessages();
  const copy = m.browse;
  const locale = toUiLang(prefs.uiLang);
  const names = new Intl.DisplayNames(locale, { type: "language" });
  const languageList = new Intl.ListFormat(locale);
  const numbers = new Intl.NumberFormat(locale);
  const genreLabels: Readonly<Record<string, string>> = copy.genres;
  const genreLabel = (genre: string) => genreLabels[genre] ?? genre;
  const compareLanguageNames = (a: string, b: string) => (names.of(a) ?? a).localeCompare(names.of(b) ?? b, locale);
  const editionSlots = [...TRANSLATION_LANGS].sort(compareLanguageNames);
  const languages = [...new Set(books.map(book => book.original))].sort(compareLanguageNames);
  const [active, setActive] = useState<string[]>([]);
  const selectedInDisplayOrder = languages.filter(code => active.includes(code));
  const selectedLanguageNames = languageList.format(selectedInDisplayOrder.map(code => names.of(code) ?? code));
  const languageSummary = active.length > 1 ? selectedInDisplayOrder.join(" + ").toUpperCase() : active.length ? names.of(active[0]) : copy.allLanguages;
  const preferredReference = prefs.srcLang;
  const [libraryFilterUser, setLibraryFilterUser] = useState<string | null>(null);
  const hideSaved = Boolean(isSignedIn && userId && libraryFilterUser === userId);
  const [list, setList] = useState(false);
  const groupOptions = ["none", "language", "genre"] as const;
  type Grouping = typeof groupOptions[number];
  const [groupChoice, changeGrouping] = useState<Grouping | null>(null);
  const grouping = groupChoice ?? (active.length > 1 ? "language" : "none");
  const [sortBy, setSortBy] = useState<"title" | "author">("title");
  const alphabetical = useSortDirection(m.library);
  const groupLabels = {
    none: copy.noGrouping,
    language: copy.originalLanguageGroup,
    genre: copy.byGenre,
  };
  function compareEntries(language: string) {
    const collator = new Intl.Collator(language);
    type Entry = { book: Book; title: string };
    return (a: Entry, b: Entry) => {
      if (sortBy === "author") {
        const order = compareAuthors(a.book.authorSortName, b.book.authorSortName, collator, alphabetical.direction);
        if (order) return order;
      }
      return alphabetical.direction * collator.compare(a.title, b.title);
    };
  }
  const [expandedShelf, expandShelf] = useState("");
  type Selection = InputSelection | { type: "catalog"; book: Book; cardLanguage: string; reading: string; reference: string };
  const [selection, confirm] = useState<Selection | null>();
  const initialBook = selection === undefined && initialBookId ? books.find(book => book.id === initialBookId) : undefined;
  const initialReading = initialBook && defaultReadingLanguage(
    initialBook.editions, Object.keys(initialBook.editions), preferredReference, prefs.tgtLang, initialBook.original,
  );
  const confirmed: Selection | null = selection ?? (
    initialBook && initialReading ? {
      type: "catalog", book: initialBook, cardLanguage: initialReading,
      reading: initialReading, reference: resolveReference(initialBook, initialReading),
    } : null
  );
  function isConfirmedCard(book: Book, language: string) {
    return confirmed?.type === "catalog" && confirmed.book.id === book.id && confirmed.cardLanguage === language;
  }
  const [requesting, setOpening] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const opening = requesting || navigating;
  const [error, setError] = useState<"signInRequired" | "unavailable" | "openFailed" | "requestFailed" | "">("");
  function isInLibrary(book: Book) {
    return Boolean(isSignedIn && Object.keys(library?.[book.id] ?? {}).length);
  }
  function toggleOriginal(code: string) {
    const next = active.includes(code) ? active.filter(lang => lang !== code) : [...active, code];
    setActive(next);
    if (confirmed?.type === "catalog" && next.length && !next.includes(confirmed.book.original)) {
      confirm(null);
      setError("");
    }
  }
  const [query, setQuery] = useState("");
  const normalizedQuery = query.trim().toLocaleLowerCase();
  const matchingBooks = normalizedQuery ? books.filter(book =>
    [book.author, book.authorSortName, ...Object.values(book.editions).map(edition => edition.title)]
      .some(value => value?.toLocaleLowerCase().includes(normalizedQuery))
  ) : books;
  const filtered = matchingBooks.flatMap(book => {
    if (active.length && !active.includes(book.original)) return [];
    if (hideSaved && isInLibrary(book)) return [];
    const language = defaultReadingLanguage(book.editions, Object.keys(book.editions), preferredReference, prefs.tgtLang, book.original);
    if (!language) return [];
    return [{ book, language, title: book.editions[language].title }];
  }).sort(compareEntries(active.length === 1 ? active[0] : locale));
  const hiddenMatches = normalizedQuery && !filtered.length && matchingBooks.length > 0;
  const literatureHeading = (languageNames: string) => copy.literature.replace("{language}", languageNames);
  const singleLanguage = active.length === 1 ? active[0] : "";
  type Shelf = { key: string; heading: string; language: string; entries: typeof filtered };
  let shelves: Shelf[];
  if (grouping === "language") {
    const shelfLanguages = active.length ? selectedInDisplayOrder : languages;
    shelves = shelfLanguages.flatMap(code => {
      const entries = filtered.filter(({ book }) => book.original === code);
      if (!entries.length && code !== singleLanguage) return [];
      const heading = literatureHeading(names.of(code) ?? code);
      return [{ key: code, heading, language: code, entries }];
    });
  } else if (grouping === "genre") {
    const genresOf = (book: Book) => book.genres.length ? book.genres : ["Other"];
    const genres = [...new Set(filtered.flatMap(({ book }) => genresOf(book)))];
    shelves = genres.sort((a, b) => genreLabel(a).localeCompare(genreLabel(b), locale)).map(genre => ({
      key: genre, heading: genreLabel(genre), language: singleLanguage,
      entries: filtered.filter(({ book }) => genresOf(book).includes(genre)),
    }));
  } else {
    const heading = active.length ? literatureHeading(selectedLanguageNames) : copy.allBooks;
    shelves = [{ key: "all", heading, language: singleLanguage, entries: filtered }];
  }
  function resolveReference(book: Book, reading: string, current?: string) {
    return resolveReferenceLanguage(
      book.editions[reading].references,
      library?.[book.id]?.[reading]?.reference,
      preferredReference,
      current,
    );
  }
  function chooseBook(book: Book, cardLanguage: string) {
    setError("");
    if (isConfirmedCard(book, cardLanguage)) {
      confirm(null);
      return;
    }
    confirm({ type: "catalog", book, cardLanguage, reading: cardLanguage, reference: resolveReference(book, cardLanguage) });
  }
  async function open() {
    if (opening || confirmed?.type !== "catalog") return;
    setError("");
    if (!isSignedIn) {
      const params = new URLSearchParams({ reading: confirmed.reading, reference: confirmed.reference });
      startNavigation(() => router.push(`/read/${encodeURIComponent(confirmed.book.id)}?${params}`));
      return;
    }
    setOpening(true);
    try {
      const result = await openEdition(confirmed.book.id, confirmed.reading, confirmed.reference);
      const href = result.href;
      if (href) startNavigation(() => router.push(href));
      else setError(result.error ?? "openFailed");
    } catch {
      setError("requestFailed");
    } finally {
      setOpening(false);
    }
  }
  return (
    <article className={`${style.page} ${style.catalog} ${readingGrid.pageGutter}`}>
      <header className={`${readingGrid.masthead} ${readingGrid.pageContent}`}>
        <div>
          <h1 className="type-page-title-serif">{copy.heading}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{copy.introduction}</p>
        </div>
        <AddTextPicker initialInput={initialInput} initial={confirmed?.type === "catalog" ? undefined : confirmed ?? undefined}
          onConfirm={selection => {
            confirm(selection);
            setError("");
          }} />
      </header>
      {confirmed?.type === "catalog" ? (
        <ReadingSelectionWidget
          kind="book"
          title={confirmed.book.editions[confirmed.reading].title}
          author={confirmed.book.author}
          languagePicker={
            <ReadingLanguagePicker readingIsSource key={confirmed.book.id} disabled={opening} name={code => names.of(code) ?? code}
              source={{
                label: copy.readingLanguage,
                languages: rankedLanguages(Object.keys(confirmed.book.editions)),
                value: confirmed.reading,
                onChange: code => {
                  confirm({ ...confirmed, reading: code, reference: resolveReference(confirmed.book, code, confirmed.reference) });
                  setError("");
                },
              }}
              target={{
                label: copy.reference,
                languages: rankedLanguages(confirmed.book.editions[confirmed.reading].references),
                value: confirmed.reference,
                onChange: code => {
                  confirm({ ...confirmed, reference: code });
                  setError("");
                },
              }} />
          }
          coverUrl={confirmed.book.cover}
          coverStyle={coverFraming[confirmed.book.id]}
          busy={opening}
          busyLabel={copy.opening}
          error={error && copy[error]}
          onStart={open}
        />
      ) : confirmed && (
        <ReadingInput key={confirmed.type} selection={confirmed} />
      )}
      <section aria-label={copy.booksLabel} className={`${readingGrid.pageContent} ${confirmed ? "pb-48" : ""}`}>
        <div className={style.languageFilterContainer}>
          <div role="group" aria-label={copy.languageFilters} className={style.languageFilter}>
            <FittingLanguageOptions label={copy.originalLanguageGroup} languages={languages} selected={active}
              name={code => names.of(code) ?? code} summary={languageSummary}
              onToggle={toggleOriginal} />
          </div>
        </div>
        <div className={`${readingGrid.toolbarGap} mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-2`}>
          <BookSearch query={query} onChange={setQuery} label={copy.searchCatalog} />
          <div className="flex flex-wrap items-center gap-2">
            {isSignedIn && (
              <ReadingFilterToggle label={copy.hideLibraryBooks} pressed={hideSaved} disabled={!library}
                onClick={() => {
                  setLibraryFilterUser(hideSaved ? null : userId ?? null);
                  if (!hideSaved && confirmed?.type === "catalog" && isInLibrary(confirmed.book)) {
                    confirm(null);
                  }
                }} />
            )}
          </div>
          <div className="ml-auto flex min-w-0 max-w-full flex-wrap items-center gap-3">
            <ArrangeBy
              flipOrder={alphabetical.flip}
              sort={{ label: m.library.sortBy, options: ["title", "author"],
                labels: { title: alphabetical.label(m.library.title), author: alphabetical.label(m.library.author) },
                selected: sortBy, onChange: setSortBy }}
              group={{ label: copy.groupBy, options: groupOptions, labels: groupLabels,
                selected: grouping, onChange: changeGrouping }} />
            <ReadingViewSwitch list={list} setList={setList} />
          </div>
        </div>
        {shelves.map(({ key, heading, language: shelfLanguage, entries }) => (
          <ReadingShelf key={`${grouping}-${key}`} heading={heading} language={shelfLanguage}
            count={(entries.length === 1 ? copy.oneBook : copy.manyBooks).replace("{count}", numbers.format(entries.length))}
            collapsible={grouping !== "none" && entries.length > 0}
            action={grouping === "genre" && !list && entries.length > 2 && (
              <button className="min-h-9 shrink-0 cursor-pointer text-sm text-index-blue underline underline-offset-4"
                aria-expanded={expandedShelf === key}
                onClick={() => expandShelf(expandedShelf === key ? "" : key)}>
                {expandedShelf === key ? copy.collapse : copy.viewAll}
              </button>
            )}>
            {list && entries.length > 0 && (
              <div className={style.listHeadings}>
                <span className={style.titleHeading}>{m.library.title}</span>
                <span className={style.pagesHeading}>{copy.pages}</span>
                <span className={style.editionsHeading}>{copy.readingEditions}</span>
              </div>
            )}
            <ul
              className={
                list
                  ? style.bookList
                  : grouping === "genre" && expandedShelf !== key
                    ? "grid auto-cols-[45%] grid-flow-col gap-4 overflow-x-auto pt-1.5 pb-2 sm:auto-cols-[23%] lg:auto-cols-[18%]"
                    : readingGrid.grid
              }
            >
              {entries.map(({ book: b, language, title }) => {
                const saved = isInLibrary(b);
                const ribbon = saved && <span aria-hidden="true" className={style.libraryRibbon} title={copy.inLibrary} />;
                const originalLabel = copy.originalLanguage.replace("{language}", names.of(b.original) ?? b.original);
                const originalLanguage = <OriginalLanguageCode code={b.original} label={originalLabel} />;
                const alternatePair = preferredReference && !b.editions[language].references.includes(preferredReference) && (
                  <span className="mt-1 block"><LanguagePair reading={language} reference={resolveReference(b, language)} /></span>
                );
                return (
                  <li key={b.id}>
                    <button
                      aria-pressed={isConfirmedCard(b, language)}
                      className={`${style.catalogEntry} ${
                        list
                          ? style.listRow
                          : `${style.book} group/book`
                      }`}
                      disabled={prefs.loading || (isSignedIn && libraryLoading)}
                      onClick={() => chooseBook(b, language)}
                    >
                      {list ? (
                        <span className={style.thumbnail} aria-hidden="true">
                          <BookOpen size={15} />
                          {b.cover && <Image src={b.cover} alt="" fill sizes="30px" unoptimized
                            style={coverFraming[b.id]} className="object-cover"
                            onError={event => { event.currentTarget.hidden = true; }} />}
                        </span>
                      ) : (
                        <span className={style.cover}>
                          {b.cover ? (
                            <Image
                              src={b.cover}
                              style={coverFraming[b.id]}
                              alt=""
                              fill
                              sizes="(max-width:650px) 45vw, 210px"
                              unoptimized
                            />
                          ) : (
                            <span className="flex h-full flex-col justify-between bg-deep-blue p-3 text-paper sm:p-5">
                              <span className="font-serif text-xl">
                                {title}
                              </span>
                              <span className="text-xs">{b.author}</span>
                            </span>
                          )}
                          {ribbon}
                        </span>
                      )}
                      {saved && <span className="sr-only">{copy.inLibrary}. </span>}
                      {list ? (
                        <>
                          <span className={`${style.bookTitle} type-book-title`}><span>{title}</span>{ribbon}</span>
                          <span className={`${style.author} type-book-author`}>
                            {b.author}{b.author && <span aria-hidden="true"> · </span>}{originalLanguage}
                            {alternatePair}
                          </span>
                        </>
                      ) : (
                        <>
                          <span className={`${caption.titleWithLanguage} block`}>
                            <span className={`${caption.title} type-book-title decoration-1 underline-offset-2 group-hover/book:underline`}>
                              <span aria-hidden="true" className={caption.languageSpace} />{title}
                            </span>
                            <span className={`${caption.languageTag} inline-flex items-center`}>{originalLanguage}</span>
                          </span>
                          {b.author && <span className={`${caption.author} type-book-author block`}>{b.author}</span>}
                          {alternatePair}
                        </>
                      )}
                      {list && (
                        <span className={style.pageCount}>
                          <span className="sr-only">{copy.pages}: </span>
                          {b.editions[language].totalPages != null ? numbers.format(b.editions[language].totalPages) : "—"}
                        </span>
                      )}
                      {list && (
                        <span className={style.rowLanguages}>
                          <span className="sr-only">{copy.readingEditions}: </span>
                          {editionSlots.map(code => b.editions[code] ? (
                            <span key={code} className={getLangColors(code)?.text}>
                              <span aria-hidden="true">{code.toUpperCase()}</span>
                              <span className="sr-only">{names.of(code) ?? code} </span>
                            </span>
                          ) : <span key={code} className={style.emptySlot} aria-hidden="true" />)}
                        </span>
                      )}
                      {!list && isConfirmedCard(b, language) && (
                        <span className="absolute right-1.5 top-1.5 z-10 grid size-6 place-items-center rounded-full border border-white bg-paper-index-blue text-white">
                          <Check aria-hidden="true" size={16} strokeWidth={3} />
                        </span>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          </ReadingShelf>
        ))}
        {!filtered.length && (
          <div className="py-6">
            <p role="status">{hiddenMatches ? copy.hiddenSearchMatches : normalizedQuery ? copy.noSearchResults : hideSaved ? copy.emptyLibraryFilter : copy.empty}</p>
            {hiddenMatches ? (
              <button type="button" className="mt-2 min-h-9 cursor-pointer text-sm text-index-blue underline underline-offset-4"
                onClick={() => {
                  setActive([]);
                  setLibraryFilterUser(null);
                }}>
                {copy.showAllMatches}
              </button>
            ) : hideSaved && !normalizedQuery && (
              <button type="button" className="mt-2 min-h-9 cursor-pointer font-sans text-sm text-index-blue underline underline-offset-4"
                onClick={() => setLibraryFilterUser(null)}>
                {copy.includeLibraryBooks}
              </button>
            )}
          </div>
        )}
      </section>
    </article>
  );
}
