"use client";

import { useRef, useState } from "react";
import { cn } from "@/lib/utils";

import { ChevronDown, Loader2, Search } from "lucide-react";

import { PageTurns } from "@/app/components/PageTurns";
import { useMessages } from "@/app/hooks/useMessages";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import { getLangColors } from "@/lib/langs";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import styles from "./ImportEbookPanel.module.css";
import { BookRow } from "./BookRow";

import type { LangLabels, UploadMessages } from "@/app/i18n/messages";
import { useGutendexBooks } from "../../hooks/useGutendexBooks";
import { toUiLang } from "@/app/i18n/messages";
import type { GutendexBook } from "../../types/gutendex";

const LANGUAGE_OPTIONS = ["en", "fr", "es", "de", "it"] as const;

const GUTENDEX_PAGE_SIZE = 32;

export type BookSearchState = { search: string; languages: string[]; page: number };

export function ImportEbookPanel({
  selectedBookId,
  initialSearch,
  onClearSelection,
  onSelectBook,
  langLabels,
  msgs,
}: {
  selectedBookId: number | null;
  onClearSelection: () => void;
  onSelectBook: (book: GutendexBook, search: BookSearchState) => void;
  initialSearch?: BookSearchState;
  langLabels: LangLabels;
  msgs: UploadMessages["importEbook"];
}) {
  const [search, setSearch] = useState(initialSearch?.search ?? "");
  const [selectedLanguages, setSelectedLanguages] = useState<string[]>(initialSearch?.languages ?? []);
  const [page, setPage] = useState(initialSearch?.page ?? 1);

  const resultsRef = useRef<HTMLDivElement>(null);
  const [searchDraft, setSearchDraft] = useState(initialSearch?.search ?? "");

  const { books, loading, error, count } = useGutendexBooks({
    search,
    languages: selectedLanguages,
    page,
  });

  const hasSearched = search.trim().length > 0 || selectedLanguages.length > 0;

  function toggleLanguage(code: string) {
    setSelectedLanguages((current) =>
      current.includes(code) ? current.filter((lang) => lang !== code) : [...current, code],
    );
    setSearch(searchDraft.trim());
    changePage(1);
  }

  function changePage(nextPage: number) {
    onClearSelection();
    resultsRef.current?.scrollTo({ top: 0 });
    setPage(nextPage);
  }

  const pageCount = Math.ceil(count / GUTENDEX_PAGE_SIZE);
  const pageLabel = useMessages().reader.general.page;

  const languageOptions = (
    <div role="group" aria-label={msgs.language} className="grid grid-cols-5 divide-x divide-foreground/30 border border-foreground/50">
      {LANGUAGE_OPTIONS.map((code) => {
        const colors = LANG_COLOR_BY_CODE[code];
        const selected = selectedLanguages.includes(code);
        return (
          <button
            type="button"
            key={code}
            aria-pressed={selected}
            onClick={() => toggleLanguage(code)}
            className={cn(
              "min-h-9 min-w-0 cursor-pointer border-b-2 px-1 font-folio text-[13px] font-normal leading-snug sm:text-sm",
              "focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue",
              colors.text, colors.hoverBg,
              selected ? [colors.bg, "border-b-current"] : "border-b-transparent",
            )}
          >
            {langLabels[toUiLang(code)]}
          </button>
        );
      })}
    </div>
  );

  return (
    <form
      data-book-search={hasSearched ? "active" : "idle"}
      className={cn(styles.panel, "flex min-h-0 min-w-0 flex-1 flex-col bg-background")}
      onSubmit={(event) => {
        event.preventDefault();
        setSearch(searchDraft.trim());
        changePage(1);
      }}
    >
      <div className={cn(styles.controls, "flex shrink-0 flex-col gap-2 border-border p-3 sm:gap-3 sm:px-4", hasSearched && "border-b")}>
        <div className="flex min-w-0 flex-1 items-stretch border border-foreground/50 bg-card focus-within:outline-2 focus-within:outline-index-blue">
          <Input
            aria-label={msgs.searchBy}
            placeholder={msgs.searchBy}
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            className="h-10 min-w-0 flex-1 rounded-none border-0 bg-transparent font-ui text-base shadow-none focus-visible:ring-0 dark:bg-transparent"
          />
          <button
            type="submit"
            aria-label={msgs.searchGutenberg}
            className="grid w-11 shrink-0 cursor-pointer place-items-center text-index-blue hover:bg-index-blue/5 focus-visible:outline-index-blue"
          >
            <Search aria-hidden="true" className="size-5" />
          </button>
        </div>
        <div className={cn(styles.expandedFilter, "flex flex-col gap-1")}>
          <span className="font-folio text-xs text-muted-foreground">{msgs.language}</span>
          {languageOptions}
        </div>
        <div className={styles.compactFilter}>
          <Popover>
            <PopoverTrigger className="flex min-h-8 w-full items-center justify-between gap-2 font-ui text-sm focus-visible:outline-index-blue">
              <span>{msgs.language}</span>
              <span className="flex items-center gap-2 font-folio text-xs uppercase text-index-blue">
                {selectedLanguages.map(code => <span key={code} className={getLangColors(code)?.text}>{code}</span>)}
                <ChevronDown aria-hidden="true" className="size-4" />
              </span>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-[min(22rem,calc(100vw-3rem))] rounded-none border-0 p-0">
              {languageOptions}
            </PopoverContent>
          </Popover>
        </div>
      </div>

      {hasSearched && (
        <>
          <div ref={resultsRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 sm:px-4">
            {loading ? (
              <div role="status" className="flex h-full items-center justify-center gap-2 text-sm text-muted-foreground">
                <Loader2 aria-hidden="true" className="size-5 motion-safe:animate-spin" />
                {msgs.searching}
              </div>
            ) : error ? (
              <div role="alert" className="mt-3 border border-destructive-border bg-destructive-subtle p-3 text-sm text-destructive-subtle-foreground">
                {error}
              </div>
            ) : books.map(book => (
              <BookRow key={book.id} book={book} selectedBookId={selectedBookId} onSelect={book => onSelectBook(book, { search, languages: selectedLanguages, page })} msgs={msgs} />
            ))}
          </div>
          {!error && (!loading || count > 0) && (
            <footer className="grid min-h-10 shrink-0 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-1 border-t border-border px-3 py-1 sm:px-4">
              <p className="font-folio text-xs text-muted-foreground" aria-live="polite">
                <span className="text-foreground">{count.toLocaleString()}</span>{" "}
                {count === 1 ? msgs.bookFound : msgs.booksFound}
              </p>
              {pageCount > 0 && (
                <PageTurns pageNumber={page} pageCount={pageCount} pageLabel={pageLabel}
                  prevLabel={msgs.prev} nextLabel={msgs.next} disabled={loading}
                  onPrevPage={() => changePage(page - 1)} onNextPage={() => changePage(page + 1)}
                  onSelectPage={changePage} />
              )}
            </footer>
          )}
        </>
      )}
    </form>
  );
}
