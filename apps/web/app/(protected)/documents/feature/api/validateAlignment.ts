import type { AlignmentPayload, TokenBlock } from "../types/pageTranslation";

function validBlock(block: TokenBlock) {
  return Array.isArray(block.words) && block.words.every(word => typeof word === "string") &&
    Array.isArray(block.spaces) && block.spaces.length === block.words.length &&
    block.spaces.every(space => typeof space === "string") &&
    Array.isArray(block.sentIds) && block.sentIds.length === block.words.length &&
    block.sentIds.every(Number.isSafeInteger) &&
    Array.isArray(block.parIds) && block.parIds.length === block.words.length &&
    block.parIds.every(Number.isSafeInteger) &&
    [block.sentToParIds, block.sentToWordIds, block.parToSentIds, block.parToWordIds]
      .every(map => map && typeof map === "object");
}

export function validateAlignment(data: AlignmentPayload) {
  const { src, tgt, align } = data;
  const validLinks = (links: Record<number, number[]>, from: number, size: number) =>
    Object.entries(links).every(([key, ids]) => Number.isSafeInteger(Number(key)) &&
      Number(key) >= 0 && Number(key) < from && Array.isArray(ids) &&
      ids.every(id => Number.isSafeInteger(id) && id >= 0 && id < size));
  if (!validBlock(src) || !validBlock(tgt) ||
      !validLinks(align.srcToTgt, src.words.length, tgt.words.length) ||
      !validLinks(align.tgtToSrc, tgt.words.length, src.words.length)) {
    throw new Error("Invalid alignment");
  }
  return data;
}
