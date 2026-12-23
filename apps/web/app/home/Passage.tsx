"use client";

import { ChevronDown, Eye, EyeOff } from "lucide-react";
import { Fragment, useEffect, useState } from "react";
import Image from "next/image";

import { alignmentHighlightClass } from "@/lib/appearance";
import { buildClusters } from "@/lib/textClusters";
import { useSpokenPassage } from "@/app/(protected)/documents/feature/components/HoverText/useSpokenPassage";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { PronunciationIcon } from "@/app/(protected)/documents/feature/components/Pronounce/PronunciationIcon";
import readerStyles from "@/app/(protected)/documents/feature/components/Reader/ReaderLayout.module.css";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuRadioGroup, DropdownMenuRadioItem, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import type { ExcerptToken, Language, OpeningPassage, PassageToken } from "./excerpt";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "./Home.module.css";

export type WordSelection = { language: Language; token: ExcerptToken };
export const wordKey = ({ language, token }: { language: Language; token: PassageToken }) => `${language}-${token.id}`;

const alignedWord = `${alignmentHighlightClass} underline underline-offset-4`;
const spokenWord = `${LANG_COLOR_BY_CODE.fr.highlight} underline underline-offset-4 decoration-1 [text-decoration-skip-ink:none]`;

type ReadingSelection = { language: Language; token: PassageToken };

type Scope = "word" | "sentence";
const isWord = (token: PassageToken) => /\p{L}/u.test(token.word);
const sentenceText = (tokens: PassageToken[]) => tokens.map(t => t.word + t.space).join("").trim();

function ScopePicker({ action, value, onChange }: { action: "listen" | "blur"; value: Scope; onChange: (scope: Scope) => void }) {
  const h = useMessages().home;
  const label = action === "listen" ? h.listenScope : h.blurScope;

  return <span className={styles.scopePicker}>
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger type="button" className={styles.scopeTrigger} aria-label={`${label}, ${h[value]}`}>
        {h[value]}
        <ChevronDown size={12} aria-hidden="true" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className={styles.scopeMenu} aria-label={label}>
        <DropdownMenuRadioGroup value={value} onValueChange={scope => {
          if (scope === "word" || scope === "sentence") onChange(scope);
        }}>
          <DropdownMenuRadioItem value="word">{h.word}</DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="sentence">{h.sentence}</DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  </span>;
}

