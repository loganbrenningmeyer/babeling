import { isHyphenSuffix } from "../../../../../lib/textClusters";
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

// Keep the clicked anchor separate from the reciprocal expression used for Explain.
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

// The heading includes the full visual cluster. Each attached pronoun retains
// its own page index, even when it aligns to a different translation.
export function headingParts(page: AlignmentPayload, swapped: boolean, ids: number[]) {
  const { words, spaces, sentIds } = swapped ? page.src : page.tgt;
  const visible = new Set(ids);
  for (let i of ids) {
    while (!spaces[i] && sentIds[i] === sentIds[i + 1] && isHyphenSuffix(words[i + 1])) {
      visible.add(++i);
    }
  }
  const ordered = [...visible].sort((a, b) => a - b);
  return ordered.map((id, i) => {
    const previous = ordered[i - 1];
    const gap = !i ? "" : previous + 1 === id ? spaces[previous] : " … ";
    const attached = i > 0 && gap === "" && isHyphenSuffix(words[id]);
    return { id, separator: attached ? "-" : gap, word: attached ? words[id].slice(1) : words[id] };
  });
}
