import { useVocabularyReading } from "./feature/useVocabularyReading";
import { useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { DefinitionPlayback } from "../documents/feature/components/Pronounce/DefinitionPlayback";
import { PronounceButton } from "../documents/feature/components/Pronounce/PronounceButton";
import { useAnnotationSpeech } from "../documents/feature/components/Annotate/useAnnotationSpeech";
import {
  DictionaryPassage,
  partOfSpeech,
} from "./feature/components/VocabularyCard";
import type { VocabularyWord, VocabularyMeaning } from "./feature/meanings";
import s from "./Vocabulary.module.css";

const head = (word: VocabularyWord) =>
  word.definition.lemma || word.definition.form;

// The same unvocalized spelling can have a different sound for each meaning.
function MeaningPronunciation({ meaning }: { meaning: VocabularyMeaning }) {
  const m = useMessages();
  const text = meaning.definition.lemma || meaning.definition.form;
  const sound = useVocabularyReading(meaning, text);
  if (!sound) return null;
  return (
    <div className={s.phonetic}>
      <bdi lang="ar">{sound.vocalized || text}</bdi>
      <PronounceButton
        iconOnly
        reading={sound}
        text={text}
        tgtLang="ar"
        label={m.reader.annotationCard.pronounceWord}
        className="size-8 justify-center border-0 p-0"
      />
      {sound.ipa}
    </div>
  );
}

function DictionaryEntry({
  word,
  onRemove,
}: {
  word: VocabularyWord;
  onRemove: (id: number) => Promise<void>;
}) {
  const m = useMessages();
  const player = usePronunciation();
  const speech = useAnnotationSpeech(head(word));
  const pos = new Set(word.meanings.map(partOfSpeech));
  const byMeaning = word.tgtLang === "ar" && word.meanings.length > 1;
  const sound = useVocabularyReading(word, byMeaning ? undefined : head(word));
  const ipa = word.tgtLang === "ar" ? sound?.ipa :
    word.definition.ipaLemma ||
    (!word.definition.lemma && word.definition.ipaForm);
  return (
    <DefinitionPlayback.Provider value={{ player }}>
      <h2 dir="auto" lang={word.tgtLang}>
        <span className="min-w-0 break-words">{speech.content}</span>
        <PronounceButton
          reading={sound}
          iconOnly
          observe={speech.observe}
          text={head(word)}
          tgtLang={word.tgtLang}
          label={m.reader.annotationCard.pronounceWord}
          className="size-8 shrink-0 justify-center border-0 p-0"
        />
      </h2>
      {player.error && (
        <p role="status">
          {player.error === "busy"
            ? m.reader.listen.busy
            : m.reader.listen.unavailable}
        </p>
      )}
      <div className={s.phonetic}>
        {sound?.vocalized && <bdi lang="ar">{sound.vocalized}</bdi>}
        {ipa}
        {pos.size === 1 && <i>{partOfSpeech(word)}</i>}
      </div>
      {word.meanings.map((meaning, i) => (
        <section
          key={meaning.meaningId ?? meaning.glossaryItemId}
          className={word.meanings.length > 1 ? s.numbered : undefined}
        >
          <h3>
            {word.meanings.length > 1 && (
              <span className={s.number}>{i + 1}. </span>
            )}
            <span>
              {pos.size > 1 && <i>{partOfSpeech(meaning)} </i>}
              <bdi lang={meaning.srcLang}>{meaning.definition.gloss}</bdi>
            </span>
          </h3>
          {byMeaning && <MeaningPronunciation meaning={meaning} />}
          <div className={s.contextGroup}>
            {meaning.contexts.map((item) => (
              <DictionaryPassage
                key={item.glossaryItemId}
                item={item}
                onRemove={onRemove}
              />
            ))}
          </div>
        </section>
      ))}
    </DefinitionPlayback.Provider>
  );
}

export function VocabularyDictionary({
  words,
  lang,
  onRemove,
}: {
  words: VocabularyWord[];
  lang: string;
  onRemove: (id: number) => Promise<void>;
}) {
  const m = useMessages();
  const [letter, jump] = useState("");
  const [selected, select] = useState("");
  const [reading, open] = useState(false);
  const entry = useRef<HTMLElement>(null);
  const index = useRef<HTMLDivElement>(null);
  const initial = (word: VocabularyWord) => {
    const first = Array.from(head(word).trim())[0] || "#";
    return (
      first.toLocaleUpperCase(lang).normalize("NFD").replace(/\p{M}/gu, "") ||
      first
    );
  };
  const used = new Set(words.map(initial));
  const latin = [...used].some((c) => /^[A-Z]$/.test(c));
  const alphabet = [
    ...new Set([...(latin ? "ABCDEFGHIJKLMNOPQRSTUVWXYZ" : ""), ...used]),
  ].sort(new Intl.Collator(lang).compare);
  const active = used.has(letter) ? letter : "";
  const visible = active
    ? words.filter((word) => initial(word) === active)
    : words;
  const position = Math.max(
    0,
    visible.findIndex((word) => word.wordKey === selected)
  );
  const current = visible[position];
  const row = () =>
    index.current?.querySelector<HTMLButtonElement>('[aria-current="true"]');

  useLayoutEffect(() => {
    entry.current?.scrollTo(0, 0);
    if (
      reading ||
      (entry.current &&
        getComputedStyle(entry.current).visibility === "visible")
    ) {
      row()?.scrollIntoView({ block: "nearest" });
    }
  }, [current.wordKey, reading, active]);

  function choose(word: VocabularyWord) {
    select(word.wordKey);
    open(true);
    requestAnimationFrame(() => {
      const button = row();
      if (button && getComputedStyle(button).visibility === "visible")
        button.focus({ preventScroll: true });
      else entry.current?.focus({ preventScroll: true });
    });
  }

  return (
    <>
      <nav dir={lang === "ar" ? "rtl" : undefined} className={s.alpha} aria-label={m.vocabulary.initial}>
        {["", ...alphabet].map((c) => (
          <button
            key={c}
            disabled={!!c && !used.has(c)}
            aria-pressed={active === c}
            onClick={() => {
              jump(c);
              select("");
              open(false);
              index.current?.scrollTo(0, 0);
            }}
          >
            {c || m.library.all}
          </button>
        ))}
      </nav>
      <div className={s.spread} data-reading={reading}>
        <aside>
          <div className={s.label}>
            {(visible.length === 1
              ? m.vocabulary.oneWord
              : m.vocabulary.manyWords
            ).replace("{count}", String(visible.length))}
          </div>
          <div
            ref={index}
            className={s.index}
            lang={lang}
            onKeyDown={(e) => {
              if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
              e.preventDefault();
              const next = visible[position + (e.key === "ArrowDown" ? 1 : -1)];
              if (next) choose(next);
            }}
          >
            {visible.map((word) => (
              <button
                key={word.wordKey}
                tabIndex={word === current ? 0 : -1}
                aria-current={word === current}
                onClick={() => choose(word)}
              >
                <bdi>{head(word)}</bdi>
                {word === current && <ChevronRight size={16} />}
              </button>
            ))}
          </div>
        </aside>
        <article ref={entry} tabIndex={-1}>
          <div className={s.actions}>
            <button
              className={s.back}
              onClick={() => {
                open(false);
                requestAnimationFrame(() =>
                  row()?.focus({ preventScroll: true })
                );
              }}
            >
              <ArrowLeft size={16} />
              {m.library.back}
            </button>
            <button
              aria-label={m.vocabulary.previousWord}
              disabled={!position}
              onClick={() => choose(visible[position - 1])}
            >
              <ChevronLeft size={18} />
            </button>
            <button
              aria-label={m.vocabulary.nextWord}
              disabled={position === visible.length - 1}
              onClick={() => choose(visible[position + 1])}
            >
              <ChevronRight size={18} />
            </button>
          </div>
          <DictionaryEntry
            key={current.wordKey}
            word={current}
            onRemove={onRemove}
          />
        </article>
      </div>
    </>
  );
}
