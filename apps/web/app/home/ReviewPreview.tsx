"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import { useMessages } from "@/app/hooks/useMessages";
import { BookOpenCheck, Sparkle } from "lucide-react";
import { getLangLabel } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { DictationInput } from "@/app/(protected)/vocabulary/feature/components/DictationInput";
import { ReviewAnswer } from "@/app/(protected)/vocabulary/feature/components/ReviewAnswer";
import { BlankSentence } from "@/app/(protected)/vocabulary/feature/components/BlankSentence";
import { HighlightedTokenSlice } from "@/app/(protected)/library/feature/components/GlossaryItemCard/HighlightedTokenSlice";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { PronunciationIcon } from "@/app/(protected)/documents/feature/components/Pronounce/PronunciationIcon";
import type { ReviewWord } from "./reviewWords";

import styles from "./Home.module.css";

function ReviewPassage({ word, reference = false, blank = false }: {
  word: ReviewWord; reference?: boolean; blank?: boolean;
}) {
  const m = useMessages();
  const lang = reference ? "en" : word.language;
  const colors = LANG_COLOR_BY_CODE[lang];
  return <blockquote className={`${reference ? styles.referencePassage : styles.reviewContext} ${colors.border}`}>
    <p className={`font-mono text-xs uppercase tracking-wide ${colors.text}`}>{getLangLabel(lang, m.langs)}</p>
    <div dir="ltr" lang={lang}>
      {blank ? <BlankSentence slice={word.prompt} label={m.vocabulary.review.blank} /> :
        <HighlightedTokenSlice slice={reference ? word.reference : word.prompt} className="leading-snug" highlightClassName={colors.highlight} />}
    </div>
  </blockquote>;
}

