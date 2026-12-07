import { strict as assert } from "node:assert";
import { test, type TestContext } from "node:test";
import { PageSession, ReaderAlignmentQueue } from "../../apps/web/app/(protected)/documents/feature/lib/pageSession";
import { ReaderDocumentCache } from "../../apps/web/app/(protected)/documents/feature/lib/readerDocumentCache";
import { makeEmptyReaderSession } from "../../apps/web/app/(protected)/documents/feature/lib/session";

import { readerTargetLanguage } from "../../apps/web/lib/langs";
import { readingHref } from "../../apps/web/app/(protected)/library/feature/utils/translations";

const page = { documentPageId: 1, srcLang: "en", tgtLang: "es" };
const translation = {
  source_text: "Hello", target_text: "Hola",
  paragraphs: [{ par_id: 0, sentences: [{ sent_id: 0, source: "Hello", target: "Hola" }] }],
};
const alignment = { ...makeEmptyReaderSession().alignment, readerAlignmentVersion: 1 };

test("alignment and save failures retain completed stages and retry independently", async t => {
  const entry = new PageSession(page, "Hello");
  const stages: string[] = [];
  entry.subscribe(() => stages.push(entry.snapshot().stage));
  const calls = { translate: 0, align: 0, save: 0 };
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    if (url.startsWith("/api/page_translations?")) {
      assert.equal(entry.snapshot().stage, "loading");
      return Response.json({ page_translation: null });
    }
    if (url === "/api/translate") {
      assert.equal(entry.snapshot().stage, "translating");
      calls.translate++;
      return Response.json(translation);
    }
    if (url === "/api/align") {
      assert.equal(entry.snapshot().stage, "aligning");
      calls.align++;
      assert.equal(entry.snapshot().translation?.targetText, "Hola");
      return calls.align === 1 ? new Response(null, { status: 503 }) : Response.json(alignment);
    }
    assert.equal(init.method, "POST");
    assert.equal(entry.snapshot().stage, "saving");
    calls.save++;
    assert.equal(entry.snapshot().session?.tgtText, "Hola");
    return calls.save === 1 ? new Response(null, { status: 503 }) :
      Response.json({ page_translation: { translated_text: "Hola", alignment_data: alignment } });
  });

  await Promise.all([entry.load(), entry.load()]);
  assert.equal(entry.snapshot().failed, true);
  assert.equal(entry.snapshot().translation?.targetText, "Hola");
  await entry.load();
  assert.equal(entry.snapshot().failed, true);
  entry.updateUi(ui => ({ ...ui, navParId: 4 }));
  await entry.load();
  assert.equal(entry.snapshot().session?.ui.navParId, 4);
  assert.equal(entry.snapshot().stage, "ready");
  assert.equal(entry.snapshot().failed, false);
  assert.deepEqual(calls, { translate: 1, align: 2, save: 2 });
  assert.ok(stages.indexOf("aligning") < stages.indexOf("saving"));
});

test("image-only pages skip providers and saved alignments display immediately", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({
    page_translation: { translated_text: "Hola", alignment_data: alignment },
  }));
  const image = new PageSession(page, "  ");
  await image.load();
  assert.equal(image.snapshot().stage, "ready");
  assert.equal(fetch.mock.callCount(), 0);

  const saved = new PageSession(page, "Hello");
  await saved.load();
  await saved.load();
  assert.equal(fetch.mock.callCount(), 1);
  assert.equal(saved.snapshot().session?.tgtText, "Hola");
});

test("leaving during translation retains the prose and defers alignment until the reader returns", async t => {
  const entry = new PageSession(page, "Hello");
  const leave = entry.subscribe(() => {});
  let alignCalls = 0;
  t.mock.method(globalThis, "fetch", async (url: string) => {
    if (url.startsWith("/api/page_translations?")) return Response.json({ page_translation: null });
    if (url === "/api/translate") {
      leave();
      return Response.json(translation);
    }
    if (url === "/api/align") {
      alignCalls++;
      return Response.json(alignment);
    }
    return Response.json({ page_translation: { translated_text: "Hola", alignment_data: alignment } });
  });
  await entry.load();
  assert.equal(entry.snapshot().stage, "idle");
  assert.equal(entry.snapshot().translation?.targetText, "Hola");
  assert.equal(alignCalls, 0);
  entry.subscribe(() => {});
  await entry.load();
  assert.equal(entry.snapshot().stage, "ready");
  assert.equal(alignCalls, 1);
});

