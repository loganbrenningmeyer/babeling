import type { AlignmentPayload } from "../types/pageTranslation";

export function hasReaderUnits(page?: AlignmentPayload | null): boolean {
  return page?.readerAlignmentVersion === 4 || page?.readerAlignmentVersion === 5;
}

// Versions 4 (191) and 5 (251) share group semantics. Each bilingual unit is stored as a complete
// reciprocal block. One opposite member identifies all same-pane members.
export function readerUnit(
  page: AlignmentPayload | undefined,
  sourcePane: boolean,
  swapped: boolean,
  index: number,
): number[] {
  if (!page || !hasReaderUnits(page)) return [index];
  const { srcToTgt, tgtToSrc } = page.align;
  const fromSource = sourcePane !== swapped;
  const other = (fromSource ? srcToTgt : tgtToSrc)[index]?.[0];
  if (other === undefined) return [index];
  const members = (fromSource ? tgtToSrc : srcToTgt)[other];
  if (!members?.includes(index)) return [index];
  return [index, ...members.filter(i => i !== index)];
}
