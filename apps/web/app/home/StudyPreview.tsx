"use client";

import { useMessages } from "@/app/hooks/useMessages";
import { Fragment, useId, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { ArrowLeftRight, ChevronLeft, ChevronRight, MoveVertical } from "lucide-react";

import { ReviewPreview } from "./ReviewPreview";
import { DefinitionPreview } from "./DefinitionPreview";
import { Passage, wordKey, type WordSelection } from "./Passage";
import type { ExcerptToken, OpeningPassage, PassageToken } from "./excerpt";
import { ImportPreview } from "./ImportPreview";
import styles from "./Home.module.css";
import preview from "./PreviewColors.module.css";
import { previewWheelMedia, usePreviewNavigation } from "./usePreviewNavigation";

const touchMedia = "(hover: none), (pointer: coarse)";
function subscribeTouch(update: () => void) {
  const media = window.matchMedia(touchMedia);
  media.addEventListener("change", update);
  return () => media.removeEventListener("change", update);
}
const usesTouch = () => window.matchMedia(touchMedia).matches;

function highlightedSentence(tokens: PassageToken[], selected: number[]) {
  return tokens.map(token => <Fragment key={token.id}>
    {selected.includes(token.id) ? <mark>{token.word}</mark> : token.word}{token.space}
  </Fragment>);
}

export function StudyPreview({ excerpt, opening }: {
  excerpt: { fr: ExcerptToken[]; en: PassageToken[] };
  opening: OpeningPassage;
}) {
  const m = useMessages();
  const h = m.home;
  const touch = useSyncExternalStore(subscribeTouch, usesTouch, () => false);
  const pages = [
    {
      title: h.readTitle, emphasis: h.readEmphasis, label: h.readLabel,
      hint: touch ? h.tapHint : h.hoverHint,
    },
    {
      title: h.defineTitle, emphasis: h.defineEmphasis, label: h.definitions,
      hint: h.defineHint,
    },
    {
      title: h.rememberTitle, emphasis: h.rememberEmphasis, label: m.library.glossary,
      hint: h.reviewHint,
    },
    {
      title: h.importTitle, emphasis: h.importEmphasis, label: h.imports,
      hint: h.importHint,
    },
  ] as const;
  const position = (label: string, index: number) => h.position.replace("{label}", label)
    .replace("{index}", String(index + 1)).replace("{total}", String(pages.length));
  const { page, pagerPage, goTo, frame, pane, foldLayer, scrollTrack } = usePreviewNavigation(pages.length);
  const destinations = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const row = destinations.current;
    const active = row?.querySelector<HTMLElement>("button[aria-current] span");
    if (!row || !active) return;

    const alignUnderline = () => {
      const rect = active.getBoundingClientRect();
      if (!rect.width) return;
      row.style.setProperty("--underline-x", `${rect.left - row.getBoundingClientRect().left}px`);
      row.style.setProperty("--underline-width", `${rect.width}px`);
    };
    alignUnderline();
    const resize = new ResizeObserver(alignUnderline);
    resize.observe(row);
    // Earlier labels can shift the active label when fonts finish loading.
    row.querySelectorAll("button").forEach(button => resize.observe(button));
    return () => resize.disconnect();
  }, [pagerPage, h]);

  const gestureStart = useRef<{ x: number; y: number } | null>(null);
  const stageId = useId();
  const titleId = useId();
  const [saved, setSaved] = useState<WordSelection[]>([]);
  // Demo words use the same recorded audio and explanations as starred words.
  const reviewSelection = !saved.length
    ? excerpt.fr.filter(t => t.entry && ["sentier", "rivière", "pins"].includes(t.word))
      .map(token => ({ language: "fr" as const, token }))
    : saved;
  const reviewWords = reviewSelection.map(({ language, token }) => {
    // Keep starred words in their original context. Vary the practice prompts
    // only for the built-in set, retaining each word's recorded pronunciation.
    const word = { language, form: token.word, gloss: token.entry!.definition.gloss, clip: token.clip };
    if (!saved.length && token.word === "sentier") return {
      ...word,
      prompt: <>Le <mark>sentier</mark> traverse la forêt.</>,
      reference: <>The <mark>trail</mark> crosses the forest.</>,
      explanation: "A **sentier** is a narrow path, usually made for walking.",
    };
    if (!saved.length && token.word === "rivière") return {
      ...word,
      prompt: <>Nous avons traversé la <mark>rivière</mark> sur un vieux pont de bois.</>,
      reference: <>We crossed the <mark>river</mark> on an old wooden bridge.</>,
      explanation: "The phrase **traverser la rivière** means to cross the river.",
    };
    return {
      ...word,
      explanation: token.entry!.usage.explanation,
      prompt: highlightedSentence(excerpt[language], [token.id]),
      reference: highlightedSentence(excerpt.en, token.links),
    };
  });

  function toggle(word: WordSelection) {
    const key = wordKey(word);
    setSaved(previous => previous.some(item => wordKey(item) === key)
      ? previous.filter(item => wordKey(item) !== key) : [word, ...previous]);
  }

  const previous = pages[pagerPage - 1];
  const next = pages[pagerPage + 1];
  const { label } = pages[page];
  return <section className={`${styles.preview} ${preview.colors}`} aria-label={h.examples}>
    <div className={styles.pager} role="group" aria-label={h.navigation}>
      <button type="button" className={styles.step} aria-disabled={!previous} aria-controls={stageId}
        aria-label={previous ? `${h.previous}, ${previous.label}` : h.previous} onClick={() => goTo(pagerPage - 1)}>
        <ChevronLeft size={15} aria-hidden="true" />
      </button>
      <div ref={destinations} className={styles.destinations}>
        {pages.map(({ label }, index) =>
          <button key={index} type="button" aria-controls={stageId}
            aria-label={position(label, index)} aria-current={index === pagerPage ? "step" : undefined}
            title={label} onClick={() => goTo(index)}>
            <span>{label}</span>
          </button>
        )}
      </div>
      <button type="button" className={styles.step} aria-disabled={!next} aria-controls={stageId}
        aria-label={next ? `${h.next}, ${next.label}` : h.next} onClick={() => goTo(pagerPage + 1)}>
        <ChevronRight size={15} aria-hidden="true" />
      </button>
    </div>
    <div className={styles.previewFrame} ref={frame}>
      {pages.map(({ title, emphasis }, index) => <header key={index} className={styles.previewHeader}
        data-preview-header={index} hidden={index !== page}>
        <h2 id={`${titleId}-${index}`}>{title} <em>{emphasis}</em></h2>
      </header>)}
      <div className={styles.scrollTrack} ref={scrollTrack}>
        <div className={styles.paneViewport}>
          <div id={stageId} className={styles.pane} ref={pane} role="region" aria-labelledby={`${titleId}-${page}`} tabIndex={-1}
            onTouchStart={event => {
              const touch = event.touches[0];
              gestureStart.current = event.touches.length === 1 ? { x: touch.clientX, y: touch.clientY } : null;
            }}
            onTouchCancel={() => { gestureStart.current = null; }}
            onTouchEnd={event => {
              const start = gestureStart.current;
              gestureStart.current = null;
              if (!start || window.matchMedia(previewWheelMedia).matches) return;
              const { clientX, clientY } = event.changedTouches[0];
              const dx = clientX - start.x;
              if (Math.abs(dx) > 55 && Math.abs(dx) > 2 * Math.abs(clientY - start.y)) {
                goTo(page + (dx < 0 ? 1 : -1));
              }
            }}>
            {pages.map(({ hint }, index) => <div key={index} className={styles.slide}
              data-active={index === page} inert={index !== page} aria-hidden={index !== page || undefined}>
              <div className={`${styles.instruction} type-ui-instruction`}>
                <p>{hint}</p>
              </div>
              <div className={styles.scene}>
                {index === 0 && <Passage touch={touch} excerpt={opening} visible={page === 0} />}
                {index === 1 && <>
                  <DefinitionPreview words={excerpt.fr} saved={saved} onToggleWord={toggle} visible={page === 1} />
                  <div className={styles.savedNotice}>
                    <p role="status">{saved.length > 0 && (saved.length === 1 ? m.vocabulary.oneWord : m.vocabulary.manyWords).replace("{count}", String(saved.length))}</p>
                    {saved.length > 0 && <button type="button" className="type-ui-action" onClick={() => goTo(2)}>{h.practiceSaved} <ChevronRight size={15} aria-hidden="true" /></button>}
                  </div>
                </>}
                {index === 2 && <ReviewPreview visible={page === 2} key={saved.map(wordKey).join(",")} words={reviewWords} />}
                {index === 3 && <ImportPreview />}
              </div>
            </div>)}
          </div>
        </div>
      </div>
      <footer className={styles.previewFooter}>
        <p className={styles.scrollHint}><MoveVertical size={14} aria-hidden="true" /> {h.scroll}</p>
        <p className={styles.swipeHint}><ArrowLeftRight size={14} aria-hidden="true" /> {h.swipe}</p>
      </footer>
    </div>
    <div className={styles.foldLayer} ref={foldLayer} inert aria-hidden="true" />
    <span className="sr-only" role="status">{position(label, page)}</span>
  </section>;
}
