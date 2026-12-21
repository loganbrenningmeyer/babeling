import { displayGutenbergAuthor } from "../../types/gutendex";
import { Download } from "lucide-react";
import type { UploadMessages } from "@/app/i18n/messages";
import { getLangColors } from "@/lib/langs";
import { cn } from "@/lib/utils";
import type { GutendexBook } from "../../types/gutendex";

const rowColumns = "grid grid-cols-[minmax(0,1fr)_2.5rem_4.5rem] items-center gap-x-2 px-2 sm:grid-cols-[minmax(0,1fr)_4rem_5rem]";

export function BookRow({ book, selectedBookId, onSelect, msgs, locale }: {
  locale: string;
  book: GutendexBook;
  selectedBookId: number | null;
  onSelect: (edition: GutendexBook) => void;
  msgs: UploadMessages["importEbook"];
}) {
  const authors = book.authors.map(displayGutenbergAuthor).join(" · ");
  const selected = book.id === selectedBookId;
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={() => onSelect(book)}
      className={cn(rowColumns, "relative w-full cursor-pointer after:pointer-events-none after:absolute after:inset-x-0 after:bottom-0 py-2 text-left focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue",
        selected ? "bg-index-blue/10 hover:bg-index-blue/15 after:border-b-2 after:border-index-blue" : "hover:bg-index-blue/5 after:border-b after:border-border last:after:border-b-0")}
    >
      <span className="min-w-0 pr-2 sm:pr-5">
        <span dir="auto" title={book.title} className="line-clamp-2 font-serif text-lg font-semibold leading-tight [overflow-wrap:anywhere]">
          {book.title}
        </span>
        <span dir="auto" title={authors} className="line-clamp-2 text-sm text-muted-foreground [overflow-wrap:anywhere]">
          {authors}
        </span>
        {!!book.translators?.length && <span title={book.translators.join(" · ")} className="line-clamp-2 text-xs text-muted-foreground">{msgs.translatedBy} {book.translators.join(" · ")}</span>}
      </span>
      <span className="flex flex-wrap justify-end gap-x-1.5 font-mono text-xs font-semibold uppercase text-muted-foreground">
        {book.languages.map(code => <span key={code} className={getLangColors(code)?.text}>{code}</span>)}
      </span>
      <span className="font-mono text-right text-xs tabular-nums"><Download aria-hidden="true" className="mr-1 inline size-3 text-muted-foreground" /><span className="sr-only">{msgs.downloads} </span>{book.downloadCount.toLocaleString(locale)}</span>
    </button>
  );
}
