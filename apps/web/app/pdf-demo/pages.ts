import { timedFetch } from "@/lib/timedFetch";
import type { AlignmentPayload } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { TranslateParagraphDTO } from "@/app/(protected)/documents/feature/types/translate";
import type { Layout } from "@/app/(protected)/documents/feature/components/Reader/PdfLayout";

export type PdfDocument = { id: string; name: string; count: number };
export const sample: PdfDocument = {
  id: "field-notes-v1",
  name: "Coastal observatory",
  count: 2,
};
export type PreparedPage = {
  layout: Layout;
  paragraphs: TranslateParagraphDTO[];
  alignment?: AlignmentPayload;
};
type SavedWords = Omit<PreparedPage, "layout"> & { sources: string[] };
let database: Promise<IDBDatabase> | undefined;
function openCache() {
  return (database ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("babeling-pdf-demo", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("pages");
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  }));
}
export async function json<T>(url: string, init: RequestInit = {}): Promise<T> {
  const response = await timedFetch(url, init);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : data.error || `Request failed (${response.status}).`
    );
  }
  return response.json();
}
async function readWords(key: string) {
  const db = await openCache();
  return new Promise<SavedWords | undefined>((resolve, reject) => {
    const req = db.transaction("pages").objectStore("pages").get(key);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
async function saveWords(key: string, data: SavedWords) {
  const db = await openCache();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("pages", "readwrite");
    tx.objectStore("pages").put(data, key);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}
export async function prepare(
  doc: PdfDocument,
  n: number,
  src: string,
  tgt: string,
  signal: AbortSignal,
  status: (message: string, preview?: PreparedPage) => void
): Promise<PreparedPage> {
  const fixture =
    doc.id === sample.id
      ? await json<PreparedPage>(`/pdf-demo/page-${n}.json`, { signal })
      : null;
  if (fixture && src === "en" && tgt === "fr") return fixture;
  const layout =
    fixture?.layout ??
    (await json<Layout>(`/api/pdf-demo?document=${doc.id}&page=${n}`, {
      signal,
    }));
  const sources = layout.regions
    .filter((r) => r.kind === "text")
    .map((r) => r.text);
  if (!sources.length) return { layout, paragraphs: [] };
  const key = JSON.stringify([1, doc.id, n, src, tgt]);
  const saved = await readWords(key).catch(() => undefined);
  if (
    saved?.alignment &&
    JSON.stringify(saved.sources) === JSON.stringify(sources)
  )
    return { layout, paragraphs: saved.paragraphs, alignment: saved.alignment };
  const post = (body: unknown) => ({
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  status("Translating page…", { layout, paragraphs: [] });
  const { paragraphs } = await json<{ paragraphs: TranslateParagraphDTO[] }>(
    "/api/translate",
    post({ source_text: sources.join("\n\n"), src_lang: src, tgt_lang: tgt })
  );
  if (
    paragraphs.length !== sources.length ||
    paragraphs.some((p, i) => p.par_id !== i)
  )
    throw Error("The translated passages do not match the page regions.");
  const markers = (s: string) =>
    (s.match(/BBLMATH\d+X/g) ?? []).sort().join(" ");
  for (const p of paragraphs)
    for (const s of p.sentences)
      if (markers(s.source) !== markers(s.target)) s.target = s.source;
  status("Aligning words…", { layout, paragraphs });
  const alignment = await json<AlignmentPayload>(
    "/api/align",
    post({ paragraphs, src_lang: src, tgt_lang: tgt })
  );
  if (sources.some((_, i) => !alignment.src.parToWordIds[i]?.length))
    throw Error("Word alignment is missing a PDF passage.");
  if (signal.aborted) throw signal.reason;
  await saveWords(key, { sources, paragraphs, alignment }).catch(() => {
    /* Reading still works when browser storage is full. */
  });
  return { layout, paragraphs, alignment };
}