test("manual retranslation shows the fresh-page stages, restores failures and retries privately", async t => {
  const entry = new PageSession(page, "Hello");
  const states: string[] = [];
  entry.subscribe(() => {
    const { stage, translation, session } = entry.snapshot();
    states.push([stage, translation?.targetText, session?.tgtText].join("|"));
  });
  const writes: string[] = [];
  const saved = (text: string) => ({ page_translation: { translated_text: text, alignment_data: alignment } });
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    if (init.method === "GET") return Response.json(saved("Anterior"));
    writes.push(url);
    assert.equal(init.method, "PUT");
    assert.equal(new Headers(init.headers).get("Accept"), "application/x-ndjson");
    const preview = JSON.stringify({ translation }) + "\n";
    const end = writes.length === 1 ? { error: "Failed" } : saved("Hola");
    const stream = new ReadableStream({
      start(controller) {
        const encoder = new TextEncoder();
        controller.enqueue(encoder.encode(preview.slice(0, 11)));
        controller.enqueue(encoder.encode(preview.slice(11) + JSON.stringify(end) + "\n"));
        controller.close();
      },
    });
    return new Response(stream, { headers: { "Content-Type": "application/x-ndjson" } });
  });
  await entry.load();
  states.length = 0;
  await Promise.all([entry.retranslate(), entry.retranslate()]);
  assert.equal(entry.snapshot().failed, true);
  assert.deepEqual(states, ["translating||", "aligning|Hola|", "aligning||Anterior"]);
  states.length = 0;
  await entry.load();
  assert.equal(entry.snapshot().failed, false);
  assert.deepEqual(states, ["translating||", "aligning|Hola|", "ready||Hola"]);
  assert.equal(writes.length, 2);
  assert.ok(writes.every(url => url.includes("force=true")));
});

test("a pending library refresh keeps the old text readable and skips shared generation", async t => {
  const entry = new PageSession(page, "Hello");
  const methods: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    assert.ok(url.startsWith("/api/page_translations?"));
    assert.ok(!url.includes("force=true"));
    methods.push(String(init.method));
    if (init.method === "PUT") assert.equal(entry.snapshot().session?.tgtText, "Old");
    return Response.json({
      refresh_personal: init.method === "GET",
      page_translation: { translated_text: init.method === "GET" ? "Old" : "Fresh", alignment_data: alignment },
    });
  });
  await entry.load();
  assert.deepEqual(methods, ["GET", "PUT"]);
  assert.equal(entry.snapshot().session?.tgtText, "Fresh");
});

function mockFreshPage(t: TestContext, beforeTranslate?: () => Promise<void>) {
  const calls: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    calls.push(url.split("?")[0]);
    if (init.method === "GET") return Response.json({ page_translation: null });
    if (url === "/api/translate") {
      await beforeTranslate?.();
      return Response.json(translation);
    }
    if (url === "/api/align") return Response.json(alignment);
    return Response.json({ page_translation: { translated_text: "Hola", alignment_data: alignment } });
  });
  return calls;
}

test("a page turn joins background translation and saves the alignment once", async t => {
  const entry = new PageSession(page, "Hello");
  const lookahead = new AbortController();
  let release!: () => void;
  const translating = new Promise<void>(resolve => { release = resolve; });
  let started!: () => void;
  const startedTranslation = new Promise<void>(resolve => { started = resolve; });
  const calls = mockFreshPage(t, async () => {
    started();
    await translating;
  });

  const pending = entry.load(lookahead.signal);
  await startedTranslation;
  lookahead.abort();
  const leave = entry.subscribe(() => {});
  await entry.load();
  release();
  await pending;
  assert.equal(entry.snapshot().stage, "ready");
  assert.deepEqual(calls, ["/api/page_translations", "/api/translate", "/api/align", "/api/page_translations"]);
  leave();
});

test("lookahead without a subscriber completes, but leaving before the cache lookup avoids generation", async t => {
  const controller = new AbortController();
  const calls = mockFreshPage(t);
  const first = new PageSession(page, "Hello");
  await first.load(controller.signal);
  assert.equal(first.snapshot().stage, "ready");
  assert.equal(calls.length, 4);
  const abandoned = new PageSession({ ...page, documentPageId: 2 }, "Hello");
  const pending = abandoned.load(controller.signal);
  controller.abort();
  await pending;
  assert.equal(abandoned.snapshot().stage, "idle");
  assert.equal(calls.length, 5);
});

