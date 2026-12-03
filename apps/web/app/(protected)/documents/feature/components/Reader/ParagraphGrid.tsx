"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/lib/utils";

import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { readerFonts } from "@/lib/reader-font";
import type { TranslateResponse } from "../../types/translate";
import { Separator } from "@/components/ui/separator";

import { HoverText } from "@/app/(protected)/documents/feature/components/HoverText/HoverText";
import type { ObserveDefinitionPassage } from "../HoverText/useSpokenPassage";
import type { ListenSelection } from "../HoverText/ListenText";
import type { BlurMode } from "../../types/blur";
import type { LoadedDocumentImage, SavedPageBlock } from "../../types/document";
import type { ReaderSession } from "../../types/readerSession";
import layout from "./ReaderLayout.module.css";
import { getBlockStyle } from "./blockStyle";

export type ReaderPane = "study" | "help";

type ParagraphGridProps = {
  session: ReaderSession | null;
  translation: TranslateResponse | null;
  sourceText: string;
  hideHelp: boolean;
  documentId: number;
  pageBlocks: SavedPageBlock[];
  documentImages: LoadedDocumentImage[];
  isSwapped: boolean;
  expandedPane: ReaderPane | null;

  // Blur
  blurMode: BlurMode;
  blurredSource: Set<number>;
  setBlurredSource: React.Dispatch<React.SetStateAction<Set<number>>>;

  studyBorderClassName: string;
  helpBorderClassName: string;

  // Highlight + hover
  hoveredReferenceIndex: number | null;
  sourceHighlightIndices: number[];
  targetHighlightIndices: number[];
  sourceHighlightClassName: string;
  targetHighlightClassName: string;
  onSourceHover?: (idx: number | null) => void;
  onTargetHover?: (idx: number | null) => void;

  // Target click
  onTargetWordClick?: (idx: number, el: HTMLElement, observe: ObserveDefinitionPassage) => void;
  lookupOpen: boolean;
  listenScope: BlurMode | null;
  onListen: ListenSelection["onPlay"];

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
      tag: string | null;
    }
  | {
      kind: "image";
      key: React.Key;
      imageId: number;
      alt: string | null;
    };

