import { definitionSelectionClass } from "@/lib/appearance";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Maximize2, Star, X } from "lucide-react";
import ReactMarkdown from "react-markdown";
import { EntrySection } from "@/app/components/EntrySection";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { VocabularyExamples } from "./VocabularyExamples";
import { useVocabularyPartners } from "../useVocabularyPartners";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import { getLangColors } from "@/lib/langs";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { buildClusters } from "@/lib/textClusters";
import { useAnnotationSpeech } from "../../../documents/feature/components/Annotate/useAnnotationSpeech";
import { useSpokenPassage } from "../../../documents/feature/components/HoverText/useSpokenPassage";
import type { ObservePronunciation } from "@/app/hooks/usePronunciation";
import { DefinitionPlayback } from "../../../documents/feature/components/Pronounce/DefinitionPlayback";
import { PronunciationIcon } from "../../../documents/feature/components/Pronounce/PronunciationIcon";
import { PronounceButton } from "../../../documents/feature/components/Pronounce/PronounceButton";
import { HighlightedTokenSlice } from "../../../library/feature/components/GlossaryItemCard/HighlightedTokenSlice";
import type { LibraryGlossaryItem } from "../../../library/feature/types/glossaryItem";

export function VocabularyCard({ item, showLanguage, onRemove }: {
  item: LibraryGlossaryItem;
  showLanguage: boolean;
  onRemove: (id: number) => Promise<void>;
}) {
  const m = useMessages();
  const { definition } = item;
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
      setPending(false);
    }
  }

  const star = (
    <Button type="button" variant="ghost" size="icon-sm" disabled={pending}
      title={label} aria-label={`${label} · ${definition.form}`} aria-pressed="true"
      className="group/star shrink-0 cursor-pointer text-amber-600 hover:bg-transparent hover:text-amber-700 dark:text-amber-400 dark:hover:bg-transparent"
      onClick={unstar}>
      <Star className="fill-amber-400 group-hover/star:fill-none" />
    </Button>
  );
  const failure = failed && <p role="alert" className="text-sm text-destructive">{m.library.deleteFailed}</p>;
  return (
    <li className="flex min-w-0 flex-col">
      <Dialog>
        <div className="relative flex-1">
          <DialogTrigger asChild>
            <button type="button" className="group no-scrollbar flex h-40 w-full cursor-pointer flex-col overflow-y-auto max-md:[&>*]:shrink-0 md:h-full md:overflow-visible border border-border-strong bg-card [[data-page-style=softWhite]_&]:bg-subtle dark:bg-popover px-4 pt-4 text-left hover:border-foreground/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue sm:px-5">
              <span className="flex w-full items-baseline justify-between gap-3 pe-9">
                <span lang={item.tgtLang} className="min-w-0 break-words font-serif text-2xl font-bold leading-tight">
                  {definition.form}
                </span>
                {showLanguage && <span className={`shrink-0 font-mono text-xs ${getLangColors(item.tgtLang)?.text ?? ""}`}>
                  {getLangLabel(item.tgtLang, m.langs)}
                </span>}
              </span>
              {definition.posForm && <i className="mt-1 text-sm text-muted-foreground">{definition.posForm}</i>}
              <span className="my-3 max-w-full break-words font-serif text-xl">{definition.gloss}</span>
              <span className="mt-auto flex w-full items-center justify-between gap-4 border-t border-border py-2.5 text-muted-foreground">
                <cite className="min-w-0 break-words font-serif text-sm">{item.documentTitle}</cite>
                <Maximize2 aria-hidden="true" className="size-3.5 shrink-0 group-hover:text-foreground" />
              </span>
            </button>
          </DialogTrigger>
          <div className="absolute end-3 top-4 sm:end-4">{star}</div>
        </div>
        {failure}
        <DialogContent showCloseButton={false} className="block max-w-[calc(100%-1rem)] overflow-hidden rounded-none bg-card [[data-page-style=softWhite]_&]:bg-subtle dark:bg-popover p-0 sm:max-w-4xl">
          <DialogClose aria-label={m.library.close}
            className="group absolute top-4 right-4 grid size-8 cursor-pointer place-items-center bg-card [[data-page-style=softWhite]_&]:bg-subtle dark:bg-popover text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue">
            <X aria-hidden="true" className="size-4" />
            <span aria-hidden="true" className="absolute bottom-1.5 h-px w-3 bg-current opacity-0 group-hover:opacity-100" />
          </DialogClose>
          <VocabularyEntry item={item} star={star} failure={failure} />
        </DialogContent>
      </Dialog>
    </li>
  );
}

