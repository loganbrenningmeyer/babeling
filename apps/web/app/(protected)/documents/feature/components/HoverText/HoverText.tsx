import React from "react";
import { useMemo, useState } from "react";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { readerFonts } from "@/lib/reader-font";
import { cn } from "@/lib/utils";

import type { BlurMode } from "../../types/blur";
import { buildClusters } from "@/lib/textClusters";

import { ListenText, type ListenSelection } from "./ListenText";
import { useSpokenPassage, type ObserveDefinitionPassage } from "./useSpokenPassage";
import layout from "../Reader/ReaderLayout.module.css";
import listenStyles from "./ListenText.module.css";

type IdToWords = Record<number, number[]>;

type BlurConfig = {
  mode: BlurMode;
  sentIds: number[];
  parIds: number[];
  sentToWordIds: IdToWords;
  parToWordIds: IdToWords;
  blurred?: Set<number>;
  setBlurred?: React.Dispatch<React.SetStateAction<Set<number>>>;
};

type HoverTextProps = {
  words: string[];
  spaces: string[];
  indexOffset?: number;
  sentenceIds?: number[];
  previewSentence?: number;
  highlightIndices?: number[];
  selectedIndices?: number[];
  revealHighlighted?: boolean;
  highlightClassName: string;
  onHover?: (index: number | null) => void;
  onBlurPreview?: (id: number | null) => void;
  onWordClick?: (index: number, el: HTMLElement, detail: number, observe: ObserveDefinitionPassage) => void;
  blur?: BlurConfig;
  listen?: ListenSelection;
  disabled?: boolean;
  className?: string;
};

function blurIndexAtPointer(event: React.MouseEvent<HTMLParagraphElement>) {
  const target = event.target instanceof Element && event.target.closest<HTMLElement>("[data-blur-index]");
  if (target) return Number(target.dataset.blurIndex);

  // In the blank area at a line end, use the nearest word on that line.
  let nearest: number | undefined;
  let nearestY = Infinity;
  let nearestX = Infinity;
  for (const word of event.currentTarget.querySelectorAll<HTMLElement>("[data-blur-index]")) {
    for (const rect of word.getClientRects()) {
      const y = Math.max(rect.top - event.clientY, event.clientY - rect.bottom, 0);
      const x = Math.max(rect.left - event.clientX, event.clientX - rect.right, 0);
      if (y < nearestY || (y === nearestY && x < nearestX)) {
        nearest = Number(word.dataset.blurIndex);
        nearestY = y;
        nearestX = x;
      }
    }
  }
  return nearest;
}