const DOUBLE_TAP_MS = 350;
const IMAGE_MAX_HEIGHT_PX = 400;
const IMAGE_MAX_WIDTH_RATIO = 0.8;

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
// -- Paragraph rows are already separated by grid rows + separators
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
  sourceText,
  hideHelp,
  documentId,
  pageBlocks,
  documentImages,
  isSwapped,
  expandedPane,
  blurMode,
  blurredSource,
  setBlurredSource,
  hoveredReferenceIndex,
  sourceHighlightIndices,
  targetHighlightIndices,
  studyBorderClassName,
  helpBorderClassName,
  sourceHighlightClassName,
  targetHighlightClassName,
  onSourceHover,
  onTargetHover,
  onTargetWordClick,
  lookupOpen,
  listenScope,
  onListen,
  className,
}: ParagraphGridProps) {
  // -------------------------
  // Derived render helpers
  // -------------------------
  const { readerFont } = useUserPreferences();
  const alignment = session?.alignment;
  const reference = isSwapped ? alignment?.tgt : alignment?.src;
  const previewIndex = hideHelp ? hoveredReferenceIndex : null;
  const previewSentence = blurMode === "sentence" && previewIndex !== null ? reference?.sentIds[previewIndex] : undefined;
  const previewParagraph = blurMode === "paragraph" && previewIndex !== null ? reference?.parIds[previewIndex] : undefined;
  const preview = useMemo(() => {
    const paragraphs = new Map<number, { original: string; translated: string | null }>();
    if (alignment) return paragraphs;
    if (translation) {
      for (const p of translation.paragraphs) {
        paragraphs.set(p.parId, {
          original: p.sentences.map(s => s.source).join(" "),
          translated: p.sentences.map(s => s.target.trim()).join(" "),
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
  }, [alignment, translation, sourceText, pageBlocks]);

  const orderedParIds = useMemo(
    () => alignment ? buildOrderedParIds(alignment) : Array.from(preview.keys()),
    [alignment, preview]
  );
  const tgtParToWordIds = useMemo(
    () => alignment ? buildTgtParToWordIds(alignment) : {},
    [alignment]
  );
  const imageIds = useMemo(
    () => new Set(documentImages.map((image) => image.id)),
    [documentImages]
  );
  const rootRef = useRef<HTMLDivElement | null>(null);
  const lastTap = useRef<{ word: HTMLElement; time: number } | null>(null);
  const [tap, setTap] = useState<{ index: number; word: HTMLElement } | null>(null);
  const tapMapping = isSwapped ? alignment?.align.srcToTgt : alignment?.align.tgtToSrc;
  const alignedTapIndices = tap ? tapMapping?.[tap.index] ?? [] : null;

  useEffect(() => {
    if (!tap) return;
    const clearTap = () => {
      lastTap.current = null;
      setTap(null);
    };
    const dismissOutside = (event: MouseEvent) => {
      if (event.target instanceof Node && !tap.word.contains(event.target)) clearTap();
    };
    const mobile = window.matchMedia("(width < 48rem)");
    mobile.addEventListener("change", clearTap);
    document.addEventListener("click", dismissOutside, true);
    return () => {
      mobile.removeEventListener("change", clearTap);
      document.removeEventListener("click", dismissOutside, true);
    };
  }, [tap]);

  function activateStudyWord(index: number, word: HTMLElement, detail: number, observe: ObserveDefinitionPassage) {
    // Keyboard and assistive activations have no pointer click count.
    if (detail > 0 && window.matchMedia("(width < 48rem)").matches) {
      const time = performance.now();
      const previous = lastTap.current;
      if (previous?.word !== word || time - previous.time > DOUBLE_TAP_MS) {
        lastTap.current = { word, time };
        setTap({ index, word });
        return;
      }
    }
    lastTap.current = null;
    setTap(null);
    onTargetWordClick?.(index, word, observe);
  }

  const [gridWidth, setGridWidth] = useState<number | null>(null);
  const [imageNaturalSizes, setImageNaturalSizes] = useState<
    Record<number, { width: number; height: number }>
  >({});
  const rows = useMemo(
    () => buildRows(pageBlocks, orderedParIds),
    [pageBlocks, orderedParIds]
  );
  // Cap figures against the measured reader width in both split and expanded views.
  const maxImageWidth = gridWidth
    ? Math.max(gridWidth * IMAGE_MAX_WIDTH_RATIO, 0)
    : null;

  useEffect(() => {
    const node = rootRef.current;
    if (!node) return;

    const updateGridWidth = () => {
      setGridWidth(node.clientWidth);
    };

    updateGridWidth();

    const observer = new ResizeObserver(updateGridWidth);
    observer.observe(node);

    return () => {
      observer.disconnect();
    };
  }, []);

  return (
    <div
      data-reader-scroll
      ref={rootRef}
      onPointerDownCapture={event => {
        if (!lastTap.current?.word.contains(event.target as Node)) lastTap.current = null;
      }}
      onPointerCancel={() => { lastTap.current = null; }}
      onScroll={() => { lastTap.current = null; }}
      className={cn(
        "relative h-full overflow-y-auto overscroll-y-contain no-scrollbar",
        className
      )}
    >
      <div className="min-h-full py-8">
        {rows.map((row, idx) => {
          // -------------------------
          // Image row
          // -------------------------
          if (row.kind === "image") {
            // Skip stale references if the page points at an image that was not loaded
            if (!imageIds.has(row.imageId)) return null;

            const naturalSize = imageNaturalSizes[row.imageId];
            const renderedWidth =
              naturalSize && maxImageWidth
                ? Math.round(
                    naturalSize.width *
                      Math.min(
                        maxImageWidth / naturalSize.width,
                        IMAGE_MAX_HEIGHT_PX / naturalSize.height
                      )
                  )
                : null;

            return (
              <React.Fragment key={row.key}>
                <div data-reading-row className={layout.row}>
                  <div className="col-span-full flex justify-center py-2">
                    <figure
                      className="
                      mx-auto flex max-w-full flex-col
                      gap-3 overflow-hidden rounded-xl
                      border border-border bg-background p-3
                    "
                      style={
                        renderedWidth
                          ? { width: `${renderedWidth}px` }
                          : undefined
                      }
                    >
                      {/* -------------------------
                       * Get image data from database by imageId
                       * -- /api/documents/[documentId]/images/[imageId]
                       * ------------------------- */}
                      <img
                        src={`/api/documents/${documentId}/images/${row.imageId}`}
                        alt={row.alt ?? ""}
                        loading="lazy"
                        onLoad={(event) => {
                          const { naturalWidth, naturalHeight } =
                            event.currentTarget;
                          if (!naturalWidth || !naturalHeight) return;

                          setImageNaturalSizes((prev) => {
                            const prevSize = prev[row.imageId];
                            if (
                              prevSize?.width === naturalWidth &&
                              prevSize?.height === naturalHeight
                            ) {
                              return prev;
                            }

                            return {
                              ...prev,
                              [row.imageId]: {
                                width: naturalWidth,
                                height: naturalHeight,
                              },
                            };
                          });
                        }}
                        className="mx-auto block h-auto max-h-[25rem] w-full rounded-md"
                      />
                    </figure>
                  </div>
                </div>

                {idx < rows.length - 1 && (
                  <div className={layout.row}>
                    <div className="col-span-full py-4">
                      <Separator />
                    </div>
                  </div>
                )}
              </React.Fragment>
            );
          }

          // -------------------------
          // Text row
          // -- Render the next aligned source/target paragraph pair
          // -------------------------
          const blockStyle = getBlockStyle(row.tag);
          const referenceTextClass = cn(blockStyle.textClassName, "text-foreground/80");

          let study: React.ReactNode;
          let help: React.ReactNode;
          if (session) {
            const srcIdxs = session.alignment.src.parToWordIds[row.parId];
            const srcSlice = sliceWordsSpaces(
              session.alignment.src.words,
              session.alignment.src.spaces,
              srcIdxs
            );

            if (!srcSlice) return null;

            // The grid row provides the paragraph gap / strip the stored break to avoid doubling it
            srcSlice.spaces = stripTrailingParagraphBreak(srcSlice.spaces);

            const tgtSlice =
              sliceWordsSpaces(
                session.alignment.tgt.words,
                session.alignment.tgt.spaces,
                tgtParToWordIds[row.parId]
              ) ?? emptyTextSlice();

            tgtSlice.spaces = stripTrailingParagraphBreak(tgtSlice.spaces);

            // Pick the blur maps and slices together so a swap keeps word IDs tied to the right pane.
            const sourceBlock = isSwapped
              ? session.alignment.tgt
              : session.alignment.src;
            const sourceSlice = isSwapped ? tgtSlice : srcSlice;
            const targetSlice = isSwapped ? srcSlice : tgtSlice;
            study = (
              <HoverText
                sentenceIds={(isSwapped ? session.alignment.src : session.alignment.tgt).sentIds}
                previewSentence={previewSentence}
                words={targetSlice.words}
                spaces={targetSlice.spaces}
                indexOffset={targetSlice.offset}
                disabled={lookupOpen}
                listen={listenScope && expandedPane !== "help" ? {
                  scope: listenScope,
                  sentIds: (isSwapped ? session.alignment.src : session.alignment.tgt).sentIds,
                  onPlay: onListen,
                } : undefined}
                onHover={onTargetHover}
                highlightClassName={targetHighlightClassName}
                highlightIndices={tap ? [tap.index] : targetHighlightIndices}
                onWordClick={activateStudyWord}
                indentFirstLine={blockStyle.indentFirstLine}
                className={blockStyle.textClassName}
              />
            );
            help = (
              <HoverText
                words={sourceSlice.words}
                previewSentence={previewSentence}
                spaces={sourceSlice.spaces}
                indexOffset={sourceSlice.offset}
                listen={listenScope && expandedPane === "help" ? {
                  scope: listenScope,
                  sentIds: sourceBlock.sentIds,
                  onPlay: onListen,
                } : undefined}
                onHover={onSourceHover}
                highlightClassName={sourceHighlightClassName}
                highlightIndices={alignedTapIndices ?? sourceHighlightIndices}
                revealHighlighted={!!tap || lookupOpen}
                blur={hideHelp ? {
                  mode: blurMode,
                  sentIds: sourceBlock.sentIds,
                  parIds: sourceBlock.parIds,
                  sentToWordIds: sourceBlock.sentToWordIds,
                  parToWordIds: sourceBlock.parToWordIds,
                  blurred: blurredSource,
                  setBlurred: setBlurredSource,
                } : undefined}
                indentFirstLine={blockStyle.indentFirstLine}
                className={referenceTextClass}
              />
            );
          } else {
            const paragraph = preview.get(row.parId);
            if (!paragraph) return null;
            const renderText = (value: string | null, isHelp: boolean) => (
              <p aria-hidden={value === null || undefined} className={cn(
                readerFonts[readerFont].className, "whitespace-pre-wrap text-left",
                isHelp ? referenceTextClass : blockStyle.textClassName,
                blockStyle.indentFirstLine && "indent-[1.5em]",
                value !== null && isHelp && hideHelp && ["select-none", layout.blurredText],
              )}>
                {value ?? (
                  <span className="select-none box-decoration-clone rounded bg-muted-foreground/20 text-transparent motion-safe:animate-pulse">
                    {paragraph.original}
                  </span>
                )}
              </p>
            );
            study = renderText(isSwapped ? paragraph.original : paragraph.translated, false);
            help = renderText(isSwapped ? paragraph.translated : paragraph.original, true);
          }

          return (
            <React.Fragment key={row.key}>
              <div data-reading-row data-preview-paragraph={row.parId === previewParagraph || undefined} className={layout.row}>
                <div className={cn(layout.cell, studyBorderClassName)} inert={expandedPane === "help"}>
                  <div className={blockStyle.wrapperClassName}>{study}</div>
                </div>

                <div className={cn(layout.cell, helpBorderClassName)} inert={expandedPane === "study"}>
                  <div className={blockStyle.wrapperClassName}>{help}</div>
                </div>
              </div>

              {/* -------------------------
               * Paragraph Separator Lines
               * ------------------------- */}
              {idx < rows.length - 1 && (
                <div className={cn(layout.row, layout.separator)}>
                  <div className="py-4">
                    <Separator />
                  </div>
                  <div className="py-4"><Separator /></div>
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}
