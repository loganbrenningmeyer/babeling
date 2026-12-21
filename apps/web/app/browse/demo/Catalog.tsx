"use client";

import { recoveryCopy } from "@/app/i18n/recovery";
import { timedFetch } from "@/lib/timedFetch";
import { useState, useTransition } from "react";
import useSWR from "swr";
import { useRouter } from "next/navigation";
import { useAuth } from "@clerk/nextjs";
import Image from "next/image";
import { BookOpen, Check, ArrowLeftRight, ChevronDown } from "lucide-react";
import { ReadingFilterToggle } from "@/app/components/ReadingFilterToggle";
import { ReadingViewSwitch } from "@/app/components/ReadingViewSwitch";
import caption from "@/app/components/ReadingCaption.module.css";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { ReadingShelf } from "@/app/components/ReadingShelf";
import { BookSearch } from "@/app/components/BookSearch";
import { ArrangeBy } from "@/app/components/ArrangeBy";
import { getLangColors } from "@/lib/langs";
import { useMessages } from "@/app/hooks/useMessages";
import { useSortDirection } from "@/app/hooks/useSortDirection";
import { isUiLang, toUiLang } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { AddTextPicker } from "@/app/(protected)/browse/AddTextPicker";
import type { InputSelection } from "@/app/(protected)/browse/feature/components/TabbedInputCard";
import { ReadingSelectionWidget } from "@/app/(protected)/browse/ReadingSelectionWidget";
import { ReadingLanguagePicker } from "@/app/(protected)/browse/ReadingLanguagePicker";
import { ReadingInput } from "@/app/(protected)/browse/ReadingInput";
import { rankedLanguages, resolveReferenceLanguage } from "@/app/(protected)/browse/readingLanguage";
import { compareAuthors } from "@/lib/compareAuthors";
import { coverFraming } from "@/lib/coverFraming";
import { openEdition } from "@/app/(protected)/browse/open";
import style from "@/app/(protected)/browse/Catalog.module.css";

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
  const res = await timedFetch("/api/catalog/library", { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load catalog library status.");
  return res.json();
}

export default function Catalog({ books, initialInput, initialBookId }: { books: Book[]; initialInput?: "find" | "paste"; initialBookId?: string }) {
  const { isSignedIn, userId } = useAuth();
  const { data: library, isLoading: libraryLoading, error: libraryError, mutate: retryLibrary } = useSWR(userId ? ["catalog-library", userId] : null, fetchCatalogLibrary);
  const router = useRouter();
  const prefs = useUserPreferences();
  const m = useMessages();
  const copy = m.browse;
  const locale = toUiLang(prefs.uiLang);
  const names = new Intl.DisplayNames(locale, { type: "language" });
  const languageName = (code: string) => isUiLang(code) ? m.langs[code] : names.of(code) ?? code;
  const numbers = new Intl.NumberFormat(locale);
  const genreLabels: Readonly<Record<string, string>> = copy.genres;
  const genreLabel = (genre: string) => genreLabels[genre] ?? genre;
  const compareLanguageNames = (a: string, b: string) => languageName(a).localeCompare(languageName(b), locale);
  const languages = [...new Set([
    ...books.flatMap(book => Object.keys(book.editions)),
  ])].sort(compareLanguageNames);
  const [pair, setPair] = useState<{ reading: string; reference: string }>();
  const reading = pair?.reading ?? (languages.includes(prefs.tgtLang ?? "") ? prefs.tgtLang! :
    languages.includes("fr") && prefs.srcLang !== "fr" ? "fr" : languages.find(code => code !== prefs.srcLang) ?? languages[0]);
  const references = [...new Set(books.flatMap(book => book.editions[reading]?.references ?? []))].sort(compareLanguageNames);
  const preferredReference = pair?.reference ?? (references.includes(prefs.srcLang ?? "") ? prefs.srcLang! : rankedLanguages(references)[0]);
  function changePair(next: string, reference: string) {
    const choices = [...new Set(books.flatMap(book => book.editions[next]?.references ?? []))];
    setPair({ reading: next, reference: resolveReferenceLanguage(choices, reading, reference) });
    if (confirmed?.type === "catalog") confirm(null);
    setError("");
  }
  const [libraryFilterUser, setLibraryFilterUser] = useState<string | null>(null);
  const hideSaved = Boolean(isSignedIn && userId && libraryFilterUser === userId);
  const [originals, setOriginals] = useState(false);
  const [list, setList] = useState(false);
  const groupOptions = ["none", "language", "genre"] as const;
  type Grouping = typeof groupOptions[number];
  const [grouping, changeGrouping] = useState<Grouping>("none");
  const [sortBy, setSortBy] = useState<"title" | "author" | "pages">("title");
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
      if (sortBy === "pages") {
        const difference = a.book.editions[language].totalPages - b.book.editions[language].totalPages;
        if (difference) return alphabetical.direction * difference;
      }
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
  const confirmed: Selection | null = selection ?? (
    initialBook?.editions[reading] ? {
      type: "catalog", book: initialBook, cardLanguage: reading,
      reading, reference: resolveReference(initialBook, reading),
    } : null
  );
  function isConfirmedCard(book: Book, language: string) {
    return confirmed?.type === "catalog" && confirmed.book.id === book.id && confirmed.cardLanguage === language;
  }
  const [requesting, setOpening] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const opening = requesting || navigating;
  const [error, setError] = useState<"signInRequired" | "unavailable" | "openFailed" | "requestFailed" | "">("");
  function isHiddenEdition(book: Book, code: string) {
    return hideSaved && Boolean(library?.[book.id]?.[code]);
  }
  function readingLanguages(book: Book) {
    return Object.keys(book.editions).filter(code => !isHiddenEdition(book, code));
  }
  const [query, setQuery] = useState("");
  const normalizedQuery = query.trim().toLocaleLowerCase();
  const matchingBooks = normalizedQuery ? books.filter(book =>
    [book.author, book.authorSortName, ...Object.values(book.editions).map(edition => edition.title)]
      .some(value => value?.toLocaleLowerCase().includes(normalizedQuery))
  ) : books;
  const filtered = matchingBooks.flatMap(book => {
    const edition = book.editions[reading];
    if (!edition || (originals && book.original !== reading) || isHiddenEdition(book, reading)) return [];
    return [{ book, language: reading, title: edition.title }];
  }).sort(compareEntries(reading ?? locale));
  const groups = new Map<string, typeof filtered>();
  for (const entry of filtered) {
    // Use the first genre so each work has a single home.
    const key = grouping === "language" ? entry.book.original :
      grouping === "genre" ? entry.book.genres[0] ?? "Other" : "all";
    const group = groups.get(key);
    if (group) group.push(entry);
    else groups.set(key, [entry]);
  }
  const shelves = Array.from(groups, ([key, entries]) => ({
    key, entries, language: reading,
    heading: grouping === "language" ? languageName(key) : grouping === "genre" ? genreLabel(key) : copy.allBooks,
  })).sort((a, b) => a.heading.localeCompare(b.heading, locale));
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
          {libraryError && <p role="status" className="mt-2 text-sm">
            {recoveryCopy(locale).library}{" "}
            <button className="underline" onClick={() => void retryLibrary().catch(() => {})}>{recoveryCopy(locale).retry}</button>
          </p>}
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
            <ReadingLanguagePicker readingIsSource key={confirmed.book.id} disabled={opening} name={languageName}
              source={{
                label: copy.readingLanguage,
                languages: rankedLanguages(readingLanguages(confirmed.book)),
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
        {reading && (
          <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-y border-border py-3">
            {[
              { label: copy.readingLanguage, value: reading, options: languages, change: (code: string) => changePair(code, preferredReference) },
              { label: copy.reference, value: preferredReference, options: references, change: (code: string) => changePair(reading, code) },
            ].map(({ label, value, options, change }, index) => (
              <div key={label} className="flex items-center gap-4">
                {index === 1 && (
                  <button type="button" aria-label={m.upload.swapLanguages} className="cursor-pointer text-muted-foreground hover:text-index-blue"
                    disabled={!languages.includes(preferredReference)} onClick={() => changePair(preferredReference, reading)}>
                    <ArrowLeftRight size={16} />
                  </button>
                )}
                <label className="flex flex-col gap-1 text-xs text-muted-foreground sm:flex-row sm:items-center sm:gap-2">
                  {label}
                  <span className={`relative flex items-center ${getLangColors(value)?.text}`}>
                    <select value={value} onChange={event => change(event.target.value)}
                      className="min-h-8 cursor-pointer appearance-none bg-transparent pe-5 text-base font-medium hover:underline underline-offset-4">
                      {options.map(code => <option key={code} value={code}>{languageName(code)}</option>)}
                    </select>
                    <ChevronDown size={14} className="pointer-events-none absolute end-0" />
                  </span>
                </label>
              </div>
            ))}
          </div>
        )}
        <div className={`${readingGrid.toolbarGap} mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-2`}>
          <BookSearch query={query} onChange={setQuery} label={copy.searchCatalog} />
          <div className="flex flex-wrap items-center gap-2">
            <ReadingFilterToggle label={reading ? copy.originals.replace("{language}", languageName(reading)) : copy.originalsOnly} pressed={originals} onClick={() => setOriginals(!originals)} />
            {isSignedIn && (
              <ReadingFilterToggle label={copy.hideLibraryBooks} pressed={hideSaved} disabled={!library}
                onClick={() => {
                  setLibraryFilterUser(hideSaved ? null : userId ?? null);
                  if (!hideSaved && confirmed?.type === "catalog" && library?.[confirmed.book.id]?.[confirmed.reading]) {
                    confirm(null);
                  }
                }} />
            )}
          </div>
          <div className="ms-auto flex min-w-0 max-w-full flex-wrap items-center gap-3">
            <ArrangeBy
              flipOrder={sortBy === "pages" ? { ...alphabetical.flip, label: alphabetical.flip.reversed ? "Shortest first" : "Longest first" } : alphabetical.flip}
              sort={{ label: m.library.sortBy, options: ["title", "author", "pages"],
                labels: { pages: copy.pages, title: alphabetical.label(m.library.title), author: alphabetical.label(m.library.author) },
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
                <span className={style.editionsHeading}>{copy.originalLanguageGroup}</span>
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
                const saved = isSignedIn ? library?.[b.id]?.[language] : undefined;
                const ribbon = saved && <span aria-hidden="true" className={style.libraryRibbon} title={copy.inLibrary} />;
                const originalLabel = copy.originalLanguage.replace("{language}", languageName(b.original));
                const originalLanguage = languageName(b.original);
                const alternatePair = !b.editions[language].references.includes(preferredReference) && (
                  <span className="mt-1 block text-xs text-muted-foreground">{copy.noReferenceMatches.replace("{language}", languageName(preferredReference))}</span>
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
                                <bdi>{title}</bdi>
                              </span>
                              <span className="text-xs"><bdi>{b.author}</bdi></span>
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
                            <bdi>{b.author}</bdi>
                            {alternatePair}
                          </span>
                        </>
                      ) : (
                        <>
                          <span className={`${caption.title} type-book-title decoration-1 underline-offset-2 group-hover/book:underline`}><bdi>{title}</bdi></span>
                          {b.author && <span className={`${caption.author} type-book-author block`}><bdi>{b.author}</bdi></span>}
                          <span title={originalLabel} className="mt-1 block text-xs text-muted-foreground">
                            {locale === "en" ? `${originalLanguage} original` : originalLabel} · {numbers.format(b.editions[language].totalPages)} {copy.pages.toLocaleLowerCase(locale)}
                          </span>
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
                        <span className={`${style.editionsHeading} text-xs text-muted-foreground`} title={originalLabel}>{originalLanguage}</span>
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
          </ReadingShelf>
        ))}
        {!filtered.length && (
          <div className="py-6">
            <p role="status">{normalizedQuery || originals ? copy.noSearchResults : hideSaved ? copy.emptyLibraryFilter : copy.empty}</p>
            {(originals || hideSaved || normalizedQuery) && (
              <button type="button" className="mt-2 min-h-9 cursor-pointer text-sm text-index-blue underline underline-offset-4"
                onClick={() => { setQuery(""); setOriginals(false); setLibraryFilterUser(null); }}>
                {copy.showAllMatches}
              </button>
            )}
          </div>
        )}
      </section>
    </article>
  );
}
