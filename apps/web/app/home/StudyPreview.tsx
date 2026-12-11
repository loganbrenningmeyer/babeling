"use client";

import { useMessages } from "@/app/hooks/useMessages";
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

export function StudyPreview({ excerpt, opening }: {
  excerpt: { fr: ExcerptToken[]; en: PassageToken[] };
  opening: OpeningPassage;
}) {
  const m = useMessages();
  const h = m.home;
  const pages = [
    {
      title: h.readTitle, emphasis: h.readEmphasis, label: h.readLabel,
      instructions: [
        { icon: Mouse, text: h.hoverHint },
        { icon: MousePointerClick, text: h.listenHint },
      ],
    },
    {
      title: h.defineTitle, emphasis: h.defineEmphasis, label: h.definitions,
      instructions: [{ icon: MousePointerClick, text: h.defineHint }],
    },
    {
      title: h.rememberTitle, emphasis: h.rememberEmphasis, label: m.library.glossary,
      instructions: [{ icon: Star, text: h.reviewHint }],
    },
    {
      title: h.importTitle, emphasis: h.importEmphasis, label: h.imports,
      instructions: [{ icon: Upload, text: h.importHint }],
    },
  ] as const;
  const position = (label: string, index: number) => h.position.replace("{label}", label)
    .replace("{index}", String(index + 1)).replace("{total}", String(pages.length));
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
  return <section className={styles.preview} aria-label={h.examples}>
    <div className={styles.pager} role="group" aria-label={h.navigation}>
      <button type="button" className={styles.step} aria-disabled={!previous} aria-controls={stageId}
        aria-label={previous ? `${h.previous}, ${previous.label}` : h.previous} onClick={() => goTo(page - 1)}>
        <ChevronLeft size={15} aria-hidden="true" />
      </button>
      <div className={styles.dots} ref={dots}>
        {pages.map(({ label }, index) =>
          <button key={index} type="button" aria-controls={stageId} style={{ "--dot-index": index } as CSSProperties}
            aria-label={position(label, index)} aria-current={index === page ? "step" : undefined}
            title={label} onClick={() => goTo(index)} />
        )}
      </div>
      <button type="button" className={styles.step} aria-disabled={!next} aria-controls={stageId}
        aria-label={next ? `${h.next}, ${next.label}` : h.next} onClick={() => goTo(page + 1)}>
        <ChevronRight size={15} aria-hidden="true" />
      </button>
    </div>
    <div className={styles.previewFrame} ref={frame}>
      {pages.map(({ title, emphasis }, index) => <header key={index} className={styles.previewHeader}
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
            {pages.map(({ instructions }, index) => <div key={index} className={styles.slide}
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
                    <p role="status">{saved.length > 0 && (saved.length === 1 ? m.vocabulary.oneWord : m.vocabulary.manyWords).replace("{count}", String(saved.length))}</p>
                    {saved.length > 0 && <button type="button" className="type-ui-action" onClick={() => goTo(2)}>{h.practiceSaved} <ChevronRight size={15} aria-hidden="true" /></button>}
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
        <p className={styles.scrollHint}><ArrowDown size={14} aria-hidden="true" /> {h.scroll}</p>
        <p className={styles.swipeHint}><ArrowLeftRight size={14} aria-hidden="true" /> {h.swipe}</p>
      </footer>
    </div>
    <div className={styles.foldLayer} ref={foldLayer} inert aria-hidden="true" />
    <span className="sr-only" role="status">{position(label, page)}</span>
  </section>;
}
