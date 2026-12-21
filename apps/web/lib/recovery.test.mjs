// Run with node_modules/.bin/jiti lib/recovery.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { handleRoute, requestBody, upstream } from "./route-errors";
import { deadline } from "./timedFetch";
import { decodeDocument } from "../app/(protected)/documents/feature/api/documents";
import { getPageTranslation } from "../app/(protected)/documents/feature/api/pageTranslations";
import { saveReadProgress } from "../app/(protected)/documents/feature/api/readProgress";
import { PageSession } from "../app/(protected)/documents/feature/lib/pageSession";

const route = handleRoute(() => upstream("https://example.invalid/translate"));
const request = { documentPageId: 1, srcLang: "fr", tgtLang: "en" };
const pane = word => ({ words: [word], spaces: [""], sentIds: [0], parIds: [0],
    sentToParIds: {0:0}, sentToWordIds: {0:[0]}, parToSentIds: {0:[0]}, parToWordIds: {0:[0]} });
const alignment = { src: pane("Bonjour"), tgt: pane("Hello"),
  align: {srcToTgt: {0: [0]}, tgtToSrc: {0: [0]}} };

test("preserve rate limits and correlation IDs without exposing provider details", async t => {
  t.mock.method(globalThis, "fetch", async () => new Response("private", {
    status: 429, headers: { "Retry-After": "30", "X-Request-Id": "test-id" },
  }));
  const res = await route();
  assert.equal(res.status, 429);
  assert.equal(res.headers.get("retry-after"), "30");
  const data = await res.json();
  assert.equal(data.requestId, "test-id");
  assert.equal(data.code, "busy");
  assert.doesNotMatch(JSON.stringify(data), /private/);
});

test("network, HTML and timeout errors become safe HTTP responses", async t => {
  const replies = [
    () => { throw new TypeError("secret detail"); },
    () => new Response("secret detail", {headers: {"Content-Type":"text/html"}}),
    () => { throw new DOMException("secret detail", "TimeoutError"); },
  ];
  t.mock.method(globalThis, "fetch", async () => replies.shift()());
  for (const status of [503, 502, 504]) {
    const result = await route();
    assert.equal(result.status, status);
    assert.doesNotMatch(await result.text(), /secret detail/);
  }
});

test("invalid request bodies fail before any backend call", async () => {
  for (const body of ["null", "[1]", "{"]) {
    const result = await handleRoute(async () => Response.json(await requestBody(new Request("https://example.invalid", {method:"POST", body}))))();
    assert.equal(result.status, 400);
  }
});

test("streamed previews pass through and incomplete refreshes fail", async t => {
  const preview = {source_text:"Bonjour", target_text:"Hello", paragraphs:[{par_id:0, sentences:[]}]};
  const stream = JSON.stringify({translation: preview}) + "\n";
  t.mock.method(globalThis, "fetch", async () => new Response(stream, {headers: {"content-type":"application/x-ndjson"}}));
  assert.equal(await (await route()).text(), stream);
  let visible;
  await assert.rejects(getPageTranslation({...request, personal:"force", onTranslation: p => visible=p.targetText}), /Incomplete/);
  assert.equal(visible, "Hello");
});

test("invalid document pages and unconfirmed progress are not accepted", async t => {
  assert.throws(() => decodeDocument({document_id:1, src_lang:"fr", pages:[]}));
  t.mock.method(globalThis, "fetch", async () => Response.json({document_id:1, tgt_lang:"en", current_page_number:2}));
  await assert.rejects(saveReadProgress({documentId:1, tgtLang:"en", currentPageNumber:3}));
  const controller = new AbortController();
  const signal = deadline(30000, controller.signal);
  controller.abort();
  assert.equal(signal.aborted, true);
});

test("retry only the failed stage and keep visible work", async t => {
  const replies = [
    {page_translation:null},
    {source_text:"Bonjour", target_text:"Hello", paragraphs:[{par_id:0,sentences:[]}]},
    {...alignment, align:{srcToTgt:{0:[5]},tgtToSrc:{}}},
    alignment,
    null,
    {page_translation:{alignment_data:alignment,translated_text:"Hello"}},
  ];
  const calls = [];
  t.mock.method(globalThis, "fetch", async url => {
    calls.push(url.split("?")[0]);
    const data = replies.shift();
    return data ? Response.json(data) : new Response(null, {status:503});
  });
  const entry = new PageSession(request, "Bonjour");
  const stop = entry.subscribe(() => {});
  await entry.load();
  assert.equal(entry.snapshot().failed, true);
  assert.equal(entry.snapshot().translation.targetText, "Hello");
  await entry.load();
  assert.equal(entry.snapshot().failed, true);
  assert.equal(entry.snapshot().session.tgtText, "Hello");
  await entry.load();
  assert.equal(entry.snapshot().stage, "ready");
  assert.deepEqual(calls, ["/api/page_translations", "/api/translate", "/api/align", "/api/align",
    "/api/page_translations", "/api/page_translations"]);
  stop();
});

test("missing page access must not trigger a paid translation", async t => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async url => {
    calls.push(url.split("?")[0]);
    return new Response(null, {status:404});
  });
  const entry = new PageSession(request, "Bonjour");
  const stop = entry.subscribe(() => {});
  await entry.load();
  assert.equal(entry.snapshot().failed, true);
  assert.deepEqual(calls, ["/api/page_translations"]);
  stop();
});

test("binary payloads are not decoded as JSON", async t => {
  const bytes = Uint8Array.of(255, 251, 0, 42);
  t.mock.method(globalThis, "fetch", async () => new Response(bytes, {headers:{"Content-Type":"audio/mpeg"}}));
  const response = await route();
  assert.equal(response.headers.get("content-type"), "audio/mpeg");
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), bytes);
});

test("Library retries interrupted reads once and leaves forbidden responses alone", async (t) => {
  const { getRecentDocuments } = await import("../app/(protected)/library/feature/api/documents.ts");
  const original = globalThis.fetch;
  t.after(() => { globalThis.fetch = original; });
  let calls = 0;
  globalThis.fetch = async () => ++calls === 1 ? new Response("{") : Response.json({ documents: [] });
  await getRecentDocuments({ limit: null });
  assert.equal(calls, 2);
  globalThis.fetch = async () => { calls++; return new Response(null, { status: 503 }); };
  await assert.rejects(getRecentDocuments({ limit: null }));
  assert.equal(calls, 4);
  globalThis.fetch = async () => { calls++; return new Response(null, { status: 403 }); };
  await assert.rejects(getRecentDocuments({ limit: null }));
  assert.equal(calls, 5);
});
