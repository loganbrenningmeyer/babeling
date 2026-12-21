"use client";

import { useState } from "react";
import Link from "next/link";
import { useMessages } from "@/app/hooks/useMessages";
import { ReaderShell } from "@/app/(protected)/documents/feature/components/ReaderShell";
import type { ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import { useReaderInteraction } from "@/app/(protected)/documents/feature/hooks/useReaderInteraction";
import type { BlurMode } from "@/app/(protected)/documents/feature/types/blur";
import type { DictionaryPage } from "@/app/(protected)/documents/feature/components/Annotate/DictionaryCard";
import garden from "./garden.json";
import market from "./market.json";
import sample from "./sample.json";

function text(pane: { words: string[]; spaces: string[] }) {
  return pane.words.map((word, i) => word + pane.spaces[i]).join("");
}

export type Cards = { ar: DictionaryPage; en: DictionaryPage };
const passages = [
  { name: "The garden", data: garden, hint: "Try شجرة (tree), باب (door) or الكتاب (book)." },
  { name: "The market", data: market, hint: "Play both readings of ذهب (went and gold)." },
  { name: "The train", data: sample, hint: "Try قطار (train) or كتابها (her book)." },
];
const noop = () => {};

export function ArabicReader({ cards }: { cards: (Cards | null)[] }) {
  const [page, select] = useState(0);
  return <Passage key={page} page={page} select={select} cards={cards[page]} />;
}

function Passage({ page, select, cards }: { page: number; select: (index: number) => void; cards: Cards | null }) {
  const sample = passages[page].data;
  const [session] = useState(() => ({
    alignment: sample, srcText: text(sample.src), tgtText: text(sample.tgt),
    ui: { blurredSource: new Set<number>(), navSentId: -1, navParId: -1 },
  }));
  const m = useMessages();
  const [swapped, swap] = useState(true);
  const [expanded, expand] = useState<ReaderPane | null>(null);
  const [mode, setMode] = useState<BlurMode>("word");
  const [hide, setHide] = useState(false);
  const [blurred, setBlurred] = useState(new Set(sample.tgt.words.keys()));
  const interaction = useReaderInteraction({
    session, isSwapped: swapped, documentId: null, pageId: null, srcLang: "ar", tgtLang: "en",
    sourceBlurEnabled: hide, blurredSource: blurred, setBlurredSource: setBlurred, updateCachedUi: noop,
  });
  function resetBlur(enabled: boolean, studyArabic = swapped) {
    setHide(enabled);
    setBlurred(new Set((studyArabic ? sample.tgt : sample.src).words.keys()));
  }
  return <main className="mx-auto flex h-[94dvh] w-full max-w-6xl flex-col gap-4 p-4 md:p-8">
    <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-4">
      <h1 className="font-serif text-2xl">Arabic reader <span className="font-mono text-sm text-teal-700">BETA</span></h1>
      <div className="flex flex-wrap gap-4 text-sm text-index-blue underline underline-offset-4">
        {process.env.NODE_ENV === "development" && <Link href="/preview/arabic/pronunciation">Pronunciation lab</Link>}
        <Link href="/browse?input=paste">Try your own text →</Link>
      </div>
    </div>
    <div className="space-y-2">
      <nav aria-label="Sample passage" className="flex flex-wrap gap-2">
        {passages.map(({ name }, i) => <button key={name} type="button" aria-pressed={page === i}
          className="rounded-full border px-3 py-1 text-sm aria-pressed:bg-index-blue aria-pressed:text-white"
          onClick={() => select(i)}>{name}</button>)}
      </nav>
      <p className="text-sm text-muted-foreground">{cards
        ? <><span className="hidden md:inline">Click a study word for a Wiktionary definition. </span>
          <span className="md:hidden">Tap a study word twice for its definition. </span>{swapped ? passages[page].hint : "Try a highlighted English word. Some Arabic definitions are missing."}</>
        : "Dictionary unavailable. Check the local API and reload this page."}</p>
    </div>
    <div className="min-h-0 flex-1">
      <ReaderShell sampleReferenceDictionary={cards?.[swapped ? "en" : "ar"] ?? null} sampleDictionary={cards?.[swapped ? "ar" : "en"] ?? null} srcLang="ar" srcLangReady tgtLang="en" langLabels={m.langs} isSwapped={swapped}
        expandedPane={expanded} setExpandedPane={expand} onSwapSides={() => { resetBlur(hide, !swapped); swap(!swapped); }}
        documentId={null} currentPage={null} documentImages={[]} session={session} loading={false}
        checkingSaved={false} loadingStage={null} translation={null} pageIndex={0} pageCount={1}
        onSelectPage={noop} onPrevPage={noop} onNextPage={noop}
        blurMode={mode} onBlurModeChange={setMode} sourceBlurEnabled={hide} onSourceBlurEnabledChange={resetBlur}
        interaction={{ ...interaction, blurredSource: blurred, setBlurredSource: setBlurred }} msgs={m.reader} />
    </div>
    <footer className="text-xs text-muted-foreground">
      Definitions adapted from <a className="underline" href="https://ar.wiktionary.org/">Arabic Wiktionary</a> and{" "}
      <a className="underline" href="https://kaikki.org/dictionary/rawdata.html">Wiktionary via Kaikki</a> ·{" "}
      <a className="underline" href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA</a>
    </footer>
  </main>;
}
