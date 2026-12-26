import { supportsLanguage } from "@/types/languageOrder";
import { FormulaWord } from "@/app/(protected)/documents/feature/components/Reader/PdfLayout";
import { type clusterLines, renderLines, indentStyle, runStyle, type tokenPresentation } from "../Reader/epubDisplay";
import { Fragment, useState } from "react";
import type { ObservePronunciation } from "@/app/hooks/usePronunciation";
import { useSpokenPassage } from "./useSpokenPassage";
import type { Cluster } from "@/lib/textClusters";
import { cn } from "@/lib/utils";
import type { BlurMode } from "../../types/blur";
import styles from "./ListenText.module.css";

export type ListenSelection = {
  scope: BlurMode;
  sentIds: number[];
  onPlay: (text: string, observe: ObservePronunciation, tokens: [number, number], wordIndex?: number) => void;
};

export function ListenText({ lines, presentation, clusters, words, wordLanguage, spaces, offset, listen, isPreviewed, highlightClassName }: {
  lines?: ReturnType<typeof clusterLines>;
  presentation?: ReturnType<typeof tokenPresentation>;
  clusters: Cluster[];
  words: string[];
  wordLanguage?: string;
  spaces: string[];
  offset: number;
  listen: ListenSelection;
  isPreviewed: (localIndex: number) => boolean;
  highlightClassName: string;
}) {
  const { spoken, observePassage } = useSpokenPassage();
  const [finishedStart, setFinishedStart] = useState<number | null>(null);
  const cue = spoken?.cue;

  function afterSpace(cluster: Cluster, next?: Cluster) {
    if (!cluster.afterSpace || (lines && presentation?.lineStarts?.has(cluster.end + 1))) return null;
    return (
      <span className={cn(styles.ink, cue && cluster.wordText && next?.wordText
        && !cluster.afterWord && !next.beforeWord && cluster.start >= cue.first
        && next.start <= cue.last && !/[\r\n]/.test(cluster.afterSpace) && highlightClassName)}
        data-preview-underline={(isPreviewed(cluster.end) && isPreviewed(cluster.end + 1)) || undefined}
        data-speaking={spoken && cluster.start >= spoken.start && cluster.end < spoken.end || undefined}>
        {cluster.afterSpace}
      </span>
    );
  }
  // Each HoverText already represents a single paragraph. Group its displayed
  // clusters by the saved sentence IDs so wrapping and click targets agree.
  const groups: Cluster[][] = [];
  let previousId: number | undefined;
  for (const cluster of clusters) {
    const index = offset + cluster.anchorLocalIndex;
    const id = listen.scope === "sentence" ? listen.sentIds[index] : index;
    if (!groups.length || listen.scope === "word" || (listen.scope === "sentence" && id !== previousId)) {
      groups.push([]);
    }
    groups[groups.length - 1].push(cluster);
    previousId = id;
  }

  // A sentence or paragraph can cross visual verse lines. Each fragment plays its full saved group.
  function renderGroup(group: Cluster[], fragment: Cluster[]) {
    const start = group[0].start;
    const fragmentEnd = fragment[fragment.length - 1];
    const last = group[group.length - 1];
    const resumePreview = () => {
      if (finishedStart === start) setFinishedStart(null);
    };
    const play = () => {
      const text = words.slice(start, last.end + 1)
        .map((word, i) => word + (spaces[start + i] ?? "")).join("").trim();
      if (text) listen.onPlay(text, observePassage(group, () => setFinishedStart(start)),
        [offset + start, offset + last.end + 1], listen.scope === "word" ? offset + group[0].anchorLocalIndex : undefined);
    };
    return (
      <Fragment key={fragment[0].start}>
        <span
          role="button" tabIndex={0}
          className={cn(styles.passage, "cursor-pointer")}
          data-finished={finishedStart === start || undefined}
          onPointerEnter={resumePreview}
          onFocus={resumePreview}
          onClick={play}
          onKeyDown={event => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              if (!event.repeat) play();
            }
          }}
        >
          {fragment.map((cluster, i) => (
            <Fragment key={cluster.start}>
              <span data-epub-token="" style={{ ...runStyle(presentation?.styles[cluster.anchorLocalIndex]), ...indentStyle(lines ? undefined : presentation?.indents[cluster.start]) }}
                data-preview-underline={isPreviewed(cluster.anchorLocalIndex) || undefined}
                className={cn(!supportsLanguage("inlineWords", wordLanguage) && "inline-block", styles.ink)}
                data-speaking={spoken && cluster.start >= spoken.start && cluster.end <= spoken.end || undefined}>
                {/* Match HoverText’s language and punctuation boundaries so toggling Listen preserves kerning and line breaks. */}
                {cluster.beforeWord && <span>{cluster.beforeWord}</span>}
                {cluster.wordText && (
                  <span lang={wordLanguage} className={cue && cluster.start >= cue.first && cluster.start <= cue.last ? highlightClassName : undefined}>
                    {cluster.wordText.includes("BBLMATH") ? <FormulaWord text={cluster.wordText} /> : cluster.wordText}
                  </span>
                )}
                {cluster.afterWord && <span>{cluster.afterWord}</span>}
              </span>
              {cluster !== fragmentEnd && afterSpace(cluster, fragment[i + 1])}
            </Fragment>
          ))}
        </span>
        {afterSpace(fragmentEnd)}
      </Fragment>
    );
  }

  if (!lines) return groups.map(group => renderGroup(group, group));
  const groupAt = groups.flatMap(group => group.map(() => group));
  return renderLines(lines, clusters.length, (start, end) => {
    const fragments = [];
    while (start < end) {
      const group = groupAt[start];
      let next = start + 1;
      while (next < end && groupAt[next] === group) next++;
      fragments.push(renderGroup(group, clusters.slice(start, next)));
      start = next;
    }
    return fragments;
  });
}
