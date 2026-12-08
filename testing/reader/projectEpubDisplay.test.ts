import assert from "node:assert/strict";
import { test } from "node:test";
import { projectAlignedDisplay, projectSentenceDisplay } from "../../apps/web/app/(protected)/documents/feature/components/Reader/projectEpubDisplay.ts";
import type { TokenBlock } from "../../apps/web/app/(protected)/documents/feature/types/pageTranslation";

function block(words: string[], sentIds = words.map(() => 0)): TokenBlock {
  const ids = words.map((_, i) => i);
  const sentToWordIds: Record<number, number[]> = {};
  sentIds.forEach((s, i) => (sentToWordIds[s] ??= []).push(i));
  return { words, sentIds, spaces: words.map(() => " "), sentToWordIds,
    parIds: words.map(() => 0), parToWordIds: { 0: ids }, sentToParIds: { 0: 0 }, parToSentIds: { 0: [0] } };
}

const runs = [{ text: "frère dévoué", italic: true }, { text: "Robert Walton", breaks: 2, indent: 2 }];
const src = block(["frère", "dévoué", "Robert", "Walton"]);
const tgt = block(["affectionate", "brother", ",", "Robert", "Walton"]);
const align = { srcToTgt: { 0: [1], 1: [0], 2: [3], 3: [4] }, tgtToSrc: { 0: [1], 1: [0], 3: [2], 4: [3] } };
const project = (data: Parameters<typeof projectAlignedDisplay>[1]) =>
  projectAlignedDisplay(runs, data, src.parToWordIds[0], tgt.parToWordIds[0])?.runs;

test("reordering within a phrase preserves its emphasis and cuts after the comma", () => {
  const data = { src, tgt, align };
  const saved = structuredClone(data);
  const result = project(data)!;
  assert.deepEqual(result.filter(r => r.italic).map(r => r.text), ["affectionate", "brother"]);
  assert.deepEqual(result[3], { text: "Robert", breaks: 2, indent: 2 });
  assert.deepEqual(data, saved);
});

test("crossing links, shared words and an unlinked lexical gap suppress the break", () => {
  for (const links of [{ 0: [3], 1: [0], 2: [1], 3: [4] }, { 0: [1], 1: [0], 2: [1, 3], 3: [4] },
    { 0: [0], 1: [0], 2: [3], 3: [4] }]) {
    const result = project({ src, tgt, align: { ...align, srcToTgt: links } });
    assert.ok(!result?.some(r => r.breaks));
  }
});

test("mixed source emphasis on one target word suppresses the projected span", () => {
  const result = project({ src, tgt, align: { ...align, tgtToSrc: { ...align.tgtToSrc, 1: [0, 2] } } });
  assert.ok(!result?.some(r => r.italic));
});

test("a sentence break needs no word links and survives the transition from preview", () => {
  const preview = projectSentenceDisplay(runs, [
    { sentId: 0, source: "frère dévoué", target: "affectionate brother," },
    { sentId: 1, source: "Robert Walton", target: "Robert Walton" },
  ]);
  assert.equal(preview?.runs?.[1].breaks, 2);
  assert.equal(project({ src: block(src.words, [0, 0, 1, 1]), tgt: block(tgt.words, [0, 0, 0, 1, 1]),
    align: { srcToTgt: {}, tgtToSrc: {} } })?.[3].breaks, 2);
  assert.equal(project({ src: block(["wrong", ...src.words.slice(1)]), tgt, align }), undefined);
});

test("aligned punctuation ranks candidate breaks and matching punctuation resolves a remaining tie", () => {
  const src = block(["children", ",", "especially", "girls"]);
  const tgt = block(["enfants", ",", "surtout", "les", "filles"]);
  const runs = [{ text: "children," }, { text: "especially girls", breaks: 1 }];
  function starts(punctuationLinks: number[]) {
    const data = { src, tgt, align: { srcToTgt: { 0: [0], 1: punctuationLinks, 3: [4] }, tgtToSrc: {} } };
    return projectAlignedDisplay(runs, data, src.parToWordIds[0], tgt.parToWordIds[0])?.runs?.filter(r => r.breaks).map(r => r.text);
  }
  assert.deepEqual(starts([]), ["surtout"]);
  assert.deepEqual(starts([3]), ["filles"]);
});

test("Candide's chapter heading breaks after an unlinked numeral with attached punctuation", () => {
  const src = block(["CHAPITRE", "I.", "Comment", "Candide"]);
  const tgt = block(["CHAPTER", "I.", "How", "Candide"]);
  const runs = [{ text: "CHAPITRE I." }, { text: "Comment Candide", breaks: 1 }];
  const links = { 0: [0], 2: [2], 3: [3] };
  const result = projectAlignedDisplay(runs, { src, tgt, align: { srcToTgt: links, tgtToSrc: links } },
    src.parToWordIds[0], tgt.parToWordIds[0]);
  assert.deepEqual(result?.runs?.filter(run => run.breaks), [{ text: "How", breaks: 1 }]);
});
