"use client";

import { supportsLanguage } from "@/types/languageOrder";
import { Fragment, useEffect, useLayoutEffect, useState } from "react";
import { ArrowRight, X, Sparkles, Star, Volume2 } from "lucide-react";
import { SignInButton } from "@clerk/nextjs";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { toUiLang } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";
import { partOfSpeechLabel } from "@/app/i18n/partOfSpeech";
import { EntrySection } from "@/app/components/EntrySection";
import { headingParts, studySelection } from "../../lib/readerUnit";
import type { AlignmentPayload } from "../../types/pageTranslation";
import {
  UsageDetails,
  type DefineEntry,
  type ExplainEntry,
} from "./AnnotateCard";
import { useAnnotationSpeech } from "./useAnnotationSpeech";
import { PronounceButton } from "../Pronounce/PronounceButton";
import css from "./DictionaryCard.module.css";

import type { ArabicReading } from "@/app/hooks/usePronunciation";

type Preview = {
  pronunciation?: ArabicReading | null;
  ipa: string | null;
  visible: 1 | 2;
  meanings: {
    id: string;
    lemma: string;
    pos: string;
    gloss: string;
    gloss_lang: string;
  }[];
};
type Results = Record<number, Preview | null>;
export type DictionaryPage = {
  words: Results;
  groups: Results;
  morphology?: Record<number, { lemma: string; reading?: string; parts: string[] }>;
};
function Meanings({
  selected,
  preview,
  reference,
}: {
  selected?: string | null;
  preview: Preview;
  reference: string;
}) {
  const labels = useMessages().reader.annotationCard;
  const uiLang = toUiLang(useUserPreferences().uiLang);
  const [expanded, setExpanded] = useState(false);
  const match = preview.meanings.find((row) => row.id === selected);
  const meanings = match
    ? [match, ...preview.meanings.filter((row) => row !== match)]
    : preview.meanings;
  const visible = match ? 1 : preview.visible;
  const remaining = meanings.length - visible;
  const groups: (typeof meanings)[] = [];
  for (const row of meanings.slice(0, expanded ? undefined : visible)) {
    const group = groups.at(-1);
    const first = group?.[0];
    if (
      group &&
      first &&
      first !== match &&
      first.lemma === row.lemma &&
      first.pos === row.pos &&
      first.gloss_lang === row.gloss_lang
    ) {
      group.push(row);
    } else {
      groups.push([row]);
    }
  }
  return (
    <>
      {groups.map(([row, ...others]) => (
        <div
          className={css.meaning}
          data-match={row === match || undefined}
          key={row.id}
        >
          <div>
            <strong className="font-serif text-lg"><bdi>{row.lemma}</bdi></strong>{" "}
            {row.pos !== "unknown" && <i>{partOfSpeechLabel(row.pos, uiLang) || row.pos}</i>}{" "}
            {row.gloss_lang !== reference && (
              <small>
                {new Intl.DisplayNames([uiLang], { type: "language" }).of(
                  row.gloss_lang
                )}
              </small>
            )}
            {row === match && (
              <span className={css.matchLabel}>{labels.usedHere}</span>
            )}
          </div>
          {others.length ? (
            <ol className={css.senses} lang={row.gloss_lang} dir={row.gloss_lang === "ar" ? "rtl" : "ltr"}>
              {[row, ...others].map((sense) => (
                <li key={sense.id}>{sense.gloss}</li>
              ))}
            </ol>
          ) : (
            <p lang={row.gloss_lang} dir={row.gloss_lang === "ar" ? "rtl" : "ltr"}>{row.gloss}</p>
          )}
        </div>
      ))}
      {remaining > 0 && (
        <button
          className={css.link}
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded
            ? labels.fewer
            : (remaining === 1
                ? labels.otherMeaning
                : labels.otherMeanings
              ).replace("{n}", String(remaining))}
        </button>
      )}
    </>
  );
}

type Props = {
  alignment: AlignmentPayload;
  swapped: boolean;
  index: number;
  retryDictionary?: () => void;
  retryBookmark?: () => void;
  entries: DictionaryPage | null | undefined;
  reading: string;
  reference: string;
  readingFontClass: string;
  definition?: DefineEntry | null;
  usage?: ExplainEntry | null;
  busy: boolean;
  error?: boolean;
  saved: boolean | null;
  onExplain: () => void;
  onBookmarkTarget?: (index: number | null) => void;
  onToggleBookmark: () => void;
  onClose: () => void;
  demo?: boolean;
  isSignedIn?: boolean;
  /** Signed-out reader: these actions open sign-in and resume on this word. */
  guest?: { explainLabel: string; onListen: (text: string) => void };
};

