"use client";

import { useState, useTransition } from "react";
import useSWR from "swr";
import { useRouter } from "next/navigation";
import { SignedOut, SignInButton, useAuth } from "@clerk/nextjs";
import Image from "next/image";
import { BookOpen, Check, ChevronDown } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { TRANSLATION_LANGS } from "@/types/langs";
import { ReadingViewSwitch } from "@/app/components/ReadingViewSwitch";
import caption from "@/app/components/ReadingCaption.module.css";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { ReadingShelf } from "@/app/components/ReadingShelf";
import { BookSearch } from "@/app/components/BookSearch";
import { ArrangeBy } from "@/app/components/ArrangeBy";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import { getLangColors } from "@/lib/langs";
import { LanguageOptions } from "./feature/components/LanguageOptions";
import { useMessages } from "@/app/hooks/useMessages";
import { toUiLang } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { AddTextPicker } from "./AddTextPicker";
import type { InputSelection } from "./feature/components/TabbedInputCard";
import { ReadingSelectionWidget } from "./ReadingSelectionWidget";
import { ReadingLanguagePicker } from "./ReadingLanguagePicker";
import { ReadingInput } from "./ReadingInput";
import { defaultReadingLanguage } from "./readingLanguage";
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

function CatalogFilter({ label, pressed, disabled, onClick }: {
  label: string; pressed: boolean; disabled?: boolean; onClick: () => void;
}) {
  return (
    <button type="button" aria-pressed={pressed} disabled={disabled}
      className={style.originalsButton} onClick={onClick}>
      <span aria-hidden="true" className={style.originalsIndicator}>
        {pressed && <Check size={12} strokeWidth={2.5} />}
      </span>
      <span>{label}</span>
    </button>
  );
}

const field =
  "min-h-10 cursor-pointer border-b border-border-strong bg-background px-1 text-sm text-foreground scheme-light dark:scheme-dark focus-visible:outline-index-blue";
const button =
  "inline-flex min-h-10 items-center justify-center border border-current px-3 text-sm font-semibold cursor-pointer";

