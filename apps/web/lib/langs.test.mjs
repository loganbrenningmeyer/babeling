// Run from apps/web with node_modules/.bin/jiti lib/langs.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { createJiti } from "jiti";
import { fileURLToPath } from "node:url";

for (const enabled of [false, true]) {
  test(`Arabic reading preferences and saved links (beta ${enabled ? "enabled" : "disabled"})`, async t => {
    const previous = process.env.NEXT_PUBLIC_ARABIC_BETA;
    t.after(() => {
      if (previous === undefined) delete process.env.NEXT_PUBLIC_ARABIC_BETA;
      else process.env.NEXT_PUBLIC_ARABIC_BETA = previous;
    });
    process.env.NEXT_PUBLIC_ARABIC_BETA = enabled ? "1" : "0";
    const jiti = createJiti(import.meta.url, {
      alias: { "@": fileURLToPath(new URL("../", import.meta.url)) },
      moduleCache: false,
    });
    const { importLanguages, readerTargetLanguage, readsOriginalByDefault } = await jiti.import("./langs.ts");
    const { readingLanguages } = await jiti.import("../app/(protected)/library/feature/utils/works.ts");
    for (const uiLang of ["ar", "en", "fr"]) {
      const preferences = { uiLang, srcLang: "en", tgtLang: "ar" };
      assert.equal(readsOriginalByDefault("ar", "en", preferences), true);
      assert.equal(readsOriginalByDefault("en", "ar", preferences), false);
      assert.equal(readsOriginalByDefault("ar-EG", "it", preferences), true);
      assert.equal(readsOriginalByDefault("de", "en", preferences), true);
      assert.equal(readsOriginalByDefault("en", "de", preferences), false);
      assert.equal(readsOriginalByDefault("en", "fr", { uiLang, srcLang: null, tgtLang: null }), uiLang === "fr");
      assert.equal(readsOriginalByDefault("de", "fr", preferences), uiLang === "fr");
      for (const studyOriginal of [null, false, true]) {
        const ar = { reading: "ar", reference: "en" };
        const en = { reading: "en", reference: "ar" };
        assert.deepEqual(readingLanguages({ srcLang: "ar" }, { tgtLang: "en", studyOriginal }, preferences),
          studyOriginal === false ? en : ar);
        assert.deepEqual(readingLanguages({ srcLang: "en" }, { tgtLang: "ar", studyOriginal }, preferences),
          studyOriginal === true ? en : ar);
      }
    }
    for (const sourceKind of ["txt", "epub", "pdf", undefined]) {
      const doc = { sourceKind, srcLang: "en", originalLang: null, catalogBookId: null };
      const supportsArabic = sourceKind === "txt" || sourceKind === "epub";
      const expected = enabled && supportsArabic ? "ar" : "es";
      assert.equal(importLanguages(sourceKind).includes("ar"), expected === "ar");
      assert.equal(importLanguages(sourceKind, "ar").includes("fr"), expected === "ar");
      assert.equal(readerTargetLanguage(doc, undefined, "ar", null, false), expected);
      assert.equal(readerTargetLanguage(doc, undefined, null, "ar", false), expected);
      assert.equal(readerTargetLanguage(doc, "ar", null, null, false), supportsArabic ? "ar" : "es");
      assert.equal(readerTargetLanguage({ ...doc, srcLang: "ar" }, "ar", "ar", "fr", false), "fr");
      const catalog = { ...doc, catalogBookId: "book", originalLang: "de" };
      assert.equal(readerTargetLanguage(catalog, "ar", "ar", null, false), "de");
    }
  });
}
