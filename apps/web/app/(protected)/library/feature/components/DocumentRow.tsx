"use client";

import Link from "next/link";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import styles from "../../../Collections.module.css";
import caption from "@/app/components/ReadingCaption.module.css";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import { useRef, useState } from "react";
import { DeleteLibraryItemDialog } from "./DocumentCard/DeleteLibraryItemDialog";
import { ArrowRight, Trash2 } from "lucide-react";
import { getLangLabel } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { readingLanguages, type LibraryWork } from "../utils/works";
import { readingHref } from "../utils/translations";
import { LanguagePair } from "@/app/components/LanguagePair";
import { BookJacket, Folio } from "./LibraryBook";
import { LibraryReadingMenu } from "./LibraryReadingMenu";
import { TileTitle } from "./TileTitle";

const columns = "grid grid-cols-[2.25rem_minmax(0,1fr)_auto] items-center gap-x-2 px-3 sm:grid-cols-[2.5rem_minmax(0,1fr)_auto] min-[651px]:gap-x-[14px] md:grid-cols-[2.5rem_minmax(0,1fr)_6rem_7rem]";

export function LibraryListHeader() {
  const { library: m } = useMessages();
  return <div aria-hidden="true" className={`border-b border-border py-2 type-metadata text-muted-foreground ${columns}`}>
    <span className="col-start-2">{m.title}</span>
    <span className="hidden text-end md:block">{m.progress}</span>
  </div>;
}

export function ContinueReadingBanner({ work }: { work: LibraryWork }) {
  const { library: m } = useMessages();
  const preferences = useUserPreferences();
  const recent = work.readings[0];
  const { document } = recent;
  const { reading, reference } = readingLanguages(document, recent, preferences);

  if (useBabelingApp()) return (
    <Link prefetch={false} href={readingHref(document.id, recent)} className={styles.resume}>
      <BookJacket document={document} size="large" />
      <div className="flex min-w-0 flex-col gap-1">
        <span className="flex items-center justify-between gap-1 text-sm font-semibold text-index-blue">
          {m.continueReading}
          <ArrowRight size={17} aria-hidden className="shrink-0 rtl:rotate-180" />
        </span>
        <span className="line-clamp-2 break-words font-serif text-[23px] leading-tight italic"><bdi>{work.title}</bdi></span>
        {work.author && <span className="truncate text-sm text-muted-foreground"><bdi>{work.author}</bdi></span>}
        <div className="mt-2 flex flex-wrap items-center justify-between gap-1">
          <LanguagePair reading={reading} reference={reference} colorReference compact />
          <Folio page={recent.currentPageNumber} total={document.totalPages} />
        </div>
        {document.totalPages > 0 && <progress aria-hidden value={recent.currentPageNumber} max={document.totalPages} />}
      </div>
    </Link>
  );

  return (
    <Link prefetch={false} href={readingHref(document.id, recent)}
      className="group mb-4 block focus-visible:outline-2 focus-visible:outline-ring">
      <span className="relative z-10 block w-fit shadow-[0_1px_var(--index-blue)] bg-index-blue px-2 py-0.5 font-mono text-[11px] font-semibold text-background">
        {m.continueReading}
      </span>
      <div className="reading-frame relative before:pointer-events-none before:absolute before:-inset-y-px before:-start-[3px] before:w-[3px] before:bg-index-blue flex items-start gap-3 bg-index-blue/5 p-3 group-hover:bg-index-blue/10 sm:gap-4">
        <BookJacket document={document} size="large" />
        <div className="flex min-w-0 flex-1 flex-col justify-between gap-2 self-stretch">
          <div>
            <p className="line-clamp-2 break-words font-serif text-xl leading-tight italic underline-offset-4 group-hover:underline" dir="auto" title={work.title}>
              {work.title}
            </p>
            {work.author && <p className="mt-1 truncate font-sans text-sm text-muted-foreground" dir="auto" title={work.author}>{work.author}</p>}
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <LanguagePair reading={reading} reference={reference} />
            <span className="inline-flex items-center gap-2">
              <span aria-hidden="true" className="text-xs text-muted-foreground">·</span>
              <Folio page={recent.folio ?? recent.currentPageNumber} total={document.totalPages} />
            </span>
          </div>
        </div>
        <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center self-center rounded-full bg-index-blue text-background">
          <ArrowRight size={20} className="rtl:rotate-180" />
        </span>
      </div>
    </Link>
  );
}

