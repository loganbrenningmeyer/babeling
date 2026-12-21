"use client";

import { ChevronDown } from "lucide-react";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { EntrySection } from "@/app/components/EntrySection";
import { ExampleText } from "@/app/components/ExampleTranslations";
import { cn } from "@/lib/utils";
import { PronunciationIcon } from "../Pronounce/PronunciationIcon";
import { useAnnotationSpeech } from "./useAnnotationSpeech";
import type { ObservePronunciation } from "@/app/hooks/usePronunciation";
import { useDefinitionPlayback } from "../Pronounce/DefinitionPlayback";
import { useId, useRef, useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import { PronounceButton } from "../Pronounce/PronounceButton";
import { useMessages } from "@/app/hooks/useMessages";

import { isUiLang } from "@/app/i18n/locales";
import { partOfSpeechLabel } from "@/app/i18n/partOfSpeech";

// Keep both the clicked form and the dictionary lemma for display and bookmark creation.
export type DefineEntry = {
  senseKey?: string | null;
  form: string;
  posForm: string;
  ipaForm: string;
  learningIndex?: number | null;
  learningIpa?: string | null;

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

export function WordMetadata({ referenceLang, entry, form, tgtLang, audioFallback, observe }: {
  referenceLang: string;
  entry: DefineEntry | null;
  form: string;
  tgtLang: string;
  audioFallback?: string;
  observe?: ObservePronunciation;
}) {
  const part = entry && isUiLang(referenceLang) ? partOfSpeechLabel(entry.posForm, referenceLang) : "";
  return (
    <div className="flex flex-wrap items-center gap-x-2 font-sans text-muted-foreground">
      {part && <i lang={referenceLang}>{part}</i>}
      {part && entry?.ipaForm && <span aria-hidden="true">·</span>}
      {entry?.ipaForm && <span>{entry.ipaForm}</span>}
      {audioFallback && <PronounceButton text={form} tgtLang={tgtLang} label={audioFallback} observe={observe} iconOnly
        className="size-7 justify-center rounded-sm border-0 p-0" iconClassName="size-4" />}
    </div>
  );
}

function AnnotationExample({ example, tgtLang, readingFontClass }: {
  example: ExplainExample;
  tgtLang: string;
  readingFontClass: string;
}) {
  const labels = useMessages().reader.annotationCard;
  const { player } = useDefinitionPlayback();
  const audioKey = useId();
  const active = player.activeKey === audioKey;
  const { sentence, content, observe } = useAnnotationSpeech(example.target, true);
  const audioLabel = active ? labels.stopExample : labels.playExample;
  const { stop } = player;
  const ownsAudio = useRef(false);
  useEffect(() => { ownsAudio.current = active; }, [active]);
  useEffect(() => () => { if (ownsAudio.current) stop(); }, [stop]);
  const translationId = useId();
  const [preview, setPreview] = useState(false);
  const [pinned, setPinned] = useState(false);
  const visible = preview || pinned;

  return (
    <li dir={tgtLang === "ar" ? "rtl" : "ltr"} className="relative ps-[11px] before:absolute before:[inset-inline-start:0] before:top-[calc(0.5lh_-_1.5px)] before:size-[3px] before:bg-index-blue/50">
      <Popover open={visible} onOpenChange={open => {
        if (!open) { setPreview(false); setPinned(false); }
      }}>
        {/* The inline trigger wraps with the prose. Its end padding reserves the playback button’s space on the last line. */}
        <PopoverAnchor asChild>
          <span role="button" lang={tgtLang} tabIndex={0} aria-expanded={visible} aria-controls={visible ? translationId : undefined}
            className={cn("cursor-pointer pe-8 text-start underline decoration-dotted decoration-muted-foreground/55 underline-offset-4", readingFontClass)}
            onPointerEnter={event => { if (event.pointerType === "mouse") setPreview(true); }}
            onPointerLeave={() => setPreview(false)}
            onFocus={event => { if (event.currentTarget.matches(":focus-visible")) setPreview(true); }}
            onBlur={() => setPreview(false)}
            onKeyDown={event => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                if (!event.repeat) event.currentTarget.click();
              }
            }}
            onClick={() => { setPreview(false); setPinned(!pinned); }}>
            {content}
          </span>
        </PopoverAnchor>
        <PopoverContent id={translationId} aria-label={example.target} side="top" collisionPadding={8}
          onOpenAutoFocus={event => event.preventDefault()} onCloseAutoFocus={event => event.preventDefault()}
          onInteractOutside={event => {
            if (event.target instanceof Element && event.target.closest("[aria-controls]")?.getAttribute("aria-controls") === translationId) event.preventDefault();
          }}
          className={cn(
            "w-fit max-w-[min(22rem,calc(100vw-1rem))] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto border-0 bg-foreground px-3 py-1.5 font-sans text-sm text-background",
            // The slide-in crosses the example's edge and can interrupt its hover.
            !pinned && "pointer-events-none data-[state=open]:animate-none data-[state=closed]:animate-none"
          )}>
          <span dir="auto"><ExampleText text={example.source} /></span>
        </PopoverContent>
      </Popover>
      {tgtLang !== "ar" && <button type="button" title={audioLabel} aria-label={`${audioLabel} · ${sentence}`}
        disabled={!sentence} className="relative -ms-7 inline-flex size-7 cursor-pointer items-center justify-center align-middle bg-transparent text-muted-foreground"
        onClick={() => active ? stop() : void player.play(sentence, tgtLang, observe, audioKey)}>
        <PronunciationIcon active={active} />
      </button>}
    </li>
  );
}

function UsageDropdown({ children }: { children: React.ReactNode }) {
  const m = useMessages();
  const id = useId();
  const [expanded, setExpanded] = useState(false);
  return <div data-usage-dropdown="">
    <button type="button" className="type-ui-label" aria-expanded={expanded} aria-controls={id}
      onClick={() => setExpanded(open => !open)}>
      {m.home.usageAndExamples}<ChevronDown size={16} aria-hidden="true" />
    </button>
    <div id={id} inert={!expanded}><div>{children}</div></div>
  </div>;
}

export function UsageDetails({ entry, tgtLang, readingFontClass, collapsible = false, title }: {
  title?: string;
  collapsible?: boolean;
  entry: ExplainEntry;
  tgtLang: string;
  readingFontClass: string;
}) {
  const m = useMessages();
  const explanation = entry.explanation.trim() && (
    <div className="prose prose-sm max-w-none font-sans text-foreground prose-strong:text-foreground">
      <ReactMarkdown>{entry.explanation}</ReactMarkdown>
    </div>
  );
  const examples = entry.examples.length > 0 && (
    <ul role="list" aria-label={m.reader.annotationCard.examples} className="list-none space-y-2">
      {entry.examples.map((example, index) => (
        <AnnotationExample key={index} example={example} tgtLang={tgtLang} readingFontClass={readingFontClass} />
      ))}
    </ul>
  );
  if (!explanation && !examples) return null;

  const content = <div className="space-y-2 px-3 py-2">
    {explanation}
    {examples}
  </div>;

  if (collapsible) return <UsageDropdown>{content}</UsageDropdown>;
  return <EntrySection title={title ?? m.vocabulary.usage}>{content}</EntrySection>;
}
