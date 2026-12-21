import { getDocumentById } from "../api/documents";
import type { LoadedDocument } from "../types/document";
import { takeUpload } from "./uploadHandoff";

export class ReaderDocumentCache {
  private loaded = new Map<number, LoadedDocument>();
  private pending = new Map<number, {
    controller: AbortController;
    request: Promise<LoadedDocument>;
  }>();
  private latest: LoadedDocument | null = null;
  private listeners = new Set<() => void>();

  constructor(private userId: string, private documentId: number) {}

  subscribe = (notify: () => void) => {
    this.listeners.add(notify);
    return () => { this.listeners.delete(notify); };
  };

  // Keep the title and navigation available while a new passage loads.
  snapshot(pageNumber: number) {
    return this.loaded.get(this.clampPage(pageNumber)) ?? this.latest;
  }

  private clampPage(pageNumber: number) {
    return this.latest ? Math.min(pageNumber, Math.max(1, this.latest.totalPages)) : pageNumber;
  }

  private store(pageNumber: number, document: LoadedDocument) {
    this.latest = document;
    this.loaded.set(this.clampPage(pageNumber), document);
    this.listeners.forEach(notify => notify());
    return document;
  }

  async load(pageNumber: number): Promise<LoadedDocument> {
    const number = this.clampPage(pageNumber);
    const cached = this.loaded.get(number);
    if (cached) return cached;
    const pending = this.pending.get(number);
    if (pending) return pending.request;

    const upload = number === 1 ? takeUpload(this.userId, this.documentId) : null;
    if (upload) return this.store(number, upload);

    // A speculative fetch can become the visible fetch during a page turn.
    const controller = new AbortController();
    const request = getDocumentById(this.documentId, number, controller.signal).then(document => {
      if (controller.signal.aborted) throw controller.signal.reason;
      return this.store(number, document);
    }).finally(() => {
      if (this.pending.get(number)?.controller === controller) this.pending.delete(number);
    });
    this.pending.set(number, { controller, request });
    return request;
  }

  cancelPending() {
    for (const { controller } of this.pending.values()) controller.abort();
    this.pending.clear();
  }
}
