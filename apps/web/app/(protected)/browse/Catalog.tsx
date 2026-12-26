"use client";

import { compareLanguages } from "@/types/languageOrder";
import { timedFetch } from "../../../lib/timedFetch";
import { recoveryCopy } from "@/app/i18n/recovery";
import { HeaderActions } from "@/components/mobile/AccountSheet";

import { bookSnapshot, recentBooks, subscribeBooks } from "@/components/mobile/recent";
import { useEffect, useState, useSyncExternalStore, useTransition } from "react";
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
import { isUiLang, toUiLang } from "@/app/i18n/messages";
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
import { BrowseFilters } from "./BrowseFilters";
import { matchesFacets, type BrowseSelection } from "./catalogFacets";
import style from "./Catalog.module.css";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import { AppBrowseControls, browseOptions, rememberBrowse } from "./AppBrowse";
import app from "./AppBrowse.module.css";

export type Book = {
  id: string;
  author: string;
  authorSortName: string;
  original: string;
  form?: string | null;
  genres: string[];
  cover: string | null;
  editions: Record<string, { title: string; totalPages: number; references: string[] }>;
};
type CatalogLibrary = Record<string, Record<string, { reference: string | null; page: number }>>;

async function fetchCatalogLibrary(): Promise<CatalogLibrary> {
  const res = await timedFetch("/api/catalog/library", { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load catalog library status.");
  return res.json();
}

export default function Catalog({ books, initialInput, initialBookId }: { books: Book[]; initialInput?: "find" | "paste"; initialBookId?: string }) {
  const installed = useBabelingApp();
  const [restored] = useState(() => installed ? browseOptions() : undefined);
  const { isSignedIn, userId } = useAuth();
  const { data: library, isLoading: libraryLoading, error: libraryError, mutate: retryLibrary } = useSWR(userId ? ["catalog-library", userId] : null, fetchCatalogLibrary);
  const router = useRouter();
  const prefs = useUserPreferences();
  const m = useMessages();
  const copy = m.browse;
  const locale = toUiLang(prefs.uiLang);
  const names = new Intl.DisplayNames(locale, { type: "language" });
  const languageName = (code: string) => isUiLang(code) ? m.langs[code] : names.of(code) ?? code;
  const languageList = new Intl.ListFormat(locale);
  const numbers = new Intl.NumberFormat(locale);
  const genreLabels: Readonly<Record<string, string>> = copy.genres;
  const genreLabel = (genre: string) => genreLabels[genre] ?? genre;
  // An enabled language takes part only once a book has an edition in it.
  const editionSlots = TRANSLATION_LANGS.filter(code => books.some(book => book.editions[code]));
  const languages = [...new Set(books.map(book => book.original))].sort(compareLanguages);
  const [active, setActive] = useState<string[]>(restored?.active ?? []);
  const selectedInDisplayOrder = languages.filter(code => active.includes(code));
  const selectedLanguageNames = languageList.format(selectedInDisplayOrder.map(languageName));
  const languageSummary = active.length > 1 ? selectedInDisplayOrder.join(" + ").toUpperCase() : active.length ? languageName(active[0]) : copy.allLanguages;
  const preferredReference = editionSlots.find(code => code === prefs.srcLang) ?? null;
  const [libraryFilterUser, setLibraryFilterUser] = useState<string | null>(null);
  const hideSaved = Boolean(isSignedIn && userId && libraryFilterUser === userId);
  const [list, setList] = useState(restored?.list ?? false);
  const groupOptions = ["none", "language", "genre"] as const;
  type Grouping = typeof groupOptions[number];
  const [groupChoice, changeGrouping] = useState<Grouping | null>(restored?.groupChoice ?? null);
  const grouping = groupChoice ?? (active.length > 1 ? "language" : "none");
  const [sortBy, setSortBy] = useState<"title" | "author">(restored?.sortBy ?? "title");
  const alphabetical = useSortDirection(m.library, restored?.reversed);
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
  const [expandedShelf, expandShelf] = useState(restored?.expandedShelf ?? "");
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
  const snapshot = useSyncExternalStore(subscribeBooks, () => installed && !isSignedIn ? bookSnapshot() : "[]", () => "[]");
  const resume = confirmed?.type === "catalog" && recentBooks(snapshot).find(item =>
    item.book === confirmed.book.id && item.reading === confirmed.reading &&
    item.reference === confirmed.reference && item.page > 1 && item.page <= confirmed.book.editions[item.reading].totalPages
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
  const [facets, setFacets] = useState<BrowseSelection>(restored?.facets ?? {});
  const available = new Set(books.flatMap(book => book.form ? [book.form, ...book.genres] : book.genres));
  function changeFacets(next: BrowseSelection) {
    setFacets(next);
    if (confirmed?.type === "catalog" && !matchesFacets(confirmed.book, next)) {
      confirm(null);
      setError("");
    }
  }
  const [query, setQuery] = useState(restored?.query ?? "");
  const reversed = alphabetical.flip.reversed;
  useEffect(() => {
    if (installed) rememberBrowse({ active, facets, groupChoice, sortBy, reversed, list, query, expandedShelf });
  }, [installed, active, facets, groupChoice, sortBy, reversed, list, query, expandedShelf]);
  const normalizedQuery = query.trim().toLocaleLowerCase();
  const matchingBooks = normalizedQuery ? books.filter(book =>
    [book.author, book.authorSortName, ...Object.values(book.editions).map(edition => edition.title)]
      .some(value => value?.toLocaleLowerCase().includes(normalizedQuery))
  ) : books;
  const filtered = matchingBooks.flatMap(book => {
    if (!matchesFacets(book, facets)) return [];
    if (active.length && !active.includes(book.original)) return [];
    if (hideSaved && isInLibrary(book)) return [];
    const language = defaultReadingLanguage(book.editions, Object.keys(book.editions), preferredReference, prefs.tgtLang, book.original);
    if (!language) return [];
    return [{ book, language, title: book.editions[language].title }];
  }).sort(compareEntries(active.length === 1 ? active[0] : locale));
  const hiddenMatches = normalizedQuery && !filtered.length && matchingBooks.length > 0;
  function browseHeading(languageNames: string, genre = facets.genre) {
    if (!facets.form && !genre) {
      return languageNames || copy.allBooks;
    }
    const form = facets.form ? genreLabel(facets.form) : "";
    if (locale === "ar") {
      return [form, genre && genreLabel(genre), languageNames].filter(Boolean).join(" — ");
    }
    const title = languageNames ? [languageNames, form.toLocaleLowerCase(locale)].filter(Boolean).join(" ") : form;
    return [title, genre && genreLabel(genre)].filter(Boolean).join(" — ");
  }
  const singleLanguage = active.length === 1 ? active[0] : "";
  const resultsHeading = browseHeading(selectedLanguageNames);
  const bookCount = (count: number) => (count === 1 ? copy.oneBook : copy.manyBooks).replace("{count}", numbers.format(count));
  type Shelf = { key: string; heading: string; language: string; entries: typeof filtered };
  let shelves: Shelf[];
  if (grouping === "language") {
    const shelfLanguages = active.length ? selectedInDisplayOrder : languages;
    shelves = shelfLanguages.flatMap(code => {
      const entries = filtered.filter(({ book }) => book.original === code);
      if (!entries.length && code !== singleLanguage) return [];
      const heading = browseHeading(languageName(code));
      return [{ key: code, heading, language: code, entries }];
    });
  } else if (grouping === "genre") {
    const genresOf = (book: Book) => book.genres.length ? book.genres : ["Other"];
    const genres = [...new Set(filtered.flatMap(({ book }) => genresOf(book)))]
      .filter(value => !facets.genre || facets.genre === value);
    shelves = genres.sort((a, b) => genreLabel(a).localeCompare(genreLabel(b), locale)).map(genre => ({
      key: genre, heading: browseHeading(selectedLanguageNames, genre), language: singleLanguage,
      entries: filtered.filter(({ book }) => genresOf(book).includes(genre)),
    }));
  } else {
    shelves = [{ key: "all", heading: resultsHeading, language: singleLanguage, entries: filtered }];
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
      if (resume) params.set("page", String(resume.page));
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
  const browseTools = !installed && (
    <div className="ms-auto flex min-w-0 max-w-full flex-wrap items-center gap-3">
      <ArrangeBy
        flipOrder={alphabetical.flip}
        sort={{ label: m.library.sortBy, options: ["title", "author"],
          labels: { title: alphabetical.label(m.library.title), author: alphabetical.label(m.library.author) },
          selected: sortBy, onChange: setSortBy }}
        group={{ label: copy.groupBy, options: groupOptions, labels: groupLabels,
          selected: grouping, onChange: changeGrouping }} />
      <ReadingViewSwitch list={list} setList={setList} />
    </div>
  );
  return (
    <article className={`${installed ? app.page : ""} ${style.page} ${style.catalog} ${readingGrid.pageGutter}`}>
      <header className={`${readingGrid.masthead} ${readingGrid.pageContent}`}>
        <div>
          <h1 className="type-page-title-serif">{installed ? m.nav.browse : copy.heading}</h1>
          {libraryError && <p role="status" className="mt-2 text-sm">
            {recoveryCopy(locale).library}{" "}
            <button className="underline" onClick={() => void retryLibrary().catch(() => {})}>{m.reader.footer.retry}</button>
          </p>}
          {!installed && <p className="mt-2 text-sm text-muted-foreground">{copy.introduction}</p>}
        </div>
        <HeaderActions>
          <AddTextPicker initialInput={initialInput} initial={confirmed?.type === "catalog" ? undefined : confirmed ?? undefined}
            onConfirm={selection => {
              confirm(selection);
              setError("");
            }} />
        </HeaderActions>
      </header>
      {confirmed?.type === "catalog" ? (
        <ReadingSelectionWidget
          kind="book"
          onDismiss={installed ? () => confirm(null) : undefined}
          title={confirmed.book.editions[confirmed.reading].title}
          author={confirmed.book.author}
          pages={numbers.format(confirmed.book.editions[confirmed.reading].totalPages)}
          startLabel={resume ? `${m.library.continue} · ${m.library.pageAbbrev} ${numbers.format(resume.page)}` : undefined}
          languagePicker={
            <ReadingLanguagePicker readingIsSource key={confirmed.book.id} disabled={opening} name={languageName}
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
        <ReadingInput key={confirmed.type} selection={confirmed} onDismiss={installed ? () => confirm(null) : undefined} />
      )}
      <section aria-label={copy.booksLabel} className={`${readingGrid.pageContent} ${confirmed && !installed ? "pb-48" : ""}`}>
        {installed ? (
          <AppBrowseControls
            active={active} languages={languages} name={languageName}
            toggle={toggleOriginal} clearLanguages={() => setActive([])}
            available={available} facets={facets} changeFacets={changeFacets}
            grouping={grouping} changeGrouping={changeGrouping}
            list={list} changeList={setList} sortBy={sortBy} changeSort={setSortBy}
            reversed={reversed} flip={alphabetical.flip.onClick}
            query={query} changeQuery={setQuery} heading={resultsHeading}
            hideSaved={hideSaved} toggleSaved={isSignedIn && library
              ? () => setLibraryFilterUser(hideSaved ? null : userId ?? null) : undefined}
          />
        ) : <>
        <div className={style.discoveryRow}>
          <div className={style.languageFilterContainer}>
            <div role="group" aria-label={copy.languageFilters} className={style.languageFilter}>
              <FittingLanguageOptions label={copy.originalLanguageGroup} languages={languages} selected={active}
                name={languageName} summary={languageSummary}
                onToggle={toggleOriginal} />
            </div>
          </div>
          <div className={style.searchControls}>
            <BookSearch query={query} onChange={setQuery} label={copy.searchCatalog} />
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
        </div>
        <BrowseFilters available={available} selected={facets} onChange={changeFacets} />
        {(grouping === "none" || !shelves.length) && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t py-3">
            <h2 className="type-shelf-title flex min-w-0 items-center gap-2.5 [overflow-wrap:anywhere]">
              <span aria-hidden className={`h-[1em] shrink-0 border-s-4 border-current ${getLangColors(singleLanguage)?.text ?? "text-border-strong"}`} />
              {resultsHeading}
            </h2>
            {browseTools}
          </div>
        )}
        </>}
        {shelves.map(({ key, heading, language: shelfLanguage, entries }, index) => {
          const books = (
            <>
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
                  const { totalPages } = b.editions[language];
                  const pageCount = totalPages == null ? null : numbers.format(totalPages);
                  const saved = isInLibrary(b);
                  const ribbon = saved && <span aria-hidden="true" className={style.libraryRibbon} title={copy.inLibrary} />;
                  const originalLabel = copy.originalLanguage.replace("{language}", languageName(b.original));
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
                          <span className={installed ? `${style.cover} ${app.cover}` : style.cover}>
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
                            <span className={`${style.bookTitle} type-book-title`}><span><bdi>{title}</bdi></span>{ribbon}</span>
                            <span className={`${style.author} type-book-author`}>
                              <bdi>{b.author}</bdi>{b.author && <span aria-hidden="true"> · </span>}{originalLanguage}
                              {alternatePair}
                            </span>
                          </>
                        ) : installed ? (
                          <>
                            <span className={app.caption}><bdi>{title}</bdi></span>
                            <span className={app.author}>
                              <span className="truncate"><bdi>{b.author}</bdi></span>
                              {originalLanguage}
                            </span>
                            {alternatePair}
                          </>
                        ) : (
                          <>
                            <span className={`${caption.titleWithLanguage} block`}>
                              <span className={`${caption.languageTag} ${style.gridLanguage}`}>{originalLanguage}</span>
                              {pageCount && (
                                <span className={style.gridPages} title={`${copy.pages}: ${pageCount}`}>
                                  <span className="sr-only">{copy.pages}: </span>
                                  {pageCount}<span aria-hidden="true"> {m.library.pageAbbrev}</span>
                                </span>
                              )}
                              <span className={`${caption.title} type-book-title decoration-1 underline-offset-2 group-hover/book:underline`}>
                                <bdi>{title}</bdi>
                              </span>
                            </span>
                            {b.author && <span className={`${caption.author} type-book-author block`}><bdi>{b.author}</bdi></span>}
                            {alternatePair}
                          </>
                        )}
                        {list && (
                          <span className={style.pageCount}>
                            <span className="sr-only">{copy.pages}: </span>
                            {pageCount ?? "—"}
                          </span>
                        )}
                        {list && (
                          <span className={style.rowLanguages}>
                            <span className="sr-only">{copy.readingEditions}: </span>
                            {editionSlots.map(code => b.editions[code] ? (
                              <span key={code} className={getLangColors(code)?.text}>
                                <span aria-hidden="true">{code.toUpperCase()}</span>
                                <span className="sr-only">{languageName(code)} </span>
                              </span>
                            ) : <span key={code} className={style.emptySlot} aria-hidden="true" />)}
                          </span>
                        )}
                        {!list && isConfirmedCard(b, language) && (
                          <span className="absolute end-1.5 top-1.5 z-10 grid size-6 place-items-center rounded-full border border-white bg-paper-index-blue text-white">
                            <Check aria-hidden="true" size={16} strokeWidth={3} />
                          </span>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          );
          if (grouping === "none") return <div className="mb-6" key={key}>{books}</div>;
          return (
            <ReadingShelf key={`${grouping}-${key}`} heading={heading} language={shelfLanguage}
              tools={index === 0 ? browseTools : undefined}
              inlineCount={!installed && grouping === "language"}
              count={bookCount(entries.length)}
              collapsible={entries.length > 0}
              action={grouping === "genre" && !list && entries.length > 2 && (
                <button className="min-h-9 shrink-0 cursor-pointer text-sm text-index-blue underline underline-offset-4"
                  aria-expanded={expandedShelf === key}
                  onClick={() => expandShelf(expandedShelf === key ? "" : key)}>
                  {expandedShelf === key ? copy.collapse : copy.viewAll}
                </button>
              )}>
              {books}
            </ReadingShelf>
          );
        })}
        {!filtered.length && (
          <div className="py-6">
            <p role="status">{hiddenMatches ? copy.hiddenSearchMatches : normalizedQuery ? copy.noSearchResults : facets.form || facets.genre ? copy.noFilteredBooks : hideSaved ? copy.emptyLibraryFilter : copy.empty}</p>
            {hiddenMatches ? (
              <button type="button" className="mt-2 min-h-9 cursor-pointer text-sm text-index-blue underline underline-offset-4"
                onClick={() => {
                  setActive([]);
                  setFacets({});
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
