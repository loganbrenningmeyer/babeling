"use client";

import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import { useMessages } from "@/app/hooks/useMessages";
import { BookOpenCheck, Sparkle } from "lucide-react";
import ReactMarkdown from "react-markdown";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { PronunciationIcon } from "@/app/(protected)/documents/feature/components/Pronounce/PronunciationIcon";
import type { ExcerptToken, Language } from "./excerpt";

import styles from "./Home.module.css";

export type ReviewWord = {
  form: string;
  language: Language;
  gloss: string;
  explanation: string;
  clip: ExcerptToken["clip"];
  prompt: ReactNode;
  reference: ReactNode;
};

function ReviewAnswer({ word, visible }: { word: ReviewWord; visible: boolean }) {
  const m = useMessages();
  const { play, stop, activeKey, error } = usePronunciation(() => word.clip ?? undefined, 1);
  useEffect(() => { if (!visible) stop(); }, [visible, stop]);
  const labels = m.reader.annotationCard;
  const label = activeKey ? labels.stopPronunciation : labels.pronounceWord;
  return <div className={styles.meaning}>
    <div className={styles.reviewWord}>
      <span dir="ltr" lang={word.language}>{word.form}</span>
      <button type="button" title={label} aria-label={label} aria-pressed={!!activeKey}
        onClick={() => activeKey ? stop() : void play(word.form, word.language, undefined, "word")}>
        <PronunciationIcon active={!!activeKey} />
      </button>
    </div>
    <strong dir="ltr" lang="en">{word.gloss}</strong>
    <div className={styles.reviewExplanation} dir="ltr" lang="en"><ReactMarkdown>{word.explanation}</ReactMarkdown></div>
    {error && <span role="status" className={styles.audioError}>{m.reader.listen.unavailable}</span>}
  </div>;
}

export function ReviewPreview({ words, visible }: { words: ReviewWord[]; visible: boolean }) {
  const m = useMessages();
  const copy = m.vocabulary.review;
  const [queue, setQueue] = useState(words);
  const [revealed, setRevealed] = useState(false);
  const [requeued, setRequeued] = useState(false);
  const primaryAction = useRef<HTMLButtonElement>(null);
  const card = useRef<HTMLElement>(null);
  const exitLayer = useRef<HTMLDivElement>(null);
  const current = queue[0];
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
    primaryAction.current?.focus({ preventScroll: true });
  }

  return <div className={styles.reviewStack}>
    <article ref={card} className={styles.reviewCard} data-stacked={queue.length > 1}>
      {current ? <header>
        <h3>{copy.prompt}</h3>
        <span aria-live="polite">{requeued && !revealed && `${copy.requeued} · `}{reviewed + 1} / {words.length}</span>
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
      {current && <div className={styles.reviewBody} data-revealed={revealed} aria-live="polite" aria-atomic="true">
        {revealed && <ReviewAnswer word={current} visible={visible} />}
        <blockquote className={`${styles.reviewContext} ${LANG_COLOR_BY_CODE[current.language].border}`} dir="ltr" lang={current.language}>{current.prompt}</blockquote>
        {revealed && <blockquote className={`${styles.referencePassage} ${LANG_COLOR_BY_CODE.en.border}`} dir="ltr" lang="en">{current.reference}</blockquote>}
      </div>}
      <footer>
        {current && revealed && <button type="button" onClick={() => rate(true)}>{copy.again}</button>}
        <button type="button" ref={primaryAction} className={styles.reviewPrimary} onClick={() => {
          if (!current) { setQueue(words); setRequeued(false); }
          else if (revealed) rate(false);
          else { promptHeight.current = card.current?.offsetHeight ?? 0; setRevealed(true); }
        }}>{!current ? m.home.practiceAgain : revealed ? copy.gotIt : copy.show}</button>
      </footer>
    </article>
    <div ref={exitLayer} className={styles.reviewExit} inert aria-hidden="true" />
  </div>;
}
