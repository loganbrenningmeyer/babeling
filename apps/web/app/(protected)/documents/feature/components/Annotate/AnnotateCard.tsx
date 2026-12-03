"use client";

import { formatAnnotationExample } from "@/lib/annotationExample";
import ReactMarkdown from "react-markdown";
import { Star } from "lucide-react";
import { cn } from "@/lib/utils";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

import { PronounceButton } from "../Pronounce/PronounceButton";
import { PassagePronunciation } from "../Pronounce/PassagePronunciation";
import type { ObserveDefinitionPassage } from "../HoverText/useSpokenPassage";
import { useMessages } from "@/app/hooks/useMessages";

// Keep both the clicked form and the dictionary lemma for display and bookmark creation.
export type DefineEntry = {
  form: string;
  posForm: string;
  ipaForm: string;

  lemma: string;
  posLemma: string;
  ipaLemma: string;

  gloss: string;

  srcSentence: string;
  srcParagraph: string;
  tgtSentence: string;
  tgtParagraph: string;
};

export type ExplainExample = { source: string; target: string };

export type ExplainEntry = {
  explanation: string;
  examples: ExplainExample[];
};

const exampleUnderline = "underline decoration-dotted decoration-1 decoration-muted-foreground/55 underline-offset-4 hover:decoration-foreground/75 focus-visible:decoration-foreground/75 aria-expanded:decoration-foreground/75";

export function WordMetadata({ entry, form, tgtLang, audioFallback }: {
  entry: DefineEntry | null;
  form: string;
  tgtLang: string;
  audioFallback?: string;
}) {
  const audioLabel = entry?.ipaForm || audioFallback;
  return (
    <div className="flex flex-wrap items-center gap-2 font-ui">
      {entry?.posForm && <span className="text-warning-subtle-foreground">{entry.posForm}</span>}
      {audioLabel && (
        <PronounceButton text={form} tgtLang={tgtLang} label={audioLabel} iconOnly={!entry?.ipaForm}
          className="h-6 text-sm" iconClassName="h-3.5 w-3.5" />
      )}
    </div>
  );
}

