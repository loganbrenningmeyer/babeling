// Run from apps/web with node_modules/.bin/jiti lib/vocabularyPartners.test.mjs
import assert from "node:assert/strict";
import { buildGlossaryContextAlignment } from "../app/(protected)/documents/feature/lib/practiceItemBuilders";
import { makeAnnotateArgs } from "../app/(protected)/documents/feature/types/annotate";
import { fromGlossaryContextAlignmentDTO, toGlossaryContextAlignmentDTO } from "../app/(protected)/documents/feature/types/glossaryItem";
import { recoverPartners } from "../app/(protected)/vocabulary/feature/recoverPartners";

function block(words) {
  const ids = words.map((_, i) => i);
  return { words, spaces: words.map(() => " "), sentIds: ids.map(i => i ? 1 : 0), parIds: ids.map(() => 0),
    sentToWordIds: { 1: ids.slice(1) }, parToWordIds: { 0: ids } };
}
const fr = block(["Avant.", "Il", "n’", "y", "avait", "là", "rien"]);
const en = block(["Before.", "There", "was", "nothing"]);
const forward = { 3: [2, 6] };
const back = { 2: [3], 6: [3] };
for (const isSwapped of [true, false]) {
  const alignment = { readerAlignmentVersion: 5, src: isSwapped ? fr : en, tgt: isSwapped ? en : fr,
    align: { srcToTgt: isSwapped ? back : forward, tgtToSrc: isSwapped ? forward : back } };
  const args = { session: { alignment }, isSwapped, tgtIdx: 6 };
  const dto = toGlossaryContextAlignmentDTO(buildGlossaryContextAlignment(args));
  const contextAlignment = fromGlossaryContextAlignmentDTO(JSON.parse(JSON.stringify(dto)));
  assert.deepEqual(contextAlignment.sentence.tgt.highlightedLocalWordIds, [5]);
  assert.deepEqual(contextAlignment.sentence.tgt.partnerLocalWordIds, [1]);
  assert.deepEqual(contextAlignment.sentence.src.highlightedLocalWordIds, [2]);
  assert.deepEqual(contextAlignment.paragraph.tgt.partnerLocalWordIds, [2]);
  assert.deepEqual(makeAnnotateArgs(args).partnerIds, [2]);
  assert.deepEqual(makeAnnotateArgs({ ...args, tgtIdx: 2 }).partnerIds, [6]);
  delete contextAlignment.sentence.tgt.partnerLocalWordIds;
  const saved = { wordId: 6, contextAlignment };
  assert.deepEqual(recoverPartners(saved, alignment, isSwapped), [1]);
  assert.deepEqual(recoverPartners(saved, { ...alignment, readerAlignmentVersion: 3 }, isSwapped), []);
  contextAlignment.sentence.tgt.words[1] = "changed";
  assert.deepEqual(recoverPartners(saved, alignment, isSwapped), []);
}
