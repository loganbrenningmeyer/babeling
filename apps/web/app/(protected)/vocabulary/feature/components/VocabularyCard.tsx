import { useVocabularyReading } from "../useVocabularyReading";
import dictionaryStyles from "../../Vocabulary.module.css";
import styles from "../../../Collections.module.css";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Check, ChevronDown, ChevronLeft, ChevronRight, Maximize2, Star, X } from "lucide-react";
import ReactMarkdown from "react-markdown";
import { EntrySection } from "@/app/components/EntrySection";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { VocabularyExamples } from "./VocabularyExamples";
import { useVocabularyPartners } from "../useVocabularyPartners";
import type { VocabularyWord } from "../meanings";
import { partOfSpeechLabel } from "@/app/i18n/partOfSpeech";
import { isUiLang } from "@/app/i18n/locales";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import { getLangColors } from "@/lib/langs";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { buildClusters } from "@/lib/textClusters";
import { useAnnotationSpeech } from "../../../documents/feature/components/Annotate/useAnnotationSpeech";
import { useSpokenPassage } from "../../../documents/feature/components/HoverText/useSpokenPassage";
import type { ObservePronunciation } from "@/app/hooks/usePronunciation";
import { DefinitionPlayback, useDefinitionPlayback } from "../../../documents/feature/components/Pronounce/DefinitionPlayback";
import { PronunciationIcon } from "../../../documents/feature/components/Pronounce/PronunciationIcon";
import { PronounceButton } from "../../../documents/feature/components/Pronounce/PronounceButton";
import { HighlightedTokenSlice } from "../../../library/feature/components/GlossaryItemCard/HighlightedTokenSlice";
import type { LibraryGlossaryItem } from "../../../library/feature/types/glossaryItem";

export function partOfSpeech(meaning: LibraryGlossaryItem) {
  const d = meaning.definition;
  const pos = d.posLemma || d.posForm || "";
  return isUiLang(meaning.srcLang) ? partOfSpeechLabel(pos, meaning.srcLang) || pos : pos;
}

function MeaningLine({ meaning, number }: { meaning: LibraryGlossaryItem; number: number }) {
  const pos = partOfSpeech(meaning);
  return <>
    <span className="font-mono text-xs text-muted-foreground">{number}.</span>
    <span className="min-w-0 break-words font-serif text-lg leading-snug">
      {pos && <i className="me-2 font-sans text-sm text-muted-foreground">{pos}</i>}
      <bdi lang={meaning.srcLang}>{meaning.definition.gloss}</bdi>
    </span>
  </>;
}

