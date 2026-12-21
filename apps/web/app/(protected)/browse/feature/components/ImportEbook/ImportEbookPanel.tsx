"use client";

import { useRef, useState } from "react";
import { cn } from "@/lib/utils";

import { Loader2, Search } from "lucide-react";

import { PageTurns } from "@/app/components/PageTurns";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { TEXT_LANGS } from "@/types/langs";
import { FittingLanguageOptions } from "../FittingLanguageOptions";
import { Input } from "@/components/ui/input";

import styles from "./ImportEbookPanel.module.css";
import { BookRow } from "./BookRow";

import type { LangLabels, UploadMessages } from "@/app/i18n/messages";
import { useGutendexBooks } from "../../hooks/useGutendexBooks";
import { toUiLang } from "@/app/i18n/messages";
import type { GutendexBook } from "../../types/gutendex";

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

  const retryLabel = useMessages().reader.footer.retry;
  const { books, loading, error, count, retry } = useGutendexBooks({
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
  const locale = toUiLang(useUserPreferences().uiLang);
  const languageName = (code: string) => code === "ar"
    ? new Intl.DisplayNames([locale], { type: "language" }).of(code) ?? "العربية"
    : langLabels[toUiLang(code)];
  const languages = [...TEXT_LANGS].sort((a, b) => languageName(a).localeCompare(languageName(b), locale));
  const pageLabel = useMessages().reader.general.page;

  return (
    <form
      data-book-search={hasSearched ? "active" : "idle"}
      className="flex min-h-0 min-w-0 flex-1 flex-col bg-background"
      onSubmit={(event) => {
        event.preventDefault();
        setSearch(searchDraft.trim());
        changePage(1);
      }}
    >
      <div className={cn(styles.controls, "flex shrink-0 flex-col gap-2 border-border p-3 sm:gap-3 sm:px-4", hasSearched && "border-b")}>
        <div className="relative min-w-0 flex-1 border border-foreground/50 bg-card focus-within:outline-2 focus-within:outline-index-blue">
          <Input
            aria-label={msgs.searchBy}
            placeholder={msgs.searchBy}
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            className="h-10 rounded-none border-0 bg-transparent pl-9 font-sans text-base shadow-none focus-visible:ring-0 dark:bg-transparent"
          />
          <button
            type="submit"
            aria-label={msgs.searchGutenberg}
            className="absolute inset-y-0 left-0 flex w-9 cursor-pointer items-center pl-3 text-muted-foreground hover:bg-muted/50 focus-visible:outline-index-blue"
          >
            <Search aria-hidden="true" className="size-4" />
          </button>
        </div>
        <div className={styles.filter}>
          <FittingLanguageOptions label={msgs.language} languages={languages} selected={selectedLanguages}
            name={languageName} onToggle={toggleLanguage} />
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
                {msgs.searchFailed} <button type="button" className="underline" onClick={retry}>{retryLabel}</button>
              </div>
            ) : books.map(book => (
              <BookRow locale={locale} key={book.id} book={book} selectedBookId={selectedBookId} onSelect={book => onSelectBook(book, { search, languages: selectedLanguages, page })} msgs={msgs} />
            ))}
          </div>
          {!error && (!loading || count > 0) && (
            <footer className="grid min-h-10 shrink-0 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-1 border-t border-border px-3 py-1 sm:px-4">
              <p className="font-mono text-xs text-muted-foreground" aria-live="polite">
                <span className="text-foreground">{count.toLocaleString(locale)}</span>{" "}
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
