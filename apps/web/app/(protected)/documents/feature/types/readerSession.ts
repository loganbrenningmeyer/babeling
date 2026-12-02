import type { AlignmentPayload } from "./pageTranslation";

export type ReaderSession = {
  srcText: string;
  tgtText: string;

  alignment: AlignmentPayload;

  // Cache reveal state with the page so back / forward navigation can restore it.
  ui: {
    blurredSource: Set<number>;
    navSentId: number;
    navParId: number;
  };
};
