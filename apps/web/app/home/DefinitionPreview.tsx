"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";

import { splitAnnotationExample } from "@/lib/annotationExample";
import { InlineAnnotation } from "@/app/(protected)/documents/feature/components/Annotate/InlineAnnotation";
import { DefinitionPlayback } from "@/app/(protected)/documents/feature/components/Pronounce/DefinitionPlayback";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import type { ExcerptToken } from "./excerpt";
import { wordKey, type WordSelection } from "./Passage";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "./Home.module.css";

export function DefinitionPreview({ words, saved, onToggleWord, visible }: {
  words: ExcerptToken[];
  saved: WordSelection[];
  onToggleWord: (word: WordSelection) => void;
  visible: boolean;
}) {
  const m = useMessages();
  const [lookup, setLookup] = useState<{ token: ExcerptToken; anchor: HTMLButtonElement | null } | null>(() => {
    const token = words.find(item => item.word === "longe" && item.entry) ?? words.find(item => item.entry);
    return token ? { token, anchor: null } : null;
  });
  const passage = useRef<HTMLParagraphElement>(null);
  const definition = useRef<HTMLDivElement>(null);
  const focusCard = useRef(false);
  const token = lookup?.token;
  const resolveClip = useCallback((text: string) => {
    if (text === token?.word) return token.clip ?? undefined;
    const index = token?.entry?.usage.examples.findIndex(example => splitAnnotationExample(example.target).join("") === text);
    if (index !== undefined && index >= 0) return token?.exampleClips[index];
  }, [token]);
  const player = usePronunciation(resolveClip, 1);
  const { stop } = player;

  useEffect(() => { if (!visible) stop(); }, [visible, stop]);

  useEffect(() => {
    if (!focusCard.current) return;
    focusCard.current = false;
    definition.current?.querySelector<HTMLButtonElement>("[data-inline-annotation] button")?.focus({ preventScroll: true });
  }, [lookup]);

  // Follow the expansion inside the slide without moving the page-turn track.
  useEffect(() => {
    const card = definition.current;
    const slide = card?.closest<HTMLElement>(`.${styles.slide}`);
    if (!visible || !card || !slide) return;
    const resize = new ResizeObserver(() => {
      const open = card.querySelector('[data-usage-dropdown]:has(> [aria-expanded="true"])');
      if (!open) return;
      const bounds = slide.getBoundingClientRect();
      const panel = open.getBoundingClientRect();
      const delta = Math.min(panel.bottom - bounds.bottom + 8, panel.top - bounds.top);
      if (delta > 0) slide.scrollTop += delta;
    });
    resize.observe(card);
    return () => resize.disconnect();
  }, [visible, lookup]);

  function closeCard() {
    if (!visible) return;
    player.stop();
    (lookup?.anchor ?? passage.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"]'))?.focus({ preventScroll: true });
    setLookup(null);
  }

  const entry = lookup?.token.entry;
  const word = lookup && { language: "fr" as const, token: lookup.token };

  return <>
    <p className={`${styles.passage} ${styles.lookupPassage}`} lang="fr" dir="ltr" ref={passage}>
      {words.map(token => {
        const selected = lookup?.token.id === token.id;
        return <Fragment key={token.id}>{token.entry ? (
          <button type="button" data-highlighted={selected || undefined} aria-pressed={selected} onClick={event => {
            player.stop();
            focusCard.current = true;
            setLookup({ token, anchor: event.currentTarget });
          }}>{token.word}</button>
        ) : token.word}{token.space}</Fragment>;
      })}
    </p>
    {lookup && word && entry && <div className={styles.definition} ref={definition}>
      <DefinitionPlayback.Provider value={{ player, wordIndex: lookup.token.id }}>
        <InlineAnnotation compact collapseUsage key={`${wordKey(word)}-${visible}`} anchor={lookup.anchor} loading={false}
          defineData={entry.definition} explainData={entry.usage} tgtLang="fr" referenceLang="en"
          isBookmarked={saved.some(item => wordKey(item) === wordKey(word))}
          onToggleBookmark={() => onToggleWord(word)} onOpenChange={closeCard} />
      </DefinitionPlayback.Provider>
    </div>}
    {player.error && <p role="status" className={styles.audioError}>{m.reader.listen.unavailable}</p>}
  </>;
}
