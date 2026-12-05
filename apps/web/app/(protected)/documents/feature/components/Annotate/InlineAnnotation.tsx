import { useEffect, useId } from "react";
import { Star, X } from "lucide-react";

import { useMessages } from "@/app/hooks/useMessages";
import { Button } from "@/components/ui/button";
import layout from "../Reader/ReaderLayout.module.css";
import { PassageIndicator } from "../Reader/PassageLoading";
import { useAnnotationSpeech } from "./useAnnotationSpeech";
import { UsageDetails, WordMetadata, type DefineEntry, type ExplainEntry } from "./AnnotateCard";

export function InlineAnnotation({ anchor, loading, defineData, explainData, tgtLang, isBookmarked, onToggleBookmark, onOpenChange }: {
  anchor: HTMLElement;
  loading: boolean;
  defineData: DefineEntry | null;
  explainData: ExplainEntry | null;
  tgtLang: string;
  isBookmarked: boolean;
  onToggleBookmark: () => void;
  onOpenChange: (open: boolean) => void;
}) {
  const m = useMessages();
  const labels = m.reader.annotationCard;
  const bookmarkLabel = isBookmarked ? labels.removeFromGlossary : labels.saveToGlossary;
  const titleId = useId();
  const form = anchor.textContent || defineData?.form || "";

  const headword = useAnnotationSpeech(form);

  useEffect(() => {
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented) onOpenChange(false);
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [onOpenChange]);

  return (
    <section data-inline-annotation aria-labelledby={titleId}
      className="col-start-1 mt-3 min-w-0 border-b-2 border-b-border/70 border-l-2 border-l-index-blue/30 pb-3 pl-2.5 pt-2 font-ui text-sm leading-normal text-foreground [overflow-wrap:anywhere]">
      <div>
        <div className="flex items-center">
          <h2 id={titleId} className="min-w-0 font-reading text-2xl font-bold" title={form}>{headword.content}</h2>
          <Button variant="ghost" size="icon-sm" aria-label={bookmarkLabel} title={bookmarkLabel} aria-pressed={isBookmarked}
            className={`cursor-pointer hover:bg-transparent dark:hover:bg-transparent ${isBookmarked ? "text-amber-600 hover:text-amber-700 dark:text-amber-400 dark:hover:text-amber-500" : "text-muted-foreground hover:text-amber-600 dark:hover:text-amber-400"}`}
            disabled={loading || !defineData || !explainData} onClick={onToggleBookmark}>
            <Star className={isBookmarked ? "fill-amber-400" : "fill-none"} />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label={m.library.close} title={m.library.close}
            className={`${layout.underlineControl} relative ms-auto self-start cursor-pointer text-muted-foreground hover:bg-transparent hover:text-muted-foreground dark:hover:bg-transparent`}
            onClick={() => onOpenChange(false)}>
            <X aria-hidden="true" />
          </Button>
        </div>
        {!loading && <WordMetadata observe={headword.observe} entry={defineData} form={form} tgtLang={tgtLang} audioFallback={labels.pronounceWord} />}
        {loading ? (
          <div className="mt-2 min-h-[1.55rem]">
            <PassageIndicator kind="typing" label={labels.lookingUp} />
          </div>
        ) : (
          <p aria-live="polite" className="mt-2 max-w-[50ch] text-lg font-medium leading-snug">
            {defineData?.gloss || labels.defUnavailable}
          </p>
        )}
        {defineData?.lemma && defineData.lemma.toLowerCase() !== form.toLowerCase() && (
          <p className="mt-3 text-xs leading-5 text-muted-foreground">{labels.baseForm} {defineData.lemma}</p>
        )}
      </div>
      {explainData && <UsageDetails entry={explainData} tgtLang={tgtLang} />}
    </section>
  );
}