function useSavedPassage(item: LibraryGlossaryItem, onRemove: (id: number) => Promise<void>) {
  const m = useMessages();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const label = m.reader.annotationCard.removeFromGlossary;

  async function unstar() {
    setPending(true);
    setFailed(false);
    try {
      await onRemove(item.glossaryItemId);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  const star = (
    <Button type="button" variant="ghost" size="icon-sm" disabled={pending}
      title={label} aria-label={`${label} · ${item.definition.form}`} aria-pressed="true"
      className="group/star shrink-0 cursor-pointer text-amber-600 hover:bg-transparent hover:text-amber-700 dark:text-amber-400 dark:hover:bg-transparent"
      onClick={unstar}>
      <Star className="fill-amber-400 group-hover/star:fill-none" />
    </Button>
  );
  const failure = failed && <p role="alert" className="text-sm text-destructive">{m.library.deleteFailed}</p>;
  return { star, failure, setFailed };
}

export function VocabularyCard({ word, showLanguage, onRemove }: {
  word: VocabularyWord;
  showLanguage: boolean;
  onRemove: (id: number) => Promise<void>;
}) {
  const m = useMessages();
  const { meanings, contextCount } = word;
  const [selectedMeaning, setMeaning] = useState<string | number>();
  const [selected, select] = useState<number>();
  const active = meanings.find(c => (c.meaningId ?? c.glossaryItemId) === selectedMeaning) ?? meanings[0];
  const { contexts } = active;
  const index = Math.max(0, contexts.findIndex(c => c.glossaryItemId === selected));
  const item = contexts[index];
  const definition = meanings[0].definition;
  const multiple = meanings.length > 1;
  const summary = [
    multiple && m.vocabulary.meaningCount.replace("{count}", String(meanings.length)),
    contextCount > 1 && m.vocabulary.contexts.replace("{count}", String(contextCount)),
  ].filter(Boolean).join(" · ");
  const { star, failure, setFailed } = useSavedPassage(item, onRemove);
  return (
    <li className="flex min-w-0 flex-col">
      <Dialog onOpenChange={open => {
        if (open) {
          setMeaning(meanings[0].meaningId ?? meanings[0].glossaryItemId);
          select(undefined);
          setFailed(false);
        }
      }}>
        <div className="relative flex-1">
          <DialogTrigger asChild>
            <button type="button" className="group flex min-h-40 h-full w-full cursor-pointer flex-col border border-border-strong bg-card [[data-page-style=softWhite]_&]:bg-subtle dark:bg-popover px-4 pt-4 text-start hover:border-foreground/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue sm:px-5">
              <span className="flex w-full items-baseline justify-between gap-3 pe-9">
                <span dir="auto" lang={item.tgtLang} className="min-w-0 break-words font-serif text-2xl font-bold leading-tight">
                  {definition.lemma || definition.form}
                </span>
                {showLanguage && <span className={`shrink-0 font-mono text-xs ${getLangColors(item.tgtLang)?.text ?? ""}`}>
                  {getLangLabel(item.tgtLang, m.langs)}
                </span>}
              </span>
              {multiple ? (
                <span className="my-3 grid w-full gap-1.5">
                  {meanings.slice(0, 2).map((meaning, i) => (
                    <span key={meaning.glossaryItemId} className="flex items-baseline gap-2">
                      <MeaningLine meaning={meaning} number={i + 1} />
                    </span>
                  ))}
                  {meanings.length > 2 && <span className="text-sm text-muted-foreground">
                    {m.vocabulary.moreMeanings.replace("{count}", String(meanings.length - 2))}
                  </span>}
                </span>
              ) : <>
                <i className="mt-1 text-sm text-muted-foreground">{partOfSpeech(meanings[0])}</i>
                <span className="my-3 max-w-full break-words font-serif text-xl"><bdi lang={item.srcLang}>{definition.gloss}</bdi></span>
              </>}
              <span className="mt-auto flex w-full items-center justify-between gap-4 border-t border-border py-2.5 text-muted-foreground">
                <cite dir="auto" className="min-w-0 break-words font-serif text-sm">{summary || word.documentTitle}</cite>
                <Maximize2 aria-hidden="true" className="size-3.5 shrink-0 group-hover:text-foreground" />
              </span>
            </button>
          </DialogTrigger>
          {contextCount === 1 && <div className="absolute end-3 top-4 sm:end-4">{star}</div>}
        </div>
        {failure}
        <DialogContent showCloseButton={false} className={`${styles.entry} block max-w-[calc(100%-1rem)] overflow-hidden rounded-none bg-card [[data-page-style=softWhite]_&]:bg-subtle dark:bg-popover p-0 sm:max-w-4xl`}>
          <DialogClose aria-label={m.library.close}
            className="group absolute top-4 end-4 grid size-8 cursor-pointer place-items-center bg-card [[data-page-style=softWhite]_&]:bg-subtle dark:bg-popover text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue">
            <X aria-hidden="true" className="size-4" />
            <span aria-hidden="true" className="absolute bottom-1.5 h-px w-3 bg-current opacity-0 group-hover:opacity-100" />
          </DialogClose>
          <DialogEntry key={item.glossaryItemId} item={item}
            pos={partOfSpeech(item)}
            selector={multiple && (
              <EntrySection title={m.vocabulary.meanings}>
                {meanings.map((meaning, i) => (
                  <button key={meaning.glossaryItemId} type="button" aria-pressed={active === meaning}
                    className="flex w-full cursor-pointer items-baseline gap-2 border-b border-border px-3 py-2.5 text-start last:border-0 hover:bg-index-blue/5 aria-pressed:bg-index-blue/10 focus-visible:outline-2 focus-visible:outline-index-blue"
                    onClick={() => {
                      setMeaning(meaning.meaningId ?? meaning.glossaryItemId);
                      select(undefined);
                      setFailed(false);
                    }}>
                    <MeaningLine meaning={active === meaning ? item : meaning} number={i + 1} />
                    {active === meaning && <Check aria-hidden className="ms-auto size-4 shrink-0 self-center text-index-blue" />}
                  </button>
                ))}
              </EntrySection>
            )}
            star={star} failure={failure} navigation={contexts.length > 1 && (
              <div className="flex items-center gap-1 font-mono text-xs">
                <Button variant="ghost" size="icon-sm" aria-label={m.vocabulary.previousContext}
                  onClick={() => select(contexts[(index + contexts.length - 1) % contexts.length].glossaryItemId)}>
                  <ChevronLeft className="rtl:rotate-180" />
                </Button>
                <span aria-live="polite">{index + 1} / {contexts.length}</span>
                <Button variant="ghost" size="icon-sm" aria-label={m.vocabulary.nextContext}
                  onClick={() => select(contexts[(index + 1) % contexts.length].glossaryItemId)}>
                  <ChevronRight className="rtl:rotate-180" />
                </Button>
              </div>
            )} />
        </DialogContent>
      </Dialog>
    </li>
  );
}

export function DictionaryPassage({ item, onRemove }: {
  item: LibraryGlossaryItem;
  onRemove: (id: number) => Promise<void>;
}) {
  const { star, failure } = useSavedPassage(item, onRemove);
  return <VocabularyEntry dictionary item={item} star={star} failure={failure} />;
}

type EntryProps = {
  dictionary?: boolean;
  pos?: string;
  selector?: ReactNode;
  item: LibraryGlossaryItem;
  star: ReactNode;
  failure: ReactNode;
  navigation?: ReactNode;
};

function DialogEntry(props: EntryProps) {
  const player = usePronunciation();
  return <DefinitionPlayback.Provider value={{ player }}>
    <VocabularyEntry {...props}/>
  </DefinitionPlayback.Provider>;
}

function VocabularyEntry({ item, pos, selector, star, failure, navigation, dictionary }: EntryProps) {
  const m = useMessages();
  const { definition, usage } = item;
  const { player } = useDefinitionPlayback();
  const { sentence } = definition.contextAlignment;
  const partners = useVocabularyPartners(item);
  const lemma = definition.lemma || definition.form;
  const headword = useAnnotationSpeech(lemma);
  const sound = useVocabularyReading(item, dictionary ? undefined : lemma);
  const formSound = useVocabularyReading(item, definition.form === lemma ? undefined : definition.form);
  const formIpa = item.tgtLang === "ar" ? formSound?.ipa : definition.ipaForm;
  const fallback = useAnnotationSpeech(definition.tgtSentence || "");
  const { spoken, observePassage } = useSpokenPassage();
  const clusters = buildClusters(sentence.tgt.words, sentence.tgt.spaces);
  const contextText = clusters.length
    ? clusters.map(cluster => cluster.text + cluster.afterSpace).join("").trim()
    : fallback.sentence;
  const passages = [
    { lang: item.tgtLang, slice: sentence.tgt, text: definition.tgtSentence, color: getLangColors(item.tgtLang)?.text },
    { lang: item.srcLang, slice: sentence.src, text: definition.srcSentence, color: getLangColors(item.srcLang)?.text },
  ];

  function sentenceButton(text: string, key: string, playLabel: string, observe?: ObservePronunciation) {
    if (!text.trim() || (key === "form" && item.tgtLang === "ar" && !formSound)) return null;
    const audioKey = item.glossaryItemId + ":" + key;
    const active = player.activeKey === audioKey;
    const label = active ? m.reader.annotationCard.stopPronunciation : playLabel;
    return (
      <button type="button" title={label} aria-label={`${label} · ${text}`} aria-pressed={active}
        className="inline-flex size-7 cursor-pointer items-center justify-center align-middle text-muted-foreground"
        onClick={() => active ? player.stop() : void player.play(text, item.tgtLang, observe, audioKey, undefined, key === "form", key === "form" ? formSound : undefined)}>
        <PronunciationIcon active={active} />
      </button>
    );
  }

  function renderPassage(slice: typeof sentence.tgt, lang: string, text: string, trailing?: ReactNode) {
    const target = slice === sentence.tgt;
    if (!slice.words.length) return <p>{target ? fallback.content : text}{trailing && <> {trailing}</>}</p>;
    return <HighlightedTokenSlice trailing={trailing} spokenCue={target ? spoken?.cue : null} slice={slice} className="leading-relaxed"
      partnerIds={target ? partners : undefined}
      partnerClassName={getLangColors(lang)?.partnerHighlight}
      highlightClassName={getLangColors(lang)?.highlight ?? "bg-index-blue/15"} />;
  }

  const explanation = (usage.explanation || usage.examples.length > 0) && (
    <div className="space-y-3 break-words p-3 text-base leading-relaxed">
      {usage.explanation && <div lang={item.srcLang} dir="auto"><ReactMarkdown>{usage.explanation}</ReactMarkdown></div>}
      {usage.examples.length > 0 && <VocabularyExamples item={item} renderReading={(text, index) => (
        <SpokenExample text={text} lang={item.tgtLang}
          button={(sentence, observe) => sentenceButton(sentence, `example-${index}`, m.reader.annotationCard.playExample, observe)} />
      )} />}
    </div>
  );

  const showForm = definition.form.trim().normalize() !== lemma.trim().normalize();
  if (dictionary) return (
    <div>
      <figure>
        <div className="flex min-h-8 items-center gap-2 text-sm">
          <div className="flex min-w-0 flex-wrap items-center gap-x-2">
            <span className={`type-ui-label ${dictionaryStyles.sectionLabel}`}>{m.vocabulary.inContext}</span>
            {showForm && <span className="inline-flex min-w-0 flex-wrap items-center gap-x-2">
              <strong dir="auto" lang={item.tgtLang} className="font-serif text-lg">{definition.form}</strong>
              {formIpa && <span className="text-muted-foreground" dir="ltr">{formIpa}</span>}
              {sentenceButton(definition.form, "form", m.reader.annotationCard.pronounceWord)}
            </span>}
          </div>
          <span className="ms-auto shrink-0">{star}</span>
        </div>
        {/* One rule per pair: the translation starts on the same edge as its sentence. */}
        <div className={`mt-1 border-s-2 ps-3 ${item.tgtLang === "ar" ? "text-right" : "text-left"} ${getLangColors(item.tgtLang)?.border ?? "border-border-strong"}`}
          dir={item.tgtLang === "ar" ? "rtl" : "ltr"}>
          <div dir="auto" lang={item.tgtLang} className="font-serif text-xl">
            {renderPassage(sentence.tgt, item.tgtLang, definition.tgtSentence,
              sentenceButton(contextText, "context", m.reader.annotationCard.playSentence,
                clusters.length ? observePassage(clusters) : fallback.observe))}
          </div>
          <div dir="auto" lang={item.srcLang} className="mt-1.5 text-base text-muted-foreground">
            {renderPassage(sentence.src, item.srcLang, definition.srcSentence)}
          </div>
        </div>
        <figcaption className="mt-2 text-sm text-muted-foreground">
          <cite dir="auto" className="break-words">{item.documentTitle}</cite>
        </figcaption>
        {failure}
      </figure>
      {explanation && <details className="group/explanation">
        <summary className="flex min-h-9 cursor-pointer list-none items-center gap-1.5">
          <span className={`type-ui-label ${dictionaryStyles.sectionLabel}`}>{m.vocabulary.usageAndExamples}</span>
          <ChevronDown aria-hidden size={16} className="me-1 shrink-0 group-open/explanation:rotate-180" />
        </summary>
        {explanation}
      </details>}
    </div>
  );

  return (
    <div className="flex h-[min(32rem,75dvh)] flex-col font-sans md:block md:h-auto md:max-h-[calc(100dvh-4rem)] md:overflow-y-auto md:overscroll-contain md:p-8">
      <header className="shrink-0 px-5 pt-5 pe-16 max-md:max-h-[35%] max-md:overflow-y-auto no-scrollbar md:p-0 md:pe-10">
        <div className="flex items-center gap-1 pe-10">
          <DialogTitle dir="auto" lang={item.tgtLang} className="min-w-0 break-words font-serif text-3xl font-bold">{headword.content}</DialogTitle>
        </div>
        {failure}
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain no-scrollbar px-5 pb-5 md:contents">
        <div className="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
          <i>{pos}</i>
          <span dir="ltr">{item.tgtLang === "ar" ? sound?.ipa : definition.ipaLemma || (!definition.lemma && definition.ipaForm)}</span>
          <PronounceButton reading={sound} observe={headword.observe} iconOnly text={lemma} tgtLang={item.tgtLang} label={m.reader.annotationCard.pronounceWord}
              className="size-8 justify-center rounded-none border-0 p-0" />
        </div>
        {player.error && <p role="status" className="text-sm">{player.error === "busy" ? m.reader.listen.busy : m.reader.listen.unavailable}</p>}
        <DialogDescription className={selector ? "sr-only" : "mt-1 break-words font-serif text-xl font-medium text-foreground"}><bdi lang={item.srcLang}>{definition.gloss}</bdi></DialogDescription>

        <div className="mt-5 space-y-4">
          {selector}
          <EntrySection title={m.vocabulary.inContext} action={navigation}>
            <div className="flex flex-wrap items-center gap-2 px-3 pt-2">
              <strong dir="auto" lang={item.tgtLang} className="font-serif text-lg">{definition.form}</strong>
              {star}
              {definition.form !== lemma && <>
                <span className="text-sm text-muted-foreground" dir="ltr">{formIpa}</span>
                {sentenceButton(definition.form, "form", m.reader.annotationCard.pronounceWord)}
              </>}
            </div>
            <div className="grid gap-4 p-3 sm:grid-cols-2 sm:gap-8">
              {passages.map(({ lang, slice, text, color }) => (
                <div key={lang} className="min-w-0">
                  <div className={`mb-1 flex min-h-7 items-center gap-1 font-mono text-xs ${color ?? ""}`}>
                    {getLangLabel(lang, m.langs)}
                    {slice === sentence.tgt && sentenceButton(
                      contextText, "context", m.reader.annotationCard.playSentence,
                      clusters.length ? observePassage(clusters) : fallback.observe
                    )}
                  </div>
                  <div dir="auto" lang={lang} className="break-words font-serif text-lg leading-relaxed">
                    {renderPassage(slice, lang, text)}
                  </div>
                </div>
              ))}
            </div>
          </EntrySection>
          {explanation && <EntrySection title={m.vocabulary.usageAndExamples}>
            {explanation}
          </EntrySection>}
        </div>
        <footer className="mt-5 border-t border-border pt-2.5">
          <cite dir="auto" className="block break-words font-serif text-sm text-muted-foreground">{item.documentTitle}</cite>
        </footer>
      </div>
    </div>
  );
}


function SpokenExample({ text, lang, button }: {
  text: string;
  lang: string;
  button: (sentence: string, observe?: ObservePronunciation) => React.ReactNode;
}) {
  const speech = useAnnotationSpeech(text, true);
  return <p dir="auto" lang={lang} className="font-serif text-lg">
    {speech.content}{" "}{button(speech.sentence, speech.observe)}
  </p>;
}
