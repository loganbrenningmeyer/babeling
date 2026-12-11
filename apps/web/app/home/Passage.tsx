"use client";

import Image from "next/image";
import { ChevronDown, Eye, EyeOff } from "lucide-react";
import { Fragment, useEffect, useState } from "react";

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

type ReadingSelection = { language: Language; token: PassageToken };

type Scope = "word" | "sentence";
const isWord = (token: PassageToken) => /\p{L}/u.test(token.word);
const sentenceText = (tokens: PassageToken[]) => tokens.map(t => t.word + t.space).join("").trim();

function ScopePicker({ action, value, onChange }: { action: "listen" | "blur"; value: Scope; onChange: (scope: Scope) => void }) {
  const h = useMessages().home;
  const label = action === "listen" ? h.listenScope : h.blurScope;
  const [before, after] = (action === "listen" ? h.listenControl : h.blurControl).split("{scope}");

  return <span className={styles.scopePicker}>
    {before}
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
    {after}
  </span>;
}

export function Passage({ excerpt, visible }: { excerpt: OpeningPassage; visible: boolean }) {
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
  const [active, highlight] = useState<ReadingSelection | null>(null);
  const [playScope, setPlayScope] = useState<Scope>("sentence");
  const [blurScope, setBlurScope] = useState<Scope>("sentence");
  const [blurred, setBlurred] = useState<Set<number>>(new Set());
  const englishWords = excerpt.en.flat().filter(isWord);
  const allBlurred = englishWords.every(t => blurred.has(t.id));

  function listen(words: PassageToken[], text: string, key: string) {
    if (activeKey === key) return stop();
    void play(text, "fr", observePassage(words.map(t => ({ text: t.word, start: t.id, end: t.id }))), key);
  }

  function toggleBlur(words: PassageToken[]) {
    highlight(null);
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
    const content = words.map(token => {
      const hidden = !french && (blurred.has(token.id) || concealed);
      const speaking = french && spoken?.cue && token.id >= spoken.cue.first && token.id <= spoken.cue.last;
      const matched = active?.language === lang ? active.token.id === token.id : active?.token.links.includes(token.id);
      const marked = spoken && french ? speaking : matched;
      const text = <span data-speaking={speaking || undefined}
        className={marked ? styles.alignmentHighlight : hidden ? readerStyles.blurredText : undefined}
        onPointerEnter={e => { if (e.pointerType === "mouse" && !hidden && isWord(token)) highlight({ language: lang, token }); }}
        onPointerLeave={() => highlight(null)}>{token.word}</span>;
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
                aria-label={activeKey ? m.home.stopAudio : m.home.listenPassage}
                title={activeKey ? m.home.stopAudio : m.home.listenPassage}
                onClick={() => activeKey ? stop() : listen(french, passageText, "passage")}>
                <PronunciationIcon active={activeKey !== null} />
              </button>
              <ScopePicker key={String(visible)} action="listen" value={playScope} onChange={scope => { stop(); setPlayScope(scope); }} />
            </> : <>
              <button type="button" className={styles.scopeIcon} aria-pressed={allBlurred}
                aria-label={allBlurred ? m.home.revealAll : m.home.blurAll}
                title={allBlurred ? m.home.revealAll : m.home.blurAll} onClick={() => toggleBlur(englishWords)}>
                {allBlurred ? <Eye size={15} /> : <EyeOff size={15} />}
              </button>
              <ScopePicker key={String(visible)} action="blur" value={blurScope} onChange={setBlurScope} />
            </>}
          </div>
        </div>
        <div className={styles.passage}>
          {excerpt[lang].map((sentence, index) => <p key={index} className={styles.readerParagraph} lang={lang}>
            {renderSentence(sentence, lang, index)}
          </p>)}
        </div>
      </div>)}
    </div>
    {error && <p role="status" className={styles.audioError}>{m.reader.listen.unavailable}</p>}
  </>;
}
