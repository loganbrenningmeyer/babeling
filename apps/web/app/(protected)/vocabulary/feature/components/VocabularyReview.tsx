"use client";

import { partOfSpeech } from "./VocabularyCard";
import { useVocabularyReadingStatus } from "../useVocabularyReading";

import styles from "../../../Collections.module.css";
import { useVocabularyPartners } from "../useVocabularyPartners";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { useSpokenPassage } from "../../../documents/feature/components/HoverText/useSpokenPassage";
import type { GlossaryContextTokenSlice } from "../../../documents/feature/types/glossaryItem";
import { usePronunciation, type LocalClip } from "@/app/hooks/usePronunciation";
import { getLangLabel } from "@/app/i18n/messages";
import { ExampleText } from "@/app/components/ExampleTranslations";
import ReactMarkdown from "react-markdown";
import { spellingDifference } from "../dictation";
import { DictationInput } from "./DictationInput";
import { BlankSentence } from "./BlankSentence";
import type { VocabularyMeaning } from "../meanings";
import { blankAnswer, canMask, createReviewQueue, shuffledAnswers } from "../reviewQueue";
import { VocabularyExamples } from "./VocabularyExamples";
import { BookOpenCheck, ChevronDown, Sparkle, X } from "lucide-react";
import { splitAnnotationExample } from "@/lib/annotationExample";
import { getLangColors } from "@/lib/langs";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { PronunciationIcon } from "../../../documents/feature/components/Pronounce/PronunciationIcon";
import { HighlightedTokenSlice } from "../../../library/feature/components/GlossaryItemCard/HighlightedTokenSlice";
import type { LibraryGlossaryItem } from "../../../library/feature/types/glossaryItem";
import inputStyles from "../../../browse/ReadingInput.module.css";

const action = "cursor-pointer px-4 py-2 font-mono text-sm font-semibold underline-offset-4 [text-decoration-skip-ink:none] hover:underline focus-visible:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue disabled:cursor-default disabled:opacity-50";
const primary = `${action} bg-index-blue text-primary-foreground`;
const secondary = `${action} border border-border-strong`;
const footer = "flex shrink-0 gap-3 border-t border-border px-4 py-4 sm:px-6 [&>button]:flex-1";

function prefersReducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

type ReviewQuestion = ReturnType<typeof createReviewQueue>[number];

type ReviewProps = {
  items: LibraryGlossaryItem[];
  listeningDemoClips?: Record<string, LocalClip>;
};

export function VocabularyReview({ items, listeningDemoClips }: {
  items: VocabularyMeaning[];
  listeningDemoClips?: Record<string, LocalClip>;
}) {
  const m = useMessages();
  const nextActionRef = useRef<HTMLButtonElement>(null);
  const [round, setRound] = useState(0);
  const prompts = items.map(({ contexts }) => contexts[round % contexts.length]);
  return <Dialog defaultOpen={!!listeningDemoClips} onOpenChange={open => {
    if (!open) setRound(n => n + 1);
  }}>
      <DialogTrigger className={`${inputStyles.selectAction} ${inputStyles.addTextAction} inline-flex items-center gap-2`} disabled={!items.length}>
        <BookOpenCheck aria-hidden className="size-4" />
        <span>{m.vocabulary.review.start}</span>
      </DialogTrigger>
      <DialogContent showCloseButton={false}
        overlayClassName="bg-background/95 supports-backdrop-filter:bg-black/40 backdrop-blur-md"
        className={`${styles.review} w-fit max-w-[calc(100%-1rem)] gap-0 rounded-none border-0 bg-transparent p-0 shadow-none sm:max-w-4xl`}
        onOpenAutoFocus={event => {
          if (!nextActionRef.current) return;
          event.preventDefault();
          nextActionRef.current.focus({ preventScroll: true });
        }}>
        <RecallSession items={prompts} listeningDemoClips={listeningDemoClips} nextActionRef={nextActionRef} />
      </DialogContent>
    </Dialog>;
}

