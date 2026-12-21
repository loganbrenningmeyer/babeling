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
    const { importLanguages, readerTargetLanguage } = await jiti.import("./langs.ts");
    for (const sourceKind of ["txt", "epub", "pdf", undefined]) {
      const doc = { sourceKind, srcLang: "en", originalLang: null, catalogBookId: null };
      const supportsArabic = sourceKind === "txt" || sourceKind === "epub";
      const expected = enabled && supportsArabic ? "ar" : "es";
      assert.equal(importLanguages(sourceKind).includes("ar"), expected === "ar");
      assert.equal(readerTargetLanguage(doc, undefined, "ar", null, false), expected);
      assert.equal(readerTargetLanguage(doc, undefined, null, "ar", false), expected);
      assert.equal(readerTargetLanguage(doc, "ar", null, null, false), supportsArabic ? "ar" : "es");
      assert.equal(readerTargetLanguage({ ...doc, srcLang: "ar" }, "ar", "ar", "fr", false), "fr");
      const catalog = { ...doc, catalogBookId: "book", originalLang: "de" };
      assert.equal(readerTargetLanguage(catalog, "ar", "ar", null, false), "de");
    }
  });
}
