import type { GlossaryContextTokenSlice } from "@/app/(protected)/documents/feature/types/glossaryItem";
import type { WordSelection } from "./Passage";
import type { ExcerptToken, PassageToken } from "./excerpt";

function sentence(tokens: PassageToken[], selected: number[]): GlossaryContextTokenSlice {
  return {
    words: tokens.map(t => t.word),
    spaces: tokens.map(t => t.space),
    globalWordIds: tokens.map(t => t.id),
    highlightedLocalWordIds: tokens.flatMap((t, i) => selected.includes(t.id) ? [i] : []),
  };
}

function sample(words: string[], ...indices: number[]): GlossaryContextTokenSlice {
  return {
    words, spaces: words.map((_, i) => i < words.length - 2 ? " " : ""),
    globalWordIds: words.map((_, i) => i), highlightedLocalWordIds: indices,
  };
}

const modes = ["multipleChoice", "fillBlank", "listeningRecall"] as const;

export function makeReviewWords(excerpt: { fr: ExcerptToken[]; en: PassageToken[] }, saved: WordSelection[] = []) {
  const selection = saved.length ? saved : excerpt.fr
    .filter(t => t.entry && ["sentier", "rivière", "avant"].includes(t.word))
    .map(token => ({ language: "fr" as const, token }));
  return selection.map(({ language, token }, i) => {
    const { definition, usage } = token.entry!;
    const mode = modes[i % modes.length];
    const answerKey = mode === "multipleChoice" ? definition.gloss : token.word;
    const options = mode === "multipleChoice" ? ["bridge", "forest", "hill", "river"] : ["route", "vallée", "forêt", "colline"];
    const answers = options.filter(option => option !== answerKey).slice(0, 3);
    answers.splice((i + 1) % 4, 0, answerKey);
    const word = {
      mode, answers, answerKey, language, form: token.word, lemma: definition.lemma, gloss: definition.gloss, clip: token.clip,
    };
    // Keep saved words in their original context. Only the demo uses shorter examples.
    if (!saved.length && token.word === "sentier") return {
      ...word,
      prompt: sample(["Le", "sentier", "traverse", "la", "forêt", "."], 1),
      reference: sample(["The", "trail", "crosses", "the", "forest", "."], 1),
      explanation: "A **sentier** is a narrow path, usually made for walking.",
    };
    if (!saved.length && token.word === "rivière") return {
      ...word,
      prompt: sample(["Nous", "avons", "traversé", "la", "rivière", "."], 4),
      reference: sample(["We", "crossed", "the", "river", "."], 3),
      explanation: "The phrase **traverser la rivière** means to cross the river.",
    };
    if (!saved.length && token.word === "avant") return {
      ...word,
      prompt: sample(["Elle", "vérifie", "son", "sac", "avant", "de", "partir", "."], 4),
      reference: sample(["She", "checks", "her", "bag", "before", "leaving", "."], 4),
      contextClip: token.exampleClips[0],
      explanation: "**Avant de partir** means “before leaving.”",
    };
    return {
      ...word, explanation: usage.explanation,
      prompt: sentence(excerpt[language], [token.id]),
      reference: sentence(excerpt.en, token.links),
    };
  });
}

export type ReviewWord = ReturnType<typeof makeReviewWords>[number];
