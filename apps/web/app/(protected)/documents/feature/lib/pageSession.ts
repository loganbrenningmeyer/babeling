import { align } from "../api/align";
import { getPageTranslation, savePageTranslation } from "../api/pageTranslations";
import { translate } from "../api/translate";
import type { ReaderSession } from "../types/readerSession";
import type { TranslateResponse } from "../types/translate";
import { makeEmptyReaderSession, makeReaderSession } from "./session";

type Stage = "idle" | "loading" | "aligning" | "saving" | "refreshing" | "ready";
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

// One entry per saved page and language pair. An in-flight request can finish and save
// after navigation, but only readers subscribed to this entry see its updates.
export class PageSession {
  private state = initialPageState;
  private listeners = new Set<() => void>();
  constructor(
    private page: { documentPageId: number; srcLang: string; tgtLang: string },
    private sourceText: string,
  ) {}

  snapshot = () => this.state;
  subscribe = (notify: () => void) => {
    this.listeners.add(notify);
    return () => { this.listeners.delete(notify); };
  };

  private publish(patch: Partial<PageState>) {
    this.state = { ...this.state, ...patch };
    this.listeners.forEach(notify => notify());
  }

  updateUi = (update: UiUpdate) => {
    const { session } = this.state;
    if (!session) return;
    const ui = typeof update === "function" ? update(session.ui) : update;
    this.publish({ session: { ...session, ui } });
  };

  private refreshMode: "force" | "pending" = "pending";

  async retranslate(mode: "force" | "pending" = "force") {
    if (this.state.stage !== "ready" && !(this.state.stage === "refreshing" && this.state.failed)) return;
    this.refreshMode = mode;
    this.publish({ stage: "refreshing", failed: false });
    try {
      const saved = await getPageTranslation({ ...this.page, personal: mode });
      if (!saved) throw new Error("Missing personal translation");
      const session = makeReaderSession({
        srcText: this.sourceText, tgtText: saved.translatedText, alignment: saved.alignmentData,
      });
      this.publish({ stage: "ready", session });
    } catch {
      this.publish({ failed: true });
    }
  }

  async load() {
    if (this.state.stage === "refreshing") {
      if (this.state.failed) await this.retranslate(this.refreshMode);
      return;
    }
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
        const saved = await getPageTranslation({ ...this.page, onPending: previous => {
          this.refreshMode = "pending";
          this.publish({ stage: "refreshing", session: previous ? makeReaderSession({
            srcText: this.sourceText, tgtText: previous.translatedText, alignment: previous.alignmentData,
          }) : null });
        } });
        if (saved) {
          session = makeReaderSession({
            srcText: this.sourceText, tgtText: saved.translatedText, alignment: saved.alignmentData,
          });
          this.publish({ stage: "ready", session });
          if (!saved.alignmentData.readerAlignmentVersion && srcLang !== tgtLang &&
              (srcLang === "en" || tgtLang === "en")) {
            const refreshed = await getPageTranslation({ ...this.page, refreshAlignment: true }).catch(() => null);
            if (refreshed?.alignmentData.readerAlignmentVersion && this.state.session?.alignment === session.alignment) {
              this.publish({ session: { ...this.state.session, alignment: refreshed.alignmentData } });
            }
          }
          return;
        }
        // A fast page turn may finish the cache lookup after the reader leaves.
        if (!this.listeners.size) {
          this.publish({ stage: "idle" });
          return;
        }
        translation = await translate({ sourceText: this.sourceText, srcLang, tgtLang });
        if (!this.listeners.size) {
          this.publish({ stage: "idle", translation });
          return;
        }
        this.publish({ stage: "aligning", translation });
      }
      if (!session && translation) {
        const alignment = await align({ paragraphs: translation.paragraphs, srcLang, tgtLang });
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