const letters = /\p{L}/u;
export function DictionaryCard({
  alignment: a,
  swapped,
  index,
  entries,
  retryDictionary,
  retryBookmark,
  reading,
  reference,
  readingFontClass,
  definition,
  usage,
  busy,
  error,
  saved,
  onExplain,
  onBookmarkTarget,
  onToggleBookmark,
  onClose,
  demo = false,
  isSignedIn = true,
  guest,
}: Props) {
  const messages = useMessages();
  const labels = messages.reader.annotationCard;
  const bookmarkLabel = demo
    ? "Demo bookmark · this page only"
    : saved
      ? labels.removeFromGlossary
      : labels.saveToGlossary;
  const translation = swapped ? a.tgt : a.src;
  const links = swapped ? a.align.srcToTgt : a.align.tgtToSrc;
  const sel = studySelection(a, swapped, index);
  const key = sel.ids[0];
  const headingTokens = headingParts(a, swapped, sel.ids);
  const form = headingTokens.map((t) => t.separator + t.word).join("");
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) onClose();
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [onClose]);
  const multi = headingTokens.length > 1;
  const parts = multi
    ? headingTokens.filter((t) => letters.test(t.word)).map((t) => t.id)
    : [];
  const phrase = sel.ids.length > 1 ? entries?.groups[key] : undefined;
  const contextual = usage && definition?.gloss;
  const hasPhrase = !!phrase;
  // The parent keys the card by the original click. Browsing within it never
  // changes the selection used for speech, alignment or Explain.
  const [choice, setChoice] = useState<number | null | undefined>(undefined);
  const clicked = parts.includes(index) ? index : (parts[0] ?? null);
  const active = choice === undefined ? (hasPhrase ? null : clicked) : choice;
  const bookmarkTarget = multi ? active : index;
  useLayoutEffect(() => {
    onBookmarkTarget?.(bookmarkTarget);
  }, [bookmarkTarget, onBookmarkTarget]);
  const whole = sel.ids.length > 1 ? phrase : entries?.words[key];
  const preview = active === null ? whole : entries?.words[active];
  const analysis = supportsLanguage("morphology", reading) && bookmarkTarget !== null ? entries?.morphology?.[bookmarkTarget] : undefined;
  const sound = reading === "ar" ? preview?.pronunciation ?? undefined : undefined;
  const spokenWord = sound && active !== null ? (swapped ? a.src : a.tgt).words[active] : form;
  const vocalized = sound?.guidance !== "plain" ? sound?.vocalized : null;
  const surface = (word: string) => word.normalize("NFC").replace(/[\u064B-\u0652\u0670]/gu, "");
  const displayWord = vocalized && surface(vocalized) === surface(spokenWord) ? vocalized : spokenWord;
  const headword = useAnnotationSpeech(multi ? form : displayWord);
  const ipa = reading === "ar" ? preview?.ipa : form === sel.form ? whole?.ipa : null;
  const showAudio = !guest && (reading === "ar" ? sound && (isSignedIn || sound.demoClip) : isSignedIn);
  const selected = definition?.senseKey;
  function heading() {
    if (!parts.length || !entries) return headword.content;
    let offset = 0;
    return headingTokens.map(({ id, separator, word }) => {
      const start = offset + separator.length;
      offset = start + word.length;
      const cue = headword.cue;
      const speaking = cue && start <= cue.last && offset > cue.first;
      return (
        <Fragment key={id}>
          {separator}
          {parts.includes(id) ? (
            <button
              type="button"
              className={css.word}
              aria-pressed={active === id}
              data-speaking={speaking || undefined}
              onClick={() => setChoice(hasPhrase && active === id ? null : id)}
            >
              {sound && active === id ? displayWord : word}
            </button>
          ) : (
            word
          )}
        </Fragment>
      );
    });
  }
  const aligned = (links[active ?? key] ?? [])
    .map(
      (id, i, list) =>
        (i === 0
          ? ""
          : id === list[i - 1] + 1
            ? translation.spaces[list[i - 1]]
            : " … ") + translation.words[id]
    )
    .join("");
  return (
    <section data-inline-annotation aria-label={form} className={css.card}>
      <EntrySection
        title={labels.definition}
        action={
          <button aria-label={messages.library.close} onClick={onClose}>
            <X size={18} />
          </button>
        }
      >
        <div className="p-3">
          <div className="flex items-center gap-2 flex-wrap">
            <strong dir="auto" lang={reading} className={`${readingFontClass} text-3xl`}>
              {heading()}
            </strong>
            {showAudio && (
              <PronounceButton
                iconOnly
                label={labels.pronounceWord}
                observe={multi && sound ? undefined : headword.observe}
                reading={sound}
                text={spokenWord}
                tgtLang={reading}
              />
            )}
            {guest && (
              <button title={labels.pronounceWord} aria-label={labels.pronounceWord} onClick={() => guest.onListen(spokenWord)}>
                <Volume2 size={19} />
              </button>
            )}
            {ipa && <span dir="ltr" className="text-muted-foreground">/{ipa}/</span>}
            {(isSignedIn || guest) && (
              <button
                className="ms-auto"
                title={bookmarkLabel}
                aria-label={bookmarkLabel}
                aria-pressed={!guest && !!saved}
                disabled={!guest && (busy || saved === null || (multi && !entries))}
                onClick={onToggleBookmark}
              >
                <Star
                  size={19}
                  className={!guest && saved ? "fill-amber-400 text-amber-600" : ""}
                />
              </button>
            )}
          </div>
          {reading === "pt" && analysis && analysis.lemma !== form.toLowerCase() && (
            <p lang="pt-BR" className="mt-1 text-sm text-muted-foreground">
              <strong>{analysis.lemma}</strong>
            </p>
          )}
          {reading === "ja" && analysis && (
            <p lang="ja" dir="ltr" className="mt-1 text-sm text-muted-foreground">
              {analysis.reading && <span>{analysis.reading} · </span>}<strong>{analysis.lemma}</strong>
            </p>
          )}
          {analysis && analysis.parts.length > 1 && (
            <p lang="ko" dir="ltr" className="mt-1 text-sm text-muted-foreground">
              <strong>{analysis.lemma}</strong> · {analysis.parts.join(" + ")}
            </p>
          )}
          {aligned && (
            <p className="mt-1 flex items-baseline gap-2 text-sm text-muted-foreground">
              {labels.alignedWith}{" "}
              <span
                lang={reference}
                dir="auto"
                className="font-serif text-lg font-semibold text-foreground"
              >
                {aligned}
              </span>
            </p>
          )}
          {retryBookmark && <p role="alert">{messages.vocabulary.loadError}{" "}
            <button className="underline" onClick={retryBookmark}>{messages.reader.footer.retry}</button>
          </p>}
          {entries === undefined ? (
            <p role="status">{labels.lookingUp}…</p>
          ) : !entries ? (
            <p role="alert">{labels.defUnavailable}{" "}
              {retryDictionary && <button className="underline" onClick={retryDictionary}>{messages.reader.footer.retry}</button>}
            </p>
          ) : preview ? (
            <Meanings
              key={active ?? "phrase"}
              selected={selected}
              preview={preview}
              reference={reference}
            />
          ) : contextual &&
            (!demo ||
              active === null ||
              definition?.learningIndex === active ||
              (sel.ids.length === 1 && active === index)) ? (
            <p className="my-2" lang={reference} dir="auto">
              {contextual}
            </p>
          ) : (
            <p className="my-2 text-muted-foreground">{labels.noEntry}</p>
          )}
        </div>
      </EntrySection>
      {definition && usage ? (
        <>
          <div lang={reference} dir={reference === "ar" ? "rtl" : "ltr"}><UsageDetails
            title={labels.inSentence}
            entry={usage}
            tgtLang={reading}
            readingFontClass={readingFontClass}
          />
          </div>
          {demo && saved && (
            <p className="px-3 py-1 text-sm text-index-blue">
              Starred for this page only.
            </p>
          )}
        </>
      ) : guest ? (
        <button className={css.action} onClick={onExplain}>
          <Sparkles size={15} />
          {guest.explainLabel}
          <ArrowRight className="ms-auto rtl:rotate-180" size={16} />
        </button>
      ) : isSignedIn ? (
        <>
          <button className={css.action} disabled={busy} onClick={onExplain}>
            <Sparkles size={15} />
            {busy
              ? labels.explaining
              : error
                ? labels.retryExplain
                : labels.explain}
            <ArrowRight className="ms-auto rtl:rotate-180" size={16} />
          </button>
          {error && <p role="alert">{labels.explainError}</p>}
        </>
      ) : (
        <SignInButton mode="modal">
          <button className={css.action}>
            <Sparkles size={15} />
            Sign in to explain in context
          </button>
        </SignInButton>
      )}
    </section>
  );
}
