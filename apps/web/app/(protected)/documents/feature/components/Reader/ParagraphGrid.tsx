"use client";

import { touchReader, useStudyHold } from "./useStudyHold";
import { hasReaderUnits, readerUnit } from "../../lib/readerUnit";
import { PdfCellPair, PdfSheet, PdfContext, PdfCrop, pdfViewBox } from "@/app/(protected)/documents/feature/components/Reader/PdfLayout";
import { createPortal } from "react-dom";
import { PdfArtwork } from "./PdfArtwork";
import pdfStyles from "./PdfLayout.module.css";
import React, { useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { getLangColors } from "@/lib/langs";
import { cn } from "@/lib/utils";

import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { readerFonts } from "@/lib/reader-font";
import type { TranslateResponse } from "../../types/translate";

import { HoverText } from "@/app/(protected)/documents/feature/components/HoverText/HoverText";
import type { ObserveDefinitionPassage } from "../HoverText/useSpokenPassage";
import type { ObservePronunciation } from "@/app/hooks/usePronunciation";
import type { BlurMode } from "../../types/blur";
import type { LoadedDocumentImage, SavedPageBlock } from "../../types/document";
import type { ReaderHover } from "../../lib/readerHover";
import type { ReaderSession } from "../../types/readerSession";
import layout from "./ReaderLayout.module.css";
import { TypingIndicator } from "./PassageLoading";
import { firstLineStyle, PreviewRuns } from "./epubDisplay";
import { projectAlignedDisplay, projectSentenceDisplay } from "./projectEpubDisplay";
import { getBlockStyle } from "./blockStyle";

export type ReaderPane = "study" | "help";

type ParagraphGridProps = {
  session: ReaderSession | null;
  translation: TranslateResponse | null;
  translating: boolean;
  sourceText: string;
  hideHelp: boolean;
  documentId: number;
  imageBase?: string;
  hiddenRows?: import("../../types/document").HiddenRows;
  pageBlocks: SavedPageBlock[];
  documentImages: LoadedDocumentImage[];
  isSwapped: boolean;
  expandedPane: ReaderPane | null;

  // Blur
  blurMode: BlurMode;
  blurredSource: Set<number>;
  setBlurredSource: React.Dispatch<React.SetStateAction<Set<number>>>;


  // Highlight + hover
  previewBlur: boolean;
  hover?: ReaderHover;
  sourceHighlightIndices: number[];
  targetHighlightIndices: number[];
  sourceHighlightClassName: string;
  targetHighlightClassName: string;
  onSourceHover?: (idx: number | null) => void;
  onTargetHover?: (idx: number | null) => void;

  // Target click
  onTargetWordClick?: (idx: number, el: HTMLElement, observe: ObserveDefinitionPassage) => void;
  annotation: React.ReactNode;
  onCloseAnnotation: () => void;
  selectedIndex: number | null;
  selectedSourceIndices: number[];
  keyboardStudyWords?: boolean;
  passageLanguages?: { study: string; reference: string };
  pageFooter?: React.ReactNode;
  speakingReferenceParagraph?: number | null;
  listenScope: BlurMode | null;
  onListen: (text: string, observe: ObservePronunciation, side: ReaderPane, paragraph: number, tokens: [number, number], wordIndex?: number) => void;

  className?: string;
};

type TextSlice = {
  words: string[];
  spaces: string[];
  offset: number;
};

type ReaderRow =
  | {
      kind: "text";
      key: React.Key;
      parId: number;
      display?: SavedPageBlock["display"];
      tag: string | null;
    }
  | {
      kind: "image";
      key: React.Key;
      imageId: number;
      alt: string | null;
    };

// -------------------------
// Slice words/spaces by word index range
// -- Keeps the original global index offset so hover/alignment still maps correctly
// -------------------------
function sliceWordsSpaces(
  words: string[],
  spaces: string[],
  idxs?: number[]
): TextSlice | null {
  if (!idxs?.length) return null;

  const start = Math.min(...idxs);
  const end = Math.max(...idxs);

  return {
    words: words.slice(start, end + 1),
    spaces: spaces.slice(start, end + 1),
    offset: start,
  };
}

// -------------------------
// Remove paragraph-level trailing newlines
// -- Paragraph rows are already separated by the row gap
// -------------------------
function stripTrailingParagraphBreak(spaces: string[]) {
  if (!spaces.length) return spaces;
  const out = [...spaces];
  const last = out.length - 1;
  out[last] = out[last].replace(/\n+$/, "");
  return out;
}

// -------------------------
// Fallback empty target slice
// -- Defensive only; target alignment should normally exist for each source paragraph
// -------------------------
function emptyTextSlice(): TextSlice {
  return {
    words: [],
    spaces: [],
    offset: 0,
  };
}

// -------------------------
// Build stable ordered paragraph IDs from aligned source text
// -------------------------
function buildOrderedParIds(alignment: ReaderSession["alignment"]) {
  const uniq = Array.from(new Set(alignment.src.parIds));
  uniq.sort((a, b) => a - b);
  return uniq;
}

// Get target paragraph id --> word idx map
function buildTgtParToWordIds(alignment: ReaderSession["alignment"]) {
  const out: Record<number, number[]> = {};
  for (let i = 0; i < alignment.tgt.words.length; i++) {
    const sentId = alignment.tgt.sentIds[i];
    const parId = alignment.src.sentToParIds[sentId];
    (out[parId] ??= []).push(i);
  }
  return out;
}

function buildRows(
  pageBlocks: SavedPageBlock[],
  orderedParIds: number[]
): ReaderRow[] {
  // -------------------------
  // No saved page blocks:
  // -- Fall back to the previous behavior and render pure text paragraphs in order
  // -------------------------
  if (!pageBlocks.length) {
    return orderedParIds.map((parId) => ({
      kind: "text",
      key: `par-${parId}`,
      parId,
      tag: "p",
    }));
  }

  const rows: ReaderRow[] = [];
  const sortedBlocks = [...pageBlocks].sort(
    (a, b) => a.blockIndex - b.blockIndex
  );
  let textRowIndex = 0;

  // -------------------------
  // Walk the persisted page blocks in block_index order
  // -- Text blocks consume the next aligned paragraph
  // -- Image blocks are emitted directly into the render row stream
  // -------------------------
  for (const block of sortedBlocks) {
    if (block.blockType === "image") {
      if (!block.documentImageId) continue;

      rows.push({
        kind: "image",
        key: `image-${block.id}`,
        imageId: block.documentImageId,
        alt: block.alt ?? null,
      });
      continue;
    }

    const parId = orderedParIds[textRowIndex];
    textRowIndex += 1;

    if (parId == null) continue;

    rows.push({
      kind: "text",
      key: `text-${block.id}`,
      parId,
      display: block.display,
      tag: block.tag ?? "p",
    });
  }

  // -------------------------
  // Safety fallback:
  // -- If there are more aligned paragraphs than persisted text blocks,
  //    append the remaining text rows so reader content does not disappear
  // -------------------------
  for (; textRowIndex < orderedParIds.length; textRowIndex++) {
    const parId = orderedParIds[textRowIndex];
    rows.push({
      kind: "text",
      key: `text-fallback-${parId}`,
      parId,
      tag: "p",
    });
  }

  return rows;
}

// -------------------------
// [Source] | [Target] content rows with images interleaved in page-block order
// -------------------------
export function ParagraphGrid({
  session,
  translation,
  translating,
  sourceText,
  hideHelp,
  documentId, imageBase,
  hiddenRows,
  pageBlocks,
  documentImages,
  isSwapped,
  expandedPane,
  blurMode,
  blurredSource,
  setBlurredSource,
  previewBlur,
  hover,
  sourceHighlightIndices,
  targetHighlightIndices,
  sourceHighlightClassName,
  targetHighlightClassName,
  onSourceHover,
  onTargetHover,
  onTargetWordClick,
  onCloseAnnotation,
  annotation,
  selectedIndex,
  selectedSourceIndices,
  keyboardStudyWords,
  passageLanguages,
  pageFooter,
  speakingReferenceParagraph,
  listenScope,
  onListen,
  className,
}: ParagraphGridProps) {
  // -------------------------
  // Derived render helpers
  // -------------------------
  const pdf = useContext(PdfContext);
  const positioned = pdf?.positioned;
  const pdfEmphasis = !!pdf;
  const viewBox = pdf && pdfViewBox(pdf.layout, pdf.trimMargins);
  const [noteHost,setNoteHost]=useState<HTMLDivElement|null>(null);
  const [studySheet,setStudySheet]=useState<HTMLDivElement|null>(null);
  const [helpSheet,setHelpSheet]=useState<HTMLDivElement|null>(null);
  const textRegions = useMemo(() => pdf?.layout.regions.filter(r => r.kind === "text"), [pdf?.layout]);
  const arabicPair = passageLanguages?.study === "ar" || passageLanguages?.reference === "ar";
  const studyBorder = passageLanguages && getLangColors(passageLanguages.study)?.border;
  const referenceBorder = passageLanguages && getLangColors(passageLanguages.reference)?.border;
  const { readerFont } = useUserPreferences();
  const alignment = session?.alignment;
  const reference = isSwapped ? alignment?.tgt : alignment?.src;
  const studyBlock = isSwapped ? alignment?.src : alignment?.tgt;
  const [blurPreview, setBlurPreview] = useState<{ reference: typeof reference; mode: BlurMode; id: number } | null>(null);
  const canPreviewBlur = previewBlur && hideHelp && blurMode !== "word";
  const previewId = canPreviewBlur && blurPreview?.reference === reference && blurPreview?.mode === blurMode
    ? blurPreview.id : undefined;
  const previewSentence = blurMode === "sentence" ? previewId : undefined;
  const previewParagraph = blurMode === "paragraph" ? previewId : undefined;

  function onBlurPreview(id: number | null) {
    setBlurPreview(current => {
      if (id === null) return null;
      if (current?.reference === reference && current?.mode === blurMode && current.id === id) return current;
      return { reference, mode: blurMode, id };
    });
  }
  const preview = useMemo(() => {
    const paragraphs = new Map<number, { original: string; translated: string | null }>();
    if (alignment) return paragraphs;
    if (translation) {
      for (const p of translation.paragraphs) {
        paragraphs.set(p.parId, {
          original: p.sentences.map((s, i) => s.source + (i + 1 < p.sentences.length ? s.sourceGap ?? " " : "")).join(""),
          translated: p.sentences.map(s => s.target.trim()).join((isSwapped ? passageLanguages?.reference : passageLanguages?.study) === "ja" ? "" : " "),
        });
      }
    } else {
      const blocks = pageBlocks.filter(b => b.blockType === "text");
      const originals = blocks.length ? blocks.map(b => b.text ?? "") : sourceText.split(/\n\s*\n/);
      originals.forEach((original, id) => {
        if (original) paragraphs.set(id, { original, translated: null });
      });
    }
    return paragraphs;
  }, [alignment, translation, sourceText, pageBlocks, isSwapped, passageLanguages]);

  const alignedIds = useMemo(
    () => alignment ? buildOrderedParIds(alignment) : [],
    [alignment]
  );
  const orderedParIds = useMemo(() => alignment ? alignedIds : Array.from(preview.keys()), [alignment, alignedIds, preview]);
  const tgtParToWordIds = useMemo(
    () => alignment ? buildTgtParToWordIds(alignment) : {},
    [alignment]
  );
  // Keep paragraph arrays stable across pointer moves so HoverText can reuse
  // its token presentation, punctuation clusters and annotation measurements.
  const paragraphSlices = useMemo(() => {
    const slices = new Map<number, { srcSlice: TextSlice; tgtSlice: TextSlice }>();
    if (!alignment) return slices;
    const { src, tgt } = alignment;
    for (const id of alignedIds) {
      const srcSlice = sliceWordsSpaces(src.words, src.spaces, src.parToWordIds[id]);
      if (!srcSlice) continue;
      const tgtSlice = sliceWordsSpaces(tgt.words, tgt.spaces, tgtParToWordIds[id]) ?? emptyTextSlice();
      // The grid supplies the paragraph gap.
      srcSlice.spaces = stripTrailingParagraphBreak(srcSlice.spaces);
      tgtSlice.spaces = stripTrailingParagraphBreak(tgtSlice.spaces);
      slices.set(id, { srcSlice, tgtSlice });
    }
    return slices;
  }, [alignment, alignedIds, tgtParToWordIds]);
  const imageIds = useMemo(
    () => new Set(documentImages.map((image) => image.id)),
    [documentImages]
  );
  const readerRoot = useStudyHold();
  const [studyTap, setStudyTap] = useState<{ index: number; word: HTMLElement; block: typeof studyBlock } | null>(null);
  const tap = studyTap?.block === studyBlock ? studyTap : null;
  const tapMapping = isSwapped ? alignment?.align.srcToTgt : alignment?.align.tgtToSrc;
  const studyUnit = (index: number) => readerUnit(alignment ?? undefined, false, isSwapped, index);
  const alignedTapIndices = tap ? tapMapping?.[tap.index] ?? [] : null;

  useEffect(() => {
    if (!tap) return;
    const clearTap = () => setStudyTap(null);
    const dismissOutside = (event: MouseEvent) => {
      if (event.target instanceof Node && !tap.word.contains(event.target)) clearTap();
    };
    const mobile = window.matchMedia(touchReader);
    mobile.addEventListener("change", clearTap);
    // iOS may skip click on blank, non-interactive text.
    document.addEventListener("pointerup", dismissOutside, true);
    document.addEventListener("click", dismissOutside, true);
    return () => {
      mobile.removeEventListener("change", clearTap);
      document.removeEventListener("pointerup", dismissOutside, true);
      document.removeEventListener("click", dismissOutside, true);
    };
  }, [tap]);

  const pendingAnchor = useRef<{ word: HTMLElement; top: number } | null>(null);
  const selectedParagraph = selectedIndex === null || !alignment ? undefined : isSwapped
    ? alignment.src.parIds[selectedIndex]
    : alignment.src.sentToParIds[alignment.tgt.sentIds[selectedIndex]];

  useLayoutEffect(() => {
    const anchor = pendingAnchor.current;
    pendingAnchor.current = null;
    const scroll = anchor?.word.closest<HTMLElement>("[data-reader-scroll]");
    if (!anchor || !scroll) return;
    // The note measures the selected word’s line in its layout effect before this frame.
    const frame = requestAnimationFrame(() => {
      if (anchor.word.isConnected) scroll.scrollTop += anchor.word.getBoundingClientRect().top - anchor.top;
    });
    return () => cancelAnimationFrame(frame);
  }, [selectedIndex]);

  function activateStudyWord(index: number, word: HTMLElement, detail: number, observe: ObserveDefinitionPassage) {
    if (annotation && index === selectedIndex) {
      setStudyTap(null);
      onCloseAnnotation();
      return;
    }
    // Keyboard and assistive activations have no pointer click count.
    if (detail > 0 && window.matchMedia(touchReader).matches) {
      if (annotation) onCloseAnnotation();
      onTargetHover?.(null);
      setStudyTap(tap?.word === word ? null : { index, word, block: studyBlock });
      return;
    }
    setStudyTap(null);
    pendingAnchor.current = { word, top: word.getBoundingClientRect().top };
    onTargetWordClick?.(index, word, observe);
  }

  const rows = useMemo(
    () => {
      const all = buildRows(pageBlocks, orderedParIds);
      if (!hiddenRows || hiddenRows[0] !== orderedParIds.length) return all;
      const hidden = new Set(hiddenRows[1].map(i => orderedParIds[i]));
      return all.filter(row => row.kind === "image" || !hidden.has(row.parId));
    },
    [pageBlocks, orderedParIds, hiddenRows]
  );
  const translatedDisplays = useMemo(() => {
    const displays = new Map<number, SavedPageBlock["display"]>();
    const sentences = new Map(translation?.paragraphs.map(p => [p.parId, p.sentences]));
    for (const row of rows) {
      if (row.kind !== "text" || !row.display?.runs?.length) continue;
      const runs = row.display.runs;
      const display = alignment
        ? projectAlignedDisplay(runs, alignment, alignment.src.parToWordIds[row.parId] ?? [], tgtParToWordIds[row.parId] ?? [], pdfEmphasis)
        : projectSentenceDisplay(runs, sentences.get(row.parId) ?? []);
      if (display) displays.set(row.parId, display);
    }
    return displays;
  }, [rows, alignment, translation, tgtParToWordIds, pdfEmphasis]);
  return (
    <div
      ref={readerRoot}
      data-reader-scroll
      className={cn(
        "relative h-full overflow-y-auto overscroll-y-contain no-scrollbar",
        layout.touchReader,
        pageFooter && "flex flex-col",
        className
      )}
    >
      <div className={positioned ? undefined : cn(pageFooter ? "grow shrink-0 py-4" : "min-h-full pt-4 pb-8", layout.passageRows)}>
        {pdf && positioned && viewBox && <div className={cn(layout.row,pdfStyles.spread)}>
          {(["study","help"] as const).map((pane,i)=>{
            const hidden=!!expandedPane && expandedPane!==pane;
            return <div key={pane} data-pdf-viewport={pane} inert={hidden}
              className={pdfStyles.viewport}>
              <PdfSheet viewBox={viewBox} zoom={pdf.zoom} sheetRef={i ? setHelpSheet : setStudySheet}
                mount={i ? undefined : setNoteHost}>
                <PdfArtwork layout={pdf.layout} viewBox={viewBox} selected={i || !annotation ? null : selectedIndex}
                  ready={!!(i ? helpSheet : studySheet)}/>
              </PdfSheet>
            </div>;
          })}
        </div>}
        {rows.map((row) => {
          // -------------------------
          // Image row
          // -------------------------
          if (row.kind === "image") {
            // Skip stale references if the page points at an image that was not loaded
            if (pdf) {
              const region=pdf.layout.regions[row.imageId-1];
              return positioned || !region ? null : <figure key={row.key} data-reading-row data-illustration className="mx-auto w-fit max-w-full">
                <PdfCrop equation={region.kind==="formula"} layout={pdf.layout} box={region.box} alt={row.alt ?? "PDF illustration"} style={{maxWidth:"100%",width:region.box[2]-region.box[0]}}/>
              </figure>;
            }
            if (!imageIds.has(row.imageId)) return null;

            return (
              <div key={row.key} data-reading-row data-illustration className={layout.row}>
                <figure className="col-span-full mx-auto w-full max-w-[80cqw]">
                  {/* -------------------------
                   * Get image data from database by imageId
                   * -- /api/documents/[documentId]/images/[imageId]
                   * ------------------------- */}
                  <img
                    src={`${imageBase ?? `/api/documents/${documentId}/images`}/${row.imageId}`}
                    alt={row.alt ?? ""}
                    loading="lazy"
                    className="mx-auto block h-auto max-h-[40dvh] w-auto max-w-full dark:bg-stone-100"
                  />
                </figure>
              </div>
            );
          }

          // -------------------------
          // Text row
          // -- Render the next aligned source/target paragraph pair
          // -------------------------
          const blockStyle = getBlockStyle(row.tag);
          const translatedDisplay = translatedDisplays.get(row.parId);
          const referenceTextClass = cn(blockStyle.textClassName, "text-foreground/65", expandedPane === "help" && "max-md:text-foreground");

          let study: React.ReactNode;
          let help: React.ReactNode;
          if (session) {
            const slices = paragraphSlices.get(row.parId);
            if (!slices) return null;
            const { srcSlice, tgtSlice } = slices;

            // Pick the blur maps and slices together so a swap keeps word IDs tied to the right pane.
            const sourceBlock = isSwapped
              ? session.alignment.tgt
              : session.alignment.src;
            const sourceSlice = isSwapped ? tgtSlice : srcSlice;
            const targetSlice = isSwapped ? srcSlice : tgtSlice;
            study = (
              <HoverText
                annotation={row.parId === selectedParagraph ? (positioned && noteHost && annotation ? createPortal(annotation,noteHost) : annotation) : null}
                sentenceIds={(isSwapped ? session.alignment.src : session.alignment.tgt).sentIds}
                previewSentence={previewSentence}
                display={isSwapped ? row.display : translatedDisplay}
                align={row.display?.align}
                paragraphIndent={row.display?.verse && !isSwapped ? undefined : row.display?.paragraph?.indent}
                originalWords={(isSwapped ? session.alignment.src : session.alignment.tgt).originalWords}
                words={targetSlice.words}
                spaces={targetSlice.spaces}
                indexOffset={targetSlice.offset}
                listen={listenScope && expandedPane !== "help" ? {
                  scope: listenScope,
                  sentIds: (isSwapped ? session.alignment.src : session.alignment.tgt).sentIds,
                  onPlay: (text, observe, tokens, index) => onListen(text, observe, "study", row.parId, tokens, index),
                } : undefined}
                hoverPane={tap ? undefined : hover?.target}
                onHover={onTargetHover}
                highlightClassName={targetHighlightClassName}
                selectedIndices={selectedIndex === null ? [] : studyUnit(selectedIndex)}
                showUnitFocus={hasReaderUnits(alignment)}
                activeUnitIndex={tap?.index ?? selectedIndex}
                highlightIndices={tap ? studyUnit(tap.index) : targetHighlightIndices}
                onWordClick={activateStudyWord}
                keyboardWords={keyboardStudyWords}
                selectableSpaces={arabicPair}
                wordLanguage={passageLanguages?.study}
                className={blockStyle.textClassName}
              />
            );
            // Keep just the playing paragraph live after a swap so the rest
            // of the reference text still respects Blur.
            help = (
              <HoverText
                display={!isSwapped ? row.display : translatedDisplay}
                align={row.display?.align}
                paragraphIndent={row.display?.verse && isSwapped ? undefined : row.display?.paragraph?.indent}
                originalWords={sourceBlock.originalWords}
                words={sourceSlice.words}
                previewSentence={previewSentence}
                spaces={sourceSlice.spaces}
                indexOffset={sourceSlice.offset}
                listen={listenScope && (expandedPane === "help" || (!expandedPane && row.parId === speakingReferenceParagraph)) ? {
                  scope: listenScope,
                  sentIds: sourceBlock.sentIds,
                  onPlay: (text, observe, tokens, index) => onListen(text, observe, "help", row.parId, tokens, index),
                } : undefined}
                hoverPane={tap ? undefined : hover?.source}
                onHover={onSourceHover}
                selectableSpaces={arabicPair}
                wordLanguage={passageLanguages?.reference}
                onBlurPreview={canPreviewBlur ? onBlurPreview : undefined}
                highlightClassName={sourceHighlightClassName}
                showUnitFocus={hasReaderUnits(alignment)}
                highlightIndices={alignedTapIndices ?? sourceHighlightIndices}
                selectedIndices={selectedSourceIndices}
                revealHighlighted={!!tap}
                blur={hideHelp ? {
                  mode: blurMode,
                  sentIds: sourceBlock.sentIds,
                  parIds: sourceBlock.parIds,
                  sentToWordIds: sourceBlock.sentToWordIds,
                  parToWordIds: sourceBlock.parToWordIds,
                  blurred: blurredSource,
                  setBlurred: setBlurredSource,
                } : undefined}
                className={referenceTextClass}
              />
            );
          } else {
            const paragraph = preview.get(row.parId);
            if (!paragraph) return null;
            const renderText = (value: string | null, isHelp: boolean) => {
              if (value === null) return null;
              const lang = isHelp ? passageLanguages?.reference : passageLanguages?.study;
              const rtl = lang === "ar";
              return (
                <p lang={lang} dir={rtl ? "rtl" : "ltr"} data-arabic-passage={rtl || undefined} className={cn(
                  readerFonts[readerFont].className, "whitespace-pre-wrap text-left",
                  isHelp ? referenceTextClass : blockStyle.textClassName,
                  isHelp && hideHelp && ["select-none", layout.blurredText],
                )} style={{ textAlign: rtl ? "start" : row.display?.align, ...firstLineStyle(
                  row.display?.verse && isHelp === isSwapped ? undefined : row.display?.paragraph?.indent) }}><PreviewRuns text={value}
                  display={isHelp !== isSwapped ? row.display : translatedDisplay} /></p>
              );
            };
            const original = renderText(paragraph.original, !isSwapped);
            const translated = translating && row.parId === orderedParIds[0]
              ? <TypingIndicator />
              : renderText(paragraph.translated, isSwapped);
            study = isSwapped ? original : translated;
            help = isSwapped ? translated : original;
          }

          const region=textRegions?.[row.parId];
          if (pdf && region) {
            return <PdfCellPair key={row.key} className={positioned ? "contents" : layout.row}
              cells={(["study", "help"] as const).map((side, i) => ({
                className: cn(layout.cell, i ? referenceBorder : studyBorder),
                hidden: !!expandedPane && expandedPane !== side,
                region, translated: i ? isSwapped : !isSwapped, column: i, sheet: i ? helpSheet : studySheet,
                paragraph: row.parId, note: !i && !!annotation && selectedParagraph === row.parId,
                children: <div data-annotation-column={!i || undefined}>{i ? help : study}</div>,
              }))} />;
          }
          return (
            <div key={row.key} data-reading-row data-paragraph-layout={row.display?.paragraph ? true : undefined}
              data-gap-before={row.display?.paragraph?.before}
              data-gap-after={row.display?.paragraph?.after} data-heading={/^h[1-6]$/.test(row.tag ?? "") || undefined}
              data-flush={row.display?.paragraph?.indent === "0" || undefined} data-preview-paragraph={row.parId === previewParagraph || undefined} className={layout.row}>
              {/* Move the existing ListenText and its live timing observer with the language. */}
              <div key={isSwapped ? "original" : "translation"} className={cn(layout.cell, studyBorder)} inert={expandedPane === "help"}>
                <div data-annotation-column className={cn(blockStyle.wrapperClassName, row.display && layout.epubMeasure, row.display?.verse && "px-[5%]")}>
                  {study}
                </div>
              </div>

              <div key={isSwapped ? "translation" : "original"} className={cn(layout.cell, referenceBorder)} inert={expandedPane === "study"}>
                <div className={cn(blockStyle.wrapperClassName, row.display && layout.epubMeasure, row.display?.verse && "px-[5%]")}>{help}</div>
              </div>
            </div>
          );
        })}
      </div>
      {pageFooter && (
        <div className={cn("flex w-full shrink-0 justify-center text-center", readerFonts[readerFont].className)}
          style={{ paddingBottom: "max(28px, env(safe-area-inset-bottom, 0px))" }}>
          {pageFooter}
        </div>
      )}
    </div>
  );
}
