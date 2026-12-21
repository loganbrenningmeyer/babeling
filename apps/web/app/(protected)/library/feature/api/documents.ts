import { timedFetch } from "../../../../../lib/timedFetch";
import {
  LibraryDocumentResponse,
  LibraryDocumentResponseDTO,
  fromLibraryDocumentResponseDTO,
} from "../types/document";

// A session transition can interrupt the response body even after HTTP 200.
// Retry one safe read only, never a mutation or a schema validation error.
async function readLibrary(retry = true): Promise<LibraryDocumentResponseDTO> {
  let res: Response | undefined;
  try {
    res = await timedFetch("/api/library/documents", { cache: "no-store" });
    if (!res.ok) throw new Error("Failed to load recent documents");
    return await res.json();
  } catch (error) {
    if (!retry || (res && !res.ok && ![401, 502, 503, 504].includes(res.status))) throw error;
    await new Promise(resolve => setTimeout(resolve, 400));
    return readLibrary(false);
  }
}

/**************************
 * `getRecentDocuments()`
 * -- Fetches recent documents / latest tgtLangs from user's library
 **************************/
export async function getRecentDocuments(args: {
  limit: number | null;
}): Promise<LibraryDocumentResponse> {
  const { limit } = args;

  const { documents } = fromLibraryDocumentResponseDTO(await readLibrary());

  documents.sort((a, b) => {
    const ta = a.lastOpenedAt ? new Date(a.lastOpenedAt).getTime() : 0;
    const tb = b.lastOpenedAt ? new Date(b.lastOpenedAt).getTime() : 0;
    return tb - ta;
  });

  return {
    documents: limit == null ? documents : documents.slice(0, limit),
  };
}


export async function deleteLibraryItem(documentId: number, tgtLang?: string) {
  const path = `/api/library/documents/${documentId}`;
  // A language removes that reading position / an omitted language removes the library entry.
  const url = tgtLang === undefined
    ? path
    : `${path}/translations?${new URLSearchParams({ tgt_lang: tgtLang })}`;
  const response = await timedFetch(url, { method: "DELETE" });
  if (!response.ok) throw new Error("Library deletion failed");
}

export async function renameLibraryDocument(documentId: number, title: string) {
  const response = await timedFetch(`/api/library/documents/${documentId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  if (!response.ok) throw new Error("Library rename failed");
}
