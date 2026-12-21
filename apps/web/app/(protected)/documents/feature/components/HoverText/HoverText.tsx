import { FormulaWord } from "@/app/(protected)/documents/feature/components/Reader/PdfLayout";
import { clusterLines, firstLineStyle, renderLines, tokenPresentation, runStyle, indentStyle } from "../Reader/epubDisplay";
import type { EpubDisplay } from "../../types/document";
import { definitionSelectionClass } from "@/lib/appearance";
import React from "react";
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { uiDirection } from "@/app/i18n/locales";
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
  originalWords?: Record<number, string>;
  display?: EpubDisplay | null;
  align?: EpubDisplay["align"];
  paragraphIndent?: string;
  words: string[];
  spaces: string[];
  indexOffset?: number;
  sentenceIds?: number[];
  annotation?: React.ReactNode;
  previewSentence?: number;
  showUnitFocus?: boolean;
  activeUnitIndex?: number | null;
  highlightIndices?: number[];
  selectedIndices?: number[];
  revealHighlighted?: boolean;
  highlightClassName: string;
  onHover?: (index: number | null) => void;
  onBlurPreview?: (id: number | null) => void;
  onWordClick?: (index: number, el: HTMLElement, detail: number, observe: ObserveDefinitionPassage) => void;
  keyboardWords?: boolean;
  wordLanguage?: string;
  selectableSpaces?: boolean;
  blur?: BlurConfig;
  listen?: ListenSelection;
  disabled?: boolean;
  className?: string;
};

