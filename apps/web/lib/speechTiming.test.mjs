import assert from "node:assert/strict";
import test from "node:test";
import { mapSpeechCues } from "./speechTiming.ts";

function matches(words, marks) {
  const tokens = words.map((text, i) => ({ text, start: i + 5, end: i + 5 }));
  const timings = marks.map((word, i) => ({ word, start: i, end: i + 1 }));
  return mapSpeechCues(tokens, timings).map(({ first, last, start, end }) => [first, last, start, end]);
}

test("Arabic timings preserve reading order across vowels, elongation, split clitics and numbers", () => {
  assert.deepEqual(matches(
    ["ذَهَـبَ", "وعاد", "بِالْقِطَارِ", "١٢", ":", "۳۰", "."],
    ["ذهب", "و", "عَادَ", "بالقطار", "12:30."],
  ), [[5,5,0,1], [6,6,1,2], [6,6,2,3], [7,7,3,4], [8,10,4,5]]);
});

test("mixed Arabic and Latin speech marks resume after an unmatched word", () => {
  assert.deepEqual(matches(
    ["«قال", "سامي", "Babeling", "قال»"],
    ["قال", "اسم", "babeling", "قَالَ"],
  ), [[5,5,0,1], [7,7,2,3], [8,8,3,4]]);
});

test("Latin accents and punctuation retain existing timing boundaries", () => {
  assert.deepEqual(matches(["à", "a", "l’école"], ["a", "l’", "école"]), [
    [6,6,0,1], [7,7,1,2], [7,7,2,3],
  ]);
});

test("Japanese and Korean provider marks can span multiple saved reader tokens", () => {
  assert.deepEqual(matches(["今日", "は", "雨", "です。"], ["今日は雨です。"]), [[5, 8, 0, 1]]);
  assert.deepEqual(matches(["학교", "에", "갑니다."], ["학교에", "갑니다."]), [
    [5, 6, 0, 1], [7, 7, 1, 2],
  ]);
});

test("catalog spans preserve repeated words, punctuation clusters and tied starts", () => {
  const group = [
    { text: "“Oh", start: 8, end: 9 },
    { text: "oh", start: 10, end: 10 },
    { text: "dear!”", start: 11, end: 13 },
  ];
  assert.deepEqual(mapSpeechCues(group, [
    { word: "Oh", tokens: [1, 2], start: 0, end: 0.2 },
    { word: "oh dear", tokens: [2, 4], start: 0.2, end: 1 },
  ]), [
    { first: 8, last: 8, start: 0, end: 0.2 },
    { first: 10, last: 11, start: 0.2, end: 1 },
  ]);
});
