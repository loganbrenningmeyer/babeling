import assert from "node:assert/strict";
import test from "node:test";
import { cardSelection } from "../app/(protected)/documents/feature/lib/cardSelection.ts";

const pane = {
  words: ["Go", ".", "Stay", "here", ".", "Bye", "."],
  spaces: ["", " ", " ", "", "\n", "", ""],
  sentIds: [0, 0, 1, 1, 1, 2, 2],
  parIds: [0, 0, 0, 0, 0, 1, 1],
};

test("a card finds its word, sentence and paragraph on the page", () => {
  assert.deepEqual(cardSelection(pane, 3, "here", true), { scope: "word", tokens: [3, 4] });
  assert.deepEqual(cardSelection(pane, 3, "Stay here."), { scope: "sentence", tokens: [2, 5] });
  assert.deepEqual(cardSelection(pane, 3, "Go. Stay here."), { scope: "paragraph", tokens: [0, 5] });
});

test("other text has no place on the page", () => {
  assert.equal(cardSelection(pane, 3, "to be", true), undefined);
  assert.equal(cardSelection(pane, 3, "An example sentence."), undefined);
});
