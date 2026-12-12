import type { GlossaryContextTokenSlice } from "../../../documents/feature/types/glossaryItem";

export function BlankSentence({ slice, label }: { slice: GlossaryContextTokenSlice; label: string }) {
  const hidden = new Set(slice.highlightedLocalWordIds);
  return <p className="whitespace-pre-wrap">
    {slice.words.map((word, i) => {
      // One blank per contiguous span, retaining the whitespace after its last token.
      if (hidden.has(i) && hidden.has(i + 1)) return null;
      return <span key={i}>
        {hidden.has(i)
          ? <span role="img" aria-label={label} className="inline-block h-[1em] w-20 border-b-2 border-index-blue bg-index-blue/10 align-baseline" />
          : word}
        {slice.spaces[i]}
      </span>;
    })}
  </p>;
}
