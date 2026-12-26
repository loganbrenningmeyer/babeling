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
      const supportsArabic = sourceKind !== "pdf"; // Without a kind, these are the catalog's languages.
      const expected = enabled && supportsArabic ? "ar" : "es";
      assert.equal(importLanguages(sourceKind).includes("ar"), expected === "ar");
      assert.equal(importLanguages(sourceKind, "ar").includes("fr"), expected === "ar");
      assert.equal(readerTargetLanguage(doc, undefined, "ar", null, false), expected);
      assert.equal(readerTargetLanguage(doc, undefined, null, "ar", false), expected);
      assert.equal(readerTargetLanguage(doc, "ar", null, null, false), supportsArabic ? "ar" : "es");
      assert.equal(readerTargetLanguage({ ...doc, srcLang: "ar" }, "ar", "ar", "fr", false), "fr");
      const catalog = { ...doc, catalogBookId: "book", originalLang: "de" };
      assert.equal(readerTargetLanguage(catalog, "ar", "ar", null, false), "ar");
      assert.equal(readerTargetLanguage(catalog, undefined, "ar", null, false), "de");
    }
  });
}

test("pickers keep the same language order across beta settings and saved subsets", async t => {
  const flags = ["JAPANESE", "KOREAN", "ARABIC", "PORTUGUESE"].map(name => "NEXT_PUBLIC_" + name + "_BETA");
  for (const flag of flags) {
    const original = process.env[flag];
    t.after(() => {
      if (original === undefined) delete process.env[flag];
      else process.env[flag] = original;
    });
  }
  const base = ["en", "es", "fr", "de", "it"];
  const extras = ["pt", "ja", "ko", "ar"];
  const bit = { ja: 1, ko: 2, ar: 4, pt: 8 };
  for (let mask = 0; mask < 16; mask++) {
    flags.forEach((flag, index) => { process.env[flag] = mask & (1 << index) ? "1" : "0"; });
    const jiti = createJiti(import.meta.url, {
      alias: { "@": fileURLToPath(new URL("../", import.meta.url)) },
      moduleCache: false,
    });
    const { TEXT_LANGS, TRANSLATION_LANGS } = await jiti.import("../types/langs.ts");
    const { rankedLanguages } = await jiti.import("../app/(protected)/browse/readingLanguage.ts");
    const active = [...base, ...extras.filter(code => mask & bit[code])];
    assert.deepEqual(TRANSLATION_LANGS, active);
    assert.deepEqual(TEXT_LANGS, active);
    assert.deepEqual(rankedLanguages(["ar", "fr", "ko", "es", "ja"]), ["es", "fr", "ja", "ko", "ar"]);
    const { enabledLanguages } = await jiti.import("../types/languageOrder.ts");
    const { importLanguageCode, importLanguages, readerTargetLanguage } = await jiti.import("./langs.ts");
    const { contentCode } = await jiti.import("../types/langs.ts");
    assert.deepEqual(enabledLanguages("pdf"), base);
    assert.deepEqual(enabledLanguages("catalog"), TRANSLATION_LANGS);
    assert.deepEqual(enabledLanguages("eld"), mask & 8 ? [...base, "pt"] : base);
    assert.deepEqual(enabledLanguages("interface"), [...base, ...(mask & 8 ? ["pt"] : []), ...(mask & 4 ? ["ar"] : [])]);
    const { canListen } = await jiti.import("../app/(protected)/vocabulary/feature/reviewQueue.ts");
    const { browserUiLanguage } = await jiti.import("../app/i18n/locales.ts");
    assert.equal(browserUiLanguage("pt-BR,es;q=0.5"), mask & 8 ? "pt" : "es");
    assert.equal(canListen({ tgtLang: "pt", definition: { form: "coração" } }), !!(mask & 8));
    assert.equal(canListen({ tgtLang: "ar", definition: { form: "كتاب" } }), !!(mask & 4));
    for (const sourceKind of ["txt", "epub"]) {
      assert.deepEqual(importLanguages(sourceKind), active);
      for (const tag of ["pt-BR", "pt_PT", "por", "PT"]) {
        assert.equal(importLanguageCode(tag, active), mask & 8 ? "pt" : undefined);
        assert.equal(importLanguageCode(tag, importLanguages("pdf")), undefined);
      }
      for (const code of extras) {
        assert.equal(contentCode(code), code);
        assert.deepEqual(importLanguages(sourceKind, code), active.includes(code) ? active : []);
        const saved = { sourceKind, srcLang: "en", originalLang: null, catalogBookId: null };
        assert.equal(readerTargetLanguage(saved, code, null, null, false), code);
      }
    }
  }
});
