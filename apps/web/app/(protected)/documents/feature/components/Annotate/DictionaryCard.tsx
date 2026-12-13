"use client";

import { useEffect, useState } from "react";
import { ArrowRight, X, Sparkles, Star } from "lucide-react";
import { SignInButton } from "@clerk/nextjs";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { toUiLang } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";
import { partOfSpeechLabel } from "@/app/i18n/partOfSpeech";
import { EntrySection } from "@/app/components/EntrySection";
import { studySelection } from "../../lib/readerUnit";
import type { AlignmentPayload } from "../../types/pageTranslation";
import {
  UsageDetails,
  type DefineEntry,
  type ExplainEntry,
} from "./AnnotateCard";
import { useAnnotationSpeech } from "./useAnnotationSpeech";
import { PronounceButton } from "../Pronounce/PronounceButton";
import css from "./DictionaryCard.module.css";

type Preview = {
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
export type DictionaryPage = { words: Results; groups: Results };
function Meanings({
  selected,
  preview,
  form,
  reference,
}: {
  selected?: string | null;
  preview: Preview;
  form: string;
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
  return (
    <>
      {meanings.slice(0, expanded ? undefined : visible).map((row) => (
        <div
          className={css.meaning}
          data-match={row === match || undefined}
          key={row.id}
        >
          <div>
            {row.lemma.toLowerCase() !== form.toLowerCase() && (
              <strong className="font-serif text-lg">{row.lemma} </strong>
            )}
            <i>{partOfSpeechLabel(row.pos, uiLang) || row.pos}</i>{" "}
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
          <p lang={row.gloss_lang}>{row.gloss}</p>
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
  onToggleBookmark: () => void;
  onClose: () => void;
  demo?: boolean;
  isSignedIn?: boolean;
};

const letters = /\p{L}/u;
export function DictionaryCard({
  alignment: a,
  swapped,
  index,
  entries,
  reading,
  reference,
  readingFontClass,
  definition,
  usage,
  busy,
  error,
  saved,
  onExplain,
  onToggleBookmark,
  onClose,
  demo = false,
  isSignedIn = true,
}: Props) {
  const messages = useMessages();
  const labels = messages.reader.annotationCard;
  const bookmarkLabel = demo
    ? "Demo bookmark · this page only"
    : saved
      ? labels.removeFromGlossary
      : labels.saveToGlossary;
  const study = swapped ? a.src : a.tgt;
  const translation = swapped ? a.tgt : a.src;
  const links = swapped ? a.align.srcToTgt : a.align.tgtToSrc;
  const sel = studySelection(a, swapped, index);
  const key = sel.ids[0];
  const headword = useAnnotationSpeech(sel.form);
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) onClose();
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [onClose]);
  const form = sel.form;
  const preview =
    sel.ids.length > 1 ? entries?.groups[key] : entries?.words[key];
  const ipa = preview?.ipa;
  const parts =
    sel.ids.length > 1
      ? sel.ids.filter((i) => letters.test(study.words[i]))
      : [];
  const selected = definition?.senseKey;
  const matchedPart =
    !preview && selected
      ? parts.find((i) =>
          entries?.words[i]?.meanings.some((row) => row.id === selected)
        )
      : undefined;
  const preferred =
    matchedPart ??
    (!preview && entries
      ? entries.words[index]
        ? index
        : parts.find((i) => entries.words[i])
      : undefined);
  const aligned = (links[key] ?? [])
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
        title={labels.dictionary}
        action={
          <button aria-label={messages.library.close} onClick={onClose}>
            <X size={18} />
          </button>
        }
      >
        <div className="p-3">
          <div className="flex items-center gap-2 flex-wrap">
            <strong lang={reading} className={`${readingFontClass} text-3xl`}>
              {headword.content}
            </strong>
            {isSignedIn && (
              <PronounceButton
                iconOnly
                label={labels.pronounceWord}
                observe={headword.observe}
                text={form}
                tgtLang={reading}
              />
            )}
            {ipa && <span className="text-muted-foreground">/{ipa}/</span>}
            {isSignedIn && (
              <button
                className="ml-auto"
                title={bookmarkLabel}
                aria-label={bookmarkLabel}
                aria-pressed={!!saved}
                disabled={busy || saved === null}
                onClick={onToggleBookmark}
              >
                <Star
                  size={19}
                  className={saved ? "fill-amber-400 text-amber-600" : ""}
                />
              </button>
            )}
          </div>
          {aligned && (
            <p className="mt-1 flex items-baseline gap-2 text-sm text-muted-foreground">
              {labels.alignedWith}{" "}
              <span
                lang={reference}
                className="font-serif text-lg font-semibold text-index-blue"
              >
                {aligned}
              </span>
            </p>
          )}
          {entries === undefined ? (
            <p role="status">{labels.lookingUp}…</p>
          ) : !entries ? (
            <p role="alert">{labels.defUnavailable}</p>
          ) : preview ? (
            <Meanings
              selected={selected}
              preview={preview}
              form={form}
              reference={reference}
            />
          ) : definition?.gloss && usage ? (
            <p className="my-2" lang={reference}>{definition.gloss}</p>
          ) : !parts.length ? (
            <p className="my-2 text-muted-foreground">{labels.noEntry}</p>
          ) : null}
          {entries &&
            parts.map((i) => (
              <details
                key={`${index}-${i}`}
                open={i === preferred}
                className="border-t mt-2 pt-2"
              >
                <summary className="cursor-pointer">
                  {labels.word} · <b>{study.words[i]}</b>
                </summary>
                {entries?.words[i] ? (
                  <Meanings
                    selected={matchedPart === i ? selected : null}
                    preview={entries.words[i]}
                    form={study.words[i]}
                    reference={reference}
                  />
                ) : (
                  <p>{labels.noEntry}</p>
                )}
              </details>
            ))}
        </div>
      </EntrySection>
      {definition && usage ? (
        <>
          <UsageDetails
            title={labels.inSentence}
            entry={usage}
            tgtLang={reading}
            readingFontClass={readingFontClass}
          />
          {demo && saved && (
            <p className="px-3 py-1 text-sm text-index-blue">
              Starred for this page only.
            </p>
          )}
        </>
      ) : isSignedIn ? (
        <>
          <button className={css.action} disabled={busy} onClick={onExplain}>
            <Sparkles size={15} />
            {busy
              ? labels.explaining
              : error
                ? labels.retryExplain
                : labels.explain}
            <ArrowRight className="ml-auto" size={16} />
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
