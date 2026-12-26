import assert from "node:assert/strict";
import test from "node:test";
import { createJiti } from "jiti";
import { fileURLToPath } from "node:url";
import { buildClusters } from "./textClusters.ts";
import { studySelection } from "../app/(protected)/documents/feature/lib/readerUnit.ts";

for (const enabled of [false, true]) {
  test("Japanese personal reading and detection, switch " + enabled, async t => {
    const previous = process.env.NEXT_PUBLIC_JAPANESE_BETA;
    t.after(() => {
      if (previous === undefined) delete process.env.NEXT_PUBLIC_JAPANESE_BETA;
      else process.env.NEXT_PUBLIC_JAPANESE_BETA = previous;
    });
    process.env.NEXT_PUBLIC_JAPANESE_BETA = enabled ? "1" : "0";
    const jiti = createJiti(import.meta.url, {
      alias: { "@": fileURLToPath(new URL("../", import.meta.url)) },
      moduleCache: false,
    });
    const { contentCode } = await jiti.import("../types/langs.ts");
    const { UI_LANGS } = await jiti.import("../app/i18n/locales.ts");
    const { messages, getLangLabel } = await jiti.import("../app/i18n/messages.ts");
    const { importLanguages, readerTargetLanguage } = await jiti.import("./langs.ts");
    const { detectImportLanguage } = await jiti.import("../app/(protected)/browse/importLanguage.ts");
    const { readingLanguages } = await jiti.import("../app/(protected)/library/feature/utils/works.ts");
    assert.equal(contentCode("ja"), "ja");
    assert.equal(UI_LANGS.includes("ja"), false);
    assert.equal(getLangLabel("ja", messages.en.langs), "Japanese");
    for (const sourceKind of ["txt", "epub", "pdf", undefined]) {
      const offered = sourceKind !== "pdf"; // Without a kind, these are the catalog's languages.
      const doc = { srcLang: "en", sourceKind };
      assert.equal(importLanguages(sourceKind).includes("ja"), offered && enabled);
      assert.equal(readerTargetLanguage(doc, "ja", null, null, false), offered ? "ja" : "es");
      assert.equal(readerTargetLanguage(doc, undefined, "ja", null, false), offered && enabled ? "ja" : "es");
      assert.equal(readerTargetLanguage({ ...doc, catalogBookId: "x" }, "ja", null, null, false), "ja");
      assert.equal(readerTargetLanguage({ ...doc, catalogBookId: "x" }, undefined, "ja", null, false), enabled ? "ja" : "es");
    }
    for (const studyOriginal of [true, false]) {
      assert.deepEqual(readingLanguages({ srcLang: "ja" }, { tgtLang: "ar", studyOriginal }, {}),
        studyOriginal ? { reading: "ja", reference: "ar" } : { reading: "ar", reference: "ja" });
    }
    const sample = "東京で本を読みました。";
    for (const input of [sample, sample.normalize("NFD"), new File([sample], "sample.txt")]) {
      assert.equal(await detectImportLanguage(input), enabled ? "ja" : undefined);
    }
    assert.notEqual(await detectImportLanguage("I visited 東京 last week."), "ja");
  });
}

test("Japanese punctuation, repeated words and reciprocal selection after swapping", () => {
  const src = { words: ["「", "本", "？", "」", "本", "読んだ", "."],
    spaces: ["", "", "", " ", "", "", ""], sentIds: [0, 0, 0, 0, 1, 1, 1] };
  const clusters = buildClusters(src.words, src.spaces);
  assert.deepEqual(clusters.map(c => c.anchorLocalIndex), [1, 4, 5]);
  assert.equal(clusters.map(c => c.text + c.afterSpace).join(""), "「本？」 本読んだ.");
  const page = { src, readerAlignmentVersion: 5,
    tgt: { words: ["Book", "read", "it"], spaces: [" ", " ", ""], sentIds: [0, 1, 1] },
    align: { srcToTgt: { 1: [0], 4: [1, 2], 5: [1, 2] }, tgtToSrc: { 0: [1], 1: [4, 5], 2: [4, 5] } } };
  assert.deepEqual(studySelection(page, true, 5), { ids: [4, 5], form: "本読んだ" });
  assert.deepEqual(studySelection(page, false, 1), { ids: [1, 2], form: "read it" });
});
