"use server";

import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

export async function openEdition(
  book: string,
  reading: string,
  reference: string,
  publishedDocumentId?: number
) {
  const auth = await getBackendToken().catch(() => null);
  if (!auth) return { error: "unavailable" as const };
  if ("error" in auth) return { error: "signInRequired" as const };
  const base = getApiBaseUrl();
  if ("error" in base) return { error: "unavailable" as const };
  const res = await fetch(
    `${base.API_BASE_URL}/catalog/${encodeURIComponent(book)}/open`,
    {
      method: "POST",
      signal: AbortSignal.timeout(20000),
      headers: {
        Authorization: `Bearer ${auth.token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ reading, reference, published_document_id: publishedDocumentId }),
    }
  ).catch(() => null);
  if (!res) return { error: "requestFailed" as const };
  if (!res.ok) return { error: "openFailed" as const };
  const { documentId, page, target } = await res.json().catch(() => null) ?? {};
  if (!Number.isSafeInteger(documentId) || documentId < 1 || !Number.isSafeInteger(page) || page < 1 || !target) {
    return { error: "openFailed" as const };
  }
  return {
    href: `/documents/${documentId}?tgt=${encodeURIComponent(target)}&page=${page}`,
  };
}
