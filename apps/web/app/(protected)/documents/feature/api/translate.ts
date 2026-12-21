import { timedFetch } from "../../../../../lib/timedFetch";
import type { TranslateResponse, TranslateResponseDTO } from "../types/translate";

/**************************
 * `translate()`
 * -- 
 **************************/
export async function translate(args: {
  sourceText: string;
  srcLang: string;
  tgtLang: string;
}): Promise<TranslateResponse> {
  const res = await timedFetch("/api/translate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source_text: args.sourceText,
      src_lang: args.srcLang,
      tgt_lang: args.tgtLang,
    }),
  }, 190000);

  if (!res.ok) {
    throw new Error("Translate failed");
  }

  // Keep the paragraph / sentence IDs for the follow-up word alignment.
  return toTranslation(await res.json());
}

export function toTranslation(data: TranslateResponseDTO): TranslateResponse {
  if (typeof data.source_text !== "string" || typeof data.target_text !== "string" ||
      !Array.isArray(data.paragraphs) || !data.paragraphs.length) throw new Error("Invalid translation");
  return {
    sourceText: data.source_text,
    targetText: data.target_text,
    paragraphs: data.paragraphs.map((p) => ({
      parId: p.par_id,
      sentences: p.sentences.map((s) => ({
        sentId: s.sent_id,
        sourceGap: s.source_gap,
        source: s.source,
        target: s.target,
      })),
    })),
  };
}
