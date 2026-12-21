import { useEffect, useId } from "react";
import { Star, X } from "lucide-react";

import { getLangColors } from "@/lib/langs";
import { readerFonts, type ReaderFont } from "@/lib/reader-font";
import { useMessages } from "@/app/hooks/useMessages";
import { EntrySection } from "@/app/components/EntrySection";
import { Button } from "@/components/ui/button";
import layout from "../Reader/ReaderLayout.module.css";
import { TypingIndicator } from "../Reader/PassageLoading";
import { useAnnotationSpeech } from "./useAnnotationSpeech";
import { UsageDetails, WordMetadata, type DefineEntry, type ExplainEntry } from "./AnnotateCard";

export function InlineAnnotation({ anchor, selectionForm, readerFont = "lora", compact = false, collapseUsage = false, loading, defineData, explainData, tgtLang, referenceLang, isBookmarked, onToggleBookmark, onOpenChange }: {
  selectionForm?: string;
  anchor: HTMLElement | null;
  readerFont?: ReaderFont;
  compact?: boolean;
  collapseUsage?: boolean;
  loading: boolean;
  defineData: DefineEntry | null;
  explainData: ExplainEntry | null;
  tgtLang: string;
  referenceLang: string;
  isBookmarked: boolean | null;
  onToggleBookmark?: () => void;
  onOpenChange: (open: boolean) => void;
}) {
  const m = useMessages();
  const labels = m.reader.annotationCard;
  const bookmarkLabel = isBookmarked ? labels.removeFromGlossary : labels.saveToGlossary;
  const titleId = useId();
  const form = selectionForm || defineData?.form || anchor?.textContent || "";
  const readingFontClass = readerFonts[readerFont].className;

  const headword = useAnnotationSpeech(form);

  useEffect(() => {
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented) onOpenChange(false);
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [onOpenChange]);

  const metadata = (defineData || !loading) && <WordMetadata referenceLang={referenceLang} observe={headword.observe} entry={defineData} form={form} tgtLang={tgtLang} audioFallback={loading ? undefined : labels.pronounceWord} />;

  return (
    <section data-inline-annotation aria-labelledby={titleId}
      className="col-start-1 min-w-0 self-start space-y-1.5 border border-border p-1.5 font-sans text-sm leading-normal text-foreground [overflow-wrap:anywhere]">
      <EntrySection title={labels.definition} action={
          <Button variant="ghost" size="icon-sm" aria-label={m.library.close} title={m.library.close}
              className={`${layout.underlineControl} ${layout.closeUnderline} relative size-6 cursor-pointer text-muted-foreground hover:bg-transparent hover:text-muted-foreground dark:hover:bg-transparent`}
              onClick={() => onOpenChange(false)}>
              <X aria-hidden="true" />
            </Button>
        }>
        <div className="px-3 py-2">
          <div className="flex items-center">
            <p id={titleId} dir="auto" lang={tgtLang} className={`min-w-0 text-2xl font-bold ${compact ? "leading-none [text-box-trim:trim-both] [text-box-edge:cap_alphabetic]" : ""} ${readingFontClass}`} title={form}><span className={`rounded px-0.5 ${getLangColors(tgtLang)?.highlight ?? ""}`}>{headword.content}</span></p>
            {onToggleBookmark && <Button variant="ghost" size="icon-sm" aria-label={bookmarkLabel} title={bookmarkLabel} aria-pressed={isBookmarked ?? undefined}
              className={`cursor-pointer hover:bg-transparent dark:hover:bg-transparent ${isBookmarked ? "text-amber-600 hover:text-amber-700 dark:text-amber-400 dark:hover:text-amber-500" : "text-muted-foreground hover:text-amber-600 dark:hover:text-amber-400"}`}
              disabled={isBookmarked === null || loading || !defineData || !explainData} onClick={onToggleBookmark}>
              <Star className={isBookmarked ? "fill-amber-400" : "fill-none"} />
            </Button>}
          </div>
          {metadata}
          {loading && !defineData?.gloss ? (
            <div className="mt-1 min-h-[1.55rem]">
              <TypingIndicator label={labels.lookingUp} />
            </div>
          ) : (
            <p dir="auto" aria-live="polite" className="mt-1 max-w-[50ch] text-lg font-medium leading-snug">
              {defineData?.gloss || labels.defUnavailable}
            </p>
          )}
          {!compact && defineData?.lemma && defineData.lemma.toLowerCase() !== form.toLowerCase() && (
            <p className="mt-1 text-xs leading-5 text-muted-foreground">
              {labels.baseForm} <bdi lang={tgtLang} className={readingFontClass}>{defineData.lemma}</bdi>
            </p>
          )}
        </div>
      </EntrySection>
      {loading && defineData?.gloss && !explainData && (
        <EntrySection title={m.vocabulary.usage}>
          <div className="px-3 py-2"><TypingIndicator label={labels.lookingUp} /></div>
        </EntrySection>
      )}
      {explainData && <UsageDetails collapsible={collapseUsage} entry={explainData} tgtLang={tgtLang} readingFontClass={readingFontClass} />}
    </section>
  );
}
