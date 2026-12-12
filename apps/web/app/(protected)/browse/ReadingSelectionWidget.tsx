import { BookOpen, FileText, LoaderCircle, Type } from "lucide-react";
import Image from "next/image";
import { useState, type CSSProperties, type ReactNode } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "./ReadingInput.module.css";

type Props = {
  kind: "book" | "file" | "text";
  title: string;
  languagePicker: ReactNode;
  author?: string;
  coverStyle?: CSSProperties;
  coverUrl?: string | null;
  pdfCover?: boolean;
  busy: boolean;
  busyLabel?: string;
  error?: string | null;
  onStart: () => void;
};

function BookCover({ url, style, pdf }: { url: string; style?: CSSProperties; pdf?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <BookOpen aria-hidden="true" strokeWidth={1.5} className="size-5 shrink-0 text-muted-foreground" />;

  return <Image src={url} style={style} alt="" unoptimized width={64} height={96}
    className={pdf
      ? "h-20 w-auto max-w-24 self-center object-contain sm:h-24 sm:max-w-32"
      : "aspect-[2/3] h-auto w-12 self-end object-cover sm:w-16"}
    onError={() => setFailed(true)} />;
}

export function ReadingSelectionWidget({ kind, title, author, languagePicker, coverUrl, coverStyle, pdfCover, busy, busyLabel, error, onStart }: Props) {
  const { upload } = useMessages();
  const Icon = { book: BookOpen, file: FileText, text: Type }[kind];

  return (
    <section className={`${styles.widget} before:reading-frame before:bg-paper dark:before:bg-[var(--elevated)]`} aria-label={title}>
      <div className="grid min-h-20 grid-cols-[auto_minmax(0,1fr)_auto] items-stretch gap-2 sm:min-h-24 sm:gap-3">
        {coverUrl ? <BookCover key={coverUrl} url={coverUrl} style={coverStyle} pdf={pdfCover} /> : (
          <Icon aria-hidden="true" strokeWidth={1.5} className="size-5 shrink-0 text-muted-foreground" />
        )}
        <div className="flex min-w-0 flex-col">
          <p className={`line-clamp-2 break-words font-serif text-xl leading-tight ${kind === "book" ? "italic" : ""}`} title={title}>{title}</p>
          {author && <p className="mt-1 truncate font-sans text-sm text-muted-foreground">{author}</p>}
          {languagePicker}
        </div>
        <button
          type="button"
          disabled={busy}
          aria-busy={busy}
          aria-label={upload.startReading}
          title={upload.startReading}
          className={`${styles.startButton} size-20 cursor-pointer disabled:cursor-wait self-center text-background focus-visible:outline-none sm:size-24`}
          onClick={onStart}
        >
          <span className={styles.arrowDisc}>
            {busy ? <LoaderCircle aria-hidden="true" className="size-6 motion-safe:animate-spin" /> : (
            <span aria-hidden="true" className={styles.readingArrow}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="m12 5 7 7-7 7" />
              </svg>
            </span>
            )}
          </span>
        </button>
      </div>
      {busyLabel && <span role="status" className="sr-only">{busy ? busyLabel : ""}</span>}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </section>
  );
}
