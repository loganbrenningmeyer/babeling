import assert from "node:assert/strict";
import { blankAnswer, hasChoices, shuffledAnswers, createReviewQueue } from "../app/(protected)/vocabulary/feature/reviewQueue";
import { sampleVocabulary } from "../app/preview/vocabulary-review/sampleVocabulary";

const queue = createReviewQueue(sampleVocabulary.slice(0, 4));
assert.equal(new Set(queue.map(card => card.mode)).size, 4);
const card = queue.find(card => card.mode === "multipleChoice");
assert.deepEqual(new Set(card.answers), new Set([card.item.definition.gloss, ...card.item.reviewChoices]));
for (const reviewChoices of [undefined, null, ["a", "b"], ["a", "A", "b"], ["a", "", "b"], ["a", "b", "Nothing"]]) {
  const prompts = Array(8).fill({ ...sampleVocabulary[0], reviewChoices });
  assert.ok(createReviewQueue(prompts).every(card => card.mode !== "multipleChoice"));
}

const phrase = sampleVocabulary[3];
assert.equal(blankAnswer(phrase), "se rend compte");
assert.ok(hasChoices(blankAnswer(phrase), phrase.blankChoices));
assert.deepEqual(new Set(shuffledAnswers(phrase, true)), new Set(["se rend compte", ...phrase.blankChoices]));
const separate = structuredClone(phrase);
separate.definition.contextAlignment.sentence.tgt.highlightedLocalWordIds = [1, 3];
assert.equal(blankAnswer(separate), "");
assert.equal(hasChoices(blankAnswer(separate), phrase.blankChoices), false);
assert.equal(hasChoices("Chante", ["chante", "joue", "marche"]), false);

const arabic = structuredClone(phrase);
Object.assign(arabic.definition.contextAlignment.sentence.tgt, {
  words: ["كَتَبَ", "سامي", "رسالة", "."],
  spaces: [" ", " ", "", ""],
  highlightedLocalWordIds: [0],
});
assert.equal(blankAnswer(arabic), "كَتَبَ");
assert.equal(hasChoices("كَتَبَ", ["كتب", "حمل", "قرأ"]), false);
assert.equal(hasChoices("كَتَبَ", ["رسم", "حمل", "قرأ"]), true);
