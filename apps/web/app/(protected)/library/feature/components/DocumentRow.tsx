"use client";

import Link from "next/link";
import { SplitControl } from "@/components/ScopeControl/SplitControl";
import caption from "@/app/components/ReadingCaption.module.css";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import styles from "@/components/ScopeControl/ScopeControl.module.css";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ArrowRight, ChevronDown } from "lucide-react";
import { getLangLabel } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { readingLanguages, type LibraryWork } from "../utils/works";
import { readingHref } from "../utils/translations";
import { LanguagePair } from "@/app/components/LanguagePair";
import { BookJacket, Folio } from "./LibraryBook";
import { TileTitle } from "./TileTitle";

const columns = "grid grid-cols-[2.25rem_minmax(0,1fr)_auto] items-center gap-x-2 px-3 sm:grid-cols-[2.5rem_minmax(0,1fr)_auto] min-[651px]:gap-x-[14px] md:grid-cols-[2.5rem_minmax(0,1fr)_6rem_7rem]";

export function LibraryListHeader() {
  const { library: m } = useMessages();
  return <div aria-hidden="true" className={`border-b border-border py-2 font-folio text-[11px] text-muted-foreground ${columns}`}>
    <span className="col-start-2">{m.title}</span>
    <span className="hidden text-right md:block">{m.progress}</span>
  </div>;
}

export function ContinueReadingBanner({ work }: { work: LibraryWork }) {
  const { library: m } = useMessages();
  const { uiLang } = useUserPreferences();
  const recent = work.readings[0];
  const { document } = recent;
  const { reading, reference } = readingLanguages(document, recent, uiLang);
  return (
    <Link prefetch={false} href={readingHref(document.id, recent)}
      className="group mb-4 block focus-visible:outline-2 focus-visible:outline-ring">
      <span className="relative z-10 block w-fit shadow-[0_1px_var(--index-blue)] bg-index-blue px-2 py-0.5 font-folio text-[11px] font-semibold text-background">
        {m.continueReading}
      </span>
      <div className="reading-frame relative before:pointer-events-none before:absolute before:-inset-y-px before:-left-[3px] before:w-[3px] before:bg-index-blue flex items-start gap-3 bg-index-blue/5 p-3 group-hover:bg-index-blue/10 sm:gap-4">
        <BookJacket document={document} size="large" />
        <div className="flex min-w-0 flex-1 flex-col justify-between gap-2 self-stretch">
          <div>
            <p className="line-clamp-2 break-words font-reading text-xl leading-tight italic underline-offset-4 group-hover:underline" title={work.title}>
              {work.title}
            </p>
            {work.author && <p className="mt-1 truncate font-sans text-sm text-muted-foreground" title={work.author}>{work.author}</p>}
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <LanguagePair reading={reading} reference={reference} />
            <span className="inline-flex items-center gap-2">
              <span aria-hidden="true" className="text-xs text-muted-foreground">·</span>
              <Folio page={recent.currentPageNumber} total={document.totalPages} />
            </span>
          </div>
        </div>
        <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center self-center rounded-full bg-index-blue text-background">
          <ArrowRight size={20} />
        </span>
      </div>
    </Link>
  );
}

export function DocumentRow({ work }: { work: LibraryWork }) {
  const { browse, langs } = useMessages();
  const document = work.recent;
  const recent = work.readings[0];
  const { tgtLang: defaultReading, srcLang: defaultReference, uiLang, loading: preferencesLoading } = useUserPreferences();
  const { reading, reference } = readingLanguages(document, recent, uiLang);
  const showReference = Boolean(reference && reference !== defaultReference);
  const showReading = recent && !preferencesLoading && (reading !== defaultReading || showReference);
  const originalLabel = browse.originalLanguage.replace("{language}", getLangLabel(work.original, langs));
  return (
    <li className="group/row relative isolate border-b border-border hover:bg-muted/50 has-[button[aria-expanded=true]]:z-30">
      <div className={`gap-y-2 py-3 ${columns}`}>
        <div className="self-start"><BookJacket document={document} /></div>
        <div className="min-w-0">
          <h3 className="font-reading text-lg leading-tight italic [overflow-wrap:anywhere]">
            <Link prefetch={false} href={readingHref(document.id, recent)}
              className="underline-offset-4 group-hover/row:underline focus-visible:underline
                after:absolute after:inset-0 after:z-10 after:content-['']
                focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-ring">{work.title}</Link>
          </h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {work.author && <>{work.author}<span aria-hidden="true"> · </span></>}
            <OriginalLanguageCode code={work.original} label={originalLabel} />
          </p>
          {showReading && (
            <div className="mt-1">
              <LanguagePair reading={reading} reference={!preferencesLoading && showReference ? reference : undefined} />
            </div>
          )}
        </div>
        <div className="col-start-2 justify-self-end md:col-auto">
          <Folio page={recent?.currentPageNumber ?? 1} total={document.totalPages} />
        </div>
        <div className="pointer-events-none relative z-20 justify-self-end">
          <SavedReadings work={work} />
        </div>
      </div>
    </li>
  );
}

