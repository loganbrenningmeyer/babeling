import type { DefineEntry, ExplainEntry } from "@/app/(protected)/documents/feature/components/Annotate/AnnotateCard";
import type { TokenBlock } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { ReaderSession } from "@/app/(protected)/documents/feature/types/readerSession";
import { sampleIpa, type SampleLang } from "./sampleReader";

import arabic from "./sampleArabic.json";
import metadata from "./sampleLemmas.json";
import usage from "./sampleUsage.json";

const lemmas: Record<SampleLang, Record<number, string[]>> = { ...metadata, ar: arabic.lemmas };

type SampleWordUsage = { note: number; examples: number[] };
const wordUsage: Record<SampleLang, Record<number, SampleWordUsage>> = { ...usage.words, ar: arabic.words };

function sentenceText(block: TokenBlock, sentenceId: number) {
  const indices = block.sentToWordIds[sentenceId] ?? [];
  return indices.map(index => block.words[index] + block.spaces[index]).join("").trim();
}

function paragraphText(block: TokenBlock, sentenceId: number) {
  const indices = block.parToWordIds[block.sentToParIds[sentenceId]] ?? [];
  return indices.map(index => block.words[index] + block.spaces[index]).join("").trim();
}

function alignedGloss(block: TokenBlock, linked: number[]) {
  const words = linked.filter(index => /\p{L}|\p{N}/u.test(block.words[index]));
  return words.map((index, position) => block.words[index] +
    (words[position + 1] === index + 1 ? block.spaces[index] : " ")).join("").trim();
}

function pronunciation(text: string, language: SampleLang) {
  const ipa = sampleIpa(text, language)?.replace(/[-_]/g, "").trim();
  return ipa ? `/${ipa}/` : "";
}

export function sampleAnnotation(
  session: ReaderSession, index: number, form: string, reading: SampleLang, reference: SampleLang,
): { definition: DefineEntry; usage: ExplainEntry } {
  const { src, tgt, align } = session.alignment;
  const [category, lemma = form] = lemmas[reading][index] ?? [];
  const linked = align.tgtToSrc[index] ?? [];
  const sentId = tgt.sentIds[index];
  const word = wordUsage[reading][index];
  return {
    definition: {
      form, posForm: category ?? "", ipaForm: pronunciation(form, reading),
      lemma, posLemma: category ?? "", ipaLemma: pronunciation(lemma, reading),
      gloss: alignedGloss(src, linked),
      srcSentence: sentenceText(src, sentId), srcParagraph: paragraphText(src, sentId),
      tgtSentence: sentenceText(tgt, sentId), tgtParagraph: paragraphText(tgt, sentId),
    },
    usage: {
      explanation: word ? (reference === "ar" ? arabic.notes[word.note] : usage.notes[word.note][reference]).replace("{}", () => `**${tgt.words[index]}**`) : "",
      examples: word?.examples.map(id => ({
        source: reference === "ar" ? arabic.examples[id] : usage.examples[id][reference],
        target: reading === "ar" ? arabic.examples[id] : usage.examples[id][reading],
      })) ?? [],
    },
  };
}