export function HoverText({
  words,
  spaces,
  indexOffset = 0,
  sentenceIds,
  previewSentence,
  highlightIndices = [],
  selectedIndices = [],
  revealHighlighted = false,
  highlightClassName,
  onHover,
  onBlurPreview,
  onWordClick,
  blur,
  listen,
  disabled,
  className,
}: HoverTextProps) {
  const { spoken, observePassage } = useSpokenPassage();
  const { readerFont } = useUserPreferences();
  const clusters = useMemo(() => buildClusters(words, spaces), [words, spaces]);

  // Toggle blur/unblur (initially all blurred source)
  const [internalBlurred, internalSetBlurred] = useState<Set<number>>(() =>
    blur ? new Set(words.map((_, i) => i)) : new Set()
  );

  const blurred = blur?.blurred ?? internalBlurred;
  const setBlurred = blur?.setBlurred ?? internalSetBlurred;

  // -------------------------
  // Toggle source blur by word / sentence / paragraph
  // -------------------------
  const toggleBlur = (i: number) => {
    // Do not blur target text
    if (!blur) return;

    setBlurred((prev) => {
      const next = new Set(prev);
      const wordIsBlurred = next.has(i);

      // Word blur
      if (blur.mode === "word") {
        if (wordIsBlurred) {
          next.delete(i);
        } else {
          next.add(i);
        }
        return next;
      }

      // Sentence blur
      if (blur.mode === "sentence") {
        const sentId = blur.sentIds[i];
        const idxs = blur.sentToWordIds[sentId];
        for (const j of idxs) {
          // Toggle sentence with clicked word
          if (next.has(j) === wordIsBlurred) {
            if (next.has(j)) {
              next.delete(j);
            } else {
              next.add(j);
            }
          }
        }
        return next;
      }

      // Paragraph blur
      if (blur.mode === "paragraph") {
        const parId = blur.parIds[i];
        const idxs = blur.parToWordIds[parId];
        for (const j of idxs) {
          // Toggle paragraph with clicked word
          if (next.has(j) === wordIsBlurred) {
            if (next.has(j)) {
              next.delete(j);
            } else {
              next.add(j);
            }
          }
        }
        return next;
      }

      return next;
    });
  };

  // -------------------------
  // (source): blur / (target): explain
  // -------------------------
  const handleClick = (i: number, e: React.MouseEvent) => {
    // If blur is enabled, click toggles blur
    if (!onWordClick && window.matchMedia("(width < 48rem)").matches) onHover?.(i);
    if (blur) toggleBlur(i);
    // Otherwise, use click handler
    onWordClick?.(i, e.currentTarget as HTMLElement, e.detail, scope => {
      const group = scope === "paragraph" ? clusters : clusters.filter(cluster =>
        sentenceIds?.[indexOffset + cluster.anchorLocalIndex] === sentenceIds?.[i]
      );
      return observePassage(group);
    });
  };

  function renderSpace(space: string) {
    if (!space) return null;

    // Split on newlines and insert <br/>
    const parts = space.split("\n");

    // If there are no newlines, just render the string
    if (parts.length === 1) return parts[0];

    const out: React.ReactNode[] = [];
    for (let k = 0; k < parts.length; k++) {
      if (k > 0) out.push(<br key={`br-${k}`} />);
      // Render the chunk after each newline (could be indentation spaces)
      if (parts[k].length > 0) out.push(parts[k]);
    }
    return out;
  }

  const highlightSet = new Set(highlightIndices);
  const selectedSet = new Set(selectedIndices);
  const hoverMark = "bg-index-blue/[0.14] dark:bg-index-blue/20";
  const selectionMark = "bg-amber-400/25 dark:bg-amber-400/30";
  const marks = clusters.map(cluster => {
    if (!cluster.wordText) return "";
    if (spoken) return spoken.cue && cluster.start >= spoken.cue.first && cluster.start <= spoken.cue.last ? highlightClassName : "";
    let hovered = false;
    for (let i = cluster.start; i <= cluster.end; i++) {
      if (!/[\p{L}\p{N}]/u.test(words[i])) continue;
      if (selectedSet.has(indexOffset + i)) return selectionMark;
      if (highlightSet.has(indexOffset + i)) hovered = true;
    }
    return hovered ? hoverMark : "";
  });
  const isConcealed = (position: number) => {
    const cluster = clusters[position];
    return blur && cluster && blurred.has(indexOffset + cluster.anchorLocalIndex)
      && marks[position] !== selectionMark && !(revealHighlighted && marks[position]);
  };
  const previewIds = sentenceIds ?? blur?.sentIds;
  const isPreviewed = (localIndex: number) => previewSentence !== undefined
    && previewIds?.[indexOffset + localIndex] === previewSentence;
  const areaBlur = !listen && blur?.mode !== "word" ? blur : undefined;
  const previewScope = onBlurPreview ? areaBlur : undefined;


  return (
    <p
      onClick={areaBlur && (event => {
        if (event.target instanceof Element && event.target.closest("[data-blur-word]")) return;
        if (window.getSelection()?.isCollapsed === false) return;
        const index = blurIndexAtPointer(event);
        if (index !== undefined) toggleBlur(index);
      })}
      onPointerMove={previewScope && (event => {
        if (event.pointerType !== "mouse") return;
        const index = previewScope.mode === "paragraph" ? indexOffset : blurIndexAtPointer(event);
        const ids = previewScope.mode === "paragraph" ? previewScope.parIds : previewScope.sentIds;
        onBlurPreview?.(index === undefined ? null : ids[index] ?? null);
      })}
      onPointerLeave={previewScope && (event => {
        if (event.pointerType === "mouse") onBlurPreview?.(null);
      })}
      className={cn(
        readerFonts[readerFont].className,
        "whitespace-pre-wrap text-left",
        areaBlur && "cursor-pointer",
        disabled ? "pointer-events-none" : "",  
        className
      )}
    >
      {listen ? (
        <ListenText clusters={clusters} words={words} spaces={spaces} offset={indexOffset} listen={listen}
          isPreviewed={isPreviewed} highlightClassName={highlightClassName} />
      ) : clusters.map((c, position) => {
        // The cluster keeps punctuation attached for wrapping. Only the word receives the mark.
        const baseIndex = c.anchorLocalIndex + indexOffset;
        const speaking = !!spoken && c.start >= spoken.start && c.end <= spoken.end;
        const markClass = marks[position];
        const joinNext = markClass && marks[position + 1] === markClass
          && !c.afterWord && !clusters[position + 1]?.beforeWord && !/[\r\n]/.test(c.afterSpace);
        const isBlurred = isConcealed(position);
        const glyphClass = isBlurred ? cn("inline-block", layout.blurredText) : undefined;

        return (
          <span key={baseIndex} data-hover-cluster="" data-blur-index={areaBlur ? baseIndex : undefined} className="inline">
            <span
              data-speaking={speaking || undefined}
              data-study-sentence={sentenceIds?.[baseIndex]}
              data-preview-underline={(!isBlurred && isPreviewed(c.anchorLocalIndex)) || undefined}
              className={cn("inline-block", sentenceIds && listenStyles.ink)}
            >
              {c.beforeWord && <span className={glyphClass}>{c.beforeWord}</span>}
              {c.wordText && (
                <span
                  data-blur-word={areaBlur ? "" : undefined}
                  onPointerEnter={event => {
                    if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) onHover?.(baseIndex);
                  }}
                  onPointerLeave={event => {
                    if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) onHover?.(null);
                  }}
                  onClick={event => handleClick(baseIndex, event)}
                  className={cn("cursor-pointer touch-manipulation", markClass)}
                >
                  <span className={glyphClass}>{c.wordText}</span>
                </span>
              )}
              {c.afterWord && <span className={glyphClass}>{c.afterWord}</span>}
            </span>

            <span aria-hidden data-speaking={(speaking && c.end < spoken.end) || undefined}
              data-preview-underline={(!isBlurred && !isConcealed(position + 1) && position + 1 < clusters.length
                && isPreviewed(c.end) && isPreviewed(c.end + 1)) || undefined}
              className={cn("select-none whitespace-pre-wrap", sentenceIds && listenStyles.ink, joinNext && markClass)}>
              {renderSpace(c.afterSpace)}
            </span>
          </span>
        );
      })}
    </p>
  )
}