type EntryProps = { work: LibraryWork; onDeleted: (id: number) => void };

function DeleteUpload({ work, onDeleted }: EntryProps) {
  const { library } = useMessages();
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  if (work.recent.catalogBookId) return null;
  const label = `${library.deleteFromLibrary} · ${work.title}`;
  return <>
    <button ref={trigger} type="button" aria-label={label} title={label}
      className="pointer-events-auto relative z-20 grid size-8 place-items-center rounded border bg-background text-muted-foreground hover:text-destructive"
      onClick={() => setOpen(true)}><Trash2 aria-hidden="true" size={15} /></button>
    {open && <DeleteLibraryItemDialog document={work.recent} translations={[]} wholeDocumentOnly
      onClose={() => { setOpen(false); trigger.current?.focus(); }}
      onDeleted={() => onDeleted(work.recent.id)} />}
  </>;
}

export function DocumentRow({ work, onDeleted }: EntryProps) {
  const { browse, langs } = useMessages();
  const document = work.recent;
  const recent = work.readings[0];
  const originalLabel = browse.originalLanguage.replace("{language}", getLangLabel(work.original, langs));
  return (
    <li className="group/row relative isolate border-b border-border hover:bg-muted/50 has-[button[aria-expanded=true]]:z-30">
      <div className={`gap-y-2 py-3 ${columns}`}>
        <div className="self-start"><BookJacket document={document} /></div>
        <div className="min-w-0">
          <h3 className="font-serif text-lg leading-tight italic [overflow-wrap:anywhere]">
            <Link prefetch={false} href={readingHref(document.id, recent)}
              className="underline-offset-4 group-hover/row:underline focus-visible:underline
                after:absolute after:inset-0 after:z-10 after:content-['']
                focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-ring"><bdi>{work.title}</bdi></Link>
          </h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {work.author && <><bdi>{work.author}</bdi><span aria-hidden="true"> · </span></>}
            <OriginalLanguageCode code={work.original} label={originalLabel} />
          </p>
        </div>
        <div className="col-start-2 justify-self-end md:col-auto">
          <Folio page={recent?.folio ?? recent?.currentPageNumber ?? 1} total={document.totalPages} />
        </div>
        <div className="pointer-events-none relative z-20 flex items-center gap-2 justify-self-end">
          <DeleteUpload work={work} onDeleted={onDeleted} />
          <LibraryReadingMenu work={work} />
          <ArrowRight aria-hidden="true" size={16} className="text-muted-foreground rtl:rotate-180" />
        </div>
      </div>
    </li>
  );
}

export function DocumentTile({ work, onDeleted }: EntryProps) {
  const app = useBabelingApp();
  const reading = work.readings[0];

  return (
    <li className="relative isolate min-w-0">
      <div className="relative">
        <BookJacket document={work.recent} size="grid" />
        <div className="absolute end-1 top-1 z-20"><DeleteUpload work={work} onDeleted={onDeleted} /></div>
        <LibraryReadingMenu work={work} cover />
      </div>
      <h3 className={`${caption.title} type-book-title`}>
        <Link prefetch={false} href={readingHref(work.recent.id, reading)} aria-label={work.title}
          className="decoration-1 underline-offset-2 hover:underline after:absolute after:inset-0 after:z-10 after:content-['']
            focus-visible:underline focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-index-blue">
          {app ? <span className="line-clamp-2"><bdi>{work.title}</bdi></span> : <span className="relative block"><TileTitle title={work.title} /></span>}
        </Link>
      </h3>
      {work.author && <p className={`${caption.author} type-book-author line-clamp-2`} dir="auto" title={work.author}>{work.author}</p>}
    </li>
  );
}
