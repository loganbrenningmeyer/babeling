import assert from "node:assert/strict";
import test from "node:test";
import { buildClusters } from "./textClusters.ts";

test("German quotes travel with the quoted words and leave outer spaces breakable", () => {
  const words = ["Bettes", ".", "»", "Gregor", ",", "«", "rief"];
  const clusters = buildClusters(words, ["", " ", "", "", "", " ", ""]);
  assert.deepEqual(clusters.map(c => [c.text, c.afterSpace, c.anchorLocalIndex]), [
    ["Bettes.", " ", 0], ["»Gregor,«", " ", 3], ["rief", "", 6],
  ]);
});

test("consecutive speakers can wrap between closing and opening marks", () => {
  const clusters = buildClusters(["da", ".", "«", "»", "Ich", "weiß", ",", "«"],
    ["", "", " ", "", " ", "", "", ""]);
  assert.deepEqual(clusters.map(c => c.text), ["da.«", "»Ich", "weiß,«"]);
  assert.equal(clusters[0].afterSpace, " ");
  assert.equal(clusters[1].anchorLocalIndex, 4);
});

test("French spaced and Spanish unspaced quotes retain their inside spacing", () => {
  for (const space of [" ", ""]) {
    const clusters = buildClusters(["dit", "«", "un", "mot", "»", "."],
      [" ", space, " ", space, "", ""]);
    assert.deepEqual(clusters.map(c => c.text), ["dit", "«" + space + "un", "mot" + (space ? "\u00a0" : "") + "»."]);
    assert.equal(clusters[1].anchorLocalIndex, 2);
  }
});

test("Arabic punctuation follows the written word without changing the anchor", () => {
  const clusters = buildClusters(["«", "أين", "كتابي", "؟", "»", "هنا", "،", "نعم", "؛"], ["", " ", "", "", " ", "", " ", "", ""]);
  assert.deepEqual(clusters.map(c => [c.text, c.anchorLocalIndex]), [
    ["«أين", 1], ["كتابي؟»", 2], ["هنا،", 5], ["نعم؛", 7],
  ]);
});
