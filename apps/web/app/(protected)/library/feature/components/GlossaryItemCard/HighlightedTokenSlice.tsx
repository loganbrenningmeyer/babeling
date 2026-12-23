import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { buildClusters } from "@/lib/textClusters";

import type { GlossaryContextTokenSlice } from "@/app/(protected)/documents/feature/types/glossaryItem";


export function HighlightedTokenSlice({
  slice,
  spokenCue,
  partnerClassName,
  partnerIds,
  className,
  highlightClassName = "bg-yellow-200/70",
  trailing,
}: {
  slice: GlossaryContextTokenSlice;
  spokenCue?: { first: number; last: number } | null;
  className?: string;
  highlightClassName?: string;
  partnerClassName?: string;
  partnerIds?: number[];
  trailing?: ReactNode;
}) {
  const partners = new Set(partnerIds);
  const highlighted = new Set(slice.highlightedLocalWordIds);
  // Reuse reader clusters so saved highlights keep their punctuation and word boundaries.
  const clusters = buildClusters(slice.words, slice.spaces);

  function renderSpace(space: string) {
    if (!space) return null;

    const parts = space.split("\n");
    if (parts.length === 1) return parts[0];

    const out: ReactNode[] = [];
    for (let k = 0; k < parts.length; k += 1) {
      if (k > 0) out.push(<br key={`br-${k}`} />);
      if (parts[k].length > 0) out.push(parts[k]);
    }
    return out;
  }

  return (
    <p className={cn("whitespace-pre-wrap leading-6", className)}>
      {clusters.map((cluster, i) => {
        const indices = Array.from(
          { length: cluster.end - cluster.start + 1 },
          (_, j) => cluster.start + j
        );
        const isHighlighted = indices.some(idx => highlighted.has(idx));
        const isPartner = !isHighlighted && indices.some(idx => partners.has(idx));
        const speaking = spokenCue && cluster.start >= spokenCue.first && cluster.start <= spokenCue.last;
        const space =
          i === clusters.length - 1
            ? cluster.afterSpace.replace(/\s+$/, "")
            : cluster.afterSpace;

        return (
          <span
            key={`${
              slice.globalWordIds[cluster.anchorLocalIndex] ?? cluster.anchorLocalIndex
            }-${cluster.start}`}
          >
            {cluster.beforeWord}
            {cluster.wordText && <span
              data-speaking={speaking || undefined}
              className={cn(
                isPartner && partnerClassName && `${partnerClassName} rounded`,
                isHighlighted &&
                  `${highlightClassName} rounded px-0.5 text-foreground font-semibold`,
                speaking && "bg-index-blue/30 dark:bg-index-blue/40"
              )}
            >
              {cluster.wordText}
            </span>}
            {cluster.afterWord}
            {renderSpace(space)}
          </span>
        );
      })}
      {trailing && <> {trailing}</>}
    </p>
  );
}
