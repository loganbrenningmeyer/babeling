import test from "node:test";
import assert from "node:assert/strict";
import { pageInput, pageNavigation } from "../app/(protected)/documents/feature/lib/pageNavigation";
import { partOfSpeechLabel } from "../app/i18n/partOfSpeech";

test("page turns and shortcut hints mirror with the interface", () => {
  assert.deepEqual(pageNavigation("ar"), {
    rtl: true, prevKey: "ArrowRight", nextKey: "ArrowLeft", prevArrow: "→", nextArrow: "←",
  });
  for (const lang of ["en", "fr", "es", "it", "de"]) {
    assert.deepEqual(pageNavigation(lang), {
      rtl: false, prevKey: "ArrowLeft", nextKey: "ArrowRight", prevArrow: "←", nextArrow: "→",
    });
  }
});

test("page input accepts Arabic and Western decimal digits only", () => {
  for (const text of ["123", " ١٢٣ ", "۱۲۳"]) assert.equal(pageInput(text), 123);
  for (const text of ["", "١.٢", "-١", "١e٣", "abc"]) assert.ok(Number.isNaN(pageInput(text)));
});

test("Arabic labels accept dictionary tags and existing translated names", () => {
  assert.equal(partOfSpeechLabel("noun", "ar"), "اسم");
  assert.equal(partOfSpeechLabel("verbe", "ar"), "فعل");
  assert.equal(partOfSpeechLabel("اسم", "fr"), "nom");
  assert.equal(partOfSpeechLabel("prep", "ar"), "حرف جر");
});
