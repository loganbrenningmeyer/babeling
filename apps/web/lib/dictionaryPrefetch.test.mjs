// Run with node_modules/.bin/jiti lib/dictionaryPrefetch.test.mjs.
import test from "node:test";
import assert from "node:assert/strict";
import { loadDictionaryPage } from "../app/(protected)/documents/feature/lib/dictionaryPage";
import { PageSession } from "../app/(protected)/documents/feature/lib/pageSession";

function example() {
  const block = word => ({ words: [word], spaces: [""], sentIds: [0], parIds: [0],
    sentToParIds: {0:0}, sentToWordIds: {0:[0]}, parToSentIds: {0:[0]}, parToWordIds: {0:[0]} });
  return { src: block("bonjour"), tgt: block("hello"), align: { srcToTgt: {0:[0]}, tgtToSrc: {0:[0]} } };
}

test("a page turn joins pending and completed previews, scoped to direction and alignment", async t => {
  const page = example();
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.match(url, /^\/api\/reader-dictionary\?/);
    requests.push(JSON.parse(init.body).study.words[0]);
    return Response.json({ words: {}, groups: {} });
  });
  const pending = loadDictionaryPage(page, true, "fr", "en");
  assert.equal(loadDictionaryPage(page, true, "fr", "en"), pending);
  await pending;
  assert.equal(loadDictionaryPage(page, true, "fr", "en"), pending);
  await loadDictionaryPage(page, false, "en", "fr");
  await loadDictionaryPage(example(), true, "fr", "en");
  assert.deepEqual(requests, ["bonjour", "hello", "bonjour"]);
});

test("failed prefetch is evicted for a normal page load", async t => {
  const page = example();
  let calls = 0;
  t.mock.method(globalThis, "fetch", async () =>
    ++calls === 1 ? new Response(null, {status: 503}) : Response.json({words:{},groups:{}}));
  await assert.rejects(loadDictionaryPage(page, true, "fr", "en"));
  await loadDictionaryPage(page, true, "fr", "en");
  assert.equal(calls, 2);
});

test("observing a prepared page never triggers a visible-only alignment upgrade", async t => {
  const methods = [];
  t.mock.method(globalThis, "fetch", async (_url, init) => {
    methods.push(init.method);
    return Response.json({page_translation: {alignment_data: example(), translated_text: "hello"}});
  });
  const next = new PageSession({ documentPageId: 2, srcLang: "fr", tgtLang: "en" }, "bonjour");
  const stages = [];
  const stop = next.observe(() => stages.push(next.snapshot().stage));
  await next.load(new AbortController().signal);
  stop();
  assert.deepEqual(stages, ["loading", "ready"]);
  assert.deepEqual(methods, ["GET"]);
});

test("Korean previews request the selected gloss language after swapping", async t => {
  const page = example();
  const urls = [];
  t.mock.method(globalThis, "fetch", async url => {
    urls.push(url);
    return Response.json({ words: {}, groups: {}, morphology: { 0: { lemma: "책", parts: ["책", "을"] } } });
  });
  const data = await loadDictionaryPage(page, true, "ko", "ar");
  assert.equal(data.morphology[0].lemma, "책");
  await loadDictionaryPage(page, false, "ar", "ko");
  assert.deepEqual(urls, ["/api/reader-dictionary?lang=ko&reference=ar", "/api/reader-dictionary?lang=ar&reference=ko"]);
});
