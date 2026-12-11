"use client";

import { useState, type CSSProperties, type KeyboardEvent } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { ReaderFontPreviewProvider } from "@/components/UserPreferencesProvider";
import { ReaderShell } from "@/app/(protected)/documents/feature/components/ReaderShell";
import { ReaderTypeSettings, defaultTypeSize } from "@/app/(protected)/documents/feature/components/Reader/ReaderTypeSettings";
import { HelpPopover } from "@/app/(protected)/documents/feature/components/HelpInfo/HelpPopover";
import type { ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import type { BlurMode } from "@/app/(protected)/documents/feature/types/blur";
import { useSourceRevealNav } from "@/app/(protected)/documents/feature/hooks/useSourceRevealNav";
import type { ReaderPageStylePreference } from "@/app/(protected)/documents/feature/hooks/useReaderPageStyle";
import { ChapterOpener } from "../reader-study/ChapterOpener";
import { passages, studyPassages } from "./passages";

function SampleReader({ fullPage, poster }: { fullPage: boolean; poster: boolean }) {
  const pages = fullPage ? studyPassages : passages;
  const m = useMessages();
  const [page, setPage] = useState(0);
  const [swapped, setSwapped] = useState(false);
  const [expanded, setExpanded] = useState<ReaderPane | null>(null);
  const [size, setSize] = useState(defaultTypeSize);
  const [preference, setPreference] = useState<ReaderPageStylePreference>("paper");
  const [blur, setBlur] = useState(false);
  const [scope, setScope] = useState<BlurMode>("sentence");
  const { session, pairs } = pages[page];
  const [hidden, setHidden] = useState(() => new Set(session.ui.blurredSource));
  const [hover, setHover] = useState<number | null>(null);
  const [selection, setSelection] = useState<{ index: number; anchor: HTMLElement } | null>(null);
  const [saved, setSaved] = useState(new Set<string>());
  const [sent, setSent] = useState(-1);
  const [par, setPar] = useState(-1);
  const reveal = useSourceRevealNav({ session, isSwapped: swapped, sourceBlurEnabled: blur,
    blurredSource: hidden, setBlurredSource: setHidden, navSentId: sent, setNavSentId: setSent,
    navParId: par, setNavParId: setPar });
  const style = preference === "followApp" ? undefined : preference;
  const key = [page, swapped, selection?.index].join("/");
  const pair = selection && pairs[selection.index];
  const study = swapped ? 0 : 1;
  const reference = swapped ? 1 : 0;
  const word = pair?.[study].replace(/\.$/, "") ?? "";
  function selectPage(next: number) {
    if (next === page || next < 0 || next >= pages.length) return;
    setSelection(null);
    setHover(null);
    setHidden(new Set(pages[next].session.ui.blurredSource));
    setPage(next);
    setSent(-1);
    setPar(-1);
  }
  function shortcuts(event: KeyboardEvent) {
    if (selection || event.defaultPrevented || !(event.target instanceof Element)
      || event.target.closest("input, [role=dialog], [data-reader-shortcuts]")) return;
    if (event.ctrlKey || event.metaKey) {
      if (event.key === "ArrowLeft") selectPage(page - 1);
      else if (event.key === "ArrowRight") selectPage(page + 1);
      else return;
    } else {
      if (expanded || !blur) return;
      switch (event.key) {
        case "ArrowLeft": reveal.prev("sentence"); break;
        case "ArrowRight": reveal.next("sentence"); break;
        case "ArrowUp": reveal.prev("paragraph"); break;
        case "ArrowDown": reveal.next("paragraph"); break;
        default: return;
      }
    }
    event.preventDefault();
  }
  return <div data-page-style={style} onKeyDown={shortcuts} tabIndex={0} aria-label="Sample reader"
    role="region" style={{ "--reader-type-size": size + "px" } as CSSProperties}
    className="border border-border bg-background text-foreground">
    {poster && <ChapterOpener page={page} />}
    <div className="flex h-12 items-center gap-2 px-[3vw]">
      {poster ? <span className="mr-auto font-mono text-[11px] uppercase tracking-wider">Parallel text</span> : <span className="mr-auto font-serif text-xl italic">Weather notes</span>}
      <HelpPopover inert={false} pageStyle={style} />
      <ReaderTypeSettings inert={false} size={size} onSizeChange={setSize} pageStyle={style}
        pageStylePreference={preference} onPageStyleChange={setPreference} />
    </div>
    <div className={poster ? "h-[clamp(19rem,45dvh,36rem)]" : fullPage ? "h-[clamp(21rem,55dvh,40rem)]" : "h-[min(28rem,75dvh)]"}>
      <ReaderShell srcLang="en" tgtLang="fr" srcLangReady langLabels={m.langs} isSwapped={swapped}
        expandedPane={expanded} setExpandedPane={setExpanded} onSwapSides={() => {
          setSelection(null); setHover(null); setSwapped(!swapped);
        }}
        documentId={null} currentPage={null} documentImages={[]} session={session}
        loading={false} checkingSaved={false} loadingStage={null} translation={null}
        pageIndex={page} pageCount={pages.length} onSelectPage={selectPage}
        onPrevPage={() => selectPage(page - 1)} onNextPage={() => selectPage(page + 1)}
        blurMode={scope} onBlurModeChange={setScope} sourceBlurEnabled={blur} onSourceBlurEnabledChange={setBlur}
        msgs={m.reader} interaction={{
          blurredSource: hidden, setBlurredSource: setHidden, sourceHighlightIndices: hover === null ? [] : [hover],
          targetHighlightIndices: hover === null ? [] : [hover], onSourceHover: setHover, onTargetHover: setHover,
          selectedIndex: selection?.index ?? null, selectedSourceIndices: selection ? [selection.index] : [],
          onTargetWordClick: (index, anchor) => setSelection({ index, anchor }),
          popoverOpen: !!selection, anchorEl: selection?.anchor ?? null,
          onPopoverOpenChange: open => { if (!open) setSelection(null); },
          explanationLoading: false, isBookmarked: saved.has(key),
          onToggleBookmark: () => setSaved(previous => {
            const next = new Set(previous);
            if (next.has(key)) next.delete(key); else next.add(key);
            return next;
          }),
          defineData: pair ? { form: word, posForm: pair[2], ipaForm: "", lemma: word, posLemma: pair[2],
            ipaLemma: "", gloss: pair[reference].replace(/\.$/, "").toLowerCase(), srcSentence: "", tgtSentence: "",
            srcParagraph: session.srcText, tgtParagraph: session.tgtText } : null,
          explainData: pair ? { explanation: "", examples: [{
            source: swapped ? session.tgtText : session.srcText, target: swapped ? session.srcText : session.tgtText,
          }] } : null,
        }} />
    </div>
  </div>;
}

export function ReaderExample({ fullPage = false, poster = false }: { fullPage?: boolean; poster?: boolean }) {
  return <ReaderFontPreviewProvider><SampleReader fullPage={fullPage} poster={poster} /></ReaderFontPreviewProvider>;
}