test("renewed lookahead keeps the in-flight lookup when the reader returns", async t => {
  const entry = new PageSession(page, "Hello");
  const old = new AbortController();
  const current = new AbortController();
  const calls = mockFreshPage(t);
  const pending = entry.load(old.signal);
  old.abort();
  await entry.load(current.signal);
  await pending;
  assert.equal(entry.snapshot().stage, "ready");
  assert.deepEqual(calls, ["/api/page_translations", "/api/translate", "/api/align", "/api/page_translations"]);
});

test("lookahead reuses an old saved alignment and delays rescoring until the page opens", async t => {
  const entry = new PageSession(page, "Hello");
  const methods: string[] = [];
  t.mock.method(globalThis, "fetch", async (_url: string, init: RequestInit) => {
    methods.push(String(init.method));
    return Response.json({ page_translation: { translated_text: "Hola", alignment_data: {
      ...alignment, readerAlignmentVersion: init.method === "PATCH" ? 2 : 0,
    } } });
  });
  await entry.load(new AbortController().signal);
  assert.deepEqual(methods, ["GET"]);
  entry.subscribe(() => {});
  await Promise.all([entry.load(), entry.load()]);
  assert.deepEqual(methods, ["GET", "PATCH"]);
  assert.equal(entry.snapshot().session?.alignment.readerAlignmentVersion, 2);
});

function gate() {
  let release!: () => void;
  const promise = new Promise<void>(resolve => { release = resolve; });
  return { promise, release };
}

test("lookahead translates during the visible alignment and aligns before its save finishes", async t => {
  const queue = new ReaderAlignmentQueue();
  const first = new PageSession(page, "First", queue);
  const next = new PageSession({ ...page, documentPageId: 2 }, "Second", queue);
  first.subscribe(() => {});
  const firstAlign = gate(), firstSave = gate();
  const aligning = gate(), translated = gate(), savedNext = gate();
  next.subscribe(() => {
    if (next.snapshot().translation) translated.release();
  });
  const alignCalls: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    if (init.method === "GET") return Response.json({ page_translation: null });
    const body = JSON.parse(String(init.body));
    if (url === "/api/translate") return Response.json({
      ...translation, paragraphs: [{ par_id: 0, sentences: [{ sent_id: 0, source: body.source_text, target: "Hola" }] }],
    });
    if (url === "/api/align") {
      const source = body.paragraphs[0].sentences[0].source;
      alignCalls.push(source);
      if (source === "First") {
        aligning.release();
        await firstAlign.promise;
      }
      return Response.json(alignment);
    }
    if (body.document_page_id === 1) await firstSave.promise;
    else savedNext.release();
    return Response.json({ page_translation: { translated_text: "Hola", alignment_data: alignment } });
  });
  const currentLoad = first.load();
  await aligning.promise;
  const nextLoad = next.load(new AbortController().signal);
  await translated.promise;
  assert.deepEqual(alignCalls, ["First"]);
  firstAlign.release();
  await savedNext.promise;
  assert.equal(first.snapshot().stage, "saving");
  assert.deepEqual(alignCalls, ["First", "Second"]);
  firstSave.release();
  await Promise.all([currentLoad, nextLoad]);
  assert.equal(next.snapshot().stage, "ready");
});

test("abandoned queued alignment retains its translation across a failed predecessor", async t => {
  const queue = new ReaderAlignmentQueue();
  const running = gate(), queued = gate();
  const predecessor = queue.run(async () => {
    await running.promise;
    throw new Error("alignment failed");
  });
  const rejected = assert.rejects(predecessor);
  const controller = new AbortController();
  const entry = new PageSession(page, "Hello", queue);
  const unsubscribe = entry.subscribe(() => {
    if (entry.snapshot().translation) queued.release();
  });
  const calls = mockFreshPage(t);
  const load = entry.load(controller.signal);
  await queued.promise;
  controller.abort();
  unsubscribe();
  running.release();
  await Promise.all([load, rejected]);
  assert.equal(entry.snapshot().stage, "idle");
  assert.equal(entry.snapshot().translation?.targetText, "Hola");
  assert.deepEqual(calls, ["/api/page_translations", "/api/translate"]);
  entry.subscribe(() => {});
  await entry.load();
  assert.deepEqual(calls.slice(2), ["/api/align", "/api/page_translations"]);
});

