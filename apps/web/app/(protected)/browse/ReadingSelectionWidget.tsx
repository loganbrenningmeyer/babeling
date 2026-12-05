import { BookOpen, FileText, Type } from "lucide-react";
import Image from "next/image";
import { useState, type ReactNode } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import { getLangColors } from "@/lib/langs";
import styles from "./ReadingInput.module.css";

type Props = {
  kind: "book" | "file" | "text";
  title: string;
  sourceLanguage: string;
  targetLanguage: string;
  author?: string;
  coverUrl?: string | null;
  busy: boolean;
  progress?: ReactNode;
  error?: string | null;
  onStart: () => void;
};

function BookCover({ url }: { url: string }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <BookOpen aria-hidden="true" strokeWidth={1.5} className="size-5 shrink-0 text-muted-foreground" />;

  return <Image src={url} alt="" unoptimized width={64} height={96}
    className="aspect-[2/3] h-auto w-12 self-end object-cover sm:w-16" onError={() => setFailed(true)} />;
}

export function ReadingSelectionWidget({ kind, title, author, sourceLanguage, targetLanguage, coverUrl, busy, progress, error, onStart }: Props) {
  const { upload, langs } = useMessages();
  const Icon = { book: BookOpen, file: FileText, text: Type }[kind];

  return (
    <section className={`${styles.widget} before:bg-paper dark:before:bg-[var(--elevated)]`} aria-label={title}>
      <div className="grid min-h-20 grid-cols-[auto_minmax(0,1fr)_auto] items-stretch gap-2 sm:min-h-24 sm:gap-3">
        {kind === "book" && coverUrl ? <BookCover key={coverUrl} url={coverUrl} /> : (
          <Icon aria-hidden="true" strokeWidth={1.5} className="size-5 shrink-0 text-muted-foreground" />
        )}
        <div className="flex min-w-0 flex-col">
          <p className={`line-clamp-2 break-words font-reading text-xl leading-tight ${kind === "book" ? "font-bold italic" : ""}`} title={title}>{title}</p>
          {author && <p className="mt-1 truncate font-sans text-sm text-muted-foreground">{author}</p>}
          <p className="mt-auto pt-2 font-folio text-xs leading-none text-muted-foreground">
            <span className={getLangColors(sourceLanguage)?.text}>{getLangLabel(sourceLanguage, langs)}</span>
            {" → "}
            <span className={getLangColors(targetLanguage)?.text}>{getLangLabel(targetLanguage, langs)}</span>
          </p>
        </div>
        <button
          type="button"
          disabled={busy}
          aria-label={upload.startReading}
          title={upload.startReading}
          className="size-20 cursor-pointer disabled:cursor-wait disabled:opacity-70 self-center text-background focus-visible:outline-none sm:size-24"
          onClick={onStart}
        >
          <span className={styles.arrowDisc}>
            <span aria-hidden="true" className={styles.readingArrow}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="m12 5 7 7-7 7" />
              </svg>
            </span>
          </span>
        </button>
      </div>
      {busy && progress && <div role="status" className="mt-2">{progress}</div>}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </section>
  );
}
