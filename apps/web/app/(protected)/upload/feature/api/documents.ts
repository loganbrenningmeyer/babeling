import type { LoadedDocumentDTO } from "../../../documents/feature/types/document";
import { decodeDocument } from "../../../documents/feature/api/documents";

function decodeUpload(data: { document_id: number; reader?: LoadedDocumentDTO }) {
  return { documentId: data.document_id, reader: data.reader ? decodeDocument(data.reader) : null };
}


/**************************
 * `createTextDocument()`
 * -- POST: /api/documents
 *    Saves new Document to database and returns its document ID
 **************************/
export async function createTextDocument(args: {
  title: string;
  srcLang: string;
  text: string;
}) {
  const res = await fetch("/api/documents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: args.title,
      src_lang: args.srcLang,
      text: args.text,
    }),
  });

  if (!res.ok) {
    throw new Error("Failed to save document");
  }

  const data = await res.json();

  return decodeUpload(data);
}


/**************************
 * `createFileDocument()`
 * -- POST: /api/documents/upload
 *    Saves new Document from given file and returns its document ID
 **************************/
export async function createFileDocument(args: {
  title: string;
  srcLang: string;
  file: File;
  token: string;
}) {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL;
  if (!apiBaseUrl) {
    throw new Error("NEXT_PUBLIC_API_URL is not set");
  }

  // Send file bytes / metadata as multipart. fetch sets the boundary from the form.
  const fd = new FormData();
  fd.append("title", args.title);
  fd.append("src_lang", args.srcLang);
  fd.append("file", args.file);

  const res = await fetch(`${apiBaseUrl}/documents/upload`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${args.token}`,
    },
    body: fd,
  });

  const data = await res.json().catch(() => null);
  if (!res.ok || typeof data?.document_id !== "number") {
    throw new Error(data?.detail || data?.error || "Failed to save document");
  }
  return decodeUpload(data);
}