function blurIndexAtPointer(event: React.MouseEvent<HTMLElement>) {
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
  display, align, paragraphIndent, originalWords,
  words,
  spaces,
  indexOffset = 0,
  sentenceIds,
  annotation,
  previewSentence,
  showUnitFocus,
  activeUnitIndex,
  highlightIndices = [],
  selectedIndices = [],
  revealHighlighted = false,
  highlightClassName,
  onHover,
  onBlurPreview,
  onWordClick,
  keyboardWords = false,
  wordLanguage,
  selectableSpaces = false,
  blur,
  listen,
  disabled,
  className,
}: HoverTextProps) {
  const { spoken, observePassage } = useSpokenPassage();
  const { readerFont, uiLang } = useUserPreferences();
  const presentation = useMemo(() => {
    const original = originalWords
      ? words.map((word, i) => originalWords[indexOffset + i] ?? word)
      : words;
    return tokenPresentation(original, spaces, display?.runs);
  }, [words, spaces, display, originalWords, indexOffset]);
  const visualSpaces = presentation?.displaySpaces ?? spaces;
  const clusters = useMemo(() => buildClusters(words, visualSpaces), [words, visualSpaces]);

  const lines = useMemo(() => clusterLines(clusters, presentation), [clusters, presentation]);
  const passage = useRef<HTMLDivElement>(null);
  const annotationSlot = useRef<HTMLDivElement>(null);
  const selectedWord = selectedIndices[0];
  const selectedCluster = clusters.findIndex(c => indexOffset + c.anchorLocalIndex === selectedWord);
  const hasNote = Boolean(annotation);
  // Keep the card after the entire paragraph in normal flow. Splitting the
  // inline text would turn the selected line into an unjustified final line.
  useLayoutEffect(() => {
    const root = passage.current;
    const slot = annotationSlot.current;
    if (!root || !slot || listen || selectedCluster < 0) return;
    const column = root.closest<HTMLElement>("[data-annotation-column]") ?? root;
    const tokens = Array.from(root.querySelectorAll<HTMLElement>("[data-hover-cluster]"));
    const selected = tokens[selectedCluster]?.firstElementChild as HTMLElement | null;
    if (!selected) return;

    const place = () => {
      // Read the original line positions even when switching words or resizing.
      root.style.removeProperty("--note-height");
      slot.style.top = "";
      const bounds = column.getBoundingClientRect();
      const box = slot.getBoundingClientRect();
      slot.style.setProperty("--card-left", `${bounds.left - box.left}px`);
      slot.style.setProperty("--card-right", `${box.right - bounds.right}px`);

      const line = selected.getBoundingClientRect();
      let end = selectedCluster;
      while (end + 1 < tokens.length &&
        tokens[end + 1].firstElementChild!.getBoundingClientRect().top < line.bottom - 1) end++;
      const height = slot.getBoundingClientRect().height;
      // Fixed PDF pages scale their text layer. Convert screen coordinates
      // back to layout pixels without relying on the word's offset parent.
      const scale = root.closest("[data-pdf-column]") ? box.width / parseFloat(getComputedStyle(slot).width) : 1;
      const offset = (line.bottom - box.top) / (scale || 1);
      slot.style.top = `${offset}px`;
      root.style.setProperty("--note-height", `${height}px`);
      tokens.forEach((token, i) => token.toggleAttribute("data-after-note", i > end));
    };

    place();
    const observer = new ResizeObserver(place);
    for (const element of [root, column, selected, slot]) observer.observe(element);
    document.fonts.addEventListener("loadingdone", place);
    return () => {
      observer.disconnect();
      document.fonts.removeEventListener("loadingdone", place);
      root.style.removeProperty("--note-height");
      tokens.forEach(token => token.removeAttribute("data-after-note"));
    };
  }, [hasNote, selectedCluster, readerFont, listen, words.length, indexOffset, paragraphIndent, lines]);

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
  const rtl = wordLanguage === "ar";
  const handleClick = (i: number, e: React.MouseEvent) => {
    if (selectableSpaces && window.getSelection()?.isCollapsed === false) return;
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
  const selectionMark = definitionSelectionClass;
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
  const keyboardInteractive = keyboardWords && Boolean(onWordClick);

  const tokens = listen ? [] : clusters.map((c, position) => {
    // The cluster keeps punctuation attached for wrapping. Only the word receives the mark.
    const baseIndex = c.anchorLocalIndex + indexOffset;
    const speaking = !!spoken && c.start >= spoken.start && c.end <= spoken.end;
    const markClass = marks[position];
    const joinNext = markClass && marks[position + 1] === markClass
      && !c.afterWord && !clusters[position + 1]?.beforeWord && !/[\r\n]/.test(c.afterSpace);
    const isBlurred = isConcealed(position);
    const glyphClass = isBlurred ? cn(!rtl && "inline-block", layout.blurredText) : undefined;
    const previewWord = !isBlurred && isPreviewed(c.anchorLocalIndex);
    const previewSpace = !isBlurred && !isConcealed(position + 1) && position + 1 < clusters.length
      && isPreviewed(c.end) && isPreviewed(c.end + 1);

    return (
      <span key={baseIndex} data-hover-cluster="" data-blur-index={areaBlur ? baseIndex : undefined} className="inline">
        <span
          data-epub-token=""
          style={{ ...runStyle(presentation?.styles[c.anchorLocalIndex]), ...indentStyle(lines ? undefined : presentation?.indents[c.start]) }}
          data-speaking={speaking || undefined}
          data-study-sentence={sentenceIds?.[baseIndex]}
          data-preview-underline={previewWord || undefined}
          className={cn(!rtl && "inline-block", (sentenceIds || previewWord) && listenStyles.ink)}
        >
          {c.beforeWord && <span className={glyphClass}>{c.beforeWord}</span>}
          {c.wordText && (
            <span
              data-study-index={onWordClick ? baseIndex : undefined}
              lang={wordLanguage}
              role={keyboardInteractive ? "button" : undefined}
              tabIndex={keyboardInteractive ? 0 : undefined}
              onFocus={keyboardInteractive ? () => onHover?.(baseIndex) : undefined}
              onBlur={keyboardInteractive ? () => onHover?.(null) : undefined}
              onKeyDown={keyboardInteractive ? event => {
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                event.currentTarget.click();
              } : undefined}
              data-held-word={markClass === selectionMark || undefined}
              data-blur-word={areaBlur ? "" : undefined}
              onPointerEnter={event => {
                if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) onHover?.(baseIndex);
              }}
              onPointerLeave={event => {
                if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) onHover?.(null);
              }}
              onMouseDown={onWordClick ? event => {
                // The second click belongs to the definition toggle. Keep ordinary drag selection.
                if (event.button === 0 && event.detail === 2) event.preventDefault();
              } : undefined}
              onClick={event => handleClick(baseIndex, event)}
              className={cn("cursor-pointer touch-manipulation", showUnitFocus && !isBlurred && !listen && (activeUnitIndex === baseIndex ? "underline underline-offset-4" : "md:hover:underline focus-visible:underline underline-offset-4"), keyboardInteractive && "focus-visible:outline-2 focus-visible:outline-index-blue", markClass)}
            >
              <span className={glyphClass}>{c.wordText.includes("BBLMATH") ? <FormulaWord text={c.wordText} /> : c.wordText}</span>
            </span>
          )}
          {c.afterWord && <span className={glyphClass}>{c.afterWord}</span>}
        </span>

        <span aria-hidden data-held-word={(joinNext && markClass === selectionMark) || undefined} data-speaking={(speaking && c.end < spoken.end) || undefined}
          data-preview-underline={previewSpace || undefined}
          className={cn(!selectableSpaces && "select-none", "whitespace-pre-wrap", (sentenceIds || previewSpace) && listenStyles.ink, joinNext && markClass)}>
          {renderSpace(lines && presentation?.lineStarts?.has(c.end + 1) ? "" : c.afterSpace)}
        </span>
      </span>
    );
  });
  // The text line already contributes half its leading at the edge facing the card.
  const annotationRow = annotation && (
    <div dir={uiDirection(uiLang)} ref={annotationSlot} data-annotation="" key="definition" className="relative flow-root text-start indent-0 py-[calc(0.5lh_-_0.5em)] whitespace-normal font-sans font-normal not-italic tracking-normal">
      <div className="ml-[var(--card-left)] mr-[var(--card-right)]">{annotation}</div>
    </div>
  );
  return (
    <div ref={passage} lang={wordLanguage} dir={rtl ? "rtl" : "ltr"} data-arabic-passage={rtl || undefined} style={{ textAlign: rtl ? "start" : align, ...firstLineStyle(paragraphIndent) }} role={hasNote ? undefined : "paragraph"}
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
        hasNote && layout.annotatedPassage,
        "whitespace-pre-wrap text-left",
        (paragraphIndent || lines) && layout.formattedText,
        areaBlur && "cursor-pointer",
        disabled ? "pointer-events-none" : "",  
        className
      )}
    >
      {listen ? (
        <ListenText wordLanguage={wordLanguage} lines={lines} presentation={presentation} clusters={clusters} words={words} spaces={spaces} offset={indexOffset} listen={listen}
          isPreviewed={isPreviewed} highlightClassName={highlightClassName} />
      ) : renderLines(lines, tokens.length, (start, end) => tokens.slice(start, end))}
      {annotationRow}
    </div>
  )
}
