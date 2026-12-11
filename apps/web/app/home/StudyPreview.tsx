"use client";

import { Fragment, useId, useRef, useState, type CSSProperties } from "react";
import { ArrowDown, ArrowLeftRight, ChevronLeft, ChevronRight, Mouse, MousePointerClick, Star, Upload } from "lucide-react";

import { ReviewPreview } from "./ReviewPreview";
import { DefinitionPreview } from "./DefinitionPreview";
import { Passage, wordKey, type WordSelection } from "./Passage";
import type { ExcerptToken, OpeningPassage, PassageToken } from "./excerpt";
import { ImportPreview } from "./ImportPreview";
import styles from "./Home.module.css";
import { previewWheelMedia, usePreviewNavigation } from "./usePreviewNavigation";

function highlightedSentence(tokens: PassageToken[], selected: number[]) {
  return tokens.map(token => <Fragment key={token.id}>
    {selected.includes(token.id) ? <mark>{token.word}</mark> : token.word}{token.space}
  </Fragment>);
}

const pages = [
  {
    title: "Read", emphasis: "side by side.", label: "Read",
    instructions: [
      { icon: Mouse, text: "Hover to see matching words." },
      { icon: MousePointerClick, text: "Click to hear French. Blur English to test yourself." },
    ],
  },
  {
    title: "Find meaning", emphasis: "in context.", label: "Definitions",
    instructions: [{ icon: MousePointerClick, text: "Select a word to look it up. Click the star to save it." }],
  },
  {
    title: "Remember", emphasis: "what you read.", label: "Vocabulary",
    instructions: [{ icon: Star, text: "Review your saved vocabulary in context." }],
  },
  {
    title: "Bring", emphasis: "your own text.", label: "Imports",
    instructions: [{ icon: Upload, text: "Three ways to start a bilingual reading." }],
  },
] as const;

export function StudyPreview({ excerpt, opening }: {
  excerpt: { fr: ExcerptToken[]; en: PassageToken[] };
  opening: OpeningPassage;
}) {
  const { page, goTo, frame, pane, foldLayer, scrollTrack, dots } = usePreviewNavigation(pages.length);
  const gestureStart = useRef<{ x: number; y: number } | null>(null);
  const stageId = useId();
  const titleId = useId();
  const [saved, setSaved] = useState<WordSelection[]>([]);
  const reviewWords = saved.map(({ language, token }) => ({
    language, form: token.word, gloss: token.entry!.definition.gloss,
    prompt: highlightedSentence(excerpt[language], [token.id]),
    reference: highlightedSentence(excerpt.en, token.links),
  }));

  function toggle(word: WordSelection) {
    const key = wordKey(word);
    setSaved(previous => previous.some(item => wordKey(item) === key)
      ? previous.filter(item => wordKey(item) !== key) : [word, ...previous]);
  }

  const previous = pages[page - 1];
  const next = pages[page + 1];
  const { label } = pages[page];
  return <section className={styles.preview} aria-label="Reading examples">
    <div className={styles.pager} role="group" aria-label="Example navigation">
      <button type="button" className={styles.step} aria-disabled={!previous} aria-controls={stageId}
        aria-label={previous ? `Previous example, ${previous.label}` : "Previous example"} onClick={() => goTo(page - 1)}>
        <ChevronLeft size={15} aria-hidden="true" />
      </button>
      <div className={styles.dots} ref={dots}>
        {pages.map(({ label }, index) =>
          <button key={label} type="button" aria-controls={stageId} style={{ "--dot-index": index } as CSSProperties}
            aria-label={`${label}, example ${index + 1} of ${pages.length}`} aria-current={index === page ? "step" : undefined}
            title={label} onClick={() => goTo(index)} />
        )}
      </div>
      <button type="button" className={styles.step} aria-disabled={!next} aria-controls={stageId}
        aria-label={next ? `Next example, ${next.label}` : "Next example"} onClick={() => goTo(page + 1)}>
        <ChevronRight size={15} aria-hidden="true" />
      </button>
    </div>
    <div className={styles.previewFrame} ref={frame}>
      {pages.map(({ title, emphasis, label }, index) => <header key={label} className={styles.previewHeader}
        data-preview-header={index} hidden={index !== page}>
        <span className={styles.previewNumber} aria-hidden="true">
          {String(index + 1).padStart(2, "0")}
        </span>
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
            {pages.map(({ label, instructions }, index) => <div key={label} className={styles.slide}
              data-active={index === page} inert={index !== page} aria-hidden={index !== page || undefined}>
              <div className={`${styles.instruction} type-ui-instruction`}>
                {instructions.map(({ icon: Icon, text }) => <p key={text}>
                  <Icon size={15} aria-hidden="true" />
                  <span>{text}</span>
                </p>)}
              </div>
              <div className={styles.scene}>
                {index === 0 && <Passage excerpt={opening} visible={page === 0} />}
                {index === 1 && <>
                  <DefinitionPreview words={excerpt.fr} saved={saved} onToggleWord={toggle} visible={page === 1} />
                  <div className={styles.savedNotice}>
                    <p role="status">{saved.length > 0 && `${saved.length} ${saved.length === 1 ? "word" : "words"} saved`}</p>
                    {saved.length > 0 && <button type="button" className="type-ui-action" onClick={() => goTo(2)}>Practice saved words <ChevronRight size={15} aria-hidden="true" /></button>}
                  </div>
                </>}
                {index === 2 && <ReviewPreview key={saved.map(wordKey).join(",")} savedWords={reviewWords} />}
                {index === 3 && <ImportPreview />}
              </div>
            </div>)}
          </div>
        </div>
      </div>
      <footer className={styles.previewFooter}>
        <p className={styles.scrollHint}><ArrowDown size={14} aria-hidden="true" /> Scroll to explore</p>
        <p className={styles.swipeHint}><ArrowLeftRight size={14} aria-hidden="true" /> Swipe to explore</p>
      </footer>
    </div>
    <div className={styles.foldLayer} ref={foldLayer} inert aria-hidden="true" />
    <span className="sr-only" role="status">{label}, example {page + 1} of {pages.length}</span>
  </section>;
}
