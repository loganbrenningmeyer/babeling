import { timedFetch } from "../../../../../lib/timedFetch";
import type {
  SaveReadProgressRequest,
  SaveReadProgressResponseDTO,
} from "../types/readProgress";

/**************************
 * `saveReadProgress()`
 * -- POST: /api/read_progress
 *    Saves current reader page progress for a document/tgtLang
 **************************/
export async function saveReadProgress(
  args: SaveReadProgressRequest
): Promise<SaveReadProgressResponseDTO> {
  // The document / target-language pair identifies the reader's resumable position.
  const res = await timedFetch("/api/read_progress", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      create_only: args.createOnly,
      document_id: args.documentId,
      tgt_lang: args.tgtLang,
      current_page_number: args.currentPageNumber, // 1-indexed
    }),
    cache: "no-store",
    keepalive: true,
  }, 15000);

  if (!res.ok) {
    throw new Error("Failed to save read progress");
  }

  const result: SaveReadProgressResponseDTO = await res.json();
  if (!Number.isSafeInteger(result.current_page_number) || result.current_page_number < 1 ||
      result.document_id !== args.documentId || result.tgt_lang !== args.tgtLang ||
      (!args.createOnly && result.current_page_number !== args.currentPageNumber)) {
    throw new Error("Progress not confirmed");
  }
  return result;
}
