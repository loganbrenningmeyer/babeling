// Prepare just the quoted passage on the server, keeping the reader's token IDs.
import riverside from "./riverside.json";
import opening from "./opening.json";
import type { AnnotateResponse } from "../(protected)/documents/feature/types/annotate";
import type { WordTiming } from "@/lib/speechTiming";

type Clip = { url: string; timings: WordTiming[] };

export type Language = "fr" | "en";
export type PassageToken = {
  id: number;
  word: string;
  space: string;
  links: number[];
};
export type ExcerptToken = PassageToken & {
  entry: AnnotateResponse | null;
  exampleClips: Clip[];
  clip: Clip | null;
};

// Frozen reader pipeline output. “de” introduces the infinitive in “avant de”;
// its review highlight shares the English “before” with “avant”.
export const homeExcerpt: { fr: ExcerptToken[]; en: PassageToken[] } = riverside;

export type OpeningPassage = {
  fr: PassageToken[][];
  en: PassageToken[][];
  passageClip: Clip;
  sentenceClips: Clip[];
  wordClips: Record<string, Clip>;
};
// Chapter XII, the exchange about Rule Forty-two, in Carroll's original
// (Project Gutenberg 11) and Henri Bué's French translation (55456).
export const openingPassage: OpeningPassage = opening;
