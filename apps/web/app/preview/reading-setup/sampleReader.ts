import { isUiLang, type UiLang } from "@/app/i18n/locales";
import type { AlignmentMap, TokenBlock } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { ReaderSession } from "@/app/(protected)/documents/feature/types/readerSession";
import type { WordTiming } from "@/lib/speechTiming";

import book from "./sampleBook.json";
import directLinks from "./sampleDirectLinks.json";
import clips from "./sampleClips.json";

type Clip = { clip: string; timings: WordTiming[]; ipa?: string };
const audio: Record<UiLang, Record<string, Clip>> = clips;
const blocks: Record<UiLang, TokenBlock> = book.blocks;
const savedLinks: Record<Exclude<UiLang, "en">, AlignmentMap> = book.links;

export const sampleBook = { author: book.author, titles: book.titles };

export function sampleText(language: UiLang) {
  const { words, spaces } = blocks[language];
  return words.map((word, index) => word + spaces[index]).join("").trim();
}

export function sampleAudioKey(text: string) {
  return text.normalize("NFC").toLowerCase().replace(/’/gu, "'")
    .replace(/\s+/gu, " ").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{M}\p{N}]+$/gu, "");
}

export function sampleAudioClip(text: string, language?: string) {
  if (!language || !isUiLang(language)) return;
  const clip = audio[language][sampleAudioKey(text)];
  if (clip) return { url: `/reading-setup-audio/alice/${language}/${clip.clip}.mp3`, timings: clip.timings };
}

export function sampleIpa(text: string, language: UiLang) {
  return audio[language][sampleAudioKey(text)]?.ipa;
}

function wordLinks(from: UiLang, to: UiLang): Record<number, number[]> {
  if (from === "en") return to === "en" ? {} : savedLinks[to].srcToTgt;
  if (to === "en") return savedLinks[from].tgtToSrc;
  if (from === to) return {};

  const pairs: Record<string, AlignmentMap> = directLinks;
  return from < to ? pairs[`${from}-${to}`].srcToTgt : pairs[`${to}-${from}`].tgtToSrc;
}

export function makeSampleSession(reading: UiLang, reference: UiLang): ReaderSession {
  const source = blocks[reference];
  return {
    srcText: sampleText(reference),
    tgtText: sampleText(reading),
    alignment: {
      src: source,
      tgt: blocks[reading],
      align: {
        srcToTgt: wordLinks(reference, reading),
        tgtToSrc: wordLinks(reading, reference),
      },
    },
    ui: { blurredSource: new Set(source.words.keys()), navSentId: -1, navParId: -1 },
  };
}
