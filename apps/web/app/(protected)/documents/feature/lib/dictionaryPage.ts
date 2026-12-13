import type { AlignmentPayload, TokenBlock } from "../types/pageTranslation";
import { studySelection } from "./readerUnit";

export function dictionaryRequest(page: AlignmentPayload, swapped: boolean) {
  const study = swapped ? page.src : page.tgt;
  const translation = swapped ? page.tgt : page.src;
  const groups: Record<number, string> = {};
  study.words.forEach((word, i) => {
    if (!/\p{L}/u.test(word)) return;
    const { ids, form } = studySelection(page, swapped, i);
    if (ids.length > 1 && form.length <= 512) groups[ids[0]] = form;
  });
  const pane = ({ words, spaces }: TokenBlock) => ({ words, spaces });
  return {
    study: pane(study),
    translation: pane(translation),
    links: swapped ? page.align.srcToTgt : page.align.tgtToSrc,
    groups,
  };
}
