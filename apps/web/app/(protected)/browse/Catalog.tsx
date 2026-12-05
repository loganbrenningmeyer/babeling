"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { SignedIn, SignedOut, SignInButton, useAuth } from "@clerk/nextjs";
import Image from "next/image";
import { Check, ChevronDown, Grid2X2, List } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useMessages } from "@/app/hooks/useMessages";
import { toUiLang } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { TabbedInputCard, type InputSelection } from "./feature/components/TabbedInputCard";
import { ReadingSelectionWidget } from "./ReadingSelectionWidget";
import { ReadingInput } from "./ReadingInput";
import inputStyles from "./ReadingInput.module.css";
import { defaultReadingLanguage } from "./readingLanguage";
import { openEdition } from "./open";
import style from "./Catalog.module.css";

export type Book = {
  id: string;
  author: string;
  original: string;
  genres: string[];
  cover: string | null;
  editions: Record<string, { title: string; references: string[] }>;
};
const field =
  "min-h-10 cursor-pointer border-b border-border-strong bg-background px-1 text-sm text-foreground scheme-light dark:scheme-dark focus-visible:outline-index-blue";
const button =
  "inline-flex min-h-10 items-center justify-center border border-current px-3 text-sm font-semibold cursor-pointer";

// Mobile keyboards can shrink the visual viewport while leaving dvh unchanged.
function fitInputDialog(dialog: HTMLDivElement | null) {
  const viewport = window.visualViewport;
  if (!dialog || !viewport) return;

  const resize = () => {
    dialog.style.setProperty("--input-height", `${viewport.height}px`);
    dialog.style.setProperty("--input-offset", `${viewport.offsetTop}px`);
    dialog.toggleAttribute("data-short-input", viewport.height < 512);
  };

  resize();
  viewport.addEventListener("resize", resize);
  viewport.addEventListener("scroll", resize);
  return () => {
    viewport.removeEventListener("resize", resize);
    viewport.removeEventListener("scroll", resize);
  };
}

