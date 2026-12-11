"use client";

import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import { useMessages } from "@/app/hooks/useMessages";
import type { Language } from "./excerpt";

import styles from "./Home.module.css";

export type ReviewWord = {
  form: string;
  language: Language;
  gloss: string;
  prompt: ReactNode;
  reference: ReactNode;
};

const samples: ReviewWord[] = [
  {
    form: "buée", language: "fr", gloss: "condensation",
    prompt: <>La <mark>buée</mark> couvre la vitre du bus.</>,
    reference: <><mark>Condensation</mark> covers the bus window.</>,
  },
  {
    form: "grince", language: "fr", gloss: "creaks",
    prompt: <>La porte <mark>grince</mark> chaque fois que le chat la pousse.</>,
    reference: <>The door <mark>creaks</mark> every time the cat pushes it.</>,
  },
  {
    form: "tiède", language: "fr", gloss: "lukewarm",
    prompt: <>Mon café est déjà <mark>tiède</mark>.</>,
    reference: <>My coffee is already <mark>lukewarm</mark>.</>,
  },
];

export function ReviewPreview({ savedWords }: { savedWords: ReviewWord[] }) {
  const words = savedWords.length ? savedWords : samples;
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
      const direction = again ? -1 : 1;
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
      <header>
        <h3>{current ? copy.prompt : copy.complete}</h3>
        <span aria-live="polite">{requeued && !revealed && current && `${copy.requeued} · `}{Math.min(reviewed + 1, words.length)} / {words.length}</span>
        <progress aria-label={copy.progress} value={reviewed} max={words.length} />
      </header>
      <div className={styles.reviewBody} data-revealed={revealed} aria-live="polite" aria-atomic="true">
        {current ? <>
          {revealed && <div className={styles.meaning}>
            <p lang={current.language}>{current.form}</p>
            <strong lang="en">{current.gloss}</strong>
          </div>}
          <blockquote className={`${styles.reviewContext} ${LANG_COLOR_BY_CODE[current.language].border}`} lang={current.language}>{current.prompt}</blockquote>
          {revealed && <blockquote className={styles.referencePassage} lang="en">{current.reference}</blockquote>}
        </> : <p>{(words.length === 1 ? copy.reviewedOne : copy.reviewedMany).replace("{count}", String(words.length))}</p>}
      </div>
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
