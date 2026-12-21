"use client";

import { useState } from "react";
import Link from "next/link";
import { useMessages } from "@/app/hooks/useMessages";
import { ReaderShell } from "@/app/(protected)/documents/feature/components/ReaderShell";
import type { ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import { useReaderInteraction } from "@/app/(protected)/documents/feature/hooks/useReaderInteraction";
import type { BlurMode } from "@/app/(protected)/documents/feature/types/blur";
import sample from "./sample.json";

function text(pane: { words: string[]; spaces: string[] }) {
  return pane.words.map((word, i) => word + pane.spaces[i]).join("");
}

// Saved output from the live translation and Pilot 06 pipeline, with no document writes.
const session = {
  alignment: sample, srcText: text(sample.src), tgtText: text(sample.tgt),
  ui: { blurredSource: new Set<number>(), navSentId: -1, navParId: -1 },
};
const noop = () => {};

export function ArabicReader() {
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
  return <main className="mx-auto flex h-[80dvh] w-full max-w-6xl flex-col gap-4 p-4 md:p-8">
    <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-4">
      <h1 className="font-serif text-2xl">Arabic reader <span className="font-mono text-sm text-teal-700">BETA</span></h1>
      <Link className="text-index-blue underline underline-offset-4" href="/browse?input=paste">Try your own text →</Link>
    </div>
    <p className="text-sm text-muted-foreground">Hover or tap to see linked words. Swap languages to study the other passage. This sample is temporary.</p>
    <div className="min-h-0 flex-1">
      <ReaderShell srcLang="ar" srcLangReady tgtLang="en" langLabels={m.langs} isSwapped={swapped}
        expandedPane={expanded} setExpandedPane={expand} onSwapSides={() => { resetBlur(hide, !swapped); swap(!swapped); }}
        documentId={null} currentPage={null} documentImages={[]} session={session} loading={false}
        checkingSaved={false} loadingStage={null} translation={null} pageIndex={0} pageCount={1}
        onSelectPage={noop} onPrevPage={noop} onNextPage={noop}
        blurMode={mode} onBlurModeChange={setMode} sourceBlurEnabled={hide} onSourceBlurEnabledChange={resetBlur}
        interaction={{ ...interaction, blurredSource: blurred, setBlurredSource: setBlurred }} msgs={m.reader} />
    </div>
  </main>;
}
