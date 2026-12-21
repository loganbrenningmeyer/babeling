import { timedFetch } from "../../../../../lib/timedFetch";
import type { LoadedDocument, LoadedDocumentDTO } from "../types/document";


/**************************
 * `getDocumentById()`
 * -- GET: /api/documents
 *    Fetches Document from database given the document ID
 **************************/
export async function getDocumentById(
  documentId: number,
  pageNumber: number,
  signal: AbortSignal,
): Promise<LoadedDocument> {
  // -------------------------
  // Fetch Document information
  // -------------------------
  const params = new URLSearchParams({ document_id: String(documentId), page_number: String(pageNumber) });
  const res = await timedFetch(`/api/documents?${params.toString()}`, {
    method: "GET",
    cache: "no-store",
    signal,
  });

  if (!res.ok) {
    if (res.status === 401) throw new Error("auth");
    throw new Error([403, 404].includes(res.status) ? "missing" : "book");
  }

  const document = decodeDocument(await res.json());
  if (document.documentId !== documentId ||
      !document.pages.some(page => page.pageNumber === Math.min(pageNumber, document.totalPages))) {
    throw new Error("book");
  }
  return document;
}

export function decodeDocument(data: LoadedDocumentDTO): LoadedDocument {

  // -------------------------
  // Sort pages
  // -- Preserve saved page blocks so the reader can interleave text + images
  // -------------------------
  const pages = (data.pages ?? []).map((p) => ({
    id: p.id,
    pageNumber: p.page_number,
    hiddenRows: data.reading_view?.hide[p.page_number],
    srcText: p.src_text,
    pdfLayoutId: p.pdf_layout_id,
    sectionId: p.section_id ?? null,
    sectionPageIndex: p.section_page_index ?? null,
    blocks: (p.blocks ?? []).map((block) => ({
      id: block.id,
      display: block.display,
      blockIndex: block.block_index,
      blockType: block.block_type,
      tag: block.tag ?? null,
      text: block.text ?? null,
      documentImageId: block.document_image_id ?? null,
      alt: block.alt ?? null,
    })),
  }));

  const total = data.total_pages ?? pages.length;
  if (!Number.isSafeInteger(data.document_id) || data.document_id < 1 || !data.src_lang || !Number.isSafeInteger(total) ||
      !pages.length || pages.some(p => !Number.isSafeInteger(p.id) || !Number.isSafeInteger(p.pageNumber) ||
        p.pageNumber < 1 || p.pageNumber > total || typeof p.srcText !== "string")) {
    throw new Error("book");
  }
  pages.sort((a, b) => a.pageNumber - b.pageNumber);

  // -------------------------
  // Preserve sections for current-page section title lookup
  // -------------------------
  const sections = (data.sections ?? []).map((s) => ({
    id: s.id,
    title: s.title,
    depth: s.depth,
    parentSectionId: s.parent_section_id,
    orderIndex: s.order_index,
    firstPageNumber: s.first_page_number,
    lastPageNumber: s.last_page_number,
  }));

  return {
    documentId: data.document_id,
    studyDirections: data.study_directions,
    studyOriginal: data.study_original ?? null,
    title: data.title,
    author: data.author,
    sourceKind: data.source_kind,
    readingView: data.reading_view,
    catalogBookId: data.catalog_book_id ?? null,
    coverImageSrc: data.cover_url,
    originalLang: data.original_lang ?? (data.catalog_book_id ? null : data.src_lang),
    srcLang: data.src_lang,
    tgtLang: data.tgt_lang ?? null,
    totalPages: data.total_pages ?? pages.length,
    pages,
    sections,
    // -------------------------
    // Preserve image metadata so page blocks can validate image references
    // -------------------------
    images: (data.images ?? []).map((image) => ({
      id: image.id,
      mediaType: image.media_type ?? null,
      byteLength: image.byte_length,
    })),
  };
}

// Null clears the document override so the reader can follow its default direction.
export async function saveStudyDirection(documentId: number, studyOriginal: boolean | null, tgtLang: string) {
  const response = await timedFetch(`/api/documents?document_id=${documentId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ study_original: studyOriginal, tgt_lang: tgtLang }),
    keepalive: true,
  });
  if (!response.ok) throw new Error("Could not save study direction");
}
