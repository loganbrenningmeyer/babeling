"use client";

import { compareLanguages } from "@/types/languageOrder";
import styles from "../../../Collections.module.css";
import Link from "next/link";
import { ArrowLeft, ArrowRight, ChevronDown, LoaderCircle, Plus } from "lucide-react";
import { useCallback, useId, useRef, useState } from "react";
import { LanguageOptions } from "@/app/(protected)/browse/feature/components/LanguageOptions";
import { LanguagePair } from "@/app/components/LanguagePair";
import caption from "@/app/components/ReadingCaption.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import { Button } from "@/components/ui/button";
import { Popover, PopoverAnchor, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { getLangColors } from "@/lib/langs";
import { cn } from "@/lib/utils";

type Reading = { reading: string; reference?: string };
export type ReadingPair = Reading & { reference: string };
export type SavedReading = Reading & { page: number; href?: string };

export function readingKey({ reading, reference }: Reading) {
  return reference ? [reading, reference].sort().join("/") : reading;
}

const pickerOptionClasses = "flex w-fit max-w-full flex-wrap [&>*]:px-2 [&>button[aria-pressed=false]]:text-muted-foreground";
const collisionPadding = 8;

type Props = {
  title: string;
  current: Reading;
  saved: readonly SavedReading[];
  available: readonly ReadingPair[];
  cover?: boolean;
  loading?: boolean;
  retry?: () => void;
  onChoose: (pair: ReadingPair) => void | Promise<void>;
};

export function ReadingMenu({ title, current, saved, available, cover, loading, retry, onChoose }: Props) {
  const { browse, library, langs, reader, upload } = useMessages();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<ReadingPair | null>(null);
  const [maxWidth, setMaxWidth] = useState<number>();
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");
  const anchor = useRef<HTMLDivElement>(null);
  const pickerId = useId();
  const requestPending = useRef(false);
  const name = (code: string) => getLangLabel(code, langs);
  const currentKey = readingKey(current);
  const savedKeys = new Set(saved.map(readingKey));
  const newReadings = available.filter(pair => !savedKeys.has(readingKey(pair)));
  const firstNewReading = newReadings.find(pair => pair.reading === current.reading) ?? newReadings.at(0);
  const readingChoices = [...new Set(newReadings.map(pair => pair.reading))].sort(compareLanguages);
  const hasMenu = saved.length > 0 || Boolean(firstNewReading || loading || retry);
  const pairLabel = [title, browse.readingLanguage + " " + name(current.reading),
    current.reference && browse.reference + " " + name(current.reference)].filter(Boolean).join(", ");
  const referenceChoices = [...new Set(newReadings.flatMap(pair => [pair.reading, pair.reference]))].sort(compareLanguages);
  const referenceOptions = newReadings.filter(pair => pair.reading === draft?.reading);
  const disabledReferences = referenceChoices.filter(code => !referenceOptions.some(pair => pair.reference === code));

  function changeOpen(next: boolean) {
    if (!next && requestPending.current) return;
    if (next) {
      setDraft(null);
      setError("");
      if (cover && anchor.current) {
        const rect = anchor.current.getBoundingClientRect();
        const room = getComputedStyle(anchor.current).direction === "rtl"
          ? rect.right : document.documentElement.clientWidth - rect.left;
        setMaxWidth(room - collisionPadding);
      }
    }
    setOpen(next);
  }

  async function choose(pair: ReadingPair) {
    if (requestPending.current) return;
    requestPending.current = true;
    setOpening(true);
    setError("");
    try {
      await onChoose(pair);
      setOpen(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : browse.requestFailed);
    } finally {
      requestPending.current = false;
      setOpening(false);
    }
  }

  function pickReading(reading: string) {
    if (!draft) return;
    const choices = newReadings.filter(pair => pair.reading === reading);
    const next = choices.find(pair => pair.reference === draft.reference)
      ?? choices.find(pair => pair.reference === draft.reading)
      ?? choices[0];
    if (next) setDraft(next);
  }

  function pickReference(reference: string) {
    const next = referenceOptions.find(pair => pair.reference === reference);
    if (next) setDraft(next);
  }

  const focusPicker = useCallback((element: HTMLFieldSetElement | null) => {
    element?.querySelector<HTMLButtonElement>('button[aria-pressed="true"]')?.focus();
  }, []);

  function returnToReadings() {
    setDraft(null);
    setError("");
    requestAnimationFrame(() => document.getElementById(pickerId)?.focus());
  }

  const anchorClass = cover
    ? cn(styles.pair, "pointer-events-none absolute inset-x-0 top-full z-20 mt-[10px] h-5")
    : "inline-flex items-center";
  const tagClass = cn(cover ? caption.languageTag : "relative", "inline-flex items-center gap-[2px] font-mono text-[11px] leading-none");
  const codes = <>
    <span aria-hidden="true" data-language-code className={cn("font-semibold", getLangColors(current.reading)?.text)}>{current.reading.toUpperCase()}</span>
    {current.reference && <>
      <span aria-hidden="true" className="h-2.5 border-l border-border-strong" />
      <span aria-hidden="true" data-language-code className="text-muted-foreground">{current.reference.toUpperCase()}</span>
    </>}
  </>;

  if (!hasMenu) return <div className={anchorClass}>
    <span title={pairLabel} className={tagClass}>{codes}<span className="sr-only">{pairLabel}</span></span>
  </div>;

  return (
    <Popover open={open} onOpenChange={changeOpen}>
      <PopoverAnchor asChild>
        <div ref={anchor} className={anchorClass}>
          <PopoverTrigger type="button" aria-label={pairLabel} title={pairLabel}
            className={cn(tagClass, caption.languageTrigger, "group w-12 focus-visible:outline-2 focus-visible:outline-index-blue")}>
            {codes}
            <ChevronDown aria-hidden="true" className="size-2.5 shrink-0 text-muted-foreground group-aria-expanded:rotate-180 motion-safe:transition-transform" />
          </PopoverTrigger>
        </div>
      </PopoverAnchor>
      <PopoverContent align={cover ? "start" : "end"} collisionPadding={collisionPadding} aria-label={library.savedReadings + " · " + title}
        style={maxWidth === undefined ? undefined : { maxWidth }}
        className="dropdown-surface w-64 max-w-[calc(100vw-1rem)] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto p-0">
        {draft ? (
          <div className="grid gap-2.5 p-1.5">
            <fieldset ref={focusPicker} className={cn(scopeStyles.choices, "min-w-0")} disabled={opening}>
              <legend className="font-mono"><span className={scopeStyles.headingTint}>{library.startNewReading}</span></legend>
              <div className="grid gap-2.5 p-2">
                <div>
                  <p className="mb-1 font-mono text-[11px]">{browse.readingLanguage}</p>
                  <LanguageOptions label={browse.readingLanguage} languages={readingChoices} selected={[draft.reading]}
                    abbreviated name={name} onToggle={pickReading} className={pickerOptionClasses} />
                </div>
                <div>
                  <p className="mb-1 font-mono text-[11px]">{browse.reference}</p>
                  <LanguageOptions label={browse.reference} languages={referenceChoices} disabledLanguages={disabledReferences} selected={[draft.reference]}
                    abbreviated name={name} onToggle={pickReference} className={pickerOptionClasses} />
                </div>
              </div>
            </fieldset>
            <div className="flex items-center justify-between gap-2">
              <Button variant="link" size="sm" disabled={opening}
                className="gap-1.5 rounded-none px-2 font-mono text-xs text-foreground focus-visible:underline [&_svg]:size-3"
                onClick={returnToReadings}>
                <ArrowLeft aria-hidden="true" className="rtl:rotate-180" /> {library.back}
              </Button>
              <Button size="icon-sm" aria-label={opening ? browse.opening : upload.startReading} title={upload.startReading}
                className="rounded-none bg-index-blue text-background hover:bg-index-blue/85"
                disabled={opening} onClick={() => void choose(draft)}>
                {opening ? <LoaderCircle aria-hidden="true" className="motion-safe:animate-spin" /> : <ArrowRight aria-hidden="true" className="rtl:rotate-180" />}
              </Button>
            </div>
          </div>
        ) : (
          <div className="grid gap-1.5 p-1.5">
            {saved.map(option => {
              const isCurrent = readingKey(option) === currentKey;
              const row = cn(
                "flex min-h-9 w-full items-center justify-between gap-2 px-1.5 text-start focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue",
                isCurrent ? "bg-index-blue/10 hover:bg-index-blue/15" : "border-b border-border hover:bg-muted",
              );
              const children = <>
                <LanguagePair reading={option.reading} reference={option.reference} />
                <span className="shrink-0 font-mono text-xs tabular-nums">{library.pageAbbrev} {option.page}</span>
              </>;
              return !isCurrent && option.href && !opening ? (
                <Link key={readingKey(option)} href={option.href} prefetch={false} className={row}>{children}</Link>
              ) : (
                <button key={readingKey(option)} type="button" aria-current={isCurrent || undefined} className={row}
                  disabled={opening} onClick={isCurrent ? () => changeOpen(false) : () => {
                    if (option.reference) void choose({ reading: option.reading, reference: option.reference });
                  }}>{children}</button>
              );
            })}
            {firstNewReading && (
              <Button id={pickerId} variant="outline" size="sm" disabled={opening}
                className="h-auto min-h-7 w-full justify-start gap-1.5 whitespace-normal rounded-none border-index-blue bg-transparent px-1.5 py-1 text-start font-mono text-xs text-index-blue hover:bg-index-blue/10 hover:text-index-blue [&_svg]:size-3"
                onClick={() => { setError(""); setDraft(firstNewReading); }}>
                <Plus aria-hidden="true" /> {library.readInAnotherLanguage}
              </Button>
            )}
            {loading && <p role="status" className="px-1.5 text-xs text-muted-foreground">{library.loading}</p>}
            {retry && <div className="px-1.5 text-xs">
              <p role="alert">{library.translationsLoadFailed}</p>
              <Button variant="link" size="sm" onClick={retry}>{reader.footer.retry}</Button>
            </div>}
            {opening && <p role="status" className="px-1.5 text-xs text-muted-foreground">{browse.opening}</p>}
          </div>
        )}
        {error && <p role="alert" className="px-2 pb-2 text-xs text-destructive">{error}</p>}
      </PopoverContent>
    </Popover>
  );
}