function RecallSession({ items, listeningDemoClips, nextActionRef }: ReviewProps & {
  nextActionRef: RefObject<HTMLButtonElement | null>;
}) {
  const m = useMessages();
  const copy = m.vocabulary.review;
  const answerLetters = useUserPreferences().uiLang === "ar" ? "أبجد" : "ABCD";
  const [queue, setQueue] = useState<ReviewQuestion[]>(() => listeningDemoClips
    ? items.map(item => ({ item, mode: "listeningRecall" as const, answers: undefined }))
    : createReviewQueue(items));
  const [draft, setDraft] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [expanded, setExpanded] = useState<"examples" | "hint" | null>(null);
  const [transitioning, setTransitioning] = useState(false);
  const [requeued, setRequeued] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const answerRef = useRef<HTMLElement>(null);
  const exitAnimationRef = useRef<Animation | null>(null);
  const exitLayerRef = useRef<HTMLDivElement>(null);
  const focusNext = useRef(false);
  const promptHeight = useRef<number | null>(null);
  const revealAnimation = useRef<Animation | null>(null);
  const { item, mode } = queue[0] ?? {};
  const expression = item?.definition.form.trim() || item?.definition.lemma?.trim() || "";
  const lemma = item?.definition.lemma?.trim() || expression;
  const word = mode === "reverseRecall" ? lemma
    : mode === "fillBlank" && item ? blankAnswer(item) || expression : expression;
  const audio = usePronunciation(listeningDemoClips
    ? text => listeningDemoClips[text]
    : undefined, mode === "listeningRecall" ? 1 : undefined);
  const audioLabels = m.reader.annotationCard;
  const { sound, pending } = useVocabularyReadingStatus(item, word);
  const listening = mode === "listeningRecall" && !audio.error && (item.tgtLang !== "ar" || pending || !!sound);
  const partners = useVocabularyPartners(revealed ? item : undefined);
  const completedCount = items.length - queue.length;

  useLayoutEffect(() => {
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
    if (!revealed) return;

    const card = cardRef.current;
    const fromHeight = promptHeight.current;
    promptHeight.current = null;
    if (card?.animate && fromHeight !== null && fromHeight !== card.offsetHeight && !prefersReducedMotion()) {
      revealAnimation.current = card.animate(
        [{ height: `${fromHeight}px` }, { height: `${card.offsetHeight}px` }],
        { duration: 200, easing: "ease-out" },
      );
    }
    answerRef.current?.focus({ preventScroll: true });
  }, [revealed, item]);

  useLayoutEffect(() => {
    if (!transitioning && focusNext.current) {
      focusNext.current = false;
      nextActionRef.current?.focus({ preventScroll: true });
    }
  }, [transitioning, revealed, item, nextActionRef]);

  useLayoutEffect(() => () => {
    const animation = exitAnimationRef.current;
    exitAnimationRef.current = null;
    animation?.cancel();
    revealAnimation.current?.cancel();
  }, []);

  useEffect(() => {
    if (!requeued) return;
    const timer = window.setTimeout(() => setRequeued(false), 1400);
    return () => window.clearTimeout(timer);
  }, [requeued]);

  function reveal() {
    if (exitAnimationRef.current) return;
    audio.stop();
    promptHeight.current = cardRef.current?.offsetHeight ?? null;
    setRequeued(false);
    setExpanded(null);
    setRevealed(true);
  }

  function rate(again: boolean) {
    if (!item || !revealed || focusNext.current || exitAnimationRef.current) return;
    audio.stop();

    function advance() {
      focusNext.current = true;
      const retry = mode === "multipleChoice" || mode === "fillBlank"
        ? { ...queue[0], answers: shuffledAnswers(item, mode === "fillBlank") } : queue[0];
      setQueue(remaining => again ? [...remaining.slice(1), retry] : remaining.slice(1));
      setDraft("");
      setSelected(null);
      setExpanded(null);
      setRevealed(false);
    }

    setRequeued(again);
    const card = cardRef.current;
    const exitLayer = exitLayerRef.current;
    if (!card?.animate || !exitLayer || prefersReducedMotion()) {
      advance();
      return;
    }

    // Keep the revealed card visible while React renders the next prompt underneath.
    const outgoing = card.cloneNode(true) as HTMLDivElement;
    outgoing.querySelectorAll("[id]").forEach(element => element.removeAttribute("id"));
    Object.assign(outgoing.style, {
      position: "absolute",
      // The completion dialog is narrower. Preserve the outgoing card's size.
      width: `${card.offsetWidth}px`,
      left: "50%",
      top: "50%",
      translate: "-50% -50%",
      height: `${card.offsetHeight}px`,
      pointerEvents: "none",
    });
    exitLayer.append(outgoing);
    const outgoingBody = outgoing.querySelector<HTMLElement>("[data-review-body]");
    if (outgoingBody && bodyRef.current) outgoingBody.scrollTop = bodyRef.current.scrollTop;
    revealAnimation.current?.cancel();

    const direction = again ? -1 : 1;
    const animation = outgoing.animate([
      { transform: "none", zIndex: 20, opacity: 1 },
      { transform: `translate(${28 * direction}vw, -3vh) rotate(${8 * direction}deg)`, zIndex: 20, opacity: 0.8, offset: 0.45 },
      { transform: `translate(${105 * direction}vw, -13vh) rotate(${17 * direction}deg)`, zIndex: 20, opacity: 0 },
    ], { duration: 260, easing: "ease-in-out", fill: "both" });
    exitAnimationRef.current = animation;
    setTransitioning(true);
    advance();

    function finish() {
      if (exitAnimationRef.current !== animation) return;
      exitAnimationRef.current = null;
      outgoing.remove();
      setTransitioning(false);
    }
    void animation.finished.then(finish, finish);
  }

  const progress = (
    <div role="progressbar" aria-label={copy.progress} aria-valuemin={0} aria-valuenow={completedCount} aria-valuemax={items.length}
      className={`h-1.5 border border-border-strong ${item ? "mt-3" : "flex-1"}`}>
      <div className="h-full min-w-3 bg-index-blue motion-safe:transition-[width] motion-safe:duration-150"
        style={{ width: `${completedCount / items.length * 100}%` }} />
    </div>
  );

  function stack(title: string, content: ReactNode) {
    return <div className={`relative isolate max-w-[calc(100vw-1rem)] ${item ? "w-[56rem]" : "w-[32rem]"}`}>
      {queue.length > 1 && <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 translate-x-1 translate-y-1 border border-border-strong bg-subtle shadow-sm" />}
      {queue.length > 2 && <div aria-hidden className="pointer-events-none absolute inset-0 -z-20 translate-x-2 translate-y-2 border border-border-strong bg-muted shadow-sm" />}
      <div ref={cardRef} className={`relative z-10 flex max-h-[min(85dvh,44rem)] flex-col border border-border bg-card shadow-lg ${item ? "overflow-hidden" : "overflow-y-auto"}`}>
        {item && <header className="shrink-0 border-b border-border bg-subtle px-4 py-3 sm:px-6">
          <div className="flex items-center justify-between gap-3 font-mono text-xs">
            <span>{mode === "listeningRecall" && !listening ? copy.contextualRecall : copy[mode]}</span>
            <div className="flex shrink-0 items-center gap-3">
              <span dir="ltr" className="whitespace-nowrap rounded-sm bg-card px-1 py-0.5">{completedCount + 1} / {items.length}</span>
              <div className="border-s border-border-strong ps-2">
                <DialogClose aria-label={m.library.close} className="grid size-8 cursor-pointer place-items-center text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-index-blue">
                  <X aria-hidden className="size-4" />
                </DialogClose>
              </div>
            </div>
          </div>
          <DialogTitle className="mt-3 font-sans text-xl leading-snug font-normal">{title}</DialogTitle>
          {progress}
          <div role="status">
            {requeued && <p className="mt-2 font-mono text-xs text-index-blue">{copy.requeued}</p>}
          </div>
        </header>}
        {content}
      </div>
      <div ref={exitLayerRef} aria-hidden inert className="contents" />
    </div>;
  }

  if (!item) return stack(copy.complete, <div className="px-6 py-10 text-center sm:py-12">
    <div aria-hidden className="relative mx-auto mb-5 grid size-20 place-items-center rounded-full bg-index-blue/10 text-index-blue motion-safe:animate-in motion-safe:zoom-in-75 motion-safe:duration-500">
      <BookOpenCheck className="size-10" strokeWidth={1.6} />
      <Sparkle className="absolute -right-1 top-0 size-5 fill-current" />
      <Sparkle className="absolute -left-1 bottom-3 size-3 fill-current" />
    </div>
    <DialogTitle className="text-balance break-words font-serif text-4xl leading-tight font-semibold tracking-tight sm:text-5xl">{copy.complete}</DialogTitle>
    <DialogDescription className="sr-only">{(items.length === 1 ? copy.reviewedOne : copy.reviewedMany).replace("{count}", String(items.length))}</DialogDescription>
    <div className="mx-auto max-w-64">
      <div className="mt-3 flex items-center gap-3">
        {progress}
        <span dir="ltr" aria-hidden className="whitespace-nowrap font-mono text-sm font-semibold tabular-nums text-index-blue">
          {completedCount} / {items.length}
        </span>
      </div>
      <DialogClose asChild>
        <button ref={nextActionRef} className={`${primary} mt-8 min-h-11 w-full`}>{copy.back}</button>
      </DialogClose>
    </div>
  </div>);

  const d = item.definition;
  const { tgt: passage, src: reference } = d.contextAlignment.sentence;
  const referenceSentence = reference.words.length || d.srcSentence.trim() ? (
    <div dir="auto" lang={item.srcLang} className="break-words font-serif text-lg leading-relaxed">
      {reference.words.length
        ? <HighlightedTokenSlice slice={reference} className="leading-relaxed" highlightClassName={getLangColors(item.srcLang)?.highlight ?? "bg-index-blue/15"} />
        : <p>{d.srcSentence}</p>}
    </div>
  ) : null;
  const readingColors = getLangColors(item.tgtLang);
  const hasHighlight = canMask(passage);
  const { explanation, examples } = item.usage;
  const contextText = d.tgtSentence.trim() || passage.words
    .map((word, index) => word + (passage.spaces[index] ?? "")).join("").trim();
  const readingLanguage = item.tgtLang;

  function listenButton(text: string, key: string, playLabel: string, detail?: number) {
    if (!revealed || !text || (key === "word" && readingLanguage === "ar" && !sound)) return null;
    const active = audio.activeKey === key;
    const label = active ? audioLabels.stopPronunciation : playLabel;
    return <button type="button" title={label} aria-label={detail === undefined ? label : `${label} · ${detail}`}
      aria-pressed={active}
      className="inline-flex size-8 shrink-0 cursor-pointer items-center justify-center text-muted-foreground hover:text-index-blue focus-visible:outline-2 focus-visible:outline-index-blue aria-pressed:text-index-blue"
      onClick={() => active ? audio.stop() : void audio.play(text, readingLanguage, undefined, key, undefined, key === "word", key === "word" ? sound : undefined)}>
      <PronunciationIcon active={active} />
    </button>;
  }

  const answers = queue[0].answers;
  const reverse = mode === "reverseRecall";
  const cloze = mode === "fillBlank";
  const answerKey = cloze ? blankAnswer(item) : d.gloss.trim();
  const choiceLanguage = cloze ? readingLanguage : item.srcLang;
  const dictation = mode === "listeningRecall";
  const difference = dictation && selected ? spellingDifference(selected, expression) : null;
  const correct = dictation ? selected !== null && !difference : selected === answerKey;
  const feedbackPanel = !selected || ((cloze || dictation) && !correct) ? "bg-index-blue/15"
    : correct ? "bg-emerald-100 dark:bg-emerald-950" : "bg-red-100 dark:bg-red-950";
  const language = getLangLabel(readingLanguage, m.langs);
  const title = listening ? copy.listeningPrompt
    : reverse ? copy.reversePrompt.replace("{language}", language)
    : cloze ? copy.blankPrompt
    : passage.highlightedLocalWordIds.length > 1 ? copy.expressionPrompt : copy.prompt;
  const wordFirst = dictation || cloze || reverse || !d.gloss.trim();
  const pos = partOfSpeech(item);
  const largeText = "text-[clamp(1.6875rem,1.03125rem_+_1.5vw,2.4375rem)] leading-none font-bold tracking-tight";
  const smallText = "text-[1.5rem] leading-none font-semibold text-muted-foreground";

  const wordRow = (
    <div className="flex items-center gap-1">
      <p id="review-expression" dir="auto" lang={readingLanguage} className={`min-w-0 ${wordFirst ? largeText : smallText}`}>{word}</p>
      {listenButton(word, "word", audioLabels.pronounceWord)}
    </div>
  );
  const glossRow = d.gloss.trim() && (
    <p id="review-gloss" dir="auto" lang={item.srcLang} className={wordFirst ? smallText : largeText}>{d.gloss}</p>
  );
  const answerLabels = !glossRow ? "review-expression"
    : wordFirst ? "review-expression review-gloss" : "review-gloss review-expression";

  return stack(title, <>
    <div ref={bodyRef} data-review-body className="min-h-0 space-y-4 overflow-y-auto overscroll-contain px-4 py-5 [overflow-anchor:none] sm:px-6">
      <DialogDescription className="sr-only">{reverse && !revealed ? d.gloss : language}</DialogDescription>
      <section id="review-answer" ref={answerRef} hidden={!revealed} tabIndex={-1} aria-labelledby={`${selected ? "choice-result " : ""}review-meaning ${answerLabels}`}
        className="focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue">
        <div className={`${feedbackPanel} px-4 py-4 sm:px-5 sm:py-5`}>
          {selected && <p id="choice-result" className="mb-3 text-sm font-semibold">
            {correct ? <span className="text-emerald-900 dark:text-emerald-200">✓ {copy.correctChoice}</span>
              : difference ? <>
                {copy.youTyped}<span className="mx-2">·</span>
                <bdi lang={readingLanguage} className="break-words font-serif text-lg">
                  {difference.typed.map((letter, index) => difference.wrong.has(index)
                    ? <mark key={index} className="bg-red-200 text-red-950 dark:bg-red-900 dark:text-red-100">{letter}</mark>
                    : letter)}
                </bdi>
              </>
              : cloze ? copy.originalAnswer
              : <span className="text-red-900 dark:text-red-200">✗ {copy.incorrectChoice} · <s dir="auto" lang={choiceLanguage}>{selected}</s></span>}
          </p>}
          <h3 id="review-meaning" className="sr-only">{copy.meaning}</h3>
          <div className="space-y-1 break-words font-serif">
            {wordFirst ? wordRow : glossRow}
            {wordFirst ? glossRow : wordRow}
            {lemma !== expression && (
              <p className="text-sm text-muted-foreground">
                {reverse ? m.vocabulary.inContext : m.reader.annotationCard.baseForm}{" "}
                <strong dir="auto" lang={readingLanguage}>{reverse ? expression : lemma}</strong>
              </p>
            )}
          </div>
          {explanation && <div dir="auto" lang={item.srcLang} className="mt-2 space-y-2 break-words leading-relaxed">
            <ReactMarkdown>{explanation}</ReactMarkdown>
          </div>}
        </div>
        {examples.length > 0 && <ReviewDisclosure id="review-examples" label={m.reader.annotationCard.examples} tone="neutral"
          expanded={expanded === "examples"} onToggle={() => {
            if (expanded === "examples" && audio.activeKey?.startsWith("example-")) audio.stop();
            setExpanded(expanded === "examples" ? null : "examples");
          }}>
          <VocabularyExamples item={item} renderReading={(text, index) => (
            <div className="flex items-start gap-1">
              <p className="min-w-0"><ExampleText text={text} /></p>
              {expanded === "examples" && listenButton(splitAnnotationExample(text).join("").trim(), `example-${index}`, audioLabels.playExample, index + 1)}
            </div>
          )} />
        </ReviewDisclosure>}
      </section>
      {!revealed && (cloze || reverse) && <div className={`border-s-2 ps-3 text-start ${getLangColors(item.srcLang)?.border}`}>
        <p className={`mb-2 font-mono text-xs uppercase tracking-wide ${getLangColors(item.srcLang)?.text}`}>{getLangLabel(item.srcLang, m.langs)}</p>
        <p dir="auto" lang={item.srcLang} className="break-words font-serif text-3xl font-semibold">{d.gloss}</p>
        {reverse && pos && <p className="mt-1 text-sm italic text-muted-foreground">{pos}</p>}
      </div>}
      {listening && !revealed ? (
        <form id="dictation" className="space-y-4" onSubmit={event => {
          event.preventDefault();
          if (!draft.trim() || transitioning) return;
          setSelected(draft.trim());
          reveal();
        }}>
          <ListeningPrompt pending={pending || transitioning} sound={sound} audio={audio} passage={passage} readingLanguage={readingLanguage} expression={expression}
            contextText={contextText} playRef={nextActionRef} />
          <DictationInput language={readingLanguage} label={copy.listeningPrompt} value={draft} onChange={setDraft} />
        </form>
      ) : reverse && !revealed ? <>
        {referenceSentence && <div className="bg-index-blue/10">
          <ReviewDisclosure id="review-hint" label={copy.hint} expanded={expanded === "hint"}
            onToggle={() => setExpanded(expanded === "hint" ? null : "hint")}>
            {referenceSentence}
          </ReviewDisclosure>
        </div>}
      </> : <div className="w-fit max-w-full space-y-3">
        <div className={`border-s-2 ps-3 ${readingColors?.border}`}>
          <div className="mb-2 flex items-center gap-1">
            <p className={`font-mono text-xs uppercase tracking-wide ${readingColors?.text}`}>{language}</p>
            {listenButton(contextText, "context", audioLabels.playSentence)}
          </div>
          <div dir="auto" lang={readingLanguage} className="break-words font-serif text-[22px] leading-snug">
            {cloze && !revealed ? <BlankSentence slice={passage} label={copy.blank} />
              : hasHighlight ? <HighlightedTokenSlice slice={passage} className="leading-snug" highlightClassName={readingColors?.highlight ?? "bg-index-blue/15"}
                  partnerIds={partners} partnerClassName={readingColors?.partnerHighlight} /> : <>
              <p className={`inline rounded px-0.5 font-semibold ${readingColors?.highlight ?? "bg-index-blue/15"}`}>{expression}</p>
              {contextText && contextText !== expression && <p className="mt-2">{contextText}</p>}
            </>}
          </div>
        </div>
        {revealed && referenceSentence && <div className={`ms-6 border-e-2 pe-3 text-end ${getLangColors(item.srcLang)?.border}`}>
          <p className={`mb-2 font-mono text-xs uppercase tracking-wide ${getLangColors(item.srcLang)?.text}`}>{getLangLabel(item.srcLang, m.langs)}</p>
          {referenceSentence}
        </div>}
      </div>}
      {answers && !revealed && <div className="grid gap-2 sm:grid-cols-2" id="review-choices" lang={choiceLanguage}>
        {answers.map((answer, index) => <button type="button" key={answer}
          ref={index === 0 ? nextActionRef : undefined}
          aria-controls="review-answer" disabled={transitioning}
          className="flex min-h-14 cursor-pointer items-center gap-3 border border-border-strong px-4 py-3 text-start font-serif text-xl hover:border-index-blue hover:bg-index-blue/10 focus-visible:outline-2 focus-visible:outline-index-blue"
          onClick={() => { setSelected(answer); reveal(); }}>
          <span aria-hidden className="font-mono text-sm text-index-blue">{answerLetters[index]}</span>
          <bdi className="min-w-0 break-words">{answer}</bdi>
        </button>)}
      </div>}
      <cite dir="auto" className="block text-xs text-muted-foreground">{item.documentTitle}</cite>
    </div>
    <div role="status">
      {audio.error && <p className="px-4 pb-2 text-sm text-muted-foreground sm:px-6">
        {audio.error === "busy" ? m.reader.listen.busy : m.reader.listen.unavailable}
      </p>}
    </div>
    {(!answers || revealed) && <footer className={footer}>
      {revealed ? <><button className={secondary} onClick={() => rate(true)}>{copy.again}</button>
        <button className={primary} onClick={() => rate(false)}>{copy.gotIt}</button></>
        : listening ? <>
          <button type="button" className={secondary} onClick={reveal}>{copy.showAnswer}</button>
          <button type="submit" form="dictation" disabled={!draft.trim() || transitioning}
            className={`${primary} disabled:cursor-default disabled:opacity-50`}>{copy.checkAnswer}</button>
        </>
        : <button ref={nextActionRef} className={primary} aria-disabled={transitioning} aria-controls="review-answer" onClick={reveal}>{reverse ? copy.showAnswer : copy.show}</button>}
    </footer>}
  </>);
}

function ReviewDisclosure({ id, label, tone = "blue", expanded, onToggle, children }: {
  id: string;
  label: string;
  tone?: "blue" | "neutral";
  expanded: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  const surface = tone === "neutral" ? "border-border bg-subtle" : "border-index-blue/25";

  return <div className={`border-t ${surface}`}>
    <button type="button" aria-expanded={expanded} aria-controls={id} onClick={onToggle}
      className="flex min-h-10 w-full cursor-pointer items-center justify-between gap-3 px-4 py-2 text-start font-mono text-xs font-semibold text-index-blue underline-offset-4 hover:underline focus-visible:underline focus-visible:outline-index-blue">
      {label}
      <ChevronDown aria-hidden className={`size-4 shrink-0 motion-safe:transition-transform ${expanded ? "rotate-180" : ""}`} />
    </button>
    <div id={id} inert={!expanded} className={`grid motion-safe:transition-[grid-template-rows] motion-safe:duration-300 ${expanded ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
      <div className="min-h-0 overflow-hidden">
        <div className="px-4 pb-4">
          {tone === "neutral" && <hr aria-hidden="true" className="mb-3 border-border-strong" />}
          {children}
        </div>
      </div>
    </div>
  </div>;
}

function ListeningPrompt({ pending, sound, audio, passage, readingLanguage, expression, contextText, playRef }: {
  sound?: ReturnType<typeof useVocabularyReadingStatus>["sound"];
  audio: ReturnType<typeof usePronunciation>;
  pending: boolean;
  passage: GlossaryContextTokenSlice;
  readingLanguage: string;
  expression: string;
  contextText: string;
  playRef: RefObject<HTMLButtonElement | null>;
}) {
  const m = useMessages();
  const copy = m.vocabulary.review;
  const language = getLangLabel(readingLanguage, m.langs);
  const readingColors = getLangColors(readingLanguage);
  const { activeKey, stop, play, playing } = audio;
  const { spoken, observePassage } = useSpokenPassage();
  const [showContext, setShowContext] = useState(false);
  const wordPlays = useRef(0);
  const prompted = useRef(false);
  useEffect(() => {
    if (pending || prompted.current) return;
    // Defer until the card is mounted so Strict Mode cleanup cancels the first attempt.
    const timer = window.setTimeout(() => {
      prompted.current = true;
      void play(expression, readingLanguage, undefined, "word", 1, true, sound, { autoplay: true });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [pending, play, expression, readingLanguage, sound]);

  // Count playback starts, excluding cancelled requests and taps to stop.
  useEffect(() => {
    if (playing && activeKey === "word") wordPlays.current++;
  }, [playing, activeKey]);

  function toggle(key: "word" | "context") {
    if (pending) return;
    prompted.current = true;
    if (activeKey === key) return stop();
    if (key === "word") {
      const slower = wordPlays.current >= 2;
      void play(expression, readingLanguage, undefined, key, slower ? 0.75 : 1, true, sound);
      return;
    }
    setShowContext(true);
    const tokens = passage.words.map((text, i) => ({ text, start: i, end: i }));
    void play(contextText, readingLanguage, canMask(passage) ? observePassage(tokens) : undefined, key, 1);
  }

  return (
    <div className={`border-s-2 ps-3 ${readingColors?.border}`}>
      <p className={`mb-3 font-mono text-xs uppercase tracking-wide ${readingColors?.text}`}>{language}</p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <button type="button" ref={playRef} aria-disabled={pending} aria-busy={pending} aria-pressed={activeKey === "word"}
          aria-label={m.reader.listen.toggle}
          title={activeKey === "word" ? m.reader.annotationCard.stopPronunciation : m.reader.listen.toggle}
          className="grid size-12 shrink-0 cursor-pointer place-items-center bg-index-blue text-primary-foreground hover:bg-index-blue/90 focus-visible:outline-2 focus-visible:-outline-offset-4 sm:size-14"
          onClick={() => toggle("word")}>
          <PronunciationIcon className="size-6 sm:size-7" active={activeKey === "word"} />
        </button>
        {contextText && <button type="button" disabled={pending} aria-pressed={activeKey === "context"}
          className="flex min-h-11 cursor-pointer items-center gap-2 font-mono text-sm font-semibold text-index-blue underline-offset-4 hover:underline focus-visible:outline-2"
          onClick={() => toggle("context")}>
          <PronunciationIcon active={activeKey === "context"} />
          {copy.hearInContext}
        </button>}
      </div>
      {showContext && canMask(passage) && (
        <div dir="auto" lang={readingLanguage} className="mt-4 border-t border-border pt-3 font-serif text-[22px] leading-relaxed break-words">
          <BlankSentence slice={passage} label={copy.blank} cue={spoken?.cue} />
        </div>
      )}
    </div>
  );
}