export function DocumentTile({ work }: { work: LibraryWork }) {
  const { library: m, browse, langs } = useMessages();
  const originalLabel = browse.originalLanguage.replace("{language}", getLangLabel(work.original, langs));
  const reading = work.readings[0];

  return (
    <li className="relative isolate min-w-0">
      <div className="relative">
        <BookJacket document={work.recent} size="grid" />
        <div className="pointer-events-none absolute end-0 top-full z-20 mt-[10px] h-5 w-12">
          {work.readings.length > 1 ? (
            <Popover>
              <PopoverTrigger type="button" title={`${m.otherReadings} · ${originalLabel}`}
                aria-label={`${m.otherReadings} · ${work.title} · ${originalLabel}`}
                className={`${caption.languageTag} ${caption.languageTrigger} inline-flex items-center gap-0.5 focus-visible:outline-2 focus-visible:outline-index-blue`}>
                <ChevronDown size={14} aria-hidden="true" className="text-muted-foreground" />
                <OriginalLanguageCode code={work.original} label={originalLabel} />
              </PopoverTrigger>
              <PopoverContent align="end" collisionPadding={8} aria-label={m.otherReadings}
                className={`dropdown-surface w-40 max-w-[calc(100vw-1rem)] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto p-1.5 font-ui ${styles.menuText}`}>
                <SavedReadingOptions work={work} />
              </PopoverContent>
            </Popover>
          ) : (
            <span className={`${caption.languageTag} inline-flex items-center`}>
              <OriginalLanguageCode code={work.original} label={originalLabel} />
            </span>
          )}
        </div>
      </div>
      <h3 className={caption.title}>
        <Link prefetch={false} href={readingHref(work.recent.id, reading)} aria-label={work.title}
          className="decoration-1 underline-offset-2 hover:underline after:absolute after:inset-0 after:z-10 after:content-['']
            focus-visible:underline focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-index-blue">
          <span className="relative block"><TileTitle title={work.title} /></span>
        </Link>
      </h3>
      {work.author && <p className={`${caption.author} line-clamp-2`} title={work.author}>{work.author}</p>}
    </li>
  );
}

function SavedReadings({ work }: { work: LibraryWork }) {
  const { library: m } = useMessages();
  const hasAlternatives = work.readings.length > 1;
  return (
    <SplitControl mirrored wide decorativeAction showSettings={hasAlternatives}
      icon={<ArrowRight aria-hidden="true" size={16} />} settingsLabel={`${m.otherReadings} · ${work.title}`}>
      <SavedReadingOptions work={work} />
    </SplitControl>
  );
}

function SavedReadingOptions({ work }: { work: LibraryWork }) {
  const { library: m } = useMessages();
  return (
    <fieldset className={styles.choices}>
      <legend className="font-folio"><span className={styles.headingTint}>{m.otherReadings}</span></legend>
      {work.readings.slice(1).map(t => <AlternateReading key={t.document.id + "/" + t.tgtLang} reading={t} />)}
    </fieldset>
  );
}

function AlternateReading({ reading: t }: { reading: LibraryWork["readings"][number] }) {
  const { library: m } = useMessages();
  const document = t.document;
  const { uiLang } = useUserPreferences();
  const { reading, reference } = readingLanguages(document, t, uiLang);
  return (
      <Link key={t.tgtLang} href={readingHref(document.id, t)} prefetch={false}
        className="flex min-h-9 items-center gap-1 border-b border-border px-2 font-folio text-xs hover:bg-muted focus-visible:bg-muted">
        <LanguagePair compact reading={reading} reference={reference} />
        <span className="ml-auto">{m.pageAbbrev} {t.currentPageNumber}</span>
      </Link>
  );
}
