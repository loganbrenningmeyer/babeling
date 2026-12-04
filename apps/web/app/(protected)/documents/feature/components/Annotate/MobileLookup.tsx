import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { motion, useIsPresent, useReducedMotion } from "framer-motion";
import { ChevronDown, Star, X } from "lucide-react";

import type { ObserveDefinitionPassage } from "../HoverText/useSpokenPassage";
import { useMessages } from "@/app/hooks/useMessages";
import { Button } from "@/components/ui/button";
import layout from "../Reader/ReaderLayout.module.css";
import { GlossSkeleton } from "./AnnotateSkeleton";
import { AnnotateCard, WordMetadata, type DefineEntry, type ExplainEntry } from "./AnnotateCard";

export function MobileLookup({ observePassage, anchor, loading, defineData, explainData, tgtLang, isBookmarked, onToggleBookmark, onOpenChange }: {
  observePassage?: ObserveDefinitionPassage;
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
  const isPresent = useIsPresent();
  const reduceMotion = useReducedMotion();
  const labels = m.reader.annotationCard;
  const [expanded, setExpanded] = useState(false);
  const titleId = useId();
  const contentId = useId();
  const panel = useRef<HTMLElement>(null);
  const previousHeight = useRef<number | null>(null);
  const targetHeight = useRef<number | null>(null);
  const form = defineData?.form || anchor.textContent || "";

  const [aboveSelection, setAboveSelection] = useState(false);

  useLayoutEffect(() => {
    panel.current?.focus({ preventScroll: true });
  }, [anchor]);

  useLayoutEffect(() => {
    const sheet = panel.current;
    const start = previousHeight.current;
    previousHeight.current = null;
    if (start === null || !sheet || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const end = sheet.offsetHeight;
    targetHeight.current = end;
    const animation = sheet.animate(
      [start, end].map(height => ({ height: `${height}px`, maxHeight: `${height}px` })),
      { duration: 220, easing: "ease-out" },
    );
    animation.onfinish = () => { targetHeight.current = null; };
    return () => {
      animation.onfinish = null;
      animation.cancel();
      targetHeight.current = null;
    };
  }, [expanded]);

  useLayoutEffect(() => {
    const sheet = panel.current;
    const scroller = anchor.closest<HTMLElement>("[data-reader-scroll]");
    if (!sheet || !scroller || expanded) return;
    // Move the compact card to the opposite edge if it would cover the sentence.
    const tokens = anchor.closest("p")?.querySelectorAll<HTMLElement>(
      `[data-study-sentence="${CSS.escape(anchor.dataset.studySentence ?? "")}"]`
    );
    function place() {
      if (!sheet || !scroller) return;
      const viewport = scroller.getBoundingClientRect();
      const first = tokens?.[0] ?? anchor;
      const last = tokens?.[tokens.length - 1] ?? anchor;
      const below = viewport.bottom - last.getBoundingClientRect().bottom;
      const above = first.getBoundingClientRect().top - viewport.top;
      const needed = (targetHeight.current ?? sheet.offsetHeight) + 12;
      setAboveSelection(below < needed && (above >= needed ||
        anchor.getBoundingClientRect().top > viewport.top + viewport.height / 2));
    }
    place();
    const observer = new ResizeObserver(place);
    observer.observe(sheet);
    observer.observe(scroller);
    return () => observer.disconnect();
  }, [anchor, expanded]);

  useEffect(() => {
    if (!isPresent) return;
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented) onOpenChange(false);
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [isPresent, onOpenChange]);

  return (
    <motion.section ref={panel}
      initial={false}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: reduceMotion ? 1 : 0.95 }}
      transition={{ duration: reduceMotion ? 0 : 0.15, ease: "easeOut" }}
      style={{ transformOrigin: aboveSelection ? "center top" : "center bottom" }}
      inert={!isPresent} role="dialog" aria-labelledby={titleId} tabIndex={-1}
      className={`absolute inset-x-2 z-30 flex min-h-0 flex-col rounded-xl bg-popover px-4 text-popover-foreground shadow-lg outline-none ${aboveSelection ? "top-2" : "bottom-2"} ${expanded ? "max-h-[70%]" : "max-h-[50%]"}`}>
      <div className="flex shrink-0 items-center gap-1 pt-2 pb-1">
        <h2 id={titleId} className="min-w-0 flex-1 truncate font-reading text-xl font-bold" title={form}>{form}</h2>
        <Button variant="ghost" size="icon-sm" aria-label={labels.saveDefinition} aria-pressed={isBookmarked}
          disabled={loading || !defineData || !explainData} onClick={onToggleBookmark}>
          <Star className={isBookmarked ? "fill-amber-400 text-amber-600" : ""} />
        </Button>
        {(defineData || explainData) && (
          <Button variant="ghost" size="sm" className="gap-1 px-2" aria-expanded={expanded} aria-controls={contentId}
            onClick={() => {
              previousHeight.current = panel.current?.offsetHeight ?? null;
              setExpanded(!expanded);
            }}>
            {labels.details}<ChevronDown aria-hidden="true" className={`size-3 ${layout.disclosureChevron}`} />
          </Button>
        )}
        <Button variant="ghost" size="icon-sm" aria-label={m.library.close} onClick={() => onOpenChange(false)}><X /></Button>
      </div>
      <div id={contentId} className="min-h-0 overflow-y-auto overscroll-contain">
        <div className="pb-2">
          <WordMetadata entry={defineData} form={form} tgtLang={tgtLang} audioFallback={labels.pronounceWord} />
        </div>
        {expanded ? (
          <AnnotateCard mobileDetails className="p-0 pb-3" defineData={defineData} explainData={explainData}
            tgtLang={tgtLang} observePassage={observePassage} />
        ) : loading ? (
          <GlossSkeleton label={m.library.loading} />
        ) : (
          <p aria-live="polite" className="mb-3 line-clamp-2 text-base leading-6 [overflow-wrap:anywhere]">
            {defineData?.gloss || labels.defUnavailable}
          </p>
        )}
      </div>
    </motion.section>
  );
}