test("a catalog page uses the published alignment, including on retry after a missing row", async t => {
  const entry = new PageSession({ ...page, srcLang: "fr", tgtLang: "en" }, "Conte.", undefined, "contes-de-perrault");
  entry.subscribe(() => {});
  const requests: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    requests.push(String(init.method) + " " + url);
    const row = { translated_text: "Tale.", alignment_data: { ...alignment, readerAlignmentVersion: 0 } };
    return Response.json({ page_translation: requests.length === 1 ? null : row });
  });
  await entry.load();
  assert.equal(entry.snapshot().failed, true);
  await entry.load();
  await entry.load();
  assert.equal(entry.snapshot().session?.tgtText, "Tale.");
  assert.deepEqual(requests, Array(2).fill("GET /api/page_translations?document_page_id=1&src_lang=fr&tgt_lang=en"));
});

const original = { srcLang: "fr", originalLang: "fr", catalogBookId: "contes-de-perrault" };
const translated = { ...original, srcLang: "de" };

test("a fresh Library link and an old same-language bookmark both select English for Perrault", () => {
  const links = [readingHref(745), readingHref(745, { currentPageNumber: 16, tgtLang: "fr" })];
  for (const href of links) {
    const target = new URL(href, "https://example.org").searchParams.get("tgt") ?? undefined;
    assert.equal(readerTargetLanguage(null, target, null, null, true), "");
    assert.equal(readerTargetLanguage(original, target, null, null, true), "");
    assert.equal(readerTargetLanguage(original, target, "en", "fr", false), "en");
  }
});

test("resume preserves explicit pairs and translated editions default to the original", () => {
  assert.equal(readerTargetLanguage(original, "de", null, null, true), "de");
  assert.equal(readerTargetLanguage(translated, undefined, "en", "de", false), "fr");
  assert.equal(readerTargetLanguage(original, undefined, "fr", "it", false), "it");
  assert.equal(readerTargetLanguage(original, "xx", null, null, false), "en");
  const uploaded = { ...original, catalogBookId: null, srcLang: "en", originalLang: "en" };
  assert.equal(readerTargetLanguage(uploaded, undefined, null, null, false), "es");
});

function deferredResponse() {
  let resolve!: (response: Response) => void;
  const promise = new Promise<Response>(release => { resolve = release; });
  return { promise, resolve };
}

function documentResponse(pageNumber: number) {
  return Response.json({
    document_id: 70, title: "Reader fixture", src_lang: "en", total_pages: 3,
    pages: [{ id: 100 + pageNumber, page_number: pageNumber, src_text: `Page ${pageNumber}` }],
  });
}

test("a page turn joins the source prefetch and can immediately read the warmed page", async t => {
  const cache = new ReaderDocumentCache("reader", 70);
  const next = deferredResponse();
  const fetch = t.mock.method(globalThis, "fetch", (url: string) =>
    url.endsWith("page_number=2") ? next.promise : Promise.resolve(documentResponse(1)));

  await cache.load(1);
  const prefetch = cache.load(2);
  const pageTurn = cache.load(2);
  assert.equal(fetch.mock.callCount(), 2);
  assert.equal(cache.snapshot(2)?.pages[0].pageNumber, 1);

  next.resolve(documentResponse(2));
  assert.equal(await prefetch, await pageTurn);
  assert.equal(cache.snapshot(2)?.pages[0].pageNumber, 2);
  assert.equal(cache.snapshot(1)?.pages[0].pageNumber, 1);
  assert.equal(await cache.load(2), cache.snapshot(2));
  assert.equal(fetch.mock.callCount(), 2);
});

test("a failed source prefetch can be retried on a page turn", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 503 }));
  const cache = new ReaderDocumentCache("reader", 70);
  await assert.rejects(cache.load(2), /Failed to load document/);

  fetch.mock.mockImplementation(async () => documentResponse(2));
  assert.equal((await cache.load(2)).pages[0].pageNumber, 2);
  assert.equal(fetch.mock.callCount(), 2);
});

test("leaving a reader scope aborts pending source fetches", async t => {
  const pending = deferredResponse();
  let signal: AbortSignal | undefined;
  t.mock.method(globalThis, "fetch", (_url: string, init: RequestInit) => {
    signal = init.signal ?? undefined;
    return pending.promise;
  });
  const cache = new ReaderDocumentCache("reader", 70);
  const first = cache.load(2);
  cache.cancelPending();
  assert.equal(signal?.aborted, true);
  pending.resolve(documentResponse(2));
  await assert.rejects(first, { name: "AbortError" });
  assert.equal(cache.snapshot(2), null);
});