export default function Catalog({ books }: { books: Book[] }) {
  const { isSignedIn } = useAuth();
  const router = useRouter();
  const prefs = useUserPreferences();
  const m = useMessages();
  const copy = m.browse;
  const locale = toUiLang(prefs.uiLang);
  const names = new Intl.DisplayNames(locale, { type: "language" });
  const numbers = new Intl.NumberFormat(locale);
  const genreLabels: Readonly<Record<string, string>> = copy.genres;
  const genreLabel = (genre: string) => genreLabels[genre] ?? genre;
  const languages = [...new Set([
    ...books.flatMap(book => Object.keys(book.editions)),
    ...(prefs.tgtLang ? [prefs.tgtLang] : []),
  ])].sort();
  const [override, setOverride] = useState<string[] | null>(null);
  const active = override ?? (prefs.tgtLang ? [prefs.tgtLang] : []);
  const languageSummary = active.length ? active.map(code => names.of(code)).join(" + ") : copy.allLanguages;
  const [originals, filter] = useState(false);
  const [reading, setReading] = useState("");
  const [list, setList] = useState(false);
  const [byGenre, group] = useState(false);
  const [expandedShelf, expandShelf] = useState("");
  const [inputOpen, setInputOpen] = useState(false);
  const [confirmed, confirm] = useState<InputSelection | { type: "catalog"; book: Book; reading: string; reference: string } | null>(null);
  const confirmedBookId = confirmed?.type === "catalog" ? confirmed.book.id : null;
  const [selected, select] = useState<Book | null>(null);
  const [reference, setReference] = useState("");
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<"signInRequired" | "unavailable" | "openFailed" | "requestFailed" | "">("");
  function matchingLanguages(book: Book) {
    const candidates = active.length ? active : Object.keys(book.editions);
    return candidates.filter(code => book.editions[code] && (!originals || book.original === code));
  }
  const filtered = books.flatMap(book => {
    const matches = matchingLanguages(book);
    const language = defaultReadingLanguage(book.editions, matches, prefs.srcLang, prefs.tgtLang, book.original);
    if (!language) return [];
    return [{ book, language, title: book.editions[language].title }];
  }).sort((a, b) => a.title.localeCompare(b.title, active.length === 1 ? active[0] : locale));
  const genres =
    byGenre
      ? [
          ...new Set(
            filtered.flatMap(({book: b}) => (b.genres.length ? b.genres : ["Other"]))
          ),
        ].sort((a, b) => genreLabel(a).localeCompare(genreLabel(b), locale))
      : [""];
  function preview(book: Book, reading: string) {
    setReading(reading);
    const refs = book.editions[reading].references;
    setReference(
      refs.includes(prefs.srcLang || "en") ? prefs.srcLang || "en" : refs[0]
    );
    select(book);
    setError("");
  }
  function chooseBook(book: Book, language: string) {
    if (book.id === confirmedBookId) {
      confirm(null);
      setError("");
      return;
    }
    const reference = prefs.srcLang;
    if (isSignedIn && reference && book.editions[language].references.includes(reference)) {
      confirm({ type: "catalog", book, reading: language, reference });
      setError("");
      return;
    }
    preview(book, language);
  }
  async function open() {
    if (confirmed?.type !== "catalog" || opening) return;
    setOpening(true);
    try {
      const result = await openEdition(confirmed.book.id, confirmed.reading, confirmed.reference);
      if (result.href) router.push(result.href);
      else setError(result.error ?? "openFailed");
    } catch {
      setError("requestFailed");
    } finally {
      setOpening(false);
    }
  }
  return (
    <article className={`${style.page} ${style.catalog}`}>
      <header className={style.masthead}>
        <h1>{copy.heading}</h1>
        <div className="flex flex-wrap items-center gap-4">
          <Dialog open={inputOpen} onOpenChange={setInputOpen}>
            <DialogTrigger className={`${inputStyles.selectAction} ${inputStyles.addTextAction}`}>
              + {copy.addText}
            </DialogTrigger>
            <DialogContent
              closeLabel={m.library.close}
              aria-describedby={undefined}
              ref={fitInputDialog}
              className={`${inputStyles.dialog} max-h-[calc(var(--input-height,100dvh)-1rem)] grid-rows-[minmax(0,1fr)] overflow-hidden rounded-none p-3 pt-9 sm:max-w-3xl sm:p-6 sm:pt-9`}
            >
              <DialogTitle className="sr-only">{copy.addText}</DialogTitle>
              <SignedIn>
                <TabbedInputCard
                  initial={confirmed && confirmed.type !== "catalog" ? confirmed : undefined}
                  langLabels={m.langs}
                  uploadMsgs={m.upload}
                  onConfirm={selection => {
                    confirm(selection);
                    setError("");
                    setInputOpen(false);
                  }}
                />
              </SignedIn>
              <SignedOut>
                <SignInButton mode="modal">
                  <button className={button}>{copy.signInToAdd}</button>
                </SignInButton>
              </SignedOut>
            </DialogContent>
          </Dialog>
        </div>
      </header>
      {confirmed?.type === "catalog" ? (
        <ReadingSelectionWidget
          kind="book"
          title={confirmed.book.editions[confirmed.reading].title}
          author={confirmed.book.author}
          sourceLanguage={confirmed.reading}
          targetLanguage={confirmed.reference}
          coverUrl={confirmed.book.cover}
          busy={opening}
          progress={copy.opening}
          error={error && copy[error]}
          onStart={open}
        />
      ) : confirmed && (
        <ReadingInput key={confirmed.type} selection={confirmed} />
      )}
      <section aria-label={copy.booksLabel} className={confirmed ? "pb-48" : undefined}>
        <div className="mb-5 mt-1 flex flex-wrap items-center justify-between gap-x-4">
          <div className={style.filters}>
            <DropdownMenu>
              <DropdownMenuTrigger className={`${field} inline-flex items-center gap-2`} aria-label={`${m.upload.importEbook.language}: ${languageSummary}`}>
                {languageSummary}<ChevronDown size={15} aria-hidden="true" />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" aria-label={m.upload.importEbook.language}>
                <DropdownMenuCheckboxItem checked={!active.length} onCheckedChange={() => setOverride([])}>
                  {copy.allLanguages}
                </DropdownMenuCheckboxItem>
                {languages.map(code => (
                  <DropdownMenuCheckboxItem key={code} checked={active.includes(code)}
                    onSelect={event => event.preventDefault()}
                    onCheckedChange={checked => setOverride(checked ? [...active, code] : active.filter(value => value !== code))}>
                    {names.of(code)}
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
            <button aria-pressed={!originals} onClick={() => filter(false)}>
              {copy.allBooks}
            </button>
            <button aria-pressed={originals} onClick={() => filter(true)}>
              {active.length === 1 ? copy.originals.replace("{language}", names.of(active[0]) ?? active[0]) : copy.originalsOnly}
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <span className={style.total} role="status">
              {(filtered.length === 1 ? copy.oneBook : copy.manyBooks).replace("{count}", numbers.format(filtered.length))}
            </span>
            <select
              className={field}
              aria-label={copy.arrange}
              value={byGenre ? "genre" : "az"}
              onChange={(e) => group(e.target.value === "genre")}
            >
              <option value="az">{copy.titleOrder}</option>
              <option value="genre">{copy.byGenre}</option>
            </select>
            <div role="group" aria-label={copy.display} className="inline-flex rounded-lg border border-border-strong bg-background p-1">
              {[
                { icon: Grid2X2, label: copy.covers, compact: false },
                { icon: List, label: copy.compactList, compact: true },
              ].map(({ icon: Icon, label, compact }) => (
                <button
                  key={label}
                  type="button"
                  aria-label={label}
                  title={label}
                  aria-pressed={list === compact}
                  className="grid size-10 cursor-pointer place-items-center rounded-md text-muted-foreground/80 transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:outline-index-blue aria-pressed:bg-muted aria-pressed:text-foreground"
                  onClick={() => setList(compact)}
                >
                  <Icon size={compact ? 18 : 16} strokeWidth={1.8} aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
        </div>
        {!filtered.length && (
          <p className="py-6">{copy.empty}</p>
        )}
        {genres.map((genre) => (
          <section key={genre} className="mb-6">
            {genre && (
              <div className="mb-3 flex items-center justify-between border-t pt-3">
                <h2 className="font-reading text-2xl">{genreLabel(genre)}</h2>
                {!list &&
                  filtered.filter(({book: b}) => b.genres.includes(genre)).length >
                    2 && (
                    <button
                      className="min-h-9 cursor-pointer text-sm text-index-blue underline underline-offset-4"
                      aria-expanded={expandedShelf === genre}
                      onClick={() =>
                        expandShelf(expandedShelf === genre ? "" : genre)
                      }
                    >
                      {expandedShelf === genre ? copy.collapse : copy.viewAll}
                    </button>
                  )}
              </div>
            )}
            <ul
              className={
                list
                  ? "divide-y divide-border"
                  : genre && expandedShelf !== genre
                    ? "grid auto-cols-[45%] grid-flow-col gap-4 overflow-x-auto pb-2 sm:auto-cols-[23%] lg:auto-cols-[18%]"
                    : style.grid
              }
            >
              {filtered
                .filter(
                  ({book: b}) =>
                    !genre ||
                    (b.genres.length ? b.genres : ["Other"]).includes(genre)
                )
                .map(({ book: b, language, title }) => (
                  <li key={b.id}>
                    <button
                      aria-pressed={b.id === confirmedBookId}
                      className={`${style.catalogEntry} ${
                        list
                          ? "grid w-full cursor-pointer gap-1 py-3 pr-9 text-left sm:grid-cols-2"
                          : style.book
                      }`}
                      disabled={prefs.loading}
                      onClick={() => chooseBook(b, language)}
                    >
                      {!list && (
                        <span className={style.cover}>
                          {b.cover ? (
                            <Image
                              src={b.cover}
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
                        </span>
                      )}
                      <span
                        className={
                          list ? "font-reading text-lg" : style.bookTitle
                        }
                      >
                        {title}
                      </span>
                      <span className={style.author}>{b.author}</span>
                      {b.id === confirmedBookId && (
                        <span className="absolute right-1.5 top-1.5 z-10 grid size-6 place-items-center rounded-full border border-white bg-paper-index-blue text-white">
                          <Check aria-hidden="true" size={16} strokeWidth={3} />
                        </span>
                      )}
                    </button>
                  </li>
                ))}
            </ul>
          </section>
        ))}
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