export function Passage({ excerpt, visible, touch }: { touch: boolean; excerpt: OpeningPassage; visible: boolean }) {
  const m = useMessages();
  const { spoken, observePassage } = useSpokenPassage();
  const french = excerpt.fr.flat();
  const sentences = excerpt.fr.map(sentenceText);
  const passageText = sentences.join(" ");
  const { play, stop, activeKey, error } = usePronunciation(text => {
    if (text === passageText) return excerpt.passageClip;
    return excerpt.wordClips[text] ?? excerpt.sentenceClips[sentences.indexOf(text)];
  }, 1);
  useEffect(() => { if (!visible) stop(); }, [visible, stop]);
  const [active, highlight] = useState<ReadingSelection | null>(() => {
    const token = french.find(t => t.word === "règle");
    return token ? { language: "fr", token } : null;
  });
  const [playScope, setPlayScope] = useState<Scope>("sentence");
  const [blurScope, setBlurScope] = useState<Scope>("sentence");
  const [blurred, setBlurred] = useState<Set<number>>(new Set());
  const englishWords = excerpt.en.flat().filter(isWord);
  const [tapped, setTapped] = useState<ReadingSelection | null>(null);
  // Blurring removes the highlight but keeps the eye button pointed at the same text.
  const selection = active ?? (touch ? tapped : null);
  const sentenceIndex = selection
    ? excerpt[selection.language].findIndex(sentence => sentence.some(t => t.id === selection.token.id))
    : -1;
  const selectedWords = (lang: Language, tokens: PassageToken[]) => tokens.filter(t =>
    selection?.language === lang ? selection.token.id === t.id : selection?.token.links.includes(t.id));

  // On touch, the text selects a match and the toolbar applies the chosen action.
  const frenchTarget = touch && playScope === "word" ? selectedWords("fr", french) : [];
  const englishTarget = !touch ? englishWords : blurScope === "word" ? selectedWords("en", englishWords)
    : sentenceIndex < 0 ? englishWords : excerpt.en[sentenceIndex].filter(isWord);
  const targetBlurred = englishTarget.length > 0 && englishTarget.every(t => blurred.has(t.id));
  const listenLabel = activeKey ? m.home.stopAudio : touch && playScope === "word"
    ? m.reader.annotationCard.pronounceWord : touch && sentenceIndex >= 0
      ? m.home.playSentence.replace("{index}", String(sentenceIndex + 1)) : m.home.listenPassage;
  const blurLabel = touch && blurScope === "word"
    ? (targetBlurred ? m.home.revealWord : m.home.blurWord).replace("{word}", englishTarget.map(t => targetBlurred ? t.id + 1 : t.word).join(" "))
    : touch && sentenceIndex >= 0
      ? (targetBlurred ? m.home.revealSentence : m.home.blurSentence).replace("{index}", String(sentenceIndex + 1))
      : targetBlurred ? m.home.revealAll : m.home.blurAll;

  function playTarget() {
    if (activeKey) return stop();
    if (touch && playScope === "word") {
      const word = frenchTarget[0];
      if (word) listen([word], word.word, `word-${word.id}`);
    } else if (touch && sentenceIndex >= 0) {
      listen(excerpt.fr[sentenceIndex], sentences[sentenceIndex], `sentence-${sentenceIndex}`);
    } else listen(french, passageText, "passage");
  }

  function listen(words: PassageToken[], text: string, key: string) {
    if (activeKey === key) return stop();
    void play(text, "fr", observePassage(words.map(t => ({ text: t.word, start: t.id, end: t.id }))), key);
  }

  function toggleBlur(words: PassageToken[]) {
    highlight(null);
    if (touch) setTapped(selection);
    setBlurred(previous => {
      const reveal = words.every(t => previous.has(t.id));
      const next = new Set(previous);
      for (const t of words) {
        if (reveal) next.delete(t.id);
        else next.add(t.id);
      }
      return next;
    });
  }

  function renderSentence(words: PassageToken[], lang: Language, index: number) {
    const french = lang === "fr";
    const wordMode = (french ? playScope : blurScope) === "word";
    const lexical = words.filter(isWord);
    const concealed = !french && lexical.every(t => blurred.has(t.id));
    function wordClass(id: number, matched?: boolean) {
      if (french && spoken) {
        const cue = spoken.cue;
        return cue && id >= cue.first && id <= cue.last ? spokenWord : undefined;
      }
      return matched ? alignedWord : undefined;
    }

    // Use the reader's punctuation anchors for visibility, keeping marks on words only.
    const clusters = buildClusters(words.map(t => t.word), words.map(t => t.space));
    if (touch) return clusters.map(cluster => {
      const token = words[cluster.anchorLocalIndex];
      const selected = active?.language === lang && active.token.id === token.id;
      const matched = selected || (active?.language !== lang && active?.token.links.includes(token.id));
      const hidden = !french && blurred.has(token.id) && !matched;
      const mark = wordClass(token.id, matched);
      return <Fragment key={token.id}>
        <button type="button" className={hidden ? readerStyles.blurredText : undefined}
          aria-pressed={selected} onClick={() => {
            stop();
            const next = selected && tapped ? null : { language: lang, token };
            highlight(next);
            setTapped(next);
          }}>
          {cluster.beforeWord}<span data-speaking={mark === spokenWord || undefined} className={mark}>{cluster.wordText}</span>{cluster.afterWord}
        </button>{cluster.afterSpace}
      </Fragment>;
    });

    const anchors = words.slice();
    if (!french) {
      for (const cluster of clusters) {
        anchors.fill(words[cluster.anchorLocalIndex], cluster.start, cluster.end + 1);
      }
    }
    const content = words.map((token, position) => {
      const anchor = anchors[position];
      const matched = selection?.language === lang ? selection.token.id === anchor.id : selection?.token.links.includes(anchor.id);
      const hidden = !french && blurred.has(anchor.id) && !matched;
      const mark = isWord(token) ? wordClass(token.id, matched) : undefined;
      const text = <span data-speaking={mark === spokenWord || undefined}
        className={mark || (hidden ? readerStyles.blurredText : undefined)}
        onPointerEnter={e => { if (e.pointerType === "mouse" && (french || !blurred.has(anchor.id)) && isWord(token)) highlight({ language: lang, token }); }}
        onPointerLeave={e => { if (e.pointerType === "mouse") highlight(null); }}>{token.word}</span>;
      return <Fragment key={token.id}>
        {wordMode && isWord(token) ? <button type="button"
          aria-pressed={french ? activeKey === `word-${token.id}` : hidden}
          aria-label={french ? undefined : hidden ? m.home.revealWord.replace("{word}", String(token.id + 1)) : m.home.blurWord.replace("{word}", () => token.word)}
          onFocus={e => { if (!hidden && e.currentTarget.matches(":focus-visible")) highlight({ language: lang, token }); }}
          onBlur={() => highlight(null)}
          onClick={() => french ? listen([token], token.word, `word-${token.id}`) : toggleBlur([token])}>{text}</button> : text}
        {token.space}
      </Fragment>;
    });
    if (wordMode) return content;
    const key = `sentence-${index}`;
    const label = french ? (activeKey === key ? m.home.stopSentence : m.home.playSentence) : concealed ? m.home.revealSentence : m.home.blurSentence;
    return <button type="button" className={styles.sentenceAction}
      aria-pressed={french ? activeKey === key : concealed}
      aria-label={`${label.replace("{index}", String(index + 1))}${concealed ? "" : `: ${sentenceText(words)}`}`}
      onClick={() => french ? listen(words, sentences[index], key) : toggleBlur(lexical)}>{content}</button>;
  }

  return <>
    <div className={styles.book}>
      <Image src="/catalog-covers/alice-in-wonderland.webp" width={48} height={64} alt="" />
      <div><h3>{m.home.alice}</h3><p>Lewis Carroll · {m.home.chapter}</p></div>
    </div>
    <div className={styles.spread}>
      {(["fr", "en"] as const).map(lang => <div key={lang} className={styles.spreadColumn}>
        <div className={styles.language}>
          <span className={LANG_COLOR_BY_CODE[lang].text}>{m.langs[lang]}</span>
          <div className={styles.previewControls}>
            {lang === "fr" ? <>
              <button type="button" className={styles.scopeIcon} aria-pressed={activeKey !== null}
                aria-label={listenLabel} title={listenLabel} onClick={playTarget}
                disabled={touch && playScope === "word" && frenchTarget.length !== 1}>
                <PronunciationIcon active={activeKey !== null} />
              </button>
              <ScopePicker key={String(visible)} action="listen" value={playScope} onChange={scope => { stop(); setPlayScope(scope); }} />
            </> : <>
              <button type="button" className={styles.scopeIcon} aria-pressed={targetBlurred}
                aria-label={blurLabel} title={blurLabel} disabled={!englishTarget.length} onClick={() => toggleBlur(englishTarget)}>
                {targetBlurred ? <Eye size={15} /> : <EyeOff size={15} />}
              </button>
              <ScopePicker key={String(visible)} action="blur" value={blurScope} onChange={setBlurScope} />
            </>}
          </div>
        </div>
        <div className={styles.passage} dir="ltr">
          {excerpt[lang].map((sentence, index) => <p key={index} className={styles.readerParagraph} lang={lang}>
            {renderSentence(sentence, lang, index)}
          </p>)}
        </div>
      </div>)}
    </div>
    {error && <p role="status" className={styles.audioError}>{m.reader.listen.unavailable}</p>}
  </>;
}