export function AnnotateCard({
  observePassage,
  defineData,
  explainData,
  tgtLang,
  isBookmarked = false,
  mobileDetails = false,
  onToggleBookmark,
  className,
}: {
  defineData: DefineEntry | null;
  explainData: ExplainEntry | null;
  tgtLang: string;
  isBookmarked?: boolean;
  mobileDetails?: boolean;
  observePassage?: ObserveDefinitionPassage;
  onToggleBookmark?: () => void;
  className?: string;
}) {
  // -------------------------
  // Use UI language text
  // -------------------------
  const m = useMessages();

  return (
    <div className={cn("relative p-4 space-y-4 [overflow-wrap:anywhere]", className)}>
      {/* -------------------------
      //* Save Glossary Item Bookmark
      //* ------------------------- */}
      {onToggleBookmark && (
        <button
          type="button"
          className="
            absolute top-6 right-6 z-10 rounded-md p-1
            transition-colors
            hover:bg-muted/50
            focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/30
          "
          aria-label={m.reader.annotationCard.saveDefinition}
          title={m.reader.annotationCard.saveDefinition}
          onClick={onToggleBookmark}
        >
          <Star
            strokeWidth={2}
            className={cn(
              "size-6 origin-top transition-all duration-200 ease-out",
              // make sure BOTH stroke and fill animate
              "[transition-color,fill,stroke,transform]",
              isBookmarked
                ? "text-amber-500 fill-amber-500 dark:text-amber-300 dark:fill-amber-300"
                : "text-amber-300/80 fill-transparent hover:text-amber-500 dark:text-amber-500/55 dark:hover:text-amber-300"
            )}
          />
        </button>
      )}

      {/* -------------------------
      //* ( Form ): Clicked Word Info
      //* ------------------------- */}
      {defineData && (
        <div className="space-y-2">
          {!mobileDetails && (
            <div className="space-y-1">
              <div className="font-reading text-xl font-bold">{defineData.form.toLowerCase()}</div>
              <WordMetadata entry={defineData} form={defineData.form} tgtLang={tgtLang} />
            </div>
          )}
          <p className="text-md leading-6 font-ui">
            {defineData.gloss ? defineData.gloss : m.reader.annotationCard.defUnavailable}
          </p>
        </div>
      )}

      {defineData && explainData && <div className="h-px bg-border" />}

      {/* -------------------------
      //* Explain Card
      //* ------------------------- */}
      {explainData && (
        <div
          className={cn(`
            prose prose-sm max-w-none font-ui
            text-foreground
            prose-headings:text-foreground
            prose-p:text-foreground
            prose-li:text-foreground
            prose-strong:text-foreground
            prose-em:text-foreground/90
            prose-code:text-foreground
            [&_li::marker]:text-muted-foreground
          `)}
        >
          <ReactMarkdown>{explainData.explanation}</ReactMarkdown>

          <TooltipProvider delayDuration={200}>
            <ul>
              {explainData.examples.map((ex, i) => (
                <li key={i}>
                  {mobileDetails ? (
                    <Popover>
                      <PopoverTrigger asChild>
                        <button type="button" className={cn("cursor-pointer text-start", exampleUnderline)}>
                          <ReactMarkdown components={{ p: "span" }}>{formatAnnotationExample(ex.target)}</ReactMarkdown>
                        </button>
                      </PopoverTrigger>
                      <PopoverContent aria-label={m.library.translation} collisionPadding={8} side="top"
                        className="w-fit max-w-[min(20rem,calc(100vw-1rem))] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto bg-foreground px-3 py-1.5 font-ui text-sm text-background">
                        <ReactMarkdown>{formatAnnotationExample(ex.source)}</ReactMarkdown>
                      </PopoverContent>
                    </Popover>
                  ) : (
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <span tabIndex={0} className={cn("cursor-help text-foreground", exampleUnderline)}>
                          <ReactMarkdown
                            components={{
                              p: ({ children }) => <span>{children}</span>,
                            }}
                          >
                            {formatAnnotationExample(ex.target)}
                          </ReactMarkdown>
                        </span>
                      </TooltipTrigger>

                      <TooltipContent className="text-sm font-ui text-background">
                        <ReactMarkdown
                          components={{
                            p: ({ children }) => <p className="m-0 text-background">{children}</p>,
                          }}
                        >
                          {formatAnnotationExample(ex.source)}
                        </ReactMarkdown>
                      </TooltipContent>
                    </Tooltip>
                  )}
                </li>
              ))}
            </ul>
          </TooltipProvider>
        </div>
      )}

      {/* -------------------------
      //* Lemma Info
      //* ------------------------- */}
      {defineData && (
        <div className="space-y-3">
          <div className="h-px w-full bg-border" />

          <div className="flex w-full flex-wrap items-center justify-between gap-3">
            <div className="flex flex-col gap-2">
              <div className="inline-flex items-baseline gap-1.5">
                <span className="text-sm text-muted-foreground">
                  {m.reader.annotationCard.baseForm}:
                </span>
                <div className="text-md font-reading font-semibold text-muted-foreground">
                  {defineData.lemma}
                </div>
              </div>

              {defineData.ipaLemma && (
                <PronounceButton
                  text={defineData.lemma}
                  label={defineData.ipaLemma}
                  tgtLang={tgtLang}
                  className="h-6 text-sm"
                  iconClassName="h-3 w-3"
                />
              )}
            </div>

            <PassagePronunciation
              observePassage={observePassage}
              sentence={defineData.tgtSentence}
              paragraph={defineData.tgtParagraph}
              tgtLang={tgtLang}
            />
          </div>
        </div>
      )}
    </div>
  );
}
