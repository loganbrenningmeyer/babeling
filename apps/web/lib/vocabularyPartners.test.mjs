// Run from apps/web with node_modules/.bin/jiti lib/vocabularyPartners.test.mjs
import { studySelection } from "../app/(protected)/documents/feature/lib/readerUnit";
import { groupMeanings, groupWords } from "../app/(protected)/vocabulary/feature/meanings";
import assert from "node:assert/strict";
import { buildGlossaryContextAlignment, buildGlossaryItemSaveRequest } from "../app/(protected)/documents/feature/lib/practiceItemBuilders";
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
  assert.deepEqual(contextAlignment.sentence.tgt.highlightedLocalWordIds, [1, 5]);
  assert.deepEqual(contextAlignment.sentence.tgt.partnerLocalWordIds, []);
  assert.deepEqual(contextAlignment.sentence.src.highlightedLocalWordIds, [2]);
  assert.deepEqual(contextAlignment.paragraph.tgt.highlightedLocalWordIds, [2, 6]);
  assert.deepEqual(makeAnnotateArgs(args).partnerIds, [2]);
  assert.deepEqual(makeAnnotateArgs({ ...args, tgtIdx: 2 }).partnerIds, [6]);
  for (const id of [2, 6]) {
    assert.deepEqual(studySelection(alignment, isSwapped, id), { ids: [2, 6], form: "n’ … rien" });
    assert.deepEqual(makeAnnotateArgs({ ...args, tgtIdx: id }).selectionIds, [2, 6]);
  }
  // Legacy snapshots have only one highlighted token.
  contextAlignment.sentence.tgt.highlightedLocalWordIds = [5];
  delete contextAlignment.sentence.tgt.partnerLocalWordIds;
  const saved = { wordId: 6, contextAlignment };
  assert.deepEqual(recoverPartners(saved, alignment, isSwapped), [1]);
  assert.deepEqual(recoverPartners(saved, { ...alignment, readerAlignmentVersion: 3 }, isSwapped), []);
  contextAlignment.sentence.tgt.words[1] = "changed";
  assert.deepEqual(recoverPartners(saved, alignment, isSwapped), []);
}

for (const [words, space, expected] of [
  [["J’", "ai"], "", "J’ai"], [["quelque", "chose"], " ", "quelque chose"],
]) {
  const tgt = block(words);
  tgt.sentIds = [1, 1];
  tgt.spaces[0] = space;
  const page = { readerAlignmentVersion: 5, tgt, align: { srcToTgt: { 0: [1, 0] }, tgtToSrc: { 0: [0], 1: [0] } } };
  for (const i of [0, 1]) assert.equal(studySelection(page, false, i).form, expected);
  page.align.tgtToSrc[1] = [0, 1];
  assert.equal(studySelection(page, false, 0).form, words[0]);
}
// The bookmark stays at the start of the group, regardless of which member
// was clicked. Only the study target is hidden during fill-in-the-blank review.
for (const isSwapped of [true, false]) {
  const study = block(["Avant.", "ne", "savez", "rien"]);
  const reference = block(["Before.", "know"]);
  const links = { 1: [1], 2: [1] };
  const backLinks = { 1: [1, 2] };
  const alignment = { readerAlignmentVersion: 5,
    src: isSwapped ? study : reference, tgt: isSwapped ? reference : study,
    align: { srcToTgt: isSwapped ? links : backLinks, tgtToSrc: isSwapped ? backLinks : links } };
  for (const lockedTargetIndex of [1, 2]) {
    const args = { session: { alignment }, isSwapped, lockedTargetIndex, documentId: 1, pageId: 1,
      logicalSrcLang: "en", logicalTgtLang: "fr", explainData: { explanation: "", examples: [] } };
    const defineData = { form: "ne savez", lemma: "savoir", learningIndex: 2, learningIpa: "/save/" };
    const { definition } = buildGlossaryItemSaveRequest({ ...args, defineData });
    assert.equal(definition.wordId, 1);
    assert.equal(definition.form, "savez");
    assert.equal(definition.ipaForm, "/save/");
    for (const { tgt } of Object.values(definition.contextAlignment)) {
      assert.deepEqual(tgt.highlightedLocalWordIds.map(i => tgt.words[i]), ["savez"]);
      assert.deepEqual(tgt.partnerLocalWordIds.map(i => tgt.words[i]), ["ne"]);
    }
    const invalid = buildGlossaryItemSaveRequest({ ...args, defineData: { ...defineData, learningIndex: 3 } });
    assert.equal(invalid.definition.form, "ne savez");
    assert.deepEqual(invalid.definition.contextAlignment.sentence.tgt.highlightedLocalWordIds, [0, 1]);
  }
}

const cards = groupMeanings(["fly", "steal", "fly", undefined, undefined].map(
  (meaningId, glossaryItemId) => ({ meaningId, glossaryItemId })
));
assert.deepEqual(cards.map(card => card.contexts.map(c => c.glossaryItemId)), [[0, 2], [1], [3], [4]]);

const occurrences = [
  ["fr", "quoi", "intj", "question"],
  ["fr", "quoi", "pron", "relative"],
  ["fr", "Quoi", "pron", "relative"],
  ["fr", "quoi que", "conj", "phrase"],
  ["en", "quoi", "noun", "loan"],
].map(([tgtLang, lemma, posLemma, meaningId], glossaryItemId) => ({
  tgtLang, definition: { lemma, posLemma }, meaningId, glossaryItemId,
}));
const words = groupWords(occurrences);
assert.equal(words.length, 3);
assert.equal(words[0].contextCount, 3);
assert.deepEqual(words[0].meanings.map(m => [m.meaningId, m.contexts.length]), [["question", 1], ["relative", 2]]);
assert.equal(groupMeanings(occurrences).length, 4);
assert.equal(groupWords(occurrences.slice(1))[0].meanings[0].meaningId, "relative");
