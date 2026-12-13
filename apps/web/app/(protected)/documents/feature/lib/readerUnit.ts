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

// Keep the original click for positioning. A reciprocal group has one stable
// lookup and bookmark identity, regardless of which member was clicked.
export function studySelection(page: AlignmentPayload, swapped: boolean, index: number) {
  const target = swapped ? page.src : page.tgt;
  const links = swapped ? page.align.srcToTgt : page.align.tgtToSrc;
  const expected = links[index] ?? [];
  const members = [...new Set(readerUnit(page, false, swapped, index))].sort((a, b) => a - b);
  const ids = members.every(i => target.sentIds[i] === target.sentIds[index] &&
    (links[i] ?? []).length === expected.length && expected.every(j => links[i]?.includes(j)))
    ? members : [index];
  const form = ids.map((id, i) => {
    const previous = ids[i - 1];
    const separator = i === 0 ? "" : previous + 1 === id ? target.spaces[previous] : " … ";
    return separator + target.words[id];
  }).join("");
  return { ids, form };
}
