import assert from "node:assert/strict";
import test from "node:test";
import { defaultReadingLanguage, resolveReferenceLanguage } from "../../apps/web/app/(protected)/browse/readingLanguage.ts";

for (const original of ["es", "it", "de", "fr"]) {
  test(`read ${original} with English reference regardless of edition order`, () => {
    const editions = { en: { references: [original] }, [original]: { references: ["en"] } };
    for (const matches of [["en", original], [original, "en"]]) {
      assert.equal(defaultReadingLanguage(editions, matches, "en", null, original), original);
    }
  });
}

test("prefer the exact pair, then another reading language with the preferred reference", () => {
  const editions = {
    en: { references: ["es"] },
    es: { references: ["en", "fr"] },
    fr: { references: ["en"] },
  };
  const choose = (matches, source, target) => defaultReadingLanguage(editions, matches, source, target, "es");
  assert.equal(choose(["en", "es", "fr"], "en", "fr"), "fr");
  assert.equal(choose(["en", "es", "fr"], "fr", "en"), "es");
  assert.equal(choose(["es", "fr"], "fr", "en"), "es");
  assert.equal(choose(["en"], "en", "es"), "en");
  assert.equal(choose(["es", "fr"], "it", "fr"), "fr");
  assert.equal(choose(["en", "es", "fr"], null, "en"), "en");
  assert.equal(choose([], "en", "fr"), undefined);
});

test("without an English reference, prefer the available reading language or the original", () => {
  const editions = { es: { references: ["it"] }, it: { references: ["es"] } };
  const choose = (matches, target) => defaultReadingLanguage(editions, matches, "en", target, "it");
  assert.equal(choose(["es"], "it"), "es");
  assert.equal(choose(["it", "es"], "es"), "es");
  assert.equal(choose(["es", "it"], "de"), "it");
});

test("an unavailable reference preference falls back to the highest-ranked published language", () => {
  assert.equal(resolveReferenceLanguage(["de", "fr"], undefined, "en"), "fr");
  assert.equal(resolveReferenceLanguage(["de", "fr"], undefined, "fr"), "fr");
});

test("keep a current choice, then prefer the default reference, then the edition's saved reference", () => {
  assert.equal(resolveReferenceLanguage(["en", "de", "fr"], "de", "en", "fr"), "fr");
  assert.equal(resolveReferenceLanguage(["en", "de"], "de", "en", "fr"), "en");
  assert.equal(resolveReferenceLanguage(["en", "de"], "de", "it"), "de");
  assert.equal(resolveReferenceLanguage(["de", "en"], "fr", null), "en");
});
