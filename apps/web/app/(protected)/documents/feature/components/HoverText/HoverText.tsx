import { supportsLanguage } from "@/types/languageOrder";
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

import type { HoverPane } from "../../lib/readerHover";
import type { BlurMode } from "../../types/blur";
import { buildClusters, type Cluster } from "@/lib/textClusters";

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
  hoverPane?: HoverPane;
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

function canJoin(clusters: Cluster[], position: number) {
  const c = clusters[position];
  return !c.afterWord && !clusters[position + 1]?.beforeWord && !/[\r\n]/.test(c.afterSpace);
}

const hoverStyle = "data-[reader-hover]:bg-index-blue/[0.14] dark:data-[reader-hover]:bg-index-blue/20";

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
  hoverPane,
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
  // Resolve alignment indices once, including clitics inside a visual word.
  // Hover owns only data-reader-hover. React owns selection and playback.
  const hoverEnabled = !!hoverPane && !listen && !spoken;
  // Reapply hover when the definition moves so selection keeps priority.
  const selectedKey = selectedIndices.join(",");
  useLayoutEffect(() => {
    const root = passage.current;
    if (!root || !hoverEnabled || !hoverPane) return;
    const nodes = root.querySelectorAll<HTMLElement>("[data-hover-cluster]");
    const positions = new Map<number, number>();
    clusters.forEach((cluster, position) => {
      for (let i = cluster.start; i <= cluster.end; i++) {
        if (/[\p{L}\p{N}]/u.test(words[i])) positions.set(indexOffset + i, position);
      }
    });
    const marked: Element[] = [];
    function clear() {
      for (const node of marked) node.removeAttribute("data-reader-hover");
      marked.length = 0;
    }
    function mark(node: Element) {
      node.setAttribute("data-reader-hover", "");
      marked.push(node);
    }
    const unsubscribe = hoverPane.subscribe(indices => {
      clear();
      const active = new Set<number>();
      for (const index of indices) {
        const position = positions.get(index);
        if (position === undefined) continue;
        const word = nodes[position]?.querySelector("[data-reader-word]");
        if (!word || word.hasAttribute("data-held-word")) continue;
        active.add(position);
        mark(word);
      }
      for (const position of active) {
        if (active.has(position + 1) && canJoin(clusters, position)) {
          mark(nodes[position].lastElementChild!);
        }
      }
    });
    return () => { unsubscribe(); clear(); };
  }, [hoverEnabled, hoverPane, clusters, words, indexOffset, lines, selectedKey]);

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

    // A zero-width inline box extends just the selected Japanese line.
    // Keep the per-token offsets for PDF artwork and formatted verse.
    if (wordLanguage === "ja" && !lines && !root.closest("[data-pdf-column]")) {
      const placeNote = () => {
        const bounds = column.getBoundingClientRect();
        const origin = root.getBoundingClientRect();
        const line = selected.getBoundingClientRect();
        slot.style.left = (bounds.left - origin.left) + "px";
        slot.style.width = bounds.width + "px";
        slot.style.top = (line.bottom - origin.top) + "px";
        selected.style.setProperty("--note-height", slot.getBoundingClientRect().height + "px");
      };
      slot.style.position = "absolute";
      selected.setAttribute("data-note-gap", "");
      placeNote();
      const observer = new ResizeObserver(placeNote);
      for (const element of [root, column, slot]) observer.observe(element);
      document.fonts.addEventListener("loadingdone", placeNote);
      return () => {
        observer.disconnect();
        document.fonts.removeEventListener("loadingdone", placeNote);
        selected.removeAttribute("data-note-gap");
        selected.style.removeProperty("--note-height");
        for (const key of ["left", "width", "top", "position"]) slot.style.removeProperty(key);
      };
    }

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
  }, [wordLanguage, hasNote, selectedCluster, readerFont, listen, words.length, indexOffset, paragraphIndent, lines]);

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
  const rtl = uiDirection(wordLanguage ?? "") === "rtl";
  // Keep one tap target even when an unspaced Korean passage wraps across lines.
  const atomicWord = !supportsLanguage("inlineWords", wordLanguage);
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

  // Keep token handlers stable while allowing clicks to use the latest
  // selection, blur mode and passage callbacks after each commit.
  const handlers = useRef({ handleClick, onHover });
  useLayoutEffect(() => {
    handlers.current = { handleClick, onHover };
  });
  const events = useMemo(() => ({
    click: (index: number, event: React.MouseEvent) => handlers.current.handleClick(index, event),
    hover: (index: number | null) => handlers.current.onHover?.(index),
  }), []);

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
      && canJoin(clusters, position);
    const isBlurred = isConcealed(position);
    const previewWord = !isBlurred && isPreviewed(c.anchorLocalIndex);
    const previewSpace = !isBlurred && !isConcealed(position + 1) && position + 1 < clusters.length
      && isPreviewed(c.end) && isPreviewed(c.end + 1);

    return (
      <Token key={baseIndex} c={c} baseIndex={baseIndex} events={events}
        presentation={presentation} lines={!!lines} atomicWord={atomicWord}
        wordLanguage={wordLanguage} selectableSpaces={selectableSpaces}
        sentenceId={sentenceIds?.[baseIndex]} hasSentences={!!sentenceIds}
        onWordClick={!!onWordClick} keyboardInteractive={!!keyboardInteractive}
        showUnitFocus={showUnitFocus} active={activeUnitIndex === baseIndex}
        areaBlur={!!areaBlur} isBlurred={!!isBlurred} markClass={markClass} joinNext={!!joinNext}
        previewWord={previewWord} previewSpace={previewSpace}
        speaking={speaking} speakingSpace={speaking && c.end < spoken.end} />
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
        wordLanguage === "ja" && "break-normal [overflow-wrap:anywhere]",
        wordLanguage === "ko" && "break-keep [overflow-wrap:anywhere]",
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

// A long unspaced paragraph can contain hundreds of interactive words.
// Only rebuild the spans whose visible state changed.
const Token = React.memo(function Token({
  c, baseIndex, events, presentation, lines, atomicWord, wordLanguage, selectableSpaces,
  sentenceId, hasSentences, onWordClick, keyboardInteractive, showUnitFocus, active,
  areaBlur, isBlurred, markClass, joinNext, previewWord, previewSpace, speaking, speakingSpace,
}: {
  c: Cluster;
  baseIndex: number;
  events: { click: (index: number, event: React.MouseEvent) => void; hover: (index: number | null) => void };
  presentation: ReturnType<typeof tokenPresentation>;
  lines: boolean;
  atomicWord: boolean;
  wordLanguage?: string;
  selectableSpaces: boolean;
  sentenceId?: number;
  hasSentences: boolean;
  onWordClick: boolean;
  keyboardInteractive: boolean;
  showUnitFocus?: boolean;
  active: boolean;
  areaBlur: boolean;
  isBlurred: boolean;
  markClass: string;
  joinNext: boolean;
  previewWord: boolean;
  previewSpace: boolean;
  speaking: boolean;
  speakingSpace: boolean;
}) {
  const glyphClass = isBlurred ? cn(atomicWord && "inline-block", layout.blurredText) : undefined;
  return (
    <span data-hover-cluster="" data-blur-index={areaBlur ? baseIndex : undefined} className="inline">
      <span
        data-epub-token=""
        style={{ ...runStyle(presentation?.styles[c.anchorLocalIndex]), ...indentStyle(lines ? undefined : presentation?.indents[c.start]) }}
        data-speaking={speaking || undefined}
        data-study-sentence={sentenceId}
        data-preview-underline={previewWord || undefined}
        className={cn(atomicWord && "inline-block", (hasSentences || previewWord) && listenStyles.ink)}
      >
        {c.beforeWord && <span className={glyphClass}>{c.beforeWord}</span>}
        {c.wordText && (
          <span
            data-reader-word=""
            data-study-index={onWordClick ? baseIndex : undefined}
            lang={wordLanguage}
            role={keyboardInteractive ? "button" : undefined}
            tabIndex={keyboardInteractive ? 0 : undefined}
            onFocus={keyboardInteractive ? () => events.hover(baseIndex) : undefined}
            onBlur={keyboardInteractive ? () => events.hover(null) : undefined}
            onKeyDown={keyboardInteractive ? event => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              event.currentTarget.click();
            } : undefined}
            data-held-word={markClass === definitionSelectionClass || undefined}
            data-blur-word={areaBlur ? "" : undefined}
            onPointerEnter={event => {
              if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) events.hover(baseIndex);
            }}
            onPointerLeave={event => {
              if (event.pointerType === "mouse" && window.matchMedia("(width >= 48rem)").matches) events.hover(null);
            }}
            onMouseDown={onWordClick ? event => {
              // The second click belongs to the definition toggle. Keep ordinary drag selection.
              if (event.button === 0 && event.detail === 2) event.preventDefault();
            } : undefined}
            onClick={event => events.click(baseIndex, event)}
            className={cn(hoverStyle, "cursor-pointer touch-manipulation", showUnitFocus && !isBlurred && (active ? "underline underline-offset-4" : "md:hover:underline focus-visible:underline underline-offset-4"), keyboardInteractive && "focus-visible:outline-2 focus-visible:outline-index-blue", markClass)}
          >
            <span className={glyphClass}>{c.wordText.includes("BBLMATH") ? <FormulaWord text={c.wordText} /> : c.wordText}</span>
          </span>
        )}
        {c.afterWord && <span className={glyphClass}>{c.afterWord}</span>}
      </span>

      <span aria-hidden data-held-word={(joinNext && markClass === definitionSelectionClass) || undefined} data-speaking={(speakingSpace) || undefined}
        data-preview-underline={previewSpace || undefined}
        className={cn(hoverStyle, !selectableSpaces && "select-none", "whitespace-pre-wrap", (hasSentences || previewSpace) && listenStyles.ink, joinNext && markClass)}>
        {renderSpace(lines && presentation?.lineStarts?.has(c.end + 1) ? "" : c.afterSpace)}
      </span>
    </span>
  );
});
