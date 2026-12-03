import { strict as assert } from "node:assert";
import { test } from "node:test";
import { PageSession } from "../../apps/web/app/(protected)/documents/feature/lib/pageSession";
import { makeEmptyReaderSession } from "../../apps/web/app/(protected)/documents/feature/lib/session";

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

test("leaving during translation retains the prose and defers GPU work until the reader returns", async t => {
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
