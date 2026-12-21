import { PROXY_FILE_LIMIT, uploadSizeDetail } from "@/lib/uploadLimits";
import { apiUrl } from "@/lib/api";
import type { LoadedDocumentDTO } from "../../../documents/feature/types/document";
import { decodeDocument } from "../../../documents/feature/api/documents";

export class UploadFailure extends Error {
  constructor(readonly status: number, readonly sizeDetail?: string) { super("Upload failed"); }
}

type UploadResponse = { document_id: number; reader?: LoadedDocumentDTO };

function decodeUpload(data: UploadResponse) {
  if (!Number.isSafeInteger(data?.document_id) || data.document_id < 1) throw new UploadFailure(502);
  // If the optional first page is incomplete, the reader can load it by ID.
  try {
    const reader = data.reader ? decodeDocument(data.reader) : null;
    if (reader?.documentId === data.document_id && reader.pages[0].pageNumber === 1) {
      return { documentId: data.document_id, reader };
    }
  } catch { /* Ignore unusable preview data after a confirmed save. */ }
  return { documentId: data.document_id, reader: null };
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
  signal?: AbortSignal;
}) {
  const res = await fetch("/api/documents", {
    method: "POST",
    signal: args.signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: args.title,
      src_lang: args.srcLang,
      text: args.text,
    }),
  });

  if (!res.ok) {
    throw new UploadFailure(res.status);
  }

  const data = await res.json();

  return decodeUpload(data);
}


/**************************
 * `createFileDocument()`
 * -- POST: /api/documents/browse
 *    Saves new Document from given file and returns its document ID
 **************************/
export async function createFileDocument(args: {
  title: string;
  srcLang: string;
  file: File;
  token: string;
  signal?: AbortSignal;
  onUploaded: () => void;
}) {
  const url = apiUrl("/documents/browse");
  if (url.startsWith("/api/") && args.file.size > PROXY_FILE_LIMIT) {
    throw new UploadFailure(413, uploadSizeDetail(args.file.size));
  }
  // The browser sets the multipart boundary when sending FormData.
  const fd = new FormData();
  fd.append("title", args.title);
  fd.append("src_lang", args.srcLang);
  fd.append("file", args.file);

  // Upload completion and the server's response can be far apart for large books.
  const data = await new Promise<UploadResponse>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    if (args.signal?.aborted) throw new UploadFailure(0);
    xhr.upload.onload = args.onUploaded;
    xhr.open("POST", url);
    if (!url.startsWith("/api/")) xhr.setRequestHeader("Authorization", `Bearer ${args.token}`);
    xhr.responseType = "json";
    xhr.timeout = 180000;
    const abort = () => xhr.abort();
    args.signal?.addEventListener("abort", abort, { once: true });
    xhr.onloadend = () => args.signal?.removeEventListener("abort", abort);
    xhr.onload = () => {
      const data = xhr.response;
      if (xhr.status >= 200 && xhr.status < 300 && typeof data?.document_id === "number") {
        resolve(data);
      } else {
        reject(new UploadFailure(xhr.status < 400 ? 502 : xhr.status));
      }
    };
    xhr.onerror = xhr.onabort = xhr.ontimeout = () => reject(new UploadFailure(0));
    xhr.send(fd);
  });
  return decodeUpload(data);
}
