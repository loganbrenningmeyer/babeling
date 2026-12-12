import type { LibraryGlossaryItem } from "../../library/feature/types/glossaryItem";
import type { GlossaryContextTokenSlice } from "../../documents/feature/types/glossaryItem";

type ReviewMode = "contextualRecall" | "fillBlank" | "reverseRecall";

export function canMask({ words, highlightedLocalWordIds: ids }: GlossaryContextTokenSlice) {
  return ids.length > 0 && ids.every(i => Number.isInteger(i) && words[i]?.trim());
}

// Draw without replacement so even short sessions include a mix of prompts.
export function createReviewQueue(items: LibraryGlossaryItem[]) {
  const modes: ReviewMode[] = [];
  const withoutBlanks: ReviewMode[] = [];
  return items.map(item => {
    const d = item.definition;
    if (!d.gloss.trim()) return { item, mode: "contextualRecall" as const };
    const eligible = canMask(d.contextAlignment.sentence.tgt);
    const bag = eligible ? modes : withoutBlanks;
    if (!bag.length) {
      bag.push("contextualRecall", "reverseRecall");
      if (eligible) bag.push("fillBlank");
    }
    const [mode] = bag.splice(Math.floor(Math.random() * bag.length), 1);
    return { item, mode };
  });
}
