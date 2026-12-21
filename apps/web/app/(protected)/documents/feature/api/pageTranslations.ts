import { timedFetch } from "../../../../../lib/timedFetch";
import { validateAlignment } from "./validateAlignment";
import type { AlignmentPayload, PageTranslation, PageTranslationResponseDTO } from "../types/pageTranslation";
import type { TranslateResponse, TranslateResponseDTO } from "../types/translate";
import { toTranslation } from "./translate";

type RefreshEvent = { translation: TranslateResponseDTO } | PageTranslationResponseDTO | { error: string };

async function readRefresh(res: Response, onTranslation: (preview: TranslateResponse) => void) {
  if (!res.body) throw new Error("Missing page refresh response");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error("Incomplete page refresh");
      buffer += value;
      let newline: number;
      while ((newline = buffer.indexOf("\n")) !== -1) {
        const event: RefreshEvent = JSON.parse(buffer.slice(0, newline));
        buffer = buffer.slice(newline + 1);
        if ("page_translation" in event) return event;
        if ("error" in event) throw new Error(event.error);
        onTranslation(toTranslation(event.translation));
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/**************************
 * `getPageTranslation()`
 * -- GET: /api/page_translations
 *    - Fetches saved page translation data for document page ID / src/tgtLang combination
 **************************/
export async function getPageTranslation(args: {
  documentPageId: number;
  srcLang: string;
  tgtLang: string;
  refreshAlignment?: boolean;
  personal?: "force" | "pending";
  onTranslation?: (preview: TranslateResponse) => void;
  onPending?: (
    previous: PageTranslation | null, refresh: () => Promise<PageTranslation | null>,
  ) => Promise<PageTranslation | null>;
}): Promise<PageTranslation | null> {
  const params = new URLSearchParams({
    document_page_id: String(args.documentPageId),
    src_lang: args.srcLang,
    tgt_lang: args.tgtLang,
  });

  if (args.personal === "force") params.set("force", "true");
  // GET loads the cached page. PATCH also persists any alignment upgrade the server can make.
  const res = await timedFetch(`/api/page_translations?${params.toString()}`, {
    method: args.personal ? "PUT" : args.refreshAlignment ? "PATCH" : "GET",
    headers: args.onTranslation ? { Accept: "application/x-ndjson" } : undefined,
    cache: "no-store",
  }, 190000);

  // The API returns a null row for cache misses. A 404 means page access was lost.

  if (!res.ok) {
    throw new Error("Failed to load page translation");
  }

  const data: PageTranslationResponseDTO = args.onTranslation && res.headers.get("content-type")?.startsWith("application/x-ndjson")
    ? await readRefresh(res, args.onTranslation)
    : await res.json();
  const page_translation = data.page_translation;

  // A missing row leaves translation / alignment to the page loader.
  if (page_translation === undefined || (page_translation && typeof page_translation.translated_text !== "string")) {
    throw new Error("Invalid page response");
  }
  const result = page_translation ? {
    id: page_translation.id,
    documentPageId: page_translation.document_page_id,
    srcLang: page_translation.src_lang,
    tgtLang: page_translation.tgt_lang,
    translatedText: page_translation.translated_text,
    alignmentData: validateAlignment(page_translation.alignment_data),
  } : null;
  if (data.refresh_personal && !args.personal) {
    const refresh = () => getPageTranslation({ ...args, personal: "pending" });
    return args.onPending ? args.onPending(result, refresh) : refresh();
  }
  return result;
}


/**************************
 * `savePageTranslation()`
 * -- POST: /api/page_translations
 *    - Saves page translation data to the database and returns the saved info
 **************************/
export async function savePageTranslation(args: {
  documentPageId: number;
  srcLang: string;
  tgtLang: string;
  translatedText: string;
  alignmentData: AlignmentPayload;
}): Promise<PageTranslation> {
  const {
    documentPageId,
    srcLang,
    tgtLang,
    translatedText,
    alignmentData,
  } = args;

  const res = await timedFetch("/api/page_translations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      document_page_id: documentPageId,
      src_lang: srcLang,
      tgt_lang: tgtLang,
      translated_text: translatedText,
      alignment_data: alignmentData,
    })
  }, 190000);

  if (!res.ok) { 
    throw new Error("Failed to load page translation");
  }

  const data = (await res.json()) as PageTranslationResponseDTO;
  const page_translation = data.page_translation;

  if (!page_translation) {
    throw new Error("Failed to load page translation");
  }

  return {
    id: page_translation.id,
    documentPageId: page_translation.document_page_id,
    srcLang: page_translation.src_lang,
    tgtLang: page_translation.tgt_lang,
    translatedText: page_translation.translated_text,
    alignmentData: page_translation.alignment_data,
  };
}
