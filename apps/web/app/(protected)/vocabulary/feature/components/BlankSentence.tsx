import type { GlossaryContextTokenSlice } from "../../../documents/feature/types/glossaryItem";

export function BlankSentence({ slice, label, cue }: {
  slice: GlossaryContextTokenSlice;
  label: string;
  cue?: { first: number; last: number } | null;
}) {
  const hidden = new Set(slice.highlightedLocalWordIds);
  return <p className="whitespace-pre-wrap">
    {slice.words.map((word, i) => {
      // One blank per contiguous span, retaining the whitespace after its last token.
      if (hidden.has(i) && hidden.has(i + 1)) return null;
      let first = i;
      while (hidden.has(first) && hidden.has(first - 1)) first--;
      const speaking = cue && first <= cue.last && i >= cue.first;
      return <span key={i}>
        {hidden.has(i)
          ? <span role="img" aria-label={label} data-speaking={speaking || undefined}
              className={`inline-block h-[1em] w-20 border-b-2 border-index-blue align-baseline ${speaking ? "bg-index-blue/40" : "bg-index-blue/10"}`} />
          : <span data-speaking={speaking || undefined} className={speaking ? "bg-index-blue/30 dark:bg-index-blue/40" : undefined}>{word}</span>}
        {slice.spaces[i]}
      </span>;
    })}
  </p>;
}
