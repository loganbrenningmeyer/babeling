import type { LoadedDocument } from "../types/document";

// Carry only the latest upload across client-side navigation. Reloads use the page API.
let pending: { userId: string; document: LoadedDocument } | null = null;

export function rememberUpload(userId: string, document: LoadedDocument) {
  pending = { userId, document };
}

export function takeUpload(userId: string, documentId: number) {
  const handoff = pending;
  pending = null;
  return handoff?.userId === userId && handoff.document.documentId === documentId
    ? handoff.document
    : null;
}
