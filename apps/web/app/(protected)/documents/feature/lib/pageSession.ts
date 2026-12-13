import { align } from "../api/align";
import { getPageTranslation, savePageTranslation } from "../api/pageTranslations";
import { translate } from "../api/translate";
import type { ReaderSession } from "../types/readerSession";
import type { TranslateResponse } from "../types/translate";
import { makeEmptyReaderSession, makeReaderSession } from "./session";

type Stage = "idle" | "loading" | "translating" | "aligning" | "saving" | "refreshing" | "ready";
type PageState = {
  stage: Stage;
  translation: TranslateResponse | null;
  session: ReaderSession | null;
  failed: boolean;
};

export const initialPageState: PageState = {
  stage: "idle", translation: null, session: null, failed: false,
};

export type UiUpdate = ReaderSession["ui"] | ((prev: ReaderSession["ui"]) => ReaderSession["ui"]);

// Share one alignment slot among pages in this reader. Translation and database
// saves run outside the queue, and a failed request releases its slot.
export class ReaderAlignmentQueue {
  private tail: Promise<void> = Promise.resolve();

  run<T>(request: () => Promise<T>): Promise<T> {
    const result = this.tail.then(request);
    this.tail = result.then(() => {}, () => {});
    return result;
  }
}

// One entry per saved page and language pair. An in-flight request can finish and save
// after navigation, but only readers subscribed to this entry see its updates.
export class PageSession {
  private state = initialPageState;
  private listeners = new Set<() => void>();
  constructor(
    private page: { documentPageId: number; srcLang: string; tgtLang: string },
    private sourceText: string,
    private alignments = new ReaderAlignmentQueue(),
    private catalogBookId?: string | null,
  ) {}

  snapshot = () => this.state;
  subscribe = (notify: () => void) => {
    this.listeners.add(notify);
    return () => { this.listeners.delete(notify); };
  };

  // A speculative observer must not count as a visible reader. Visibility
  // authorizes alignment upgrades and continued translation after navigation.
  private observers = new Set<() => void>();
  observe = (notify: () => void) => {
    this.observers.add(notify);
    return () => { this.observers.delete(notify); };
  };

  private publish(patch: Partial<PageState>) {
    this.state = { ...this.state, ...patch };
    this.listeners.forEach(notify => notify());
    this.observers.forEach(notify => notify());
  }

  updateUi = (update: UiUpdate) => {
    const { session } = this.state;
    if (!session) return;
    const ui = typeof update === "function" ? update(session.ui) : update;
    this.publish({ session: { ...session, ui } });
  };

  private refreshMode: "force" | "pending" | null = null;

  async retranslate(mode: "force" | "pending" = "force") {
    if (this.state.stage !== "ready" && !(this.refreshMode && this.state.failed)) return;
    this.refreshMode = mode;
    const previous = this.state.session;
    const showProgress = mode === "force";
    this.publish({
      stage: showProgress ? "translating" : "refreshing",
      session: showProgress ? null : previous,
      translation: null, failed: false,
    });
    try {
      const saved = await this.alignments.run(() => getPageTranslation({
        ...this.page, personal: mode,
        onTranslation: showProgress ? translation => this.publish({ stage: "aligning", translation }) : undefined,
      }));
      if (!saved) throw new Error("Missing personal translation");
      const session = makeReaderSession({
        srcText: this.sourceText, tgtText: saved.translatedText, alignment: saved.alignmentData,
      });
      this.refreshMode = null;
      this.publish({ stage: "ready", session, translation: null });
    } catch {
      this.publish({ failed: true, session: previous, translation: null });
    }
  }

  private upgradeOnOpen = false;

  private async upgradeVisibleAlignment() {
    const session = this.state.session;
    if (!this.upgradeOnOpen || !this.listeners.size || !session) return;
    this.upgradeOnOpen = false;
    const saved = await this.alignments.run(async () => {
      if (!this.listeners.size || this.state.session?.alignment !== session.alignment) {
        this.upgradeOnOpen = this.state.session?.alignment === session.alignment;
        return null;
      }
      return getPageTranslation({ ...this.page, refreshAlignment: true });
    }).catch(() => null);
    if (saved?.alignmentData.readerAlignmentVersion && this.state.session?.alignment === session.alignment) {
      this.publish({ session: { ...this.state.session, alignment: saved.alignmentData } });
    }
  }

  private lookahead: AbortSignal | null = null;

  private isWanted() {
    return this.listeners.size > 0 || this.lookahead?.aborted === false;
  }

  async load(lookahead?: AbortSignal) {
    // Revisiting the preceding page can renew interest in an already-running request.
    if (lookahead) this.lookahead = lookahead;
    if (this.refreshMode) {
      if (this.state.failed) await this.retranslate(this.refreshMode);
      return;
    }
    if (this.state.stage === "ready") return this.upgradeVisibleAlignment();
    if (this.state.stage !== "idle" && !this.state.failed) return;
    if (!this.sourceText.trim()) {
      this.publish({ stage: "ready", session: makeEmptyReaderSession() });
      return;
    }
    let { translation, session } = this.state;
    this.publish({ failed: false, stage: session ? "saving" : translation ? "aligning" : "loading" });
    const { srcLang, tgtLang } = this.page;
    try {
      if (!translation && !session) {
        const saved = await getPageTranslation({ ...this.page, onPending: (previous, refresh) => {
          this.refreshMode = "pending";
          this.publish({ stage: "refreshing", session: previous ? makeReaderSession({
            srcText: this.sourceText, tgtText: previous.translatedText, alignment: previous.alignmentData,
          }) : null });
          return this.alignments.run(async () => {
            if (this.lookahead && !this.isWanted()) return null;
            return refresh();
          });
        } });
        if (saved) {
          session = makeReaderSession({
            srcText: this.sourceText, tgtText: saved.translatedText, alignment: saved.alignmentData,
          });
          this.refreshMode = null;
          this.upgradeOnOpen = !this.catalogBookId && !saved.alignmentData.readerAlignmentVersion && srcLang !== tgtLang &&
            (srcLang === "en" || tgtLang === "en");
          this.publish({ stage: "ready", session });
          await this.upgradeVisibleAlignment();
          return;
        }
        // A published page must load its reviewed translation and word links.
        if (this.catalogBookId) throw new Error("Published page unavailable");
        // A fast page turn may finish the cache lookup after the reader leaves.
        if (!this.isWanted()) {
          this.refreshMode = null;
          this.publish({ stage: "idle", session: null });
          return;
        }
        this.publish({ stage: "translating" });
        translation = await translate({ sourceText: this.sourceText, srcLang, tgtLang });
        if (!this.isWanted()) {
          this.publish({ stage: "idle", translation });
          return;
        }
        this.publish({ stage: "aligning", translation });
      }
      if (!session && translation) {
        const { paragraphs } = translation;
        const alignment = await this.alignments.run(async () => {
          if (!this.isWanted()) return null;
          return align({ paragraphs, srcLang, tgtLang });
        });
        if (!alignment) {
          this.publish({ stage: "idle", translation });
          return;
        }
        session = makeReaderSession({
          srcText: translation.sourceText, tgtText: translation.targetText, alignment,
        });
        this.publish({ stage: "saving", session, translation: null });
      }
      if (session) {
        await savePageTranslation({
          ...this.page, translatedText: session.tgtText, alignmentData: session.alignment,
        });
        this.publish({ stage: "ready" });
      }
    } catch {
      // Preserve both readable content and the input needed to retry this stage.
      this.publish({ failed: true });
    }
  }
}
