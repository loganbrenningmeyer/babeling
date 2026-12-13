// Run from apps/web with node_modules/.bin/jiti lib/vocabularyPartners.test.mjs
import { headingParts, studySelection } from "../app/(protected)/documents/feature/lib/readerUnit";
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
// Older annotations infer a study target while retaining the original anchor.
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

// A display suffix must not change lookup IDs, the chosen review blank or its partners.
for (const isSwapped of [true, false]) {
  const study = block(["Qu’", "en", "pensez", "-vous", "?"]);
  study.spaces = ["", " ", "", "", ""];
  const reference = block(["What", "think"]);
  const links = { 1: [1], 2: [1] };
  const reverse = { 1: [1, 2] };
  const alignment = { readerAlignmentVersion: 5,
    src: isSwapped ? study : reference, tgt: isSwapped ? reference : study,
    align: { srcToTgt: isSwapped ? links : reverse, tgtToSrc: isSwapped ? reverse : links } };
  const selection = studySelection(alignment, isSwapped, 2);
  assert.deepEqual(selection, { ids: [1, 2], form: "en pensez" });
  const heading = ids => headingParts(alignment, isSwapped, ids)
    .map(t => t.separator + t.word).join("");
  assert.equal(heading(selection.ids), "en pensez-vous");
  assert.deepEqual(headingParts(alignment, isSwapped, selection.ids).at(-1),
    { id: 3, separator: "-", word: "vous" });
  assert.equal(heading([2]), "pensez-vous");
  const savedPronoun = buildGlossaryItemSaveRequest({
    session: { alignment }, isSwapped, lockedTargetIndex: 3, bookmarkTarget: 3,
    documentId: 1, pageId: 1, logicalSrcLang: "en", logicalTgtLang: "fr",
    defineData: { form: "vous", lemma: "vous" }, explainData: { examples: [] },
  }).definition;
  assert.equal(savedPronoun.form, "vous");
  assert.equal(savedPronoun.wordId, 3);
  assert.equal(savedPronoun.contextAlignment.paragraph.tgt.words[3], "-vous");
  assert.deepEqual(savedPronoun.contextAlignment.paragraph.tgt.highlightedLocalWordIds, [3]);
  assert.equal(heading([1, 2, 3]), "en pensez-vous");
  for (const target of [1, 2, null]) {
    const { definition } = buildGlossaryItemSaveRequest({
      session: { alignment }, isSwapped, lockedTargetIndex: 2, bookmarkTarget: target,
      documentId: 1, pageId: 1, logicalSrcLang: "en", logicalTgtLang: "fr",
      defineData: { form: target === null ? selection.form : study.words[target], learningIndex: 1 }, explainData: { examples: [] },
    });
    assert.equal(definition.wordId, target ?? 1);
    assert.equal(definition.form, target === null ? selection.form : study.words[target]);
    for (const { tgt } of Object.values(definition.contextAlignment)) {
      const global = i => tgt.globalWordIds[i];
      assert.deepEqual(tgt.highlightedLocalWordIds.map(global), target === null ? [1, 2] : [target]);
      assert.deepEqual(tgt.partnerLocalWordIds.map(global), target === null ? [] : [3 - target]);
    }
  }
}
