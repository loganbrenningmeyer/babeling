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
  onPlay: (text: string, observe: ObservePronunciation) => void;
};

export function ListenText({ clusters, words, spaces, offset, listen, isPreviewed, highlightClassName }: {
  clusters: Cluster[];
  words: string[];
  spaces: string[];
  offset: number;
  listen: ListenSelection;
  isPreviewed: (localIndex: number) => boolean;
  highlightClassName: string;
}) {
  const { spoken, observePassage } = useSpokenPassage();
  const [finishedStart, setFinishedStart] = useState<number | null>(null);

  function afterSpace(cluster: Cluster) {
    if (!cluster.afterSpace) return null;
    return (
      <span className={styles.ink}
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

  return groups.map(group => {
    const start = group[0].start;
    const last = group[group.length - 1];
    const resumePreview = () => {
      if (finishedStart === start) setFinishedStart(null);
    };
    const play = () => {
      const text = words.slice(start, last.end + 1)
        .map((word, i) => word + (spaces[start + i] ?? "")).join("").trim();
      if (text) listen.onPlay(text, observePassage(group, () => setFinishedStart(start)));
    };
    return (
      <Fragment key={start}>
        <span
          role="button" tabIndex={0}
          className={cn(styles.passage, "cursor-pointer rounded-sm")}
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
          {group.map(cluster => (
            <Fragment key={cluster.start}>
              <span data-preview-underline={isPreviewed(cluster.anchorLocalIndex) || undefined} className={cn(
                styles.ink, "inline-block rounded-sm",
                spoken?.cue && cluster.start >= spoken.cue.first && cluster.start <= spoken.cue.last && highlightClassName,
              )} data-speaking={spoken && cluster.start >= spoken.start && cluster.end <= spoken.end || undefined}>
                {cluster.text}
              </span>
              {cluster !== last && afterSpace(cluster)}
            </Fragment>
          ))}
        </span>
        {afterSpace(last)}
      </Fragment>
    );
  });
}
