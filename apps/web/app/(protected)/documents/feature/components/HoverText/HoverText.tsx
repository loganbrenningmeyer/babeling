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
  revealHighlighted?: boolean;
  highlightClassName: string;
  onHover?: (index: number | null) => void;
  onWordClick?: (index: number, el: HTMLElement, detail: number, observe: ObserveDefinitionPassage) => void;
  blur?: BlurConfig;
  listen?: ListenSelection;
  disabled?: boolean;
  indentFirstLine?: boolean;
  className?: string;
};

export function HoverText({
  words,
  spaces,
  indexOffset = 0,
  sentenceIds,
  previewSentence,
  highlightIndices = [],
  revealHighlighted = false,
  highlightClassName,
  onHover,
  onWordClick,
  blur,
  listen,
  disabled,
  indentFirstLine,
  className,
}: HoverTextProps) {
  const { spoken, observePassage } = useSpokenPassage();
  const { readerFont } = useUserPreferences();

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

  const clusters = useMemo(() => buildClusters(words, spaces), [words, spaces]);
  const highlightSet = new Set(highlightIndices);
  const previewIds = sentenceIds ?? blur?.sentIds;
  const isPreviewed = (localIndex: number) => previewSentence !== undefined
    && previewIds?.[indexOffset + localIndex] === previewSentence;

  return (
    <p 
      className={cn(
        readerFonts[readerFont].className,
        "whitespace-pre-wrap text-left",
        disabled ? "pointer-events-none" : "",  
        className
      )}
    >
      {/* -------------------------
      * First Line Indent
      * ------------------------- */}
      {indentFirstLine && (
        <span
          aria-hidden
          className="inline-block w-[1.5em]"
        />
      )}

      {listen ? (
        <ListenText clusters={clusters} words={words} spaces={spaces} offset={indexOffset} listen={listen}
          isPreviewed={isPreviewed} highlightClassName={highlightClassName} />
      ) : clusters.map((c) => {
        // Taps use the cluster anchor. A highlight on any member colors the whole cluster.
        const baseIndex = c.anchorLocalIndex + indexOffset;
        const speaking = !!spoken && c.start >= spoken.start && c.end <= spoken.end;
        const isHighlighted = spoken
          ? !!spoken.cue && c.start >= spoken.cue.first && c.start <= spoken.cue.last
          : Array.from(
              { length: c.end - c.start + 1 },
              (_, i) => c.start + i + indexOffset
            ).some(idx => highlightSet.has(idx));
        const isBlurred = blur && blurred.has(baseIndex) && !(revealHighlighted && isHighlighted);

        return (
          <span key={baseIndex} className="inline"
            onPointerEnter={event => {
              if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) onHover?.(baseIndex);
            }}
            onPointerLeave={event => {
              if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) onHover?.(null);
            }}
          >
            <span
              data-study-sentence={sentenceIds?.[baseIndex]}
              data-preview-underline={isPreviewed(c.anchorLocalIndex) || undefined}
              onClick={(e) => handleClick(baseIndex, e)}
              className={`inline-block rounded cursor-pointer touch-manipulation transition-colors duration-75 ${
                isHighlighted ? highlightClassName : ""
              }`}
            >
              <span data-speaking={speaking || undefined}
                className={cn("inline-block", sentenceIds && listenStyles.ink, isBlurred && layout.blurredText)}>
                {c.text}
              </span>
            </span>

            <span aria-hidden data-speaking={(speaking && c.end < spoken.end) || undefined}
              data-preview-underline={(isPreviewed(c.end) && isPreviewed(c.end + 1)) || undefined}
              className={cn("select-none whitespace-pre-wrap", sentenceIds && listenStyles.ink)}>
              {renderSpace(c.afterSpace)}
            </span>
          </span>
        );
      })}
    </p>
  )
}
