"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { splitAnnotationExample } from "@/lib/annotationExample";
import { readerFonts } from "@/lib/reader-font";
import type { TokenBlock } from "@/app/(protected)/documents/feature/types/pageTranslation";
import { DictionaryCard, type DictionaryPage } from "@/app/(protected)/documents/feature/components/Annotate/DictionaryCard";
import { DefinitionPlayback } from "@/app/(protected)/documents/feature/components/Pronounce/DefinitionPlayback";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import type { ExcerptToken, PassageToken } from "./excerpt";
import { wordKey, type WordSelection } from "./Passage";
import { useMessages } from "@/app/hooks/useMessages";
import { definitionSelectionClass } from "@/lib/appearance";
import styles from "./Home.module.css";

// The sample is a single sentence. Keep the frozen token IDs and links from the reader.
function block(tokens: PassageToken[]): TokenBlock {
  const ids = tokens.map(t => t.id);
  return {
    words: tokens.map(t => t.word), spaces: tokens.map(t => t.space),
    sentIds: tokens.map(() => 0), parIds: tokens.map(() => 0),
    sentToParIds: { 0: 0 }, sentToWordIds: { 0: ids },
    parToSentIds: { 0: [0] }, parToWordIds: { 0: ids },
  };
}

function dictionary(words: ExcerptToken[]): DictionaryPage {
  const entries: DictionaryPage = { words: {}, groups: {} };
  for (const { id, entry } of words) {
    if (!entry) continue;
    const { ipaForm, lemma, posLemma, gloss, senseKey } = entry.definition;
    entries.words[id] = {
      ipa: ipaForm.replace(/^\/|\/$/g, ""), visible: 1,
      meanings: [{ id: senseKey ?? String(id), lemma, pos: posLemma, gloss, gloss_lang: "en" }],
    };
  }
  return entries;
}

export function DefinitionPreview({ words, translation, saved, onToggleWord, visible }: {
  words: ExcerptToken[];
  translation: PassageToken[];
  saved: WordSelection[];
  onToggleWord: (word: WordSelection) => void;
  visible: boolean;
}) {
  const m = useMessages();
  const alignment = useMemo(() => ({
    src: block(translation), tgt: block(words),
    align: { srcToTgt: translation.map(t => t.links), tgtToSrc: words.map(t => t.links) },
  }), [words, translation]);
  const entries = useMemo(() => dictionary(words), [words]);
  const [explained, setExplained] = useState(false);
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

  // Reveal the explanation within the preview without scrolling the homepage.
  useEffect(() => {
    const card = definition.current;
    const slide = card?.closest<HTMLElement>(`.${styles.slide}`);
    if (!explained || !card || !slide) return;
    const panel = card.querySelector("[data-inline-annotation] > :last-child");
    if (!panel) return;
    const bounds = slide.getBoundingClientRect();
    const details = panel.getBoundingClientRect();
    slide.scrollTop += Math.max(0, Math.min(details.bottom - bounds.bottom + 8, details.top - bounds.top));
  }, [explained]);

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
          <button type="button" className={selected ? definitionSelectionClass : undefined} aria-pressed={selected} onClick={event => {
            player.stop();
            setExplained(false);
            focusCard.current = true;
            setLookup({ token, anchor: event.currentTarget });
          }}>{token.word}</button>
        ) : token.word}{token.space}</Fragment>;
      })}
    </p>
    {lookup && word && entry && <div className={styles.definition} ref={definition}>
      <DefinitionPlayback.Provider value={{ player, wordIndex: lookup.token.id }}>
        <DictionaryCard key={wordKey(word)} alignment={alignment} swapped={false} index={lookup.token.id}
          entries={entries} reading="fr" reference="en" readingFontClass={readerFonts.lora.className}
          definition={explained ? entry.definition : null} usage={explained ? entry.usage : null}
          busy={false} onExplain={() => setExplained(true)}
          saved={saved.some(item => wordKey(item) === wordKey(word))}
          onToggleBookmark={() => onToggleWord(word)} onClose={closeCard} />
      </DefinitionPlayback.Provider>
    </div>}
    {player.error && <p role="status" className={styles.audioError}>{m.reader.listen.unavailable}</p>}
  </>;
}