export function ReviewPreview({ words, visible }: { words: ReviewWord[]; visible: boolean }) {
  const m = useMessages();
  const copy = m.vocabulary.review;
  const [queue, setQueue] = useState(words);
  const [revealed, setRevealed] = useState(false);
  const [requeued, setRequeued] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const answerRef = useRef<HTMLElement>(null);
  const focusNext = useRef(false);
  const letters = useUserPreferences().uiLang === "ar" ? "أبجد" : "ABCD";
  const card = useRef<HTMLElement>(null);
  const exitLayer = useRef<HTMLDivElement>(null);
  const current = queue[0];
  const listening = current?.mode === "listeningRecall";
  const blank = current?.mode === "fillBlank";
  const title = listening ? copy.listeningPrompt : blank ? copy.blankPrompt : copy.prompt;
  const contextClip = current && "contextClip" in current ? current.contextClip : undefined;
  const contextText = contextClip && current.prompt.words.map((word, i) => word + current.prompt.spaces[i]).join("");
  const { play, stop, activeKey, error } = usePronunciation(text =>
    text === contextText ? contextClip : current?.clip ?? undefined, 1);
  useEffect(() => { if (!visible) stop(); }, [visible, stop]);
  const audioLabel = activeKey === "word" ? m.reader.annotationCard.stopPronunciation :
    listening && !revealed ? m.reader.listen.toggle : m.reader.annotationCard.pronounceWord;
  const audioButton = current && <button type="button" title={audioLabel} aria-label={audioLabel}
    aria-pressed={activeKey === "word"} className={revealed ? styles.wordAudio : styles.listenAudio}
    onClick={() => activeKey === "word" ? stop() : void play(current.form, current.language, undefined, "word")}>
    <PronunciationIcon active={activeKey === "word"} className={revealed ? "size-5" : "size-7"} />
  </button>;
  const reviewed = words.length - queue.length;

  const completionIcon = useRef<HTMLDivElement>(null);
  const complete = queue.length === 0;
  useLayoutEffect(() => {
    // Animate the live icon once per finished queue. Page-turn clones stay still.
    const icon = completionIcon.current;
    if (!complete || !icon || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const animation = icon.animate([
      { opacity: 0, transform: "scale(.75)" },
      { opacity: 1, transform: "scale(1.05)", offset: .7 },
      { opacity: 1, transform: "scale(1)" },
    ], { duration: 380, easing: "ease-out" });
    return () => animation.cancel();
  }, [complete]);

  const promptHeight = useRef(0);
  useLayoutEffect(() => {
    const el = card.current;
    if (!el || !revealed || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const animation = el.animate([{ height: `${promptHeight.current}px` }, { height: `${el.offsetHeight}px` }],
      { duration: 200, easing: "ease-out" });
    return () => animation.cancel();
  }, [revealed]);

  useLayoutEffect(() => {
    if (!focusNext.current) return;
    focusNext.current = false;
    const target = revealed ? answerRef.current : card.current?.querySelector("button");
    target?.focus({ preventScroll: true });
  }, [revealed, current]);

  function reveal(answer: string | null) {
    stop();
    promptHeight.current = card.current?.offsetHeight ?? 0;
    focusNext.current = true;
    setSelected(answer);
    setRevealed(true);
  }

  function rate(again: boolean) {
    const layer = exitLayer.current;
    if (layer?.childElementCount) return;
    if (card.current && layer && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const outgoing = card.current.cloneNode(true) as HTMLElement;
      layer.append(outgoing);
      const direction = (again ? -1 : 1) * (card.current?.matches(":dir(rtl)") ? -1 : 1);
      const animation = outgoing.animate([
        { transform: "none", opacity: 1 },
        { transform: `translate(${direction * 28}%, -3%) rotate(${direction * 8}deg)`, opacity: .8, offset: .45 },
        { transform: `translate(${direction * 115}%, -13%) rotate(${direction * 17}deg)`, opacity: 0 },
      ], { duration: 260, easing: "ease-in-out", fill: "both" });
      void animation.finished.then(() => outgoing.remove(), () => outgoing.remove());
    }
    setQueue(remaining => again ? [...remaining.slice(1), remaining[0]] : remaining.slice(1));
    setRequeued(again);
    setRevealed(false);
    stop();
    setDraft("");
    setSelected(null);
    focusNext.current = true;
  }

  return <div className={styles.reviewStack}>
    <article ref={card} className={styles.reviewCard} data-stacked={queue.length > 1}>
      {current ? <header>
        <span>{copy[current.mode]}</span>
        <span aria-live="polite">{requeued && !revealed && `${copy.requeued} · `}{reviewed + 1} / {words.length}</span>
        <h3>{title}</h3>
        <progress aria-label={copy.progress} value={reviewed} max={words.length} />
      </header> : <div className={styles.reviewComplete} role="status">
        <div ref={completionIcon} className={styles.completionIcon} aria-hidden="true">
          <BookOpenCheck size={32} strokeWidth={1.6} />
          <Sparkle size={16} fill="currentColor" />
          <Sparkle size={11} fill="currentColor" />
        </div>
        <h3>{copy.complete}</h3>
        <div className={styles.completedCount}>
          <progress aria-label={copy.progress} value={reviewed} max={words.length} />
          <span dir="ltr">{reviewed} / {words.length}</span>
        </div>
      </div>}
      {current && <div key={revealed ? "answer" : current.form} className={styles.reviewBody} data-revealed={revealed}>
        {revealed && <ReviewAnswer compact revealed mode={current.mode} answerRef={answerRef}
          selected={selected} answerKey={current.answerKey} expression={current.form} word={current.form}
          lemma={current.lemma} gloss={current.gloss} explanation={current.explanation}
          readingLanguage={current.language} referenceLanguage="en" pronunciation={audioButton} />}
        {blank && !revealed && <blockquote className={LANG_COLOR_BY_CODE.en.border}>
          <p className={`font-mono text-xs uppercase tracking-wide ${LANG_COLOR_BY_CODE.en.text}`}>{getLangLabel("en", m.langs)}</p>
          <strong lang="en" dir="ltr">{current.gloss}</strong>
        </blockquote>}
        {listening && !revealed ? <form id="preview-dictation" className="space-y-3" onSubmit={event => {
          event.preventDefault();
          if (draft.trim()) reveal(draft.trim());
        }}>
          <div className={`space-y-1 border-s-2 ps-3 ${LANG_COLOR_BY_CODE[current.language].border}`}>
            <p className={`font-mono text-xs uppercase tracking-wide ${LANG_COLOR_BY_CODE[current.language].text}`}>{getLangLabel(current.language, m.langs)}</p>
            <div className="flex items-center gap-3">
              {audioButton}
              {contextText && <button type="button" className={styles.contextAudio} aria-pressed={activeKey === "context"}
                onClick={() => activeKey === "context" ? stop() : void play(contextText, current.language, undefined, "context")}>
                <PronunciationIcon active={activeKey === "context"} />
                {copy.hearInContext}
              </button>}
            </div>
          </div>
          <DictationInput language={current.language} label={copy.listeningPrompt} value={draft} onChange={setDraft} />
        </form> : <ReviewPassage word={current} blank={blank && !revealed} />}
        {revealed && <ReviewPassage word={current} reference />}
        {!revealed && !listening && <div className={styles.choices} lang={blank ? current.language : "en"}>
          {current.answers.map((answer, index) => <button key={answer} type="button" onClick={() => reveal(answer)}>
            <span aria-hidden className="font-mono text-sm text-index-blue">{letters[index]}</span>
            <bdi>{answer}</bdi>
          </button>)}
        </div>}
        {error && <p role="status" className={styles.audioError}>{m.reader.listen.unavailable}</p>}
      </div>}
      {(!current || revealed || listening) && <footer>
        {!current ? <button type="button" className={styles.reviewPrimary} onClick={() => {
          focusNext.current = true;
          setQueue(words);
          setRequeued(false);
        }}>{m.home.practiceAgain}</button> : revealed ? <>
          <button type="button" onClick={() => rate(true)}>{copy.again}</button>
          <button type="button" className={styles.reviewPrimary} onClick={() => rate(false)}>{copy.gotIt}</button>
        </> : <>
          <button type="button" onClick={() => reveal(null)}>{copy.showAnswer}</button>
          <button type="submit" form="preview-dictation" disabled={!draft.trim()} className={styles.reviewPrimary}>{copy.checkAnswer}</button>
        </>}
      </footer>}
    </article>
    <div ref={exitLayer} className={styles.reviewExit} inert aria-hidden="true" />
  </div>;
}
