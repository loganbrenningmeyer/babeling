import { LoadingStopIcon } from "@/app/components/LoadingStopIcon";
import { AppSheet } from "@/components/mobile/AppSheet";
import { BookOpen, FileText, LoaderCircle, Type } from "lucide-react";
import Image from "next/image";
import { useState, type CSSProperties, type ReactNode } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { Dialog, DialogTitle } from "@/components/ui/dialog";
import { focusSheet } from "./AppBrowse";
import app from "./AppBrowse.module.css";
import styles from "./ReadingInput.module.css";

type Props = {
  kind: "book" | "file" | "text";
  title: string;
  languagePicker: ReactNode;
  author?: string;
  pages?: string;
  startLabel?: string;
  coverStyle?: CSSProperties;
  coverUrl?: string | null;
  pdfCover?: boolean;
  busy: boolean;
  busyLabel?: string;
  error?: string | null;
  onStart: () => void;
  stopAction?: { label: string; onClick: () => void };
  onDismiss?: () => void;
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

export function ReadingSelectionWidget({ kind, title, author, languagePicker, pages, startLabel, coverUrl, coverStyle, pdfCover, busy, busyLabel, error, onStart, stopAction, onDismiss }: Props) {
  const { upload, browse } = useMessages();
  const Icon = { book: BookOpen, file: FileText, text: Type }[kind];

  const stop = busy ? stopAction : undefined;
  const action = {
    disabled: busy && !stop,
    "aria-busy": busy && !stop,
    onClick: stop?.onClick ?? onStart,
  };
  const label = stop?.label ?? upload.startReading;

  if (onDismiss) return (
    <Dialog open onOpenChange={open => { if (!open && !busy) onDismiss(); }}>
      <AppSheet className={app.sheet} aria-describedby={undefined} showCloseButton={!busy}
        onOpenAutoFocus={focusSheet}>
        <div className="flex items-center gap-5 pe-9">
          {coverUrl ? <BookCover key={coverUrl} url={coverUrl} style={coverStyle} pdf={pdfCover} />
            : <Icon aria-hidden size={32} strokeWidth={1.5} className="shrink-0 text-muted-foreground" />}
          <div className="min-w-0">
            <DialogTitle dir="auto" className="line-clamp-4 break-words font-serif text-2xl leading-tight">{title}</DialogTitle>
            {author && <p dir="auto" className="mt-1 text-sm text-muted-foreground">{author}</p>}
            {pages && <p className="mt-2 text-xs text-muted-foreground">{browse.pages} · {pages}</p>}
          </div>
        </div>
        {languagePicker}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <button type="button" className={app.action} {...action} aria-label={stop?.label}>
          {stop ? <LoadingStopIcon /> : busy && <LoaderCircle size={18} className="motion-safe:animate-spin" aria-hidden />}
          {busy && busyLabel ? busyLabel : startLabel ?? upload.startReading}
        </button>
      </AppSheet>
    </Dialog>
  );

  return (
    <section className={`${styles.widget} before:reading-frame before:bg-paper dark:before:bg-[var(--elevated)]`} aria-label={title}>
      <div className="grid min-h-20 grid-cols-[auto_minmax(0,1fr)_auto] items-stretch gap-2 sm:min-h-24 sm:gap-3">
        {coverUrl ? <BookCover key={coverUrl} url={coverUrl} style={coverStyle} pdf={pdfCover} /> : (
          <Icon aria-hidden="true" strokeWidth={1.5} className="size-5 shrink-0 text-muted-foreground" />
        )}
        <div className="flex min-w-0 flex-col">
          <p className={`line-clamp-2 break-words font-serif text-xl leading-tight ${kind === "book" ? "italic" : ""}`} dir="auto" title={title}>{title}</p>
          {author && <p dir="auto" className="mt-1 truncate font-sans text-sm text-muted-foreground">{author}</p>}
          {languagePicker}
        </div>
        <button
          type="button"
          {...action}
          aria-label={label}
          title={label}
          className={`${styles.startButton} size-20 cursor-pointer disabled:cursor-wait self-center text-background focus-visible:outline-none sm:size-24`}
        >
          <span className={styles.arrowDisc}>
            {stop ? <LoadingStopIcon className="size-6" /> : busy ? <LoaderCircle aria-hidden="true" className="size-6 motion-safe:animate-spin" /> : (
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
