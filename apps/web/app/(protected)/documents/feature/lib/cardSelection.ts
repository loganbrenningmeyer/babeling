type Pane = { words: string[]; spaces: string[]; sentIds: number[]; parIds: number[] };

/** Where a definition card's word, sentence or paragraph sits on the page, if its text is unchanged. */
export function cardSelection(pane: Pane, index: number, text: string, headword = false):
  { scope: "word" | "sentence" | "paragraph"; tokens: [number, number] } | undefined {
  if (headword) return pane.words[index]?.trim() === text.trim() ? { scope: "word", tokens: [index, index + 1] } : undefined;
  for (const [scope, ids] of [["sentence", pane.sentIds], ["paragraph", pane.parIds]] as const) {
    let lo = index;
    let hi = index + 1;
    while (lo > 0 && ids[lo - 1] === ids[index]) lo--;
    while (hi < ids.length && ids[hi] === ids[index]) hi++;
    const shown = pane.words.slice(lo, hi).map((word, i) => word + pane.spaces[lo + i]).join("");
    if (shown.trim() === text.trim()) return { scope, tokens: [lo, hi] };
  }
}
