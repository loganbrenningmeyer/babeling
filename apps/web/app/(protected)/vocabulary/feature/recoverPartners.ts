import { readerUnit } from "../../documents/feature/lib/readerUnit";
import type { GlossaryItemDefinition } from "../../documents/feature/types/glossaryItem";
import type { AlignmentPayload } from "../../documents/feature/types/pageTranslation";

export function recoverPartners(definition: GlossaryItemDefinition, page: AlignmentPayload, swapped: boolean) {
  const { wordId, contextAlignment: { sentence } } = definition;
  const { src, tgt } = sentence;
  if (tgt.highlightedLocalWordIds.length !== 1 || tgt.globalWordIds[tgt.highlightedLocalWordIds[0]] !== wordId) return [];

  // Both token snapshots and the translation links must still refer to this occurrence.
  for (const side of ["src", "tgt"] as const) {
    const slice = sentence[side];
    const block = (side === "src") !== swapped ? page.src : page.tgt;
    if (!slice.words.length || slice.words.some((word, i) => block.words[slice.globalWordIds[i]] !== word)) return [];
  }
  const links = (swapped ? page.align.srcToTgt : page.align.tgtToSrc)[wordId] ?? [];
  if (links.length !== src.highlightedLocalWordIds.length ||
      !src.highlightedLocalWordIds.every(i => links.includes(src.globalWordIds[i]))) return [];
  const partners = new Set(readerUnit(page, false, swapped, wordId).slice(1));
  return tgt.globalWordIds.flatMap((id, i) => partners.has(id) ? [i] : []);
}