export default function Catalog({ books }: { books: Book[] }) {
  const { isSignedIn, userId } = useAuth();
  const { data: library, isLoading: libraryLoading } = useSWR(userId ? ["catalog-library", userId] : null, fetchCatalogLibrary);
  const router = useRouter();
  const prefs = useUserPreferences();
  const m = useMessages();
  const copy = m.browse;
  const locale = toUiLang(prefs.uiLang);
  const names = new Intl.DisplayNames(locale, { type: "language" });
  const numbers = new Intl.NumberFormat(locale);
  const genreLabels: Readonly<Record<string, string>> = copy.genres;
  const genreLabel = (genre: string) => genreLabels[genre] ?? genre;
  const compareLanguageNames = (a: string, b: string) => (names.of(a) ?? a).localeCompare(names.of(b) ?? b, locale);
  const editionSlots = [...TRANSLATION_LANGS].sort(compareLanguageNames);
  const languages = [...new Set([
    ...books.flatMap(book => Object.keys(book.editions)),
    ...(prefs.tgtLang ? [prefs.tgtLang] : []),
  ])].sort(compareLanguageNames);
  const [override, setOverride] = useState<string[] | null>(null);
  const active = override ?? (prefs.tgtLang ? [prefs.tgtLang] : []);
  const selectedInDisplayOrder = languages.filter(code => active.includes(code));
  const languageSummary = active.length > 1 ? selectedInDisplayOrder.join(" + ").toUpperCase() : active.length ? names.of(active[0]) : copy.allLanguages;
  const [libraryFilterUser, setLibraryFilterUser] = useState<string | null>(null);
  const hideSaved = Boolean(isSignedIn && userId && libraryFilterUser === userId);
  const [originals, setOriginals] = useState(false);
  const [reading, setReading] = useState("");
  const [list, setList] = useState(false);
  const groupOptions = ["none", "language", "genre"] as const;
  type Grouping = typeof groupOptions[number];
  const [groupChoice, setGroupChoice] = useState<Grouping | null>(null);
  const [originalsGroup, setOriginalsGroup] = useState<Grouping>("language");
  const grouping = originals ? originalsGroup : groupChoice ?? (active.length > 1 ? "language" : "none");
  const changeGrouping = originals ? setOriginalsGroup : setGroupChoice;
  const [sortBy, setSortBy] = useState<"title" | "author">("title");
  const groupLabels = {
    none: copy.noGrouping,
    language: originals ? copy.originalLanguageGroup : copy.readingLanguage,
    genre: copy.byGenre,
  };
  function compareEntries(language: string) {
    const collator = new Intl.Collator(language);
    type Entry = { book: Book; title: string };
    return (a: Entry, b: Entry) => {
      if (sortBy === "author") {
        const order = compareAuthors(a.book.authorSortName, b.book.authorSortName, collator);
        if (order) return order;
      }
      return collator.compare(a.title, b.title);
    };
  }
  const [expandedShelf, expandShelf] = useState("");
  const [confirmed, confirm] = useState<InputSelection | { type: "catalog"; book: Book; reading: string; reference: string } | null>(null);
  function isConfirmedEdition(book: Book, language: string) {
    return confirmed?.type === "catalog" && confirmed.book.id === book.id && confirmed.reading === language;
  }
  const [selected, select] = useState<Book | null>(null);
  const [reference, setReference] = useState("");
  const [requesting, setOpening] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const opening = requesting || navigating;
  const [error, setError] = useState<"signInRequired" | "unavailable" | "openFailed" | "requestFailed" | "">("");
  const languageOptions = (
    <LanguageOptions label={copy.readingLanguage} languages={languages} selected={active}
      name={code => names.of(code) ?? code}
      onToggle={code => setOverride(active.includes(code) ? active.filter(lang => lang !== code) : [...active, code])}
      className="flex w-fit max-w-full flex-wrap [&>button]:px-3" />
  );
  function isHiddenEdition(book: Book, code: string) {
    return hideSaved && Boolean(library?.[book.id]?.[code]);
  }
  function hasReadingEdition(book: Book, code: string) {
    return book.editions[code] && (!originals || book.original === code)
      && !isHiddenEdition(book, code);
  }
  function matchingLanguages(book: Book) {
    const candidates = active.length ? active : Object.keys(book.editions);
    return candidates.filter(code => hasReadingEdition(book, code));
  }
  const [query, setQuery] = useState("");
  const normalizedQuery = query.trim().toLocaleLowerCase();
  const matchingBooks = normalizedQuery ? books.filter(book =>
    [book.author, book.authorSortName, ...Object.values(book.editions).map(edition => edition.title)]
      .some(value => value?.toLocaleLowerCase().includes(normalizedQuery))
  ) : books;
  const filtered = matchingBooks.flatMap(book => {
    const matches = matchingLanguages(book);
    const language = defaultReadingLanguage(book.editions, matches, prefs.srcLang, prefs.tgtLang, book.original);
    if (!language) return [];
    return [{ book, language, title: book.editions[language].title }];
  }).sort(compareEntries(active.length === 1 ? active[0] : locale));
  const originalHeading = (languageNames: string) => copy.originals.replace("{language}", languageNames);
  const singleLanguage = active.length === 1 ? active[0] : "";
  type Shelf = { key: string; heading: string; language: string; entries: typeof filtered };
  let shelves: Shelf[];
  if (grouping === "language") {
    const shelfLanguages = active.length ? selectedInDisplayOrder : languages;
    shelves = shelfLanguages.flatMap(code => {
      const entries = matchingBooks.flatMap(book => {
        const edition = book.editions[code];
        if (!hasReadingEdition(book, code)) return [];
        return [{ book, language: code, title: edition.title }];
      }).sort(compareEntries(code));
      if (!entries.length && code !== singleLanguage) return [];
      const label = names.of(code) ?? code;
      const heading = originals ? originalHeading(label) : label;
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
    let heading = copy.allBooks;
    if (active.length) {
      const labels = new Intl.ListFormat(locale).format(selectedInDisplayOrder.map(code => names.of(code) ?? code));
      heading = originals ? originalHeading(labels) : labels;
    }
    shelves = [{ key: "all", heading, language: singleLanguage, entries: filtered }];
  }
  function preferredReference(book: Book, reading: string) {
    const saved = library?.[book.id]?.[reading]?.reference;
    return saved && book.editions[reading].references.includes(saved) ? saved : prefs.srcLang;
  }
  function resolveReference(book: Book, reading: string, current?: string) {
    const refs = book.editions[reading].references;
    if (current && refs.includes(current)) return current;
    const preferred = preferredReference(book, reading) || "en";
    return refs.includes(preferred) ? preferred : refs[0];
  }
  function preview(book: Book, reading: string) {
    setReading(reading);
    setReference(resolveReference(book, reading));
    select(book);
    setError("");
  }
  function chooseBook(book: Book, language: string) {
    if (isConfirmedEdition(book, language)) {
      confirm(null);
      setError("");
      return;
    }
    const reference = preferredReference(book, language);
    if (isSignedIn && reference && book.editions[language].references.includes(reference)) {
      confirm({ type: "catalog", book, reading: language, reference });
      setError("");
      return;
    }
    preview(book, language);
  }
  async function open() {
    if (opening || confirmed?.type !== "catalog") return;
    setError("");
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
        <h1>{copy.heading}</h1>
        <AddTextPicker initial={confirmed?.type === "catalog" ? undefined : confirmed ?? undefined}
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
                languages: Object.keys(confirmed.book.editions).filter(code => !isHiddenEdition(confirmed.book, code)).sort(compareLanguageNames),
                value: confirmed.reading,
                onChange: code => {
                  confirm({ ...confirmed, reading: code, reference: resolveReference(confirmed.book, code, confirmed.reference) });
                  setError("");
                },
              }}
              target={{
                label: copy.reference,
                languages: [...confirmed.book.editions[confirmed.reading].references].sort(compareLanguageNames),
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
        <div className={style.languageFilter}>
          <div className={style.languageRow}>
            <span className="font-folio text-xs text-muted-foreground">{copy.readingLanguage}</span>
            {languageOptions}
          </div>
          <div className={style.languageDisclosure}>
            <Popover>
              <PopoverTrigger className="group cursor-pointer focus-visible:outline-2 focus-visible:outline-ring inline-flex min-h-10 max-w-full items-center gap-3 border-b border-border-strong text-sm">
                <span className="decoration-1 underline-offset-4 group-hover:underline">{copy.readingLanguage}</span>
                <span className="font-folio text-index-blue">{languageSummary}</span>
                <ChevronDown aria-hidden="true" size={15} className="group-aria-expanded:rotate-180 motion-safe:transition-transform" />
              </PopoverTrigger>
              <PopoverContent align="start" className="w-fit max-w-[calc(100vw-2rem)] rounded-none border-0 p-0">
                {languageOptions}
              </PopoverContent>
            </Popover>
          </div>
        </div>
        <div className={`${readingGrid.toolbarGap} mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-2`}>
          <BookSearch query={query} onChange={setQuery} label={copy.searchCatalog} />
          <div className="flex flex-wrap items-center gap-2">
            <CatalogFilter label={copy.originalsOnly} pressed={originals} onClick={() => setOriginals(!originals)} />
            {isSignedIn && (
              <CatalogFilter label={copy.hideLibraryBooks} pressed={hideSaved} disabled={!library}
                onClick={() => {
                  setLibraryFilterUser(hideSaved ? null : userId ?? null);
                  if (!hideSaved && confirmed?.type === "catalog" && library?.[confirmed.book.id]?.[confirmed.reading]) {
                    confirm(null);
                  }
                }} />
            )}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-3">
            <ArrangeBy
              sort={{ label: m.library.sortBy, triggerLabel: copy.sort, options: ["title", "author"], labels: { title: m.library.title, author: m.library.author },
                selected: sortBy, onChange: setSortBy }}
              group={{ label: copy.groupBy, triggerLabel: copy.group, options: groupOptions, labels: groupLabels,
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
                const saved = isSignedIn ? library?.[b.id]?.[language] : undefined;
                const ribbon = saved && <span aria-hidden="true" className={style.libraryRibbon} title={copy.inLibrary} />;
                const originalLabel = copy.originalLanguage.replace("{language}", names.of(b.original) ?? b.original);
                const originalLanguage = <OriginalLanguageCode code={b.original} label={originalLabel} />;
                return (
                  <li key={b.id}>
                    <button
                      aria-pressed={isConfirmedEdition(b, language)}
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
                              <span className="font-reading text-xl">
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
                          <span className={style.bookTitle}><span>{title}</span>{ribbon}</span>
                          <span className={style.author}>
                            {b.author}{b.author && <span aria-hidden="true"> · </span>}{originalLanguage}
                          </span>
                        </>
                      ) : (
                        <>
                          <span className={`${caption.titleWithLanguage} block`}>
                            <span className={`${caption.title} decoration-1 underline-offset-2 group-hover/book:underline`}>
                              <span aria-hidden="true" className={caption.languageSpace} />{title}
                            </span>
                            <span className={`${caption.languageTag} inline-flex items-center`}>{originalLanguage}</span>
                          </span>
                          {b.author && <span className={`${caption.author} block`}>{b.author}</span>}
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
                          {editionSlots.map(code => b.editions[code] && !isHiddenEdition(b, code) ? (
                            <span key={code} className={getLangColors(code)?.text}>
                              <span aria-hidden="true">{code.toUpperCase()}</span>
                              <span className="sr-only">{names.of(code) ?? code} </span>
                            </span>
                          ) : <span key={code} className={style.emptySlot} aria-hidden="true" />)}
                        </span>
                      )}
                      {!list && isConfirmedEdition(b, language) && (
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
            <p role="status">{normalizedQuery ? copy.noSearchResults : hideSaved ? copy.emptyLibraryFilter : copy.empty}</p>
            {hideSaved && (
              <button type="button" className="mt-2 min-h-9 cursor-pointer font-ui text-sm text-index-blue underline underline-offset-4"
                onClick={() => setLibraryFilterUser(null)}>
                {copy.includeLibraryBooks}
              </button>
            )}
          </div>
        )}
      </section>
      <Dialog
        open={!!selected}
        onOpenChange={(v) => {
          if (!v && selected) {
            if (isSignedIn) confirm({ type: "catalog", book: selected, reading, reference });
            select(null);
          }
        }}
      >
        {selected && (
          <DialogContent closeLabel={m.library.close} aria-describedby={undefined} className="rounded-none">
            <DialogTitle className="mr-6 font-reading text-3xl">
              {selected.editions[reading].title}
            </DialogTitle>
            <p>{selected.author}</p>
            <p className="text-sm">
              {copy.edition
                .replace("{language}", names.of(reading) ?? reading)
                .replace("{original}", names.of(selected.original) ?? selected.original)}
            </p>
            {matchingLanguages(selected).length > 1 && (
              <label>{copy.readingIn}{" "}
                <select className={field} value={reading} onChange={event => preview(selected, event.target.value)}>
                  {matchingLanguages(selected).map(code => <option key={code} value={code}>{names.of(code)}</option>)}
                </select>
              </label>
            )}
            <label>
              {copy.reference}{" "}
              <select
                className={field}
                value={reference}
                onChange={(e) => setReference(e.target.value)}
              >
                {selected.editions[reading].references.map((l) => (
                  <option key={l} value={l}>
                    {names.of(l)}
                  </option>
                ))}
              </select>
            </label>
            <SignedOut>
              <SignInButton mode="modal">
                <button className={button}>{copy.signInToRead}</button>
              </SignInButton>
            </SignedOut>

          </DialogContent>
        )}
      </Dialog>
    </article>
  );
}