function VocabularyEntry({ item, star, failure }: { item: LibraryGlossaryItem; star: ReactNode; failure: ReactNode }) {
  const m = useMessages();
  const { definition, usage } = item;
  const player = usePronunciation();
  const { sentence } = definition.contextAlignment;
  const partners = useVocabularyPartners(item);
  const headword = useAnnotationSpeech(definition.form);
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
    if (!text.trim()) return null;
    const active = player.activeKey === key;
    const label = active ? m.reader.annotationCard.stopPronunciation : playLabel;
    return (
      <button type="button" title={label} aria-label={`${label} · ${text}`} aria-pressed={active}
        className="inline-flex size-7 cursor-pointer items-center justify-center align-middle text-muted-foreground"
        onClick={() => active ? player.stop() : void player.play(text, item.tgtLang, observe, key)}>
        <PronunciationIcon active={active} />
      </button>
    );
  }

  return (
    <div className="flex h-[min(32rem,75dvh)] flex-col font-sans md:block md:h-auto md:max-h-[calc(100dvh-4rem)] md:overflow-y-auto md:overscroll-contain md:p-8">
      <header className="shrink-0 px-5 pt-5 pr-16 max-md:max-h-[35%] max-md:overflow-y-auto no-scrollbar md:p-0 md:pr-10">
        <div className="flex items-center gap-1 pe-10">
          <DialogTitle lang={item.tgtLang} className="min-w-0 break-words font-serif text-3xl font-bold">{headword.content}</DialogTitle>
          {star}
        </div>
        {failure}
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain no-scrollbar px-5 pb-5 md:contents">
        <div className="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
          {definition.posForm && <i>{definition.posForm}</i>}
          {definition.ipaForm && <span>{definition.ipaForm}</span>}
          <DefinitionPlayback.Provider value={{ player }}>
            <PronounceButton observe={headword.observe} iconOnly text={definition.form} tgtLang={item.tgtLang} label={m.reader.annotationCard.pronounceWord}
              className="size-8 justify-center rounded-none border-0 p-0" />
          </DefinitionPlayback.Provider>
        </div>
        <DialogDescription className="mt-1 break-words font-serif text-xl font-medium text-foreground">{definition.gloss}</DialogDescription>
        {definition.lemma && definition.lemma !== definition.form && <p className="mt-1 text-xs text-muted-foreground">
          {m.library.from} <i lang={item.tgtLang}>{definition.lemma}</i>
        </p>}

        <div className="mt-5 space-y-4">
          <EntrySection title={m.vocabulary.inContext}>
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
                  <div lang={lang} className="break-words font-serif text-lg leading-relaxed">
                    {slice.words.length ? <HighlightedTokenSlice spokenCue={slice === sentence.tgt ? spoken?.cue : null} slice={slice} className="leading-relaxed"
                      partnerIds={slice === sentence.tgt ? partners : undefined}
                      partnerClassName="bg-amber-400/15 dark:bg-amber-400/20"
                      highlightClassName={slice === sentence.src ? getLangColors(lang)?.highlight ?? definitionSelectionClass : definitionSelectionClass} /> : <p>{slice === sentence.tgt ? fallback.content : text}</p>}
                  </div>
                </div>
              ))}
            </div>
          </EntrySection>
          {usage.explanation && <EntrySection title={m.vocabulary.usage}>
            <div className="space-y-2 break-words p-3 leading-relaxed"><ReactMarkdown>{usage.explanation}</ReactMarkdown></div>
          </EntrySection>}
          {usage.examples.length > 0 && <EntrySection title={m.reader.annotationCard.examples}>
            <div className="p-3">
              <VocabularyExamples item={item} renderReading={(text, index) => (
                <SpokenExample text={text} lang={item.tgtLang}
                  button={(sentence, observe) => sentenceButton(sentence, `example-${index}`, m.reader.annotationCard.playExample, observe)} />
              )} />
            </div>
          </EntrySection>}
        </div>
        <footer className="mt-5 border-t border-border pt-2.5">
          <cite className="block break-words font-serif text-sm text-muted-foreground">{item.documentTitle}</cite>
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
  return <p lang={lang} className="font-serif text-lg">
    {speech.content}{" "}{button(speech.sentence, speech.observe)}
  </p>;
}
