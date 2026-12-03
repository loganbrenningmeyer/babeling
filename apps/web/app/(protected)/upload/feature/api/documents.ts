import type { LoadedDocumentDTO } from "../../../documents/feature/types/document";
import { decodeDocument } from "../../../documents/feature/api/documents";

type UploadResponse = { document_id: number; reader?: LoadedDocumentDTO };

function decodeUpload(data: UploadResponse) {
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
  onUploaded: () => void;
}) {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL;
  if (!apiBaseUrl) {
    throw new Error("NEXT_PUBLIC_API_URL is not set");
  }

  // The browser sets the multipart boundary when sending FormData.
  const fd = new FormData();
  fd.append("title", args.title);
  fd.append("src_lang", args.srcLang);
  fd.append("file", args.file);

  // Upload completion and the server's response can be far apart for large books.
  const data = await new Promise<UploadResponse>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.upload.onload = args.onUploaded;
    xhr.open("POST", `${apiBaseUrl}/documents/upload`);
    xhr.setRequestHeader("Authorization", `Bearer ${args.token}`);
    xhr.responseType = "json";
    xhr.onload = () => {
      const data = xhr.response;
      if (xhr.status >= 200 && xhr.status < 300 && typeof data?.document_id === "number") {
        resolve(data);
      } else {
        reject(new Error(data?.detail || data?.error || "Failed to save document"));
      }
    };
    xhr.onerror = xhr.onabort = () => reject(new Error("Failed to upload document"));
    xhr.send(fd);
  });
  return decodeUpload(data);
}
