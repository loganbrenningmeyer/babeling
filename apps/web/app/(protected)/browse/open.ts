"use server";

import { getApiBaseUrl, getBackendToken } from "@/lib/server-api";

export async function openEdition(
  book: string,
  reading: string,
  reference: string,
  publishedDocumentId?: number
) {
  const auth = await getBackendToken();
  if ("error" in auth) return { error: "signInRequired" as const };
  const base = getApiBaseUrl();
  if ("error" in base) return { error: "unavailable" as const };
  const res = await fetch(
    `${base.API_BASE_URL}/catalog/${encodeURIComponent(book)}/open`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${auth.token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ reading, reference, published_document_id: publishedDocumentId }),
    }
  );
  if (!res.ok) return { error: "openFailed" as const };
  const { documentId, page, target } = await res.json();
  return {
    href: `/documents/${documentId}?tgt=${encodeURIComponent(target)}&page=${page}`,
  };
}
