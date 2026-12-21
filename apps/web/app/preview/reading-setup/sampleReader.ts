import { isUiLang, type UiLang } from "@/app/i18n/locales";
import type { AlignmentMap, TokenBlock } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { ReaderSession } from "@/app/(protected)/documents/feature/types/readerSession";
import type { WordTiming } from "@/lib/speechTiming";

import arabic from "./sampleArabic.json";
import arabicClips from "./sampleArabicClips.json";
import book from "./sampleBook.json";
import directLinks from "./sampleDirectLinks.json";
import clips from "./sampleClips.json";

type Clip = { clip: string; timings: WordTiming[]; ipa?: string };
const audio: Record<UiLang, Record<string, Clip>> = { ...clips, ar: arabicClips };
const blocks: Record<UiLang, TokenBlock> = { ...book.blocks, ar: arabic.block };
const savedLinks: Record<Exclude<UiLang, "en" | "ar">, AlignmentMap> = book.links;

export const sampleBook = { author: book.author, titles: { ...book.titles, ar: "مغامرات أليس في بلاد العجائب" } };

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
  if (from === to) return {};
  if (from === "ar") return to === "ar" ? {} : arabic.links[to].srcToTgt;
  if (to === "ar") return arabic.links[from].tgtToSrc;
  if (from === "en") return to === "en" ? {} : savedLinks[to].srcToTgt;
  if (to === "en") return savedLinks[from].tgtToSrc;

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
