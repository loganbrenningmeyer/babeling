import assert from "node:assert/strict";
import test from "node:test";
import { createJiti } from "jiti";
import { fileURLToPath } from "node:url";
import { existsSync } from "node:fs";

function load(t, enabled) {
  const saved = process.env.NEXT_PUBLIC_ARABIC_BETA;
  t.after(() => {
    if (saved === undefined) delete process.env.NEXT_PUBLIC_ARABIC_BETA;
    else process.env.NEXT_PUBLIC_ARABIC_BETA = saved;
  });
  process.env.NEXT_PUBLIC_ARABIC_BETA = enabled ? "1" : "0";
  return createJiti(import.meta.url, {
    alias: { "@": fileURLToPath(new URL("../", import.meta.url)) }, moduleCache: false,
  });
}

for (const enabled of [true, false]) {
  test("Arabic browser and content choices, switch " + enabled, async t => {
    const jiti = load(t, enabled);
    const { browserUiLanguage, UI_LANGS, uiDirection } = await jiti.import("../app/i18n/locales.ts");
    const { TEXT_LANGS, TRANSLATION_LANGS } = await jiti.import("../types/langs.ts");
    assert.equal(browserUiLanguage("ar-EG,fr;q=0.8"), enabled ? "ar" : "fr");
    assert.equal(browserUiLanguage("ar;q=0,de"), "de");
    assert.equal(uiDirection("ar"), "rtl");
    assert.equal(uiDirection("fr"), "ltr");
    assert.equal(UI_LANGS.includes("ar"), enabled);
    assert.equal(TEXT_LANGS.includes("ar"), enabled);
    assert.equal(TRANSLATION_LANGS.includes("ar"), false);
  });
}

test("Arabic and Brazilian Portuguese messages have the same keys and placeholders as English", async t => {
  const { messages } = await load(t, true).import("../app/i18n/messages.ts");
  function compare(en, ar, path) {
    assert.equal(typeof ar, typeof en, path);
    if (typeof en === "object") {
      assert.deepEqual(Object.keys(ar).sort(), Object.keys(en).sort(), path);
      for (const key of Object.keys(en)) compare(en[key], ar[key], path + "." + key);
    } else if (typeof en === "string") {
      const slots = text => (text.match(/\{\w+\}/g) ?? []).sort();
      assert.deepEqual(slots(ar), slots(en), path);
      if (en) assert.ok(ar.trim(), path);
    }
  }
  compare(messages.en, messages.ar, "messages");
  compare(messages.en, messages.pt, "messages.pt");
});

test("Arabic setup samples play and keep reciprocal links with every partner", async t => {
  const jiti = load(t, true);
  const { makeSampleSession, sampleAudioClip } = await jiti.import("../app/preview/reading-setup/sampleReader.ts");
  const { sampleAnnotation } = await jiti.import("../app/preview/reading-setup/sampleAnnotations.ts");
  const { TRANSLATION_LANGS } = await jiti.import("../types/langs.ts");
  for (const lang of TRANSLATION_LANGS) {
    for (const [reading, reference] of [["ar", lang], [lang, "ar"]]) {
      const session = makeSampleSession(reading, reference);
      const { src, tgt, align } = session.alignment;
      assert.ok(Object.keys(align.tgtToSrc).length);
      for (const [id, links] of Object.entries(align.tgtToSrc)) {
        for (const j of links) {
          assert.equal(tgt.sentIds[id], src.sentIds[j]);
          assert.ok(align.srcToTgt[j].includes(Number(id)));
        }
      }
      for (const [i, word] of tgt.words.entries()) {
        if (!/\p{L}/u.test(word)) continue;
        const entry = sampleAnnotation(session, i, word, reading, reference);
        assert.ok(entry.usage.examples.every(e => e.source && e.target));
        assert.ok(!entry.usage.explanation.includes("{}"));
        if (reading === "ar") verifyClip(word);
      }
      if (reading === "ar") {
        for (const indices of Object.values(tgt.sentToWordIds)) {
          verifyClip(indices.map(i => tgt.words[i] + tgt.spaces[i]).join(""));
        }
      }
    }
  }
  function verifyClip(text) {
    const clip = sampleAudioClip(text, "ar");
    assert.ok(clip?.timings.length, text);
    assert.ok(existsSync(new URL("../public" + clip.url, import.meta.url)), text);
  }
});
