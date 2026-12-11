import assert from "node:assert/strict";
import test from "node:test";
import { messages, UI_LANGS } from "../../apps/web/app/i18n/messages.ts";

function checkTranslation(source, translated, path) {
  if (typeof source === "object") {
    assert.deepEqual(Object.keys(translated).sort(), Object.keys(source).sort(), path);
    for (const key of Object.keys(source)) {
      checkTranslation(source[key], translated[key], path + "." + key);
    }
    return;
  }

  if (typeof source === "function") {
    checkTranslation(source("{language}"), translated("{language}"), path);
    return;
  }

  assert.ok(translated.trim(), path);
  const placeholders = text => (text.match(/\{\w+\}/g) ?? []).sort();
  assert.deepEqual(placeholders(translated), placeholders(source), path);
}

for (const locale of UI_LANGS) {
  test(`reader discovery and study messages are complete in ${locale}`, () => {
    for (const section of ["home", "nav", "browse", "upload", "library", "vocabulary"]) {
      checkTranslation(messages.en[section], messages[locale][section], section);
    }
  });
}
